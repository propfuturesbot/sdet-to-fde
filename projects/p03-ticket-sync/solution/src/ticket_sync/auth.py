"""OAuth 2 client credentials: get a token, keep it, renew it before (and when) it expires.

The token is cached because asking for a new one on every request doubles the traffic and counts against
rate limits. It is renewed a little before `expires_in` runs out (a margin covers clock drift and slow
requests), and `invalidate` lets the client throw it away when Helios answers 401 `token_expired` anyway,
for example after a server restart or when the two clocks disagree.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable

import httpx

log = logging.getLogger(__name__)


class AuthError(Exception):
    """Helios refused our credentials or our token. Retrying will not help; a human has to look."""


class TokenProvider:
    def __init__(
        self,
        http: httpx.AsyncClient,
        client_id: str,
        client_secret: str,
        *,
        clock: Callable[[], float] = time.monotonic,
        refresh_margin: float = 30.0,
    ) -> None:
        self._http = http
        self._client_id = client_id
        self._client_secret = client_secret
        self._clock = clock
        self._refresh_margin = refresh_margin
        self._token: str | None = None
        self._expires_at = 0.0
        # One refresh at a time: ten concurrent requests must not fetch ten tokens.
        self._lock = asyncio.Lock()
        self.fetch_count = 0

    async def get_token(self) -> str:
        async with self._lock:
            if self._token is None or self._clock() >= self._expires_at:
                await self._fetch()
            assert self._token is not None
            return self._token

    def invalidate(self, token: str) -> None:
        """Forget `token` (Helios said it expired). Only if it is still the current one: a concurrent request
        may already have replaced it."""
        if self._token == token:
            self._token = None

    async def _fetch(self) -> None:
        response = await self._http.post(
            "/oauth/token",
            data={
                "grant_type": "client_credentials",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            },
        )
        if response.is_error:
            raise AuthError(f"POST {response.url} answered {response.status_code}: {response.text[:200]}")
        body = response.json()
        expires_in = float(body["expires_in"])
        self._token = body["access_token"]
        # Renew early, but never so early that a short-lived token is renewed on every request.
        self._expires_at = self._clock() + expires_in - min(self._refresh_margin, expires_in / 10)
        self.fetch_count += 1
        log.info("fetched an access token valid for %ss", int(expires_in))
