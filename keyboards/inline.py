"""Inline keyboards builders.

Callback data convention:
    "<action>:<arg1>[:<arg2>]"
Actions:
    report:<article>            -> show /report for article
    chart:<article>             -> show price chart for article
    settings:<article>          -> open notification settings menu
    set:<article>:<field>       -> toggle notification field (price/stock/rating)
    delete:<article>            -> remove tracking
    confirm_del:<article>       -> confirm removal
    cancel:<article>            -> close menu
    sub:buy                     -> open subscribe screen
    sub:status                  -> show status
    refresh:<article>           -> refresh report
"""
from __future__ import annotations

from typing import Optional

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
)

from database.models import TrackedProduct


WB_PRODUCT_URL = "https://www.wildberries.ru/catalog/{article}/detail.aspx"


def product_url(article: str) -> str:
    return WB_PRODUCT_URL.format(article=article)


def report_keyboard(
    article: str,
    *,
    is_premium: bool,
    notify: Optional[TrackedProduct] = None,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text="Открыть на WB", url=product_url(article)
            ),
            InlineKeyboardButton(
                text="Обновить", callback_data=f"refresh:{article}"
            ),
        ]
    ]
    chart_btn = InlineKeyboardButton(
        text=("График цен" if is_premium else "График цен (Premium)"),
        callback_data=f"chart:{article}",
    )
    settings_btn = InlineKeyboardButton(
        text="Настройки уведомлений", callback_data=f"settings:{article}"
    )
    rows.append([chart_btn, settings_btn])
    rows.append(
        [
            InlineKeyboardButton(
                text="Удалить из отслеживания",
                callback_data=f"delete:{article}",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def settings_keyboard(article: str, tp: TrackedProduct) -> InlineKeyboardMarkup:
    def fmt(label: str, on: bool) -> str:
        return f"{'[вкл]' if on else '[выкл]'} {label}"

    rows = [
        [
            InlineKeyboardButton(
                text=fmt("Цена", tp.notify_price),
                callback_data=f"set:{article}:price",
            )
        ],
        [
            InlineKeyboardButton(
                text=fmt("Остатки", tp.notify_stock),
                callback_data=f"set:{article}:stock",
            )
        ],
        [
            InlineKeyboardButton(
                text=fmt("Рейтинг / отзывы", tp.notify_rating),
                callback_data=f"set:{article}:rating",
            )
        ],
        [
            InlineKeyboardButton(
                text="Назад к отчёту", callback_data=f"report:{article}"
            )
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def confirm_delete_keyboard(article: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Да, удалить", callback_data=f"confirm_del:{article}"
                ),
                InlineKeyboardButton(
                    text="Отмена", callback_data=f"cancel:{article}"
                ),
            ]
        ]
    )


def list_item_keyboard(article: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Отчёт", callback_data=f"report:{article}"
                ),
                InlineKeyboardButton(
                    text="Настройки", callback_data=f"settings:{article}"
                ),
                InlineKeyboardButton(
                    text="Удалить", callback_data=f"delete:{article}"
                ),
            ]
        ]
    )


def subscribe_keyboard(price_stars: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"Купить Premium — {price_stars} Stars",
                    callback_data="sub:buy",
                )
            ],
            [
                InlineKeyboardButton(
                    text="Что входит в Premium", callback_data="sub:info"
                )
            ],
        ]
    )


def upgrade_to_premium_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Перейти на Premium", callback_data="sub:buy"
                )
            ]
        ]
    )


def stars_invoice_prices(price_stars: int) -> list[LabeledPrice]:
    return [LabeledPrice(label="SellerSpy Premium (30 дней)", amount=price_stars)]
