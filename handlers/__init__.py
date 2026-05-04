"""Aiogram routers (commands + callback queries)."""

from aiogram import Router

from . import admin, report, start, subscription, track


def build_main_router() -> Router:
    """Combine every feature router into a single root router."""
    root = Router(name="root")
    root.include_router(start.router)
    root.include_router(track.router)
    root.include_router(report.router)
    root.include_router(subscription.router)
    root.include_router(admin.router)
    return root


__all__ = ["build_main_router"]
