"""Short-lived, single-use storage for bulk-generated student credentials.

Why this exists
---------------
Temporary passwords must never be stored in the database. The bulk import route
therefore builds the credentials CSV once, keeps it only in process memory, and
returns an unguessable download token to the administrator. The download
endpoint deletes the entry on the first successful request, so the CSV cannot be
downloaded a second time.

Operational note
----------------
This is intentionally process-local: the module-level vault works for the
current single-process deployment. If the API is later run with multiple
workers, replace this module with a shared one-time store (for example Redis or
a database row encrypted with a per-download key). Restarting the API also
invalidates outstanding links, which is a safe failure mode.
"""
from __future__ import annotations

import secrets
import threading
import time
import csv
import io
from dataclasses import dataclass
from typing import Optional

from app.core.config import settings


@dataclass
class _VaultEntry:
    batch_id: int
    admin_user_id: int
    csv_text: str
    expires_at: float


class CredentialVault:
    def __init__(self) -> None:
        self._entries: dict[str, _VaultEntry] = {}
        self._lock = threading.Lock()

    def _cleanup_expired_locked(self, now: float) -> None:
        for token in [t for t, e in self._entries.items() if e.expires_at <= now]:
            self._entries.pop(token, None)

    def put(self, batch_id: int, admin_user_id: int, csv_text: str) -> tuple[str, int]:
        """Store credentials and return ``(download_token, ttl_seconds)``."""
        now = time.monotonic()
        ttl = max(30, settings.CREDENTIAL_LINK_TTL_SECONDS)
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._cleanup_expired_locked(now)
            self._entries[token] = _VaultEntry(
                batch_id=batch_id,
                admin_user_id=admin_user_id,
                csv_text=csv_text,
                expires_at=now + ttl,
            )
        return token, ttl

    def consume(
        self,
        token: str,
        batch_id: int,
        admin_user_id: int,
    ) -> Optional[str]:
        """Return and permanently delete the CSV for a valid one-time link.

        ``None`` is returned for missing, expired, already-used, or mismatched
        entries so the API can give the same non-enumerating ``410 Gone`` reply.
        """
        now = time.monotonic()
        with self._lock:
            self._cleanup_expired_locked(now)
            entry = self._entries.get(token)
            if entry is None:
                return None
            if entry.batch_id != batch_id or entry.admin_user_id != admin_user_id:
                return None
            if entry.expires_at <= now:
                self._entries.pop(token, None)
                return None
            # Deleting before returning guarantees exactly-once delivery even if
            # the HTTP response is interrupted downstream.
            self._entries.pop(token, None)
            return entry.csv_text


credential_vault = CredentialVault()


def build_credentials_csv(credentials: list[dict[str, str]]) -> str:
    """Build the administrator-only CSV with a UTF-8 BOM for Excel."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["username", "temporary_password"])
    for item in credentials:
        writer.writerow([item["username"], item["temporary_password"]])
    return "\ufeff" + buffer.getvalue()
