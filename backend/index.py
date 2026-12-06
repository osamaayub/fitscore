"""Vercel entry point: Vercel's Python runtime serves the ASGI `app` it finds here."""

from app.main import app

__all__ = ["app"]
