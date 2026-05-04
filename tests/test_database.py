"""Integration tests for the SQLite repository layer."""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from database import db
from database.models import PriceSnapshot


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    db.configure(path)
    asyncio.run(db.init_db())
    return path


def test_user_lifecycle(db_path: Path) -> None:
    async def run() -> None:
        user = await db.upsert_user(telegram_id=42, username="alice")
        assert user.telegram_id == 42
        assert not user.is_premium
        again = await db.upsert_user(telegram_id=42, username="alice2")
        assert again.id == user.id
        assert again.username == "alice2"

        granted = await db.grant_premium(42, 30)
        assert granted.is_premium
        assert granted.premium_until is not None
        assert await db.is_premium_active(granted)

        await db.revoke_premium(42)
        revoked = await db.get_user(42)
        assert revoked is not None
        assert not revoked.is_premium

    asyncio.run(run())


def test_tracking_and_history(db_path: Path) -> None:
    async def run() -> None:
        user = await db.upsert_user(telegram_id=1, username="bob")
        tracked = await db.add_tracked_product(
            user_id=user.id, wb_article="111", product_name="Item"
        )
        assert tracked.wb_article == "111"
        again = await db.upsert_user(telegram_id=1, username="bob")
        assert again.tracked_count == 1

        items = await db.list_tracked_products(user.id)
        assert len(items) == 1

        # Insert two snapshots and read latest.
        await db.insert_price_snapshot(
            PriceSnapshot(article="111", price=100, price_with_sale=80, stock_total=10)
        )
        await db.insert_price_snapshot(
            PriceSnapshot(article="111", price=120, price_with_sale=90, stock_total=8)
        )
        latest = await db.get_latest_snapshot("111")
        assert latest is not None
        assert latest.price == 120
        assert latest.price_with_sale == 90

        # Update notification settings.
        await db.update_notification_settings(
            user_id=user.id, wb_article="111", notify_price=False, notify_stock=False
        )
        tp = await db.get_tracked_product(user.id, "111")
        assert tp is not None
        assert not tp.notify_price
        assert not tp.notify_stock

        # Remove and verify counter decrement.
        removed = await db.remove_tracked_product(user.id, "111")
        assert removed is True
        items = await db.list_tracked_products(user.id)
        assert items == []
        again2 = await db.upsert_user(telegram_id=1, username="bob")
        assert again2.tracked_count == 0

    asyncio.run(run())


def test_subscribers_of_article(db_path: Path) -> None:
    async def run() -> None:
        u1 = await db.upsert_user(telegram_id=1, username="a")
        u2 = await db.upsert_user(telegram_id=2, username="b")
        await db.add_tracked_product(user_id=u1.id, wb_article="222", product_name=None)
        await db.add_tracked_product(user_id=u2.id, wb_article="222", product_name=None)
        subs = await db.list_subscribers_of_article("222")
        assert {s.user_id for s in subs} == {u1.id, u2.id}

    asyncio.run(run())
