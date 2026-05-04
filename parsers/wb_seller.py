"""Parser for Wildberries seller (supplier) info."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Optional

import aiohttp

from .wb_product import (
    DEFAULT_HEADERS,
    ProductInfo,
    WBNotFoundError,
    WBParserError,
    WBUnavailableError,
    parse_product_response,
)

log = logging.getLogger(__name__)

SELLER_URL = "https://www.wildberries.ru/webapi/seller/data/short/{seller_id}"
SELLER_PRODUCTS_URL = (
    "https://catalog.wb.ru/sellers/v2/catalog"
    "?appType=1&curr=rub&dest=-1257786&supplier={seller_id}"
)


@dataclass
class SellerInfo:
    seller_id: str
    name: Optional[str] = None
    trademark: Optional[str] = None
    rating: Optional[float] = None
    sale_count: Optional[int] = None
    raw: Optional[dict[str, Any]] = None


def _coerce_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _coerce_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_seller_response(seller_id: str, payload: dict[str, Any]) -> SellerInfo:
    if not payload:
        raise WBNotFoundError(f"Seller {seller_id} not found")
    return SellerInfo(
        seller_id=str(seller_id),
        name=payload.get("supplierName") or payload.get("name") or payload.get("title"),
        trademark=payload.get("trademark") or payload.get("tradeMark"),
        rating=_coerce_float(payload.get("siteRating") or payload.get("rating")),
        sale_count=_coerce_int(
            payload.get("saleItemQuantity") or payload.get("salesCount")
        ),
        raw=payload,
    )


async def fetch_seller(
    seller_id: str,
    *,
    session: Optional[aiohttp.ClientSession] = None,
    timeout: float = 12.0,
    retries: int = 2,
) -> SellerInfo:
    """Best-effort fetch of seller short info."""
    seller_id = str(seller_id).strip()
    if not seller_id:
        raise WBParserError("Seller id must not be empty")
    url = SELLER_URL.format(seller_id=seller_id)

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
                        raise WBNotFoundError(f"Seller {seller_id} not found")
                    if resp.status >= 500:
                        raise WBUnavailableError(
                            f"WB returned {resp.status} for seller {seller_id}"
                        )
                    if resp.status != 200:
                        raise WBParserError(
                            f"Unexpected WB status {resp.status} for seller {seller_id}"
                        )
                    payload = await resp.json(content_type=None)
                return parse_seller_response(seller_id, payload or {})
            except WBNotFoundError:
                raise
            except (
                aiohttp.ClientError,
                asyncio.TimeoutError,
                WBUnavailableError,
            ) as exc:
                last_exc = exc
                log.warning(
                    "fetch_seller(%s) attempt %s/%s failed: %s",
                    seller_id,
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

    raise WBUnavailableError(str(last_exc) if last_exc else "Unknown WB error")


async def fetch_seller_products(
    seller_id: str,
    *,
    session: Optional[aiohttp.ClientSession] = None,
    limit: int = 30,
    timeout: float = 12.0,
):
    """Fetch a slice of products from a seller's catalog and parse them."""
    seller_id = str(seller_id).strip()
    if not seller_id:
        raise WBParserError("Seller id must not be empty")
    url = SELLER_PRODUCTS_URL.format(seller_id=seller_id)

    own_session = session is None
    if own_session:
        session = aiohttp.ClientSession(headers=DEFAULT_HEADERS)
    assert session is not None
    try:
        async with session.get(
            url, timeout=aiohttp.ClientTimeout(total=timeout)
        ) as resp:
            if resp.status >= 500:
                raise WBUnavailableError(
                    f"WB returned {resp.status} for seller catalog {seller_id}"
                )
            if resp.status != 200:
                raise WBParserError(
                    f"Unexpected WB status {resp.status} for seller catalog {seller_id}"
                )
            payload = await resp.json(content_type=None)
    finally:
        if own_session:
            await session.close()

    raw_products = (payload.get("data") or {}).get("products") or []
    parsed: list[ProductInfo] = []
    for raw in raw_products[:limit]:
        article = raw.get("id")
        if article is None:
            continue
        try:
            parsed.append(
                parse_product_response(
                    str(article), {"data": {"products": [raw]}}
                )
            )
        except Exception as exc:  # noqa: BLE001
            log.debug("Failed to parse seller product %s: %s", article, exc)
    return parsed


# Re-export commonly used helpers for convenience.
__all__ = [
    "SellerInfo",
    "SELLER_URL",
    "fetch_seller",
    "fetch_seller_products",
    "parse_seller_response",
]
