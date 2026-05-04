"""Generate price-history PNG charts via matplotlib."""
from __future__ import annotations

import datetime as _dt
import io
import logging
from typing import Iterable, Optional

import matplotlib

# Headless backend so matplotlib works in environments without a display.
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from database.models import PriceSnapshot

log = logging.getLogger(__name__)


def _parse_recorded_at(value: Optional[str]) -> Optional[_dt.datetime]:
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return _dt.datetime.strptime(value, fmt)
        except ValueError:
            continue
    try:
        return _dt.datetime.fromisoformat(value)
    except ValueError:
        return None


def render_price_chart(
    article: str,
    snapshots: Iterable[PriceSnapshot],
    *,
    title: Optional[str] = None,
) -> Optional[bytes]:
    """Build a PNG chart of price dynamics. Returns ``None`` if there's no data."""
    points = []
    for snap in snapshots:
        ts = _parse_recorded_at(snap.recorded_at)
        if ts is None:
            continue
        if snap.price is None and snap.price_with_sale is None:
            continue
        points.append((ts, snap.price, snap.price_with_sale))

    if not points:
        return None

    points.sort(key=lambda p: p[0])
    xs = [p[0] for p in points]
    base = [p[1] for p in points]
    sale = [p[2] for p in points]

    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=120)

    if any(v is not None for v in base):
        ax.plot(
            xs,
            [v if v is not None else float("nan") for v in base],
            label="Без скидки",
            linewidth=2,
            color="#888",
            linestyle="--",
        )
    if any(v is not None for v in sale):
        ax.plot(
            xs,
            [v if v is not None else float("nan") for v in sale],
            label="Со скидкой",
            linewidth=2.5,
            color="#1f77b4",
        )
        # Markers at change points.
        change_xs = []
        change_ys = []
        prev = None
        for ts, _b, s in points:
            if s is None:
                continue
            if prev is None or s != prev:
                change_xs.append(ts)
                change_ys.append(s)
            prev = s
        if change_xs:
            ax.scatter(change_xs, change_ys, color="#1f77b4", s=24, zorder=3)

    ax.set_title(title or f"Динамика цены — {article}")
    ax.set_xlabel("Дата")
    ax.set_ylabel("Цена, ₽")
    ax.grid(True, linestyle=":", alpha=0.4)
    ax.legend(loc="best")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m"))
    fig.autofmt_xdate()
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf.getvalue()
