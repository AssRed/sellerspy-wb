"""Tracking commands and callback handlers."""
from __future__ import annotations

import logging
from typing import Optional

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from config import Settings
from database import db
from database.models import PriceSnapshot, TrackedProduct, User
from keyboards import inline as kb
from parsers import (
    WBNotFoundError,
    WBParserError,
    WBUnavailableError,
    fetch_product,
)
from utils.format import escape_html, render_list_item

log = logging.getLogger(__name__)
router = Router(name="track")


def _extract_article(text: Optional[str]) -> Optional[str]:
    if text is None:
        return None
    text = text.strip()
    if not text:
        return None
    digits = "".join(ch for ch in text if ch.isdigit())
    return digits or None


def _track_limit_for(user: User, settings: Settings) -> int:
    return settings.premium_track_limit if user.is_premium else settings.free_track_limit


@router.message(Command("track"))
async def cmd_track(
    message: Message, command: CommandObject, settings: Settings
) -> None:
    if message.from_user is None:
        return
    article = _extract_article(command.args)
    if not article:
        await message.answer(
            "Укажите артикул: <code>/track 123456789</code>", parse_mode="HTML"
        )
        return

    user = await db.upsert_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
    )
    if await db.get_tracked_product(user.id, article):
        await message.answer("Этот товар уже в твоём списке отслеживания.")
        return

    limit = _track_limit_for(user, settings)
    if user.tracked_count >= limit:
        if user.is_premium:
            await message.answer(
                f"Достигнут лимит Premium-плана ({limit} товаров). "
                "Удалите ненужные через /list."
            )
        else:
            await message.answer(
                f"Лимит {limit} товаров исчерпан. Удалите один или перейдите на Premium через /subscribe.",
                reply_markup=kb.upgrade_to_premium_keyboard(),
            )
        return

    try:
        product = await fetch_product(article)
    except WBNotFoundError:
        await message.answer(
            f"Товар с артикулом <code>{article}</code> не найден на WB. "
            "Проверь правильность.",
            parse_mode="HTML",
        )
        return
    except WBUnavailableError:
        await message.answer(
            "WB временно недоступен. Попробуем снова позже.",
        )
        return
    except WBParserError as exc:
        log.warning("track parse error for %s: %s", article, exc)
        await message.answer("Не удалось разобрать ответ WB. Попробуйте позже.")
        return

    tracked = await db.add_tracked_product(
        user_id=user.id, wb_article=article, product_name=product.name
    )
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

    await message.answer(
        "Добавил в отслеживание:\n"
        f"<b>{escape_html(product.name or article)}</b>\n"
        f"Артикул: <code>{article}</code>\n\n"
        f"Используется {user.tracked_count + 1}/{limit} слотов.",
        parse_mode="HTML",
        reply_markup=kb.report_keyboard(
            article, is_premium=user.is_premium, notify=tracked
        ),
    )


@router.message(Command("untrack"))
async def cmd_untrack(message: Message, command: CommandObject) -> None:
    if message.from_user is None:
        return
    article = _extract_article(command.args)
    if not article:
        await message.answer(
            "Укажите артикул: <code>/untrack 123456789</code>", parse_mode="HTML"
        )
        return
    user = await db.get_user(message.from_user.id)
    if not user:
        await message.answer("Сначала используйте /start.")
        return
    removed = await db.remove_tracked_product(user.id, article)
    if removed:
        await message.answer("Удалил из отслеживания.")
    else:
        await message.answer("Этот артикул и так не отслеживается.")


@router.message(Command("list"))
async def cmd_list(message: Message, settings: Settings) -> None:
    if message.from_user is None:
        return
    user = await db.upsert_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
    )
    items = await db.list_tracked_products(user.id)
    limit = _track_limit_for(user, settings)
    plan = "Premium" if user.is_premium else "бесплатных"

    if not items:
        await message.answer(
            f"Список пуст ({user.tracked_count}/{limit} {plan}).\n"
            "Добавьте первый товар: <code>/track 123456789</code>",
            parse_mode="HTML",
        )
        return

    header = f"<b>Мои товары ({user.tracked_count}/{limit} {plan})</b>"
    await message.answer(header, parse_mode="HTML")

    for idx, tp in enumerate(items, start=1):
        snap = await db.get_latest_snapshot(tp.wb_article)
        text = render_list_item(idx, tp, snap)
        await message.answer(
            text,
            parse_mode="HTML",
            reply_markup=kb.list_item_keyboard(tp.wb_article),
        )

    if not user.is_premium and user.tracked_count >= limit:
        await message.answer(
            "Достигнут лимит бесплатного плана.",
            reply_markup=kb.upgrade_to_premium_keyboard(),
        )


# ---------------------------------------------------------------------------
# Callback handlers
# ---------------------------------------------------------------------------


def _split(data: Optional[str]) -> list[str]:
    return (data or "").split(":")


async def _ensure_user(query: CallbackQuery) -> Optional[User]:
    if query.from_user is None:
        return None
    return await db.upsert_user(
        telegram_id=query.from_user.id, username=query.from_user.username
    )


@router.callback_query(F.data.startswith("settings:"))
async def cb_settings(query: CallbackQuery) -> None:
    parts = _split(query.data)
    if len(parts) < 2:
        await query.answer()
        return
    article = parts[1]
    user = await _ensure_user(query)
    if user is None:
        return
    tp = await db.get_tracked_product(user.id, article)
    if tp is None:
        await query.answer("Этот артикул больше не отслеживается.", show_alert=True)
        return
    if query.message is not None:
        await query.message.edit_reply_markup(reply_markup=kb.settings_keyboard(article, tp))
    await query.answer()


@router.callback_query(F.data.startswith("set:"))
async def cb_set(query: CallbackQuery) -> None:
    parts = _split(query.data)
    if len(parts) < 3:
        await query.answer()
        return
    _, article, field = parts[0], parts[1], parts[2]
    user = await _ensure_user(query)
    if user is None:
        return
    tp = await db.get_tracked_product(user.id, article)
    if tp is None:
        await query.answer("Этот артикул больше не отслеживается.", show_alert=True)
        return
    if field == "price":
        new_value = not tp.notify_price
        await db.update_notification_settings(
            user_id=user.id, wb_article=article, notify_price=new_value
        )
        tp = TrackedProduct(**{**tp.__dict__, "notify_price": new_value})
    elif field == "stock":
        new_value = not tp.notify_stock
        await db.update_notification_settings(
            user_id=user.id, wb_article=article, notify_stock=new_value
        )
        tp = TrackedProduct(**{**tp.__dict__, "notify_stock": new_value})
    elif field == "rating":
        new_value = not tp.notify_rating
        await db.update_notification_settings(
            user_id=user.id, wb_article=article, notify_rating=new_value
        )
        tp = TrackedProduct(**{**tp.__dict__, "notify_rating": new_value})
    else:
        await query.answer()
        return
    if query.message is not None:
        await query.message.edit_reply_markup(reply_markup=kb.settings_keyboard(article, tp))
    await query.answer("Сохранено")


@router.callback_query(F.data.startswith("delete:"))
async def cb_delete(query: CallbackQuery) -> None:
    parts = _split(query.data)
    if len(parts) < 2:
        await query.answer()
        return
    article = parts[1]
    if query.message is not None:
        await query.message.edit_reply_markup(
            reply_markup=kb.confirm_delete_keyboard(article)
        )
    await query.answer()


@router.callback_query(F.data.startswith("confirm_del:"))
async def cb_confirm_delete(query: CallbackQuery) -> None:
    parts = _split(query.data)
    if len(parts) < 2:
        await query.answer()
        return
    article = parts[1]
    user = await _ensure_user(query)
    if user is None:
        return
    removed = await db.remove_tracked_product(user.id, article)
    text = "Удалил из отслеживания." if removed else "Артикул уже не отслеживается."
    if query.message is not None:
        try:
            await query.message.edit_text(text)
        except Exception:  # noqa: BLE001 - fall back if edit fails
            await query.message.answer(text)
    await query.answer()


@router.callback_query(F.data.startswith("cancel:"))
async def cb_cancel(query: CallbackQuery) -> None:
    user = await _ensure_user(query)
    parts = _split(query.data)
    article = parts[1] if len(parts) >= 2 else ""
    if user is not None and article:
        tp = await db.get_tracked_product(user.id, article)
        if tp is not None and query.message is not None:
            await query.message.edit_reply_markup(
                reply_markup=kb.report_keyboard(
                    article, is_premium=user.is_premium, notify=tp
                )
            )
    await query.answer("Отменено")
