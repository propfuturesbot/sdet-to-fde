"""A client for Quillfield's TMS API that does not take the documentation's word for anything.

Pagination stops on an empty page and then checks the count against `total` (never trusts `total_pages`),
429 and 503 are retried with the server's Retry-After or exponential backoff with jitter, and a Retry-After
that cannot be seconds is read as milliseconds and capped. `http` is any httpx.Client, so tests pass a
FastAPI TestClient bound to the in-process system.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Iterator
from typing import Any

import httpx

RETRYABLE = {429, 503}
WINDOW_SECONDS = 60  # the documented rate-limit window: no honest Retry-After is longer


class TmsError(RuntimeError):
    def __init__(self, status: int, body: str) -> None:
        super().__init__(f"TMS answered {status}: {body[:200]}")
        self.status = status


class IncompleteSync(RuntimeError):
    """Paging ended with fewer rows than the server's own total: never hand on a partial list silently."""


def retry_after_seconds(header: str | None) -> float | None:
    """Seconds to wait from a Retry-After header. Quillfield sends milliseconds (60000 for a minute): a
    value longer than the rate-limit window is read as milliseconds, and the wait is capped at the window."""
    if header is None or not header.strip().isdigit():
        return None
    value = float(header)
    if value > WINDOW_SECONDS:
        value /= 1000
    return min(value, WINDOW_SECONDS)


class TmsClient:
    def __init__(
        self,
        http: httpx.Client,
        api_key: str,
        *,
        sleep: Callable[[float], None] = time.sleep,
        max_retries: int = 5,
        rng: random.Random | None = None,
    ) -> None:
        self.http = http
        self.headers = {"X-Api-Key": api_key}
        self.sleep = sleep
        self.max_retries = max_retries
        self.rng = rng or random.Random()
        self.requests = 0  # every HTTP call, retries included: what a sync really costs

    def _send(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        headers = self.headers | kwargs.pop("headers", {})
        for attempt in range(self.max_retries + 1):
            self.requests += 1
            response = self.http.request(method, path, headers=headers, **kwargs)
            if response.status_code not in RETRYABLE or attempt == self.max_retries:
                return response
            wait = retry_after_seconds(response.headers.get("retry-after"))
            # Full jitter: a random wait up to the backoff, so many clients do not retry in lock step.
            self.sleep(wait if wait is not None else self.rng.uniform(0, min(WINDOW_SECONDS, 2**attempt)))
        raise AssertionError("unreachable")

    def _json(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self._send(method, path, **kwargs)
        if response.status_code >= 400:
            raise TmsError(response.status_code, response.text)
        return response.json()

    def shipments(self, **filters: str) -> Iterator[dict[str, Any]]:
        """Every shipment matching the filters. O(n / page size) requests plus one for the empty last page."""
        page, seen, total = 1, 0, None
        while True:
            body = self._json("GET", "/api/v1/shipments", params={**filters, "page": page, "per_page": 100})
            total = body["total"]
            if not body["shipments"]:
                break
            seen += len(body["shipments"])
            yield from body["shipments"]
            page += 1
        if seen != total:
            raise IncompleteSync(f"paged {seen} shipments but the TMS reports {total}")

    def shipment(self, pro: str) -> dict[str, Any] | None:
        response = self._send("GET", f"/api/v1/shipments/{pro}")
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            raise TmsError(response.status_code, response.text)
        found: dict[str, Any] = response.json()
        return found

    def events(self, pro: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = self._json("GET", f"/api/v1/shipments/{pro}/events")["events"]
        return rows

    def exception_codes(self) -> set[str]:
        return {row["code"] for row in self._json("GET", "/api/v1/exception-codes")["codes"]}

    def report_exception(self, pro: str, code: str, note: str, reported_by: str, key: str) -> dict[str, Any]:
        """Safe to retry: the same key always means the same exception (the key is derived by the caller)."""
        body = {"code": code, "note": note, "reported_by": reported_by}
        event: dict[str, Any] = self._json(
            "POST", f"/api/v1/shipments/{pro}/exceptions", json=body, headers={"Idempotency-Key": key}
        )
        return event
