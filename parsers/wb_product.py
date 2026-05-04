"""Parser for Wildberries product details by article number.

Uses the public ``card.wb.ru/cards/v1/detail`` endpoint. This module is
intentionally tolerant about the response shape: WB has shipped both the legacy
``priceU/salePriceU`` fields (kopecks) and the newer ``sizes[].price.{basic,
product, total}`` structure. We try both and convert to whole roubles.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Optional

import aiohttp

log = logging.getLogger(__name__)

PRODUCT_URL = (
    "https://card.wb.ru/cards/v1/detail"
    "?appType=1&curr=rub&dest=-1257786&spp=30&nm={article}"
)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ru,en;q=0.9",
}


class WBParserError(Exception):
    """Base class for parser errors."""


class WBNotFoundError(WBParserError):
    """Product/seller is not present in WB response."""


class WBUnavailableError(WBParserError):
    """WB API is temporarily unavailable / returned non-OK status."""


@dataclass
class ProductInfo:
    article: str
    name: Optional[str] = None
    brand: Optional[str] = None
    seller: Optional[str] = None
    seller_id: Optional[str] = None
    price: Optional[int] = None  # rouble integer, no sale
    price_with_sale: Optional[int] = None  # rouble integer, with sale
    sale_percent: Optional[int] = None
    stock_total: Optional[int] = None
    stock_by_warehouse: dict[int, int] = field(default_factory=dict)
    rating: Optional[float] = None
    reviews_count: Optional[int] = None
    category: Optional[str] = None

    @property
    def url(self) -> str:
        return f"https://www.wildberries.ru/catalog/{self.article}/detail.aspx"


def _kopecks_to_rub(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(round(int(value) / 100))
    except (TypeError, ValueError):
        return None


def _coerce_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _coerce_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_product_response(article: str, payload: dict[str, Any]) -> ProductInfo:
    """Parse the JSON returned by ``PRODUCT_URL`` into :class:`ProductInfo`.

    Raises :class:`WBNotFoundError` if the response has no products for the
    requested article.
    """
    products = (payload.get("data") or {}).get("products") or []
    if not products:
        raise WBNotFoundError(f"Product {article} not found")

    raw = next(
        (p for p in products if str(p.get("id")) == str(article)),
        products[0],
    )

    info = ProductInfo(article=str(article))
    info.name = raw.get("name")
    info.brand = raw.get("brand")
    info.seller = raw.get("supplier") or raw.get("seller")
    seller_id = raw.get("supplierId") or raw.get("sellerId")
    info.seller_id = str(seller_id) if seller_id is not None else None

    info.rating = _coerce_float(raw.get("reviewRating") or raw.get("rating"))
    info.reviews_count = _coerce_int(raw.get("feedbacks") or raw.get("nmReviewsCount"))

    info.category = raw.get("entity") or raw.get("kindId")

    # Pricing -- new format on the size, falling back to legacy kopeck fields.
    price_basic: Optional[int] = None
    price_product: Optional[int] = None
    sizes = raw.get("sizes") or []
    if sizes and isinstance(sizes[0], dict):
        size_price = sizes[0].get("price") or {}
        price_basic = _kopecks_to_rub(size_price.get("basic"))
        price_product = _kopecks_to_rub(
            size_price.get("product") or size_price.get("total")
        )

    if price_basic is None:
        price_basic = _kopecks_to_rub(raw.get("priceU"))
    if price_product is None:
        price_product = _kopecks_to_rub(raw.get("salePriceU"))

    info.price = price_basic
    info.price_with_sale = price_product if price_product is not None else price_basic

    sale = _coerce_int(raw.get("sale"))
    # When the API reports sale=0 but we can see a price difference,
    # compute the percentage from the prices directly.
    if (
        (sale is None or sale == 0)
        and info.price
        and info.price_with_sale is not None
        and info.price > info.price_with_sale
    ):
        sale = int(round((info.price - info.price_with_sale) / info.price * 100))
    info.sale_percent = sale

    # Stocks: the v1 endpoint exposes them through sizes[].stocks[].
    stocks_by_wh: dict[int, int] = {}
    total = 0
    for size in sizes if isinstance(sizes, list) else []:
        if not isinstance(size, dict):
            continue
        for stock in size.get("stocks") or []:
            if not isinstance(stock, dict):
                continue
            qty = _coerce_int(stock.get("qty"))
            wh = _coerce_int(stock.get("wh"))
            if qty is None or qty <= 0:
                continue
            total += qty
            if wh is not None:
                stocks_by_wh[wh] = stocks_by_wh.get(wh, 0) + qty
    info.stock_total = total if (sizes or stocks_by_wh) else None
    info.stock_by_warehouse = stocks_by_wh

    return info


async def fetch_product(
    article: str,
    *,
    session: Optional[aiohttp.ClientSession] = None,
    timeout: float = 12.0,
    retries: int = 2,
) -> ProductInfo:
    """Fetch and parse a product from WB by article number."""
    article = str(article).strip()
    if not article.isdigit():
        raise WBParserError(f"Article must be numeric, got {article!r}")

    url = PRODUCT_URL.format(article=article)
    own_session = session is None
    if own_session:
        session = aiohttp.ClientSession(headers=DEFAULT_HEADERS)
    assert session is not None

    last_exc: Optional[Exception] = None
    try:
        for attempt in range(retries + 1):
            try:
                async with session.get(
                    url, timeout=aiohttp.ClientTimeout(total=timeout)
                ) as resp:
                    if resp.status == 404:
                        raise WBNotFoundError(f"Product {article} not found")
                    if resp.status >= 500:
                        raise WBUnavailableError(
                            f"WB returned {resp.status} for {article}"
                        )
                    if resp.status != 200:
                        raise WBParserError(
                            f"Unexpected WB status {resp.status} for {article}"
                        )
                    payload = await resp.json(content_type=None)
                return parse_product_response(article, payload)
            except WBNotFoundError:
                raise
            except (
                aiohttp.ClientError,
                asyncio.TimeoutError,
                WBUnavailableError,
            ) as exc:
                last_exc = exc
                log.warning(
                    "fetch_product(%s) failed on attempt %s/%s: %s",
                    article,
                    attempt + 1,
                    retries + 1,
                    exc,
                )
                if attempt == retries:
                    raise WBUnavailableError(str(exc)) from exc
                await asyncio.sleep(1.5 * (attempt + 1))
    finally:
        if own_session:
            await session.close()

    # Should never reach here: either we returned, or raised inside the loop.
    raise WBUnavailableError(str(last_exc) if last_exc else "Unknown WB error")
