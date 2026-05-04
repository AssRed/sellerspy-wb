"""/start and /help handlers."""
from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from database import db

router = Router(name="start")


WELCOME_TEXT = (
    "<b>SellerSpy WB</b> — мониторинг конкурентов на Wildberries.\n\n"
    "Я отслеживаю цены, остатки и рейтинг по артикулу WB и присылаю уведомления, "
    "когда что-то заметно меняется.\n\n"
    "<b>Быстрый старт:</b>\n"
    "/track <code>123456789</code> — добавить товар в отслеживание\n"
    "/list — мои товары\n"
    "/report <code>123456789</code> — полный отчёт\n"
    "/subscribe — Premium (50 товаров, графики, анализ продавцов)\n"
    "/help — все команды"
)


HELP_TEXT = (
    "<b>Команды бота</b>\n\n"
    "/start — приветствие\n"
    "/help — эта справка\n"
    "/track [артикул] — добавить товар в отслеживание\n"
    "/untrack [артикул] — удалить из отслеживания\n"
    "/list — мои отслеживаемые товары\n"
    "/report [артикул] — полный отчёт по товару\n"
    "/seller [ID] — анализ магазина конкурента (Premium)\n"
    "/chart [артикул] — график динамики цены (Premium)\n"
    "/subscribe — купить Premium\n"
    "/status — статус подписки\n"
    "/admin — панель управления (только админ)"
)


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    if message.from_user is None:
        return
    await db.upsert_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
    )
    await message.answer(WELCOME_TEXT, parse_mode="HTML", disable_web_page_preview=True)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT, parse_mode="HTML", disable_web_page_preview=True)
