"""
provider_adapters.py

Thin integration layer for copy-trade providers.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import os

import requests

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("copy_trading.provider_adapters")


@dataclass
class CopyOrder:
    wallet: str
    platform: str
    market_id: str
    token_id: str
    side: str
    price: float
    notional_usd: float
    confidence: float
    category: str
    opened_at_ts: int


class CopyTradingProvider:
    name: str = "base"

    def send(self, order: CopyOrder, dry_run: bool = True) -> dict[str, Any]:
        raise NotImplementedError


class WebhookProvider(CopyTradingProvider):
    name = "webhook"

    def __init__(self, webhook_url: str, timeout_seconds: int = 10):
        self.webhook_url = webhook_url
        self.timeout_seconds = timeout_seconds

    def send(self, order: CopyOrder, dry_run: bool = True) -> dict[str, Any]:
        payload = {
            "provider": self.name,
            "dry_run": dry_run,
            "order": order.__dict__,
        }
        if dry_run:
            logger.info(f"[DRY RUN] Would POST copy order to webhook: {payload}")
            return {"status": "simulated", "provider": self.name, "payload": payload}

        response = requests.post(self.webhook_url, json=payload, timeout=self.timeout_seconds)
        response.raise_for_status()
        return {"status": "sent", "provider": self.name, "response": response.json()}


class KreoProvider(WebhookProvider):
    name = "kreo"

    @classmethod
    def from_env(cls) -> "KreoProvider":
        webhook_url = os.getenv("KREO_WEBHOOK_URL", "").strip()
        if not webhook_url:
            raise ValueError("KREO_WEBHOOK_URL is not set")
        return cls(webhook_url=webhook_url)


class OpenClawProvider(WebhookProvider):
    name = "openclaw"

    @classmethod
    def from_env(cls) -> "OpenClawProvider":
        webhook_url = os.getenv("OPENCLAW_WEBHOOK_URL", "").strip()
        if not webhook_url:
            raise ValueError("OPENCLAW_WEBHOOK_URL is not set")
        return cls(webhook_url=webhook_url)


def build_provider(provider_name: str) -> CopyTradingProvider:
    normalized = provider_name.strip().lower()
    if normalized == "kreo":
        return KreoProvider.from_env()
    if normalized == "openclaw":
        return OpenClawProvider.from_env()
    if normalized == "webhook":
        webhook_url = os.getenv("COPYTRADING_WEBHOOK_URL", "").strip()
        if not webhook_url:
            raise ValueError("COPYTRADING_WEBHOOK_URL is not set")
        return WebhookProvider(webhook_url=webhook_url)
    raise ValueError(f"Unsupported provider: {provider_name}")

