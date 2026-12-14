# The planted bugs, found: Quillfield's TMS and data

*For Joel Ferris (TMS) and Marcus Lindqvist (terminals). Each issue has a probe you can rerun
(`src/exception_desk/probes.py`) and a test that proves the probe reports the problem and goes quiet once it
is fixed (`tests/test_p11_probes.py`). Severity is about our pilot and Quillfield's customers.*

| # | Issue | Severity | Evidence | Probe and test | What the desk does meanwhile |
|---|---|---|---|---|---|
| 1 | `per_page` above 50 is silently served as 50, while the response says 100 and computes `total_pages` from 100 | high: any integration that trusts `total_pages` sees half the shipments (the summer dashboard did) | asked for 100, got 50 of 400; looping to `total_pages` returns 200 | `page_cap`; `test_trusting_total_pages_loses_half_the_shipments` | pages until an empty page, then checks the count against `total` and fails loudly if short (`IncompleteSync`) |
| 2 | 429 `Retry-After` is in milliseconds (`60000`) | medium: a client that honours it sleeps 16 hours | `Retry-After: 60000` for a 60 s window | `retry_after_units`; `test_retry_after_is_read_safely` | reads values above the window as milliseconds and caps the wait at 60 s |
| 3 | an `Idempotency-Key` reused with a different body answers 200 with the first exception | high: a second exception on the same key is lost without an error | second post (DAM) answered 200 with the first event (WTH) | `idempotency_body` | one key per proposal (`exception-desk:<proposal id>`), never per shipment or per email |
| 4 | `status` follows the last scan *received*; late batch uploads (36-60 h late) make **10 delivered shipments show `in_transit`** | high: customer service and any chatbot read this field | 10 shipments, e.g. QF4100004 | `status_order`; `test_the_cleaned_shipped_data_gives_the_fixed_systems_status_for_every_shipment` | recomputes status from the cleaned timeline (by `occurred_at`) |
| 5 | Memphis scans are local time labelled UTC (6 h early in December) | medium: wrong scan times in the portal; contributes to wrong status | median scan-to-TMS delay 6.2 h at MEM, under 15 min at the other four | `clock_skew`; `test_skew_is_judged_by_the_median_so_a_late_batch_is_not_skew` | detects skewed terminals from the data (median delay over 1 h) and reads their times as local |
| 6 | 91 tracking events are resent duplicates with new ids | low for status, high for anything that counts scans (delivery attempts, dwell) | 91 repeated `(pro, code, terminal, occurred_at)` keys | `duplicate_events` (data checker `Unique`) | keeps the first copy of each scan |
| 7 | Kestrel Machine Works (`shp_007`) weights are pounds in the `weight_kg` field | medium: billing by weight and linehaul planning | 28 shipments over the 1,000 kg per piece maximum | `weight_units` (data checker `InRange`) | not used by the desk; reported |
| 8 | the operations binder lists `WX` and `DMG`; the TMS accepts `WTH` and `DAM` (`SHT` retired) | low, but a build that copies the binder gets 422s | `binder_codes` lists DMG, SHT, WX | `binder_codes`; `test_the_operations_binder_uses_codes_the_tms_rejects` | takes codes from the TMS's own list; the binder's customer-contact rule is carried over under the TMS codes (`CUSTOMER_CONTACT`, checked against the CSV by a test) |

A ninth check, that every event belongs to a known shipment, passes (`orphan_events`): it shows the data
probes read the right tables.

## How to rerun

```bash
uv run pytest -q capstone/reference-solution/tests/test_p11_probes.py
```

Against a running TMS, each probe is a function call. The API probes need a key nobody else is using (the
rate-limit probe spends a whole window), and `idempotency_body` writes one exception, so run it on a test
system.

## Suggested fixes, in order

1. Status by `occurred_at`, tie-break by id (issue 4). One line; customers see it every day.
2. Refuse a reused key with a different body (409) (issue 3).
3. Serve up to 100 per page, or report the `per_page` actually served (issue 1).
4. Convert Memphis scans to UTC at the EDI boundary (issue 5); then the desk's correction switches itself
   off, because it is detected from the data.
5. `Retry-After` in seconds (issue 2); dedupe the EDI feed on the scan key (issue 6); convert `shp_007`
   weights and validate kg per piece on booking (issue 7); update the binder (issue 8).
