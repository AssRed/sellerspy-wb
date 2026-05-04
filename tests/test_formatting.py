"""Unit tests for utils.format helpers."""
from __future__ import annotations

from database.models import PriceSnapshot
from parsers.wb_product import ProductInfo
from utils.format import (
    escape_html,
    format_int,
    format_rub,
    percent_change,
    render_price_alert,
    render_rating_alert,
    render_report,
    render_stock_alert,
)


def test_format_helpers() -> None:
    assert format_rub(None) == "—"
    assert format_rub(2500) == "2 500 ₽"
    assert format_int(1234567) == "1 234 567"
    assert format_int(None) == "—"
    assert percent_change(100, 80) == -20.0
    assert percent_change(0, 10) is None
    assert escape_html("<a&b>") == "&lt;a&amp;b&gt;"


def _product() -> ProductInfo:
    return ProductInfo(
        article="123",
        name="Наушники",
        brand="ACME",
        seller="Store",
        seller_id="42",
        price=2500,
        price_with_sale=1800,
        sale_percent=28,
        stock_total=145,
        rating=4.7,
        reviews_count=892,
    )


def test_render_report_with_history() -> None:
    snap = PriceSnapshot(
        article="123",
        price=2500,
        price_with_sale=2000,
        stock_total=312,
        rating=4.7,
        reviews_count=845,
    )
    text = render_report(_product(), snap, new_reviews=47)
    assert "Отчёт по товару" in text
    assert "Артикул" in text and "123" in text
    assert "Изменение за 7 дней" in text
    assert "Рейтинг" in text
    assert "Новых отзывов" in text


def test_render_report_no_history() -> None:
    text = render_report(_product(), week_ago=None, new_reviews=None)
    assert "история собирается" in text


def test_alerts() -> None:
    p = _product()
    assert "Изменение цены" in render_price_alert(p, 1800, 1500)
    assert "Остатки заканчиваются" in render_stock_alert(p, 145, 12)
    rating = render_rating_alert(p, 800, 850, 4.5, 4.7)
    assert "Активность конкурента" in rating
    assert "+50" in rating
