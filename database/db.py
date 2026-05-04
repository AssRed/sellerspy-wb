"""Async SQLite connection helpers and high-level repository functions."""
from __future__ import annotations

import datetime as _dt
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Iterable, Optional, Sequence

import aiosqlite

from .models import (
    CREATE_INDEXES_SQL,
    CREATE_TABLES_SQL,
    PriceSnapshot,
    SellerTracking,
    TrackedProduct,
    User,
)

log = logging.getLogger(__name__)

_DB_PATH: Optional[Path] = None


def configure(db_path: Path) -> None:
    """Configure the database file location for subsequent connections."""
    global _DB_PATH
    db_path.parent.mkdir(parents=True, exist_ok=True)
    _DB_PATH = db_path


def get_db_path() -> Path:
    if _DB_PATH is None:
        raise RuntimeError("Database is not configured. Call database.db.configure() first.")
    return _DB_PATH


@asynccontextmanager
async def connect() -> AsyncIterator[aiosqlite.Connection]:
    """Yield a configured aiosqlite connection with row factory and FK pragma."""
    db = await aiosqlite.connect(get_db_path())
    try:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA foreign_keys = ON")
        yield db
    finally:
        await db.close()


async def init_db() -> None:
    """Create tables and indexes if they do not exist yet."""
    async with connect() as db:
        for stmt in CREATE_TABLES_SQL:
            await db.execute(stmt)
        for stmt in CREATE_INDEXES_SQL:
            await db.execute(stmt)
        await db.commit()
    log.info("Database initialised at %s", get_db_path())


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------


async def upsert_user(telegram_id: int, username: Optional[str]) -> User:
    async with connect() as db:
        await db.execute(
            """
            INSERT INTO users (telegram_id, username)
            VALUES (?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
                username = excluded.username
            """,
            (telegram_id, username),
        )
        await db.commit()
        row = await _fetch_one(
            db, "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
        )
    assert row is not None
    return User.from_row(row)


async def get_user(telegram_id: int) -> Optional[User]:
    async with connect() as db:
        row = await _fetch_one(
            db, "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
        )
    return User.from_row(row) if row else None


async def get_user_by_internal_id(user_id: int) -> Optional[User]:
    async with connect() as db:
        row = await _fetch_one(
            db, "SELECT * FROM users WHERE id = ?", (user_id,)
        )
    return User.from_row(row) if row else None


async def list_user_ids() -> list[int]:
    async with connect() as db:
        cur = await db.execute("SELECT telegram_id FROM users")
        rows = await cur.fetchall()
    return [int(r["telegram_id"]) for r in rows]


async def grant_premium(telegram_id: int, duration_days: int) -> User:
    until = _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(days=duration_days)
    until_str = until.replace(microsecond=0, tzinfo=None).isoformat(sep=" ")
    async with connect() as db:
        await db.execute(
            """
            UPDATE users
               SET is_premium = 1, premium_until = ?
             WHERE telegram_id = ?
            """,
            (until_str, telegram_id),
        )
        await db.commit()
    user = await get_user(telegram_id)
    if user is None:
        raise RuntimeError(f"User {telegram_id} not found after grant_premium")
    return user


async def revoke_premium(telegram_id: int) -> None:
    async with connect() as db:
        await db.execute(
            "UPDATE users SET is_premium = 0, premium_until = NULL WHERE telegram_id = ?",
            (telegram_id,),
        )
        await db.commit()


async def is_premium_active(user: User) -> bool:
    """Pure helper: check premium flag against premium_until (UTC)."""
    if not user.is_premium:
        return False
    if not user.premium_until:
        return True
    try:
        until = _dt.datetime.fromisoformat(user.premium_until)
    except ValueError:
        return False
    if until.tzinfo is not None:
        until = until.astimezone(_dt.timezone.utc).replace(tzinfo=None)
    return until >= _dt.datetime.now(_dt.timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------------------
# Tracked products
# ---------------------------------------------------------------------------


async def add_tracked_product(
    *, user_id: int, wb_article: str, product_name: Optional[str]
) -> TrackedProduct:
    async with connect() as db:
        cur = await db.execute(
            """
            INSERT INTO tracked_products (user_id, wb_article, product_name)
            VALUES (?, ?, ?)
            """,
            (user_id, wb_article, product_name),
        )
        new_id = cur.lastrowid
        await db.execute(
            "UPDATE users SET tracked_count = tracked_count + 1 WHERE id = ?",
            (user_id,),
        )
        await db.commit()
        row = await _fetch_one(
            db, "SELECT * FROM tracked_products WHERE id = ?", (new_id,)
        )
    assert row is not None
    return TrackedProduct.from_row(row)


async def get_tracked_product(user_id: int, wb_article: str) -> Optional[TrackedProduct]:
    async with connect() as db:
        row = await _fetch_one(
            db,
            """
            SELECT * FROM tracked_products
             WHERE user_id = ? AND wb_article = ? AND is_active = 1
            """,
            (user_id, wb_article),
        )
    return TrackedProduct.from_row(row) if row else None


async def list_tracked_products(user_id: int) -> list[TrackedProduct]:
    async with connect() as db:
        cur = await db.execute(
            """
            SELECT * FROM tracked_products
             WHERE user_id = ? AND is_active = 1
             ORDER BY created_at ASC
            """,
            (user_id,),
        )
        rows = await cur.fetchall()
    return [TrackedProduct.from_row(r) for r in rows]


async def list_all_active_articles() -> list[str]:
    async with connect() as db:
        cur = await db.execute(
            "SELECT DISTINCT wb_article FROM tracked_products WHERE is_active = 1"
        )
        rows = await cur.fetchall()
    return [str(r["wb_article"]) for r in rows]


async def list_subscribers_of_article(wb_article: str) -> list[TrackedProduct]:
    async with connect() as db:
        cur = await db.execute(
            """
            SELECT * FROM tracked_products
             WHERE wb_article = ? AND is_active = 1
            """,
            (wb_article,),
        )
        rows = await cur.fetchall()
    return [TrackedProduct.from_row(r) for r in rows]


async def remove_tracked_product(user_id: int, wb_article: str) -> bool:
    async with connect() as db:
        cur = await db.execute(
            """
            UPDATE tracked_products
               SET is_active = 0
             WHERE user_id = ? AND wb_article = ? AND is_active = 1
            """,
            (user_id, wb_article),
        )
        deactivated = cur.rowcount or 0
        if deactivated:
            await db.execute(
                "UPDATE users SET tracked_count = MAX(tracked_count - ?, 0) WHERE id = ?",
                (deactivated, user_id),
            )
        await db.commit()
    return deactivated > 0


async def update_tracked_product_name(article: str, name: str) -> None:
    async with connect() as db:
        await db.execute(
            "UPDATE tracked_products SET product_name = ? WHERE wb_article = ?",
            (name, article),
        )
        await db.commit()


async def update_notification_settings(
    *,
    user_id: int,
    wb_article: str,
    notify_price: Optional[bool] = None,
    notify_stock: Optional[bool] = None,
    notify_rating: Optional[bool] = None,
) -> None:
    sets: list[str] = []
    values: list[Any] = []
    if notify_price is not None:
        sets.append("notify_price = ?")
        values.append(int(notify_price))
    if notify_stock is not None:
        sets.append("notify_stock = ?")
        values.append(int(notify_stock))
    if notify_rating is not None:
        sets.append("notify_rating = ?")
        values.append(int(notify_rating))
    if not sets:
        return
    values.extend([user_id, wb_article])
    async with connect() as db:
        await db.execute(
            f"""
            UPDATE tracked_products
               SET {', '.join(sets)}
             WHERE user_id = ? AND wb_article = ?
            """,
            values,
        )
        await db.commit()


# ---------------------------------------------------------------------------
# Price history
# ---------------------------------------------------------------------------


async def insert_price_snapshot(snap: PriceSnapshot) -> None:
    async with connect() as db:
        await db.execute(
            """
            INSERT INTO price_history (
                article, price, price_with_sale, sale_percent,
                stock_total, rating, reviews_count, position_search
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snap.article,
                snap.price,
                snap.price_with_sale,
                snap.sale_percent,
                snap.stock_total,
                snap.rating,
                snap.reviews_count,
                snap.position_search,
            ),
        )
        await db.commit()


async def get_latest_snapshot(article: str) -> Optional[PriceSnapshot]:
    async with connect() as db:
        row = await _fetch_one(
            db,
            """
            SELECT * FROM price_history
             WHERE article = ?
             ORDER BY recorded_at DESC
             LIMIT 1
            """,
            (article,),
        )
    return PriceSnapshot.from_row(row) if row else None


async def get_snapshot_n_days_ago(article: str, days: int) -> Optional[PriceSnapshot]:
    async with connect() as db:
        row = await _fetch_one(
            db,
            """
            SELECT * FROM price_history
             WHERE article = ? AND recorded_at <= datetime('now', ?)
             ORDER BY recorded_at DESC
             LIMIT 1
            """,
            (article, f"-{int(days)} days"),
        )
    return PriceSnapshot.from_row(row) if row else None


async def get_snapshots_since(article: str, days: int) -> list[PriceSnapshot]:
    async with connect() as db:
        cur = await db.execute(
            """
            SELECT * FROM price_history
             WHERE article = ? AND recorded_at >= datetime('now', ?)
             ORDER BY recorded_at ASC
            """,
            (article, f"-{int(days)} days"),
        )
        rows = await cur.fetchall()
    return [PriceSnapshot.from_row(r) for r in rows]


async def count_recent_reviews(article: str, days: int) -> Optional[int]:
    """Difference between latest reviews_count and the one ``days`` days ago."""
    latest = await get_latest_snapshot(article)
    earlier = await get_snapshot_n_days_ago(article, days)
    if not latest or latest.reviews_count is None:
        return None
    if not earlier or earlier.reviews_count is None:
        return None
    return max(latest.reviews_count - earlier.reviews_count, 0)


# ---------------------------------------------------------------------------
# Seller tracking
# ---------------------------------------------------------------------------


async def add_seller_tracking(
    *, user_id: int, seller_id: str, seller_name: Optional[str]
) -> SellerTracking:
    async with connect() as db:
        await db.execute(
            """
            INSERT INTO seller_tracking (user_id, seller_id, seller_name)
            VALUES (?, ?, ?)
            """,
            (user_id, seller_id, seller_name),
        )
        await db.commit()
        row = await _fetch_one(
            db,
            """
            SELECT * FROM seller_tracking
             WHERE user_id = ? AND seller_id = ?
             ORDER BY id DESC LIMIT 1
            """,
            (user_id, seller_id),
        )
    assert row is not None
    return SellerTracking.from_row(row)


async def list_seller_tracking(user_id: int) -> list[SellerTracking]:
    async with connect() as db:
        cur = await db.execute(
            """
            SELECT * FROM seller_tracking
             WHERE user_id = ? AND is_active = 1
             ORDER BY created_at ASC
            """,
            (user_id,),
        )
        rows = await cur.fetchall()
    return [SellerTracking.from_row(r) for r in rows]


# ---------------------------------------------------------------------------
# Admin / stats
# ---------------------------------------------------------------------------


async def admin_stats() -> dict[str, Any]:
    async with connect() as db:
        users_total = (await _scalar(db, "SELECT COUNT(*) FROM users")) or 0
        premium_total = (
            await _scalar(db, "SELECT COUNT(*) FROM users WHERE is_premium = 1")
        ) or 0
        tracked_total = (
            await _scalar(
                db, "SELECT COUNT(*) FROM tracked_products WHERE is_active = 1"
            )
        ) or 0
        new_week = (
            await _scalar(
                db,
                "SELECT COUNT(*) FROM users WHERE created_at >= datetime('now','-7 days')",
            )
        ) or 0
    return {
        "users_total": int(users_total),
        "premium_total": int(premium_total),
        "tracked_total": int(tracked_total),
        "new_users_week": int(new_week),
    }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


async def _fetch_one(
    db: aiosqlite.Connection, sql: str, params: Iterable[Any] = ()
) -> Optional[aiosqlite.Row]:
    cur = await db.execute(sql, tuple(params))
    return await cur.fetchone()


async def _scalar(
    db: aiosqlite.Connection, sql: str, params: Sequence[Any] = ()
) -> Any:
    cur = await db.execute(sql, tuple(params))
    row = await cur.fetchone()
    if not row:
        return None
    return row[0]
