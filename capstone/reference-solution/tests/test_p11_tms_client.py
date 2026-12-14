"""The TMS client against the system as shipped: complete syncs, rate limits absorbed, safe retries."""

from __future__ import annotations

import httpx
import pytest
from exception_desk.probes import take_snapshot
from exception_desk.tms import IncompleteSync, TmsClient, retry_after_seconds
from p11_support import KEY, System


@pytest.mark.planted("page_cap")
def test_trusting_total_pages_loses_half_the_shipments(shipped: System) -> None:
    """What the sponsor's dashboard did: loop to total_pages at per_page=100."""
    http, _ = shipped
    first = http.get("/api/v1/shipments", params={"per_page": 100}, headers={"X-Api-Key": KEY}).json()
    pages = [
        http.get("/api/v1/shipments", params={"per_page": 100, "page": n}, headers={"X-Api-Key": KEY}).json()
        for n in range(1, first["total_pages"] + 1)
    ]
    assert sum(len(p["shipments"]) for p in pages) == 200 < first["total"] == 400


def test_the_client_gets_every_shipment_despite_the_cap(tms: TmsClient) -> None:
    pros = [s["pro"] for s in tms.shipments()]
    assert len(pros) == len(set(pros)) == 400


def test_a_short_sync_is_an_error_not_a_smaller_list() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        rows = [{"pro": "QF1"}, {"pro": "QF2"}] if page == 1 else []
        return httpx.Response(200, json={"shipments": rows, "total": 3})

    tms = TmsClient(httpx.Client(transport=httpx.MockTransport(handler), base_url="http://t"), KEY)
    with pytest.raises(IncompleteSync, match="paged 2 shipments but the TMS reports 3"):
        list(tms.shipments())


def test_a_full_sync_rides_out_the_rate_limit(shipped: System) -> None:
    http, clock = shipped
    tms = TmsClient(http, KEY, sleep=clock.sleep)
    start = clock.now()
    snap = take_snapshot(tms)
    assert len(snap.shipments) == 400 and len(snap.events) > 1900
    minutes = (clock.now() - start) / 60
    assert tms.requests > 405 and 6 <= minutes <= 8  # ~405 calls at 60 a minute, each 429 retried once


@pytest.mark.planted("retry_after_ms")
@pytest.mark.parametrize(
    ("header", "seconds"),
    [("60000", 60), ("30", 30), ("1500", 1.5), ("600000", 60), ("soon", None), (None, None)],
)
def test_retry_after_is_read_safely(header: str | None, seconds: float | None) -> None:
    assert retry_after_seconds(header) == seconds


def test_without_retry_after_the_client_backs_off_with_jitter() -> None:
    answers = iter([503, 503, 200])
    waits: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(next(answers), json={"codes": []})

    http = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://t")
    assert TmsClient(http, KEY, sleep=waits.append).exception_codes() == set()
    assert len(waits) == 2 and 0 <= waits[0] <= 1 and 0 <= waits[1] <= 2


def test_an_unknown_pro_is_none(tms: TmsClient) -> None:
    assert tms.shipment("QF4199999") is None


def test_reporting_with_the_same_key_records_one_exception(tms: TmsClient) -> None:
    before = len(tms.events("QF4100052"))
    first = tms.report_exception("QF4100052", "WTH", "ice", "test", key="k1")
    again = tms.report_exception("QF4100052", "WTH", "ice", "test", key="k1")
    assert first == again and len(tms.events("QF4100052")) == before + 1
