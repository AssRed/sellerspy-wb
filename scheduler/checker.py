"""APScheduler-based job that polls WB and sends change notifications."""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

import aiohttp
from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from config import Settings
from database import db
from database.models import PriceSnapshot, TrackedProduct, User
from parsers import (
    WBNotFoundError,
    WBParserError,
    WBUnavailableError,
    fetch_product,
)
from parsers.wb_product import DEFAULT_HEADERS, ProductInfo
from utils.format import (
    render_price_alert,
    render_rating_alert,
    render_stock_alert,
)

log = logging.getLogger(__name__)


def _percent_change(old: Optional[float], new: Optional[float]) -> float:
    if old is None or new is None or old == 0:
        return 0.0
    return abs(new - old) / abs(old) * 100.0


async def _notify(
    bot: Bot,
    user: User,
    text: str,
    *,
    parse_mode: str = "HTML",
) -> None:
    try:
        await bot.send_message(user.telegram_id, text, parse_mode=parse_mode)
    except TelegramAPIError as exc:
        log.warning("Failed to notify user %s: %s", user.telegram_id, exc)


async def _process_subscriber(
    bot: Bot,
    settings: Settings,
    tp: TrackedProduct,
    product: ProductInfo,
    last: Optional[PriceSnapshot],
) -> None:
    if last is None:
        return
    user = await db.get_user_by_internal_id(tp.user_id)
    if user is None:
        return

    # Premium users are notified for everything; free users only for price/stock.
    is_premium = await db.is_premium_active(user)

    # Price alert.
    if tp.notify_price and product.price_with_sale is not None and last.price_with_sale is not None:
        change = _percent_change(last.price_with_sale, product.price_with_sale)
        if change >= settings.price_change_percent:
            await _notify(
                bot,
                user,
                render_price_alert(product, last.price_with_sale, product.price_with_sale),
            )

    # Stock alert.
    if (
        tp.notify_stock
        and product.stock_total is not None
        and last.stock_total is not None
        and last.stock_total > 0
    ):
        drop = (last.stock_total - product.stock_total) / last.stock_total * 100.0
        if drop >= settings.stock_drop_percent:
            await _notify(
                bot,
                user,
                render_stock_alert(product, last.stock_total, product.stock_total),
            )

    # Rating / reviews alert (premium only by spec, but still gated by user toggle).
    if tp.notify_rating and is_premium:
        if (
            product.reviews_count is not None
            and last.reviews_count is not None
            and product.reviews_count > last.reviews_count
        ) or (
            product.rating is not None
            and last.rating is not None
            and abs(product.rating - last.rating) >= 0.1
        ):
            await _notify(
                bot,
                user,
                render_rating_alert(
                    product,
                    last.reviews_count,
                    product.reviews_count,
                    last.rating,
                    product.rating,
                ),
            )


async def check_once(bot: Bot, settings: Settings) -> None:
    """Run a single polling iteration over all tracked articles."""
    articles = await db.list_all_active_articles()
    if not articles:
        log.debug("No active tracked articles to check")
        return

    log.info("Polling %s articles", len(articles))
    async with aiohttp.ClientSession(headers=DEFAULT_HEADERS) as session:
        for article in articles:
            try:
                product = await fetch_product(article, session=session)
            except WBNotFoundError:
                log.info("Article %s no longer exists on WB", article)
                continue
            except WBUnavailableError as exc:
                log.warning("WB unavailable for %s: %s", article, exc)
                continue
            except WBParserError as exc:
                log.warning("Parser error for %s: %s", article, exc)
                continue

            last = await db.get_latest_snapshot(article)

            # Save the new snapshot before notifying so /report stays accurate.
            await db.insert_price_snapshot(
                PriceSnapshot(
                    article=article,
                    price=product.price,
                    price_with_sale=product.price_with_sale,
                    sale_percent=product.sale_percent,
                    stock_total=product.stock_total,
                    rating=product.rating,
                    reviews_count=product.reviews_count,
                )
            )
            if product.name:
                await db.update_tracked_product_name(article, product.name)

            subscribers = await db.list_subscribers_of_article(article)
            for tp in subscribers:
                try:
                    await _process_subscriber(bot, settings, tp, product, last)
                except Exception as exc:  # noqa: BLE001
                    log.exception(
                        "Error notifying tp_id=%s article=%s: %s", tp.id, article, exc
                    )

            # Light rate-limiting between articles.
            await asyncio.sleep(0.4)


def start_scheduler(bot: Bot, settings: Settings) -> AsyncIOScheduler:
    """Start the APScheduler with the configured polling interval."""
    scheduler = AsyncIOScheduler(timezone="UTC")
    interval_hours = max(int(settings.check_interval_hours), 1)
    scheduler.add_job(
        check_once,
        trigger=IntervalTrigger(hours=interval_hours),
        kwargs={"bot": bot, "settings": settings},
        id="wb_check",
        next_run_time=None,
        coalesce=True,
        max_instances=1,
    )
    scheduler.start()
    log.info("Scheduler started, interval=%sh", interval_hours)
    return scheduler
