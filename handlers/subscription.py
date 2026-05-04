"""Telegram Stars subscription handlers."""
from __future__ import annotations

import datetime as _dt
import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    Message,
    PreCheckoutQuery,
)

from config import Settings
from database import db
from keyboards import inline as kb

log = logging.getLogger(__name__)
router = Router(name="subscription")


SUBSCRIBE_TEXT_TEMPLATE = (
    "<b>SellerSpy Premium</b>\n"
    "{price_stars} Stars (~500 ₽) на 30 дней\n\n"
    "В Premium входит:\n"
    "• До {limit} отслеживаемых товаров\n"
    "• Проверка каждые {interval} часа\n"
    "• Графики динамики цены\n"
    "• Анализ магазина продавца\n"
    "• Уведомления по рейтингу и отзывам\n"
)


def _subscribe_text(settings: Settings) -> str:
    return SUBSCRIBE_TEXT_TEMPLATE.format(
        price_stars=settings.premium_price_stars,
        limit=settings.premium_track_limit,
        interval=settings.check_interval_hours,
    )


PREMIUM_PAYLOAD = "sellerspy_premium_30d"


@router.message(Command("subscribe"))
async def cmd_subscribe(message: Message, settings: Settings) -> None:
    await message.answer(
        _subscribe_text(settings),
        parse_mode="HTML",
        reply_markup=kb.subscribe_keyboard(settings.premium_price_stars),
    )


@router.message(Command("status"))
async def cmd_status(message: Message, settings: Settings) -> None:
    if message.from_user is None:
        return
    user = await db.upsert_user(
        telegram_id=message.from_user.id, username=message.from_user.username
    )
    if user.is_premium and await db.is_premium_active(user):
        until = user.premium_until or "—"
        await message.answer(
            f"<b>Premium активен</b>\n"
            f"Действует до: <code>{until}</code> UTC\n"
            f"Лимит: {settings.premium_track_limit} товаров",
            parse_mode="HTML",
        )
    else:
        await message.answer(
            f"<b>Бесплатный план</b>\n"
            f"Используется {user.tracked_count}/{settings.free_track_limit} слотов\n\n"
            f"Перейти на Premium: /subscribe",
            parse_mode="HTML",
        )


@router.callback_query(F.data == "sub:info")
async def cb_sub_info(query: CallbackQuery, settings: Settings) -> None:
    await query.answer()
    if query.message is not None:
        await query.message.answer(
            _subscribe_text(settings),
            parse_mode="HTML",
            reply_markup=kb.subscribe_keyboard(settings.premium_price_stars),
        )


@router.callback_query(F.data == "sub:buy")
async def cb_sub_buy(query: CallbackQuery, settings: Settings) -> None:
    await query.answer()
    if query.message is None or query.bot is None:
        return
    await query.bot.send_invoice(
        chat_id=query.message.chat.id,
        title="SellerSpy Premium",
        description="Premium на 30 дней: 50 товаров, графики, анализ продавцов.",
        payload=PREMIUM_PAYLOAD,
        currency="XTR",
        prices=kb.stars_invoice_prices(settings.premium_price_stars),
    )


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery) -> None:
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def successful_payment(message: Message, settings: Settings) -> None:
    if message.from_user is None or message.successful_payment is None:
        return
    payload = message.successful_payment.invoice_payload
    if payload != PREMIUM_PAYLOAD:
        log.warning("Unexpected payment payload: %s", payload)
        return
    user = await db.upsert_user(
        telegram_id=message.from_user.id, username=message.from_user.username
    )
    granted = await db.grant_premium(message.from_user.id, settings.premium_duration_days)
    until = granted.premium_until or _dt.datetime.utcnow().isoformat()
    await message.answer(
        "<b>Premium активирован!</b>\n"
        f"Лимит: {settings.premium_track_limit} товаров.\n"
        f"Действует до: <code>{until}</code> UTC.\n\n"
        "Спасибо за поддержку!",
        parse_mode="HTML",
    )
    log.info("Granted premium to user %s (db id %s)", message.from_user.id, user.id)
