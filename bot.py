"""Entry point for the SellerSpy WB Telegram bot.

Run with: ``python bot.py`` (with ``.env`` populated and dependencies installed).
"""
from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from config import load_settings
from database import db
from handlers import build_main_router
from scheduler.checker import check_once, start_scheduler


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


async def run() -> None:
    settings = load_settings()
    configure_logging(settings.log_level)
    log = logging.getLogger("sellerspy.bot")

    db.configure(settings.db_path)
    await db.init_db()

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(build_main_router())

    scheduler = start_scheduler(bot, settings)

    # Kick off an initial poll shortly after startup so that snapshots are populated.
    async def _initial_poll() -> None:
        await asyncio.sleep(5)
        try:
            await check_once(bot, settings)
        except Exception as exc:  # noqa: BLE001
            log.exception("Initial WB poll failed: %s", exc)

    asyncio.create_task(_initial_poll())

    log.info("Bot is starting polling")
    try:
        await dp.start_polling(bot, settings=settings)
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if args and args[0] in {"--initdb", "init-db"}:
        # Standalone DB init for ops/CI.
        settings = load_settings()
        configure_logging(settings.log_level)
        db.configure(settings.db_path)
        asyncio.run(db.init_db())
        return 0
    try:
        asyncio.run(run())
    except (KeyboardInterrupt, SystemExit):
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
