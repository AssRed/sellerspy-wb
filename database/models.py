"""Data classes and DDL statements for SellerSpy persistence."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional


CREATE_TABLES_SQL: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telegram_id INTEGER UNIQUE NOT NULL,
        username TEXT,
        is_premium INTEGER DEFAULT 0,
        premium_until TEXT,
        tracked_count INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS tracked_products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        wb_article TEXT NOT NULL,
        product_name TEXT,
        is_active INTEGER DEFAULT 1,
        notify_price INTEGER DEFAULT 1,
        notify_stock INTEGER DEFAULT 1,
        notify_rating INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS price_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        article TEXT NOT NULL,
        price INTEGER,
        price_with_sale INTEGER,
        sale_percent INTEGER,
        stock_total INTEGER,
        rating REAL,
        reviews_count INTEGER,
        position_search INTEGER,
        recorded_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS seller_tracking (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        seller_id TEXT NOT NULL,
        seller_name TEXT,
        is_active INTEGER DEFAULT 1,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    """,
)


CREATE_INDEXES_SQL: tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS idx_tracked_products_user ON tracked_products(user_id, is_active)",
    "CREATE INDEX IF NOT EXISTS idx_tracked_products_article ON tracked_products(wb_article, is_active)",
    "CREATE INDEX IF NOT EXISTS idx_price_history_article_recorded ON price_history(article, recorded_at)",
    "CREATE INDEX IF NOT EXISTS idx_seller_tracking_user ON seller_tracking(user_id, is_active)",
)


@dataclass
class User:
    id: int
    telegram_id: int
    username: Optional[str]
    is_premium: bool
    premium_until: Optional[str]
    tracked_count: int
    created_at: str

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "User":
        return cls(
            id=int(row["id"]),
            telegram_id=int(row["telegram_id"]),
            username=row["username"],
            is_premium=bool(row["is_premium"]),
            premium_until=row["premium_until"],
            tracked_count=int(row["tracked_count"] or 0),
            created_at=row["created_at"],
        )


@dataclass
class TrackedProduct:
    id: int
    user_id: int
    wb_article: str
    product_name: Optional[str]
    is_active: bool
    notify_price: bool
    notify_stock: bool
    notify_rating: bool
    created_at: str

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "TrackedProduct":
        return cls(
            id=int(row["id"]),
            user_id=int(row["user_id"]),
            wb_article=str(row["wb_article"]),
            product_name=row["product_name"],
            is_active=bool(row["is_active"]),
            notify_price=bool(row["notify_price"]),
            notify_stock=bool(row["notify_stock"]),
            notify_rating=bool(row["notify_rating"]),
            created_at=row["created_at"],
        )


@dataclass
class PriceSnapshot:
    article: str
    price: Optional[int] = None
    price_with_sale: Optional[int] = None
    sale_percent: Optional[int] = None
    stock_total: Optional[int] = None
    rating: Optional[float] = None
    reviews_count: Optional[int] = None
    position_search: Optional[int] = None
    recorded_at: Optional[str] = None

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "PriceSnapshot":
        return cls(
            article=str(row["article"]),
            price=row["price"],
            price_with_sale=row["price_with_sale"],
            sale_percent=row["sale_percent"],
            stock_total=row["stock_total"],
            rating=row["rating"],
            reviews_count=row["reviews_count"],
            position_search=row["position_search"],
            recorded_at=row["recorded_at"],
        )


@dataclass
class SellerTracking:
    id: int
    user_id: int
    seller_id: str
    seller_name: Optional[str]
    is_active: bool
    created_at: str

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "SellerTracking":
        return cls(
            id=int(row["id"]),
            user_id=int(row["user_id"]),
            seller_id=str(row["seller_id"]),
            seller_name=row["seller_name"],
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
        )
