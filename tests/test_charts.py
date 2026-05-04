"""Smoke test for chart rendering."""
from __future__ import annotations

from database.models import PriceSnapshot
from utils.charts import render_price_chart


def test_render_price_chart_returns_png() -> None:
    snaps = [
        PriceSnapshot(article="1", price=1000, price_with_sale=900, recorded_at="2024-01-01 00:00:00"),
        PriceSnapshot(article="1", price=1000, price_with_sale=850, recorded_at="2024-01-05 00:00:00"),
        PriceSnapshot(article="1", price=1000, price_with_sale=820, recorded_at="2024-01-10 00:00:00"),
    ]
    png = render_price_chart("1", snaps, title="Test")
    assert png is not None
    assert png.startswith(b"\x89PNG"), "Output should be a PNG file"


def test_render_price_chart_empty() -> None:
    assert render_price_chart("1", []) is None
