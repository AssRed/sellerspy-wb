"""Wildberries search parser used to estimate a product's position in SERP."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Optional

import aiohttp

from .wb_product import (
    DEFAULT_HEADERS,
    WBParserError,
    WBUnavailableError,
)

log = logging.getLogger(__name__)

SEARCH_URL = (
    "https://search.wb.ru/exactmatch/ru/common/v5/search"
    "?appType=1&curr=rub&dest=-1257786&query={query}&resultset=catalog&suppressSpellcheck=false"
)


@dataclass
class SearchResultItem:
    article: str
    name: Optional[str] = None
    brand: Optional[str] = None
    rating: Optional[float] = None
    reviews_count: Optional[int] = None


@dataclass
class SearchResult:
    query: str
    items: list[SearchResultItem]


def parse_search_response(query: str, payload: dict[str, Any]) -> SearchResult:
    products = (payload.get("data") or {}).get("products") or []
    items: list[SearchResultItem] = []
    for raw in products:
        if not isinstance(raw, dict):
            continue
        article = raw.get("id")
        if article is None:
            continue
        items.append(
            SearchResultItem(
                article=str(article),
                name=raw.get("name"),
                brand=raw.get("brand"),
                rating=_coerce_float(raw.get("reviewRating") or raw.get("rating")),
                reviews_count=_coerce_int(raw.get("feedbacks")),
            )
        )
    return SearchResult(query=query, items=items)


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


async def fetch_search(
    query: str,
    *,
    session: Optional[aiohttp.ClientSession] = None,
    timeout: float = 12.0,
    retries: int = 2,
) -> SearchResult:
    if not query or not query.strip():
        raise WBParserError("Empty search query")
    url = SEARCH_URL.format(query=query.strip().replace(" ", "+"))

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
                    if resp.status >= 500:
                        raise WBUnavailableError(
                            f"WB search returned {resp.status} for {query!r}"
                        )
                    if resp.status != 200:
                        raise WBParserError(
                            f"Unexpected WB search status {resp.status} for {query!r}"
                        )
                    payload = await resp.json(content_type=None)
                return parse_search_response(query, payload)
            except (aiohttp.ClientError, asyncio.TimeoutError, WBUnavailableError) as exc:
                last_exc = exc
                log.warning(
                    "fetch_search(%s) attempt %s/%s failed: %s",
                    query,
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


def find_position(result: SearchResult, article: str) -> Optional[int]:
    """Return 1-based position of ``article`` in the search results, or None."""
    for idx, item in enumerate(result.items, start=1):
        if item.article == str(article):
            return idx
    return None
