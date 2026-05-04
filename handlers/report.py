"""/report, /chart, /seller commands and related callbacks."""
from __future__ import annotations

import logging
from typing import Optional

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    Message,
)

from database import db
from database.models import PriceSnapshot
from keyboards import inline as kb
from parsers import (
    WBNotFoundError,
    WBParserError,
    WBUnavailableError,
    fetch_product,
    fetch_seller,
)
from parsers.wb_seller import fetch_seller_products
from utils.charts import render_price_chart
from utils.format import (
    escape_html,
    format_int,
    format_rub,
    render_report,
)

log = logging.getLogger(__name__)
router = Router(name="report")


def _extract_id(text: Optional[str]) -> Optional[str]:
    if text is None:
        return None
    digits = "".join(ch for ch in text if ch.isdigit())
    return digits or None


async def _send_report(message: Message, article: str) -> None:
    try:
        product = await fetch_product(article)
    except WBNotFoundError:
        await message.answer(
            f"Товар с артикулом <code>{article}</code> не найден на WB. Проверь правильность.",
            parse_mode="HTML",
        )
        return
    except WBUnavailableError:
        await message.answer("WB временно недоступен. Попробуем снова позже.")
        return
    except WBParserError as exc:
        log.warning("report parse error for %s: %s", article, exc)
        await message.answer("Не удалось разобрать ответ WB. Попробуйте позже.")
        return

    snap = PriceSnapshot(
        article=article,
        price=product.price,
        price_with_sale=product.price_with_sale,
        sale_percent=product.sale_percent,
        stock_total=product.stock_total,
        rating=product.rating,
        reviews_count=product.reviews_count,
    )
    await db.insert_price_snapshot(snap)

    week_ago = await db.get_snapshot_n_days_ago(article, 7)
    new_reviews = await db.count_recent_reviews(article, 7)

    user = None
    is_premium = False
    if message.from_user is not None:
        user = await db.get_user(message.from_user.id)
        is_premium = bool(user and await db.is_premium_active(user))

    tracked = None
    if user is not None:
        tracked = await db.get_tracked_product(user.id, article)

    await message.answer(
        render_report(product, week_ago, new_reviews),
        parse_mode="HTML",
        reply_markup=kb.report_keyboard(article, is_premium=is_premium, notify=tracked),
        disable_web_page_preview=True,
    )


@router.message(Command("report"))
async def cmd_report(message: Message, command: CommandObject) -> None:
    article = _extract_id(command.args)
    if not article:
        await message.answer(
            "Укажите артикул: <code>/report 123456789</code>", parse_mode="HTML"
        )
        return
    await _send_report(message, article)


@router.message(Command("chart"))
async def cmd_chart(message: Message, command: CommandObject) -> None:
    if message.from_user is None:
        return
    article = _extract_id(command.args)
    if not article:
        await message.answer(
            "Укажите артикул: <code>/chart 123456789</code>", parse_mode="HTML"
        )
        return
    user = await db.get_user(message.from_user.id)
    if not user or not await db.is_premium_active(user):
        await message.answer(
            "График цен доступен в Premium. Подключите через /subscribe.",
            reply_markup=kb.upgrade_to_premium_keyboard(),
        )
        return

    snapshots = await db.get_snapshots_since(article, days=30)
    if not snapshots:
        await message.answer(
            "Истории цен пока недостаточно — добавьте товар через /track и подождите."
        )
        return
    png = render_price_chart(article, snapshots)
    if png is None:
        await message.answer("Не удалось построить график — мало данных.")
        return
    file = BufferedInputFile(png, filename=f"price_{article}.png")
    await message.answer_photo(file, caption=f"Динамика цены — {article}")


@router.message(Command("seller"))
async def cmd_seller(message: Message, command: CommandObject) -> None:
    if message.from_user is None:
        return
    seller_id = _extract_id(command.args)
    if not seller_id:
        await message.answer(
            "Укажите ID продавца: <code>/seller 12345</code>", parse_mode="HTML"
        )
        return
    user = await db.get_user(message.from_user.id)
    if not user or not await db.is_premium_active(user):
        await message.answer(
            "Анализ магазина доступен в Premium. Подключите через /subscribe.",
            reply_markup=kb.upgrade_to_premium_keyboard(),
        )
        return

    try:
        seller = await fetch_seller(seller_id)
    except WBNotFoundError:
        await message.answer(f"Продавец <code>{seller_id}</code> не найден.", parse_mode="HTML")
        return
    except WBUnavailableError:
        await message.answer("WB временно недоступен. Попробуем снова позже.")
        return
    except WBParserError as exc:
        log.warning("seller parse error: %s", exc)
        await message.answer("Не удалось разобрать ответ WB. Попробуйте позже.")
        return

    try:
        products = await fetch_seller_products(seller_id, limit=20)
    except WBParserError as exc:
        log.warning("seller catalog parse error: %s", exc)
        products = []

    total_products = len(products)
    avg_rating: Optional[float] = None
    avg_price: Optional[int] = None
    if products:
        ratings = [p.rating for p in products if p.rating is not None]
        prices = [p.price_with_sale for p in products if p.price_with_sale is not None]
        if ratings:
            avg_rating = sum(ratings) / len(ratings)
        if prices:
            avg_price = int(sum(prices) / len(prices))

    top = sorted(
        products,
        key=lambda p: (p.reviews_count or 0),
        reverse=True,
    )[:5]

    lines = [
        f"<b>Анализ магазина: {escape_html(seller.name or seller_id)}</b>",
        "",
        f"Всего товаров (в выборке): {format_int(total_products)}",
    ]
    if avg_rating is not None:
        lines.append(f"Средний рейтинг: {avg_rating:.2f}")
    if avg_price is not None:
        lines.append(f"Средняя цена: {format_rub(avg_price)}")
    if seller.sale_count is not None:
        lines.append(f"Продажи (по WB): {format_int(seller.sale_count)}")

    if top:
        lines.append("")
        lines.append("<b>Топ товаров по отзывам:</b>")
        for idx, p in enumerate(top, start=1):
            rating = f"{p.rating:.2f}" if p.rating is not None else "—"
            price = format_rub(p.price_with_sale or p.price)
            reviews = format_int(p.reviews_count or 0)
            name = p.name or p.article
            lines.append(
                f"{idx}. {escape_html(name)} — {rating} | {price} | {reviews} отзывов"
            )

    await message.answer("\n".join(lines), parse_mode="HTML", disable_web_page_preview=True)


# ---------------------------------------------------------------------------
# Callback handlers
# ---------------------------------------------------------------------------


@router.callback_query(F.data.startswith("report:"))
async def cb_report(query: CallbackQuery) -> None:
    parts = (query.data or "").split(":")
    if len(parts) < 2 or query.message is None:
        await query.answer()
        return
    await _send_report(query.message, parts[1])
    await query.answer()


@router.callback_query(F.data.startswith("refresh:"))
async def cb_refresh(query: CallbackQuery) -> None:
    parts = (query.data or "").split(":")
    if len(parts) < 2 or query.message is None:
        await query.answer()
        return
    await _send_report(query.message, parts[1])
    await query.answer("Обновлено")


@router.callback_query(F.data.startswith("chart:"))
async def cb_chart(query: CallbackQuery) -> None:
    parts = (query.data or "").split(":")
    if len(parts) < 2 or query.from_user is None or query.message is None:
        await query.answer()
        return
    article = parts[1]
    user = await db.get_user(query.from_user.id)
    if not user or not await db.is_premium_active(user):
        await query.answer(
            "График цен доступен в Premium. Подключите через /subscribe.",
            show_alert=True,
        )
        return
    snapshots = await db.get_snapshots_since(article, days=30)
    if not snapshots:
        await query.answer("Истории цен пока недостаточно.", show_alert=True)
        return
    png = render_price_chart(article, snapshots)
    if png is None:
        await query.answer("Не удалось построить график.", show_alert=True)
        return
    file = BufferedInputFile(png, filename=f"price_{article}.png")
    await query.message.answer_photo(file, caption=f"Динамика цены — {article}")
    await query.answer()
