"""Admin panel."""
from __future__ import annotations

import logging

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from config import Settings
from database import db
from utils.format import format_int

log = logging.getLogger(__name__)
router = Router(name="admin")


def _is_admin(message: Message, settings: Settings) -> bool:
    return (
        settings.admin_id != 0
        and message.from_user is not None
        and message.from_user.id == settings.admin_id
    )


@router.message(Command("admin"))
async def cmd_admin(message: Message, settings: Settings) -> None:
    if not _is_admin(message, settings):
        await message.answer("Команда доступна только администратору.")
        return
    stats = await db.admin_stats()
    users_total = stats["users_total"]
    premium_total = stats["premium_total"]
    tracked_total = stats["tracked_total"]
    new_week = stats["new_users_week"]
    premium_pct = (
        f"{(premium_total / users_total * 100):.0f}%"
        if users_total
        else "0%"
    )
    await message.answer(
        "<b>SellerSpy — Статистика</b>\n\n"
        f"Пользователей: {format_int(users_total)}\n"
        f"Premium: {format_int(premium_total)} ({premium_pct})\n"
        f"Товаров отслеживается: {format_int(tracked_total)}\n"
        f"Новых за неделю: +{format_int(new_week)}\n\n"
        f"Админ ID: <code>{settings.admin_id}</code>",
        parse_mode="HTML",
    )
