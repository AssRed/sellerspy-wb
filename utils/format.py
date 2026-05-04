"""Pure formatting helpers used by handlers and the scheduler."""
from __future__ import annotations

from typing import Optional

from database.models import PriceSnapshot, TrackedProduct
from parsers.wb_product import ProductInfo


def format_rub(value: Optional[int]) -> str:
    if value is None:
        return "—"
    return f"{int(value):,}".replace(",", " ") + " ₽"


def format_int(value: Optional[int]) -> str:
    if value is None:
        return "—"
    return f"{int(value):,}".replace(",", " ")


def format_percent(value: Optional[float]) -> str:
    if value is None:
        return "—"
    return f"{value:+.1f}%"


def percent_change(old: Optional[int], new: Optional[int]) -> Optional[float]:
    if old is None or new is None or old == 0:
        return None
    return (new - old) / old * 100.0


def signed_diff_label(old: Optional[int], new: Optional[int]) -> str:
    pct = percent_change(old, new)
    if pct is None or old is None or new is None:
        return "нет данных"
    diff = new - old
    arrow = "▼" if diff < 0 else ("▲" if diff > 0 else "=")
    return f"{arrow} {format_rub(abs(diff))} ({pct:+.1f}%)"


def render_report(
    product: ProductInfo,
    week_ago: Optional[PriceSnapshot],
    new_reviews: Optional[int],
) -> str:
    """Render the ``/report`` text for a product."""
    lines: list[str] = []
    title = product.name or f"Артикул {product.article}"
    lines.append("<b>Отчёт по товару</b>")
    lines.append("")
    lines.append(f"<b>Название:</b> {escape_html(title)}")
    lines.append(f"<b>Артикул:</b> <code>{product.article}</code>")
    if product.brand:
        lines.append(f"<b>Бренд:</b> {escape_html(product.brand)}")
    if product.seller:
        seller_text = product.seller
        if product.seller_id:
            seller_text = f"{product.seller} (id {product.seller_id})"
        lines.append(f"<b>Продавец:</b> {escape_html(seller_text)}")

    lines.append("")
    lines.append("<b>Цены:</b>")
    lines.append(f"├ Без скидки: {format_rub(product.price)}")
    sale_label = ""
    if product.sale_percent:
        sale_label = f" (-{int(product.sale_percent)}%)"
    lines.append(f"├ Со скидкой: {format_rub(product.price_with_sale)}{sale_label}")
    if week_ago and week_ago.price_with_sale and product.price_with_sale:
        lines.append(
            "└ Изменение за 7 дней: "
            + signed_diff_label(week_ago.price_with_sale, product.price_with_sale)
        )
    else:
        lines.append("└ Изменение за 7 дней: история собирается")

    lines.append("")
    lines.append("<b>Остатки:</b>")
    lines.append(f"├ Сейчас: {format_int(product.stock_total)} шт")
    if week_ago and week_ago.stock_total is not None and product.stock_total is not None:
        diff_pct = percent_change(week_ago.stock_total, product.stock_total)
        diff_pct_str = (
            f"({diff_pct:+.0f}%)" if diff_pct is not None else ""
        )
        lines.append(
            f"└ 7 дней назад: {format_int(week_ago.stock_total)} шт {diff_pct_str}"
        )
    else:
        lines.append("└ 7 дней назад: история собирается")

    lines.append("")
    if product.rating is not None:
        rating_line = f"<b>Рейтинг:</b> {product.rating:.2f}"
        if product.reviews_count is not None:
            rating_line += f" ({format_int(product.reviews_count)} отзывов)"
        lines.append(rating_line)
    if new_reviews is not None:
        lines.append(f"Новых отзывов за неделю: +{new_reviews}")

    return "\n".join(lines)


def render_list_item(
    idx: int,
    product: TrackedProduct,
    snap: Optional[PriceSnapshot],
) -> str:
    name = product.product_name or f"Артикул {product.wb_article}"
    pieces = [f"<b>{idx}. {escape_html(name)}</b>"]
    pieces.append(f"<code>{product.wb_article}</code>")
    if snap:
        price = format_rub(snap.price_with_sale or snap.price)
        stock = format_int(snap.stock_total) + " шт" if snap.stock_total is not None else "—"
        rating = f"{snap.rating:.2f}" if snap.rating is not None else "—"
        pieces.append(f"{price} | {stock} | {rating}")
    return "\n".join(pieces)


def escape_html(text: Optional[str]) -> str:
    if text is None:
        return ""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def render_price_alert(
    product: ProductInfo,
    old_price: int,
    new_price: int,
) -> str:
    diff = new_price - old_price
    pct = percent_change(old_price, new_price) or 0.0
    direction = "Снижение" if diff < 0 else "Повышение"
    return (
        f"<b>Изменение цены у конкурента!</b>\n\n"
        f"Было: {format_rub(old_price)} → Стало: {format_rub(new_price)}\n"
        f"{escape_html(product.name or '')} (арт. <code>{product.article}</code>)\n\n"
        f"{direction} на {format_rub(abs(diff))} ({pct:+.1f}%)"
    )


def render_stock_alert(
    product: ProductInfo,
    old_stock: int,
    new_stock: int,
) -> str:
    return (
        f"<b>Остатки заканчиваются!</b>\n\n"
        f"{escape_html(product.name or '')} (арт. <code>{product.article}</code>)\n"
        f"Осталось: {format_int(new_stock)} шт (было {format_int(old_stock)} шт)\n"
        f"Конкурент может уйти с рынка."
    )


def render_rating_alert(
    product: ProductInfo,
    old_reviews: Optional[int],
    new_reviews: Optional[int],
    old_rating: Optional[float],
    new_rating: Optional[float],
) -> str:
    parts = [
        "<b>Активность конкурента выросла!</b>",
        "",
        f"{escape_html(product.name or '')} (арт. <code>{product.article}</code>)",
    ]
    if old_reviews is not None and new_reviews is not None:
        parts.append(
            f"Новых отзывов: +{new_reviews - old_reviews}"
        )
    if old_rating is not None and new_rating is not None:
        parts.append(f"Рейтинг: {old_rating:.2f} → {new_rating:.2f}")
    return "\n".join(parts)
