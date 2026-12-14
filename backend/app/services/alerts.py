"""Outbound notification delivery with signed webhook requests.

The platform does not embed provider SDKs. Configure ``ALERT_WEBHOOK_URL`` to a
small relay (Twilio/SendGrid/WhatsApp Business API adapter or an automation
platform) and ``ALERT_WEBHOOK_SECRET`` to a unique random value. Every request
is signed with HMAC-SHA256 over the exact JSON body so the relay can reject
forged calls.

Dispatch statuses stored in ``alert_dispatches``:

    SENT          the relay accepted the message
    FAILED        the relay was configured but the request failed
    LOGGED_LOCAL  no relay configured; the alert is recorded for in-app use
    IN_APP        the alert is only stored for the in-app feed
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from app.core.config import settings

logger = logging.getLogger("vemu.alerts")


class AlertConfigurationError(RuntimeError):
    """Raised when a webhook URL is configured unsafely."""


@dataclass(frozen=True)
class AlertDelivery:
    status: str
    detail: str = ""


def _validate_webhook_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise AlertConfigurationError("ALERT_WEBHOOK_URL must be a valid HTTP(S) URL.")
    if settings.ENVIRONMENT == "production" and parsed.scheme != "https":
        raise AlertConfigurationError(
            "ALERT_WEBHOOK_URL must use HTTPS in production."
        )


def _signature(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(
        secret.encode("utf-8"), body, hashlib.sha256
    ).hexdigest()


def deliver_alert(
    channel: str,
    recipient: str,
    message: str,
    *,
    webhook_url: str | None = None,
    webhook_secret: str | None = None,
    timeout: float | None = None,
) -> AlertDelivery:
    """Deliver one alert to the configured webhook.

    Never raises for transport failures: the caller records the returned status
    so a provider outage is visible instead of crashing the request.
    """
    if channel.upper() == "IN_APP":
        return AlertDelivery("IN_APP", "Stored for the in-app feed.")

    url = settings.ALERT_WEBHOOK_URL if webhook_url is None else webhook_url
    secret = (
        settings.ALERT_WEBHOOK_SECRET if webhook_secret is None else webhook_secret
    )
    if not url:
        return AlertDelivery("LOGGED_LOCAL", "No ALERT_WEBHOOK_URL configured.")

    _validate_webhook_url(url)
    if settings.ENVIRONMENT == "production" and len(secret) < 32:
        raise AlertConfigurationError(
            "ALERT_WEBHOOK_SECRET must be at least 32 characters when alerts are enabled."
        )

    payload = {
        "event": "vemu.alert",
        "channel": channel.upper(),
        "recipient": recipient,
        "message": message,
        "timestamp": int(time.time()),
    }
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "VEMU-AIML-Alerts/1.0",
        "X-VEMU-Event": "vemu.alert",
    }
    if secret:
        headers["X-VEMU-Signature"] = _signature(secret, body)

    try:
        response = httpx.post(
            url,
            content=body,
            headers=headers,
            timeout=timeout or settings.ALERT_TIMEOUT_SECONDS,
            follow_redirects=False,
            trust_env=False,
        )
    except httpx.HTTPError as exc:
        logger.warning("Alert webhook request failed: %s", exc)
        return AlertDelivery("FAILED", f"Webhook request failed: {exc}")

    if 200 <= response.status_code < 300:
        return AlertDelivery("SENT", f"Webhook accepted with HTTP {response.status_code}.")
    detail = f"Webhook returned HTTP {response.status_code}: {response.text[:300]}"
    logger.warning("Alert webhook rejected the message: %s", detail)
    return AlertDelivery("FAILED", detail)


__all__ = [
    "AlertConfigurationError",
    "AlertDelivery",
    "deliver_alert",
]
