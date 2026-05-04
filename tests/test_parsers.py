"""Unit tests for the WB response parsers. No network access."""
from __future__ import annotations

import pytest

from parsers.wb_product import (
    WBNotFoundError,
    parse_product_response,
)
from parsers.wb_search import find_position, parse_search_response
from parsers.wb_seller import parse_seller_response


PRODUCT_PAYLOAD_LEGACY = {
    "data": {
        "products": [
            {
                "id": 123456789,
                "name": "Наушники беспроводные XYZ",
                "brand": "ACME",
                "supplier": "TechStore",
                "supplierId": 4242,
                "priceU": 250000,
                "salePriceU": 180000,
                "sale": 28,
                "rating": 4.7,
                "feedbacks": 892,
                "sizes": [
                    {
                        "stocks": [
                            {"qty": 89, "wh": 1},
                            {"qty": 34, "wh": 2},
                            {"qty": 22, "wh": 3},
                        ]
                    }
                ],
            }
        ]
    }
}


PRODUCT_PAYLOAD_NEW = {
    "data": {
        "products": [
            {
                "id": 999,
                "name": "Футляр",
                "brand": "Brand",
                "supplier": "Some seller",
                "supplierId": 11,
                "reviewRating": 4.5,
                "feedbacks": 12,
                "sale": 0,
                "sizes": [
                    {
                        "price": {"basic": 100000, "product": 80000, "total": 80000},
                        "stocks": [{"qty": 5, "wh": 7}],
                    }
                ],
            }
        ]
    }
}


def test_parse_product_legacy_kopecks() -> None:
    info = parse_product_response("123456789", PRODUCT_PAYLOAD_LEGACY)
    assert info.article == "123456789"
    assert info.name == "Наушники беспроводные XYZ"
    assert info.brand == "ACME"
    assert info.seller == "TechStore"
    assert info.seller_id == "4242"
    assert info.price == 2500
    assert info.price_with_sale == 1800
    assert info.sale_percent == 28
    assert info.stock_total == 145
    assert info.rating == pytest.approx(4.7)
    assert info.reviews_count == 892
    assert info.url.endswith("/123456789/detail.aspx")
    assert info.stock_by_warehouse == {1: 89, 2: 34, 3: 22}


def test_parse_product_new_format() -> None:
    info = parse_product_response("999", PRODUCT_PAYLOAD_NEW)
    assert info.price == 1000
    assert info.price_with_sale == 800
    # Sale percent fallback: (1000-800)/1000 = 20
    assert info.sale_percent == 20
    assert info.stock_total == 5
    assert info.rating == pytest.approx(4.5)


def test_parse_product_not_found() -> None:
    with pytest.raises(WBNotFoundError):
        parse_product_response("123", {"data": {"products": []}})


def test_parse_search_response() -> None:
    payload = {
        "data": {
            "products": [
                {"id": 11, "name": "A", "brand": "X"},
                {"id": 22, "name": "B", "brand": "Y", "feedbacks": 5},
                {"id": 33, "name": "C", "brand": "Z"},
            ]
        }
    }
    result = parse_search_response("query", payload)
    assert [item.article for item in result.items] == ["11", "22", "33"]
    assert find_position(result, "22") == 2
    assert find_position(result, "999") is None


def test_parse_seller_response() -> None:
    seller = parse_seller_response(
        "111",
        {
            "supplierName": "Some Supplier",
            "trademark": "Some TM",
            "siteRating": 4.8,
            "saleItemQuantity": 1234,
        },
    )
    assert seller.seller_id == "111"
    assert seller.name == "Some Supplier"
    assert seller.trademark == "Some TM"
    assert seller.rating == pytest.approx(4.8)
    assert seller.sale_count == 1234
