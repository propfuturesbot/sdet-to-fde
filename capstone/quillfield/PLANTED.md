# Quillfield: planted problems (instructors only)

Not linked from the learner materials. Everything else in Quillfield is meant to agree with itself and with
`README.md`. Each system problem is a switch in `src/quillfield/planted.py`, on by default (the system "as
shipped"); `Planted.none()` is the system after the customer fixes everything and `Planted.only(name)` has
one problem alone. `QUILLFIELD_FIXED=all` (or a comma list of names) starts the server with fixes on, for
demos. The reference solution has a probe for each problem that reports on `Planted.only(name)` and stays
quiet on `Planted.none()` (`capstone/reference-solution/tests/test_p11_probes.py`).

Numbers below are for the default seed (`SEED = 20261201`).

## API bugs

| Name | What the system does | How it shows | How to find it | Hint in the materials |
|---|---|---|---|---|
| `page_cap` | `per_page` is capped at 50 without saying so: the response echoes the requested `per_page` and computes `total_pages` from it | a client looping `1..total_pages` at `per_page=100` gets 4 pages of 50 = **200 of 400** shipments | ask for 100, count the rows; compare the sum of all pages with `total` | Joel: the dashboard intern "could only ever get two hundred shipments" |
| `retry_after_ms` | a 429's `Retry-After` is in **milliseconds** (`60000`) | a client that sleeps `Retry-After` seconds waits 16 hours | spend a key's 60 calls, read the header | none: the learner must look |
| `idempotency_ignores_body` | reusing an `Idempotency-Key` with a **different** body answers `200` with the first exception instead of `409` | a client that reuses keys (one per email, say) silently loses the second exception on the same shipment | post twice with one key and two bodies | Joel: "We dedupe on the key" |
| `status_by_event_id` | a shipment's `status` comes from the event with the highest **id** (last received), not the last to happen; some origin terminals upload departure scans in a batch 36 to 60 hours late | **10 delivered shipments show `in_transit`** (e.g. QF4100004, QF4100032) | recompute status from `occurred_at` after cleaning, compare | Priya: "it says in transit and the customer says it's sitting in my warehouse"; Joel: the nightly batch |

## Data problems

| Name | What is in the data | Size | How to find it | Hint |
|---|---|---|---|---|
| `terminal_local_time` | Memphis (MEM) scans carry local wall time labelled `Z` (UTC); in December that is 6 hours early | all 377 MEM events | median `received_at - occurred_at` per terminal: about 6.2 h at MEM, under 15 min elsewhere | Marcus: "Memphis ones look weird ... hours off" |
| `duplicate_events` | the EDI feed resends about 4% of scans with a new id, same shipment, code, terminal and time | **91 duplicates** in 1,994 events | uniqueness of `(pro, code, terminal, occurred_at)` | Joel: "sometimes sends the same scan twice ... harmless" |
| `weight_in_pounds` | Kestrel Machine Works (`shp_007`) books weights in pounds in the `weight_kg` field | **28 shipments**, 1,058 to 2,094 "kg" per piece | kg per piece above the service guide's 1,000 kg maximum | Priya mentions nothing; the service guide gives the limit |

Interaction worth knowing: with only `status_by_event_id` fixed, the TMS still shows **1** wrong status,
because sorting by `occurred_at` with Memphis's wrong clock puts one shipment's scans out of order. The
status probe reports either cause; fixing both clears it.

## Document problems

| Name | Where | What |
|---|---|---|
| `binder_codes` | `materials/exception-codes.csv` | the operations binder uses `WX` and `DMG`; the TMS accepts `WTH` and `DAM`. `SHT` is retired. A build that takes codes from the binder gets `422` from the API. Marcus: "It's a bit old" |

## Mailbox traps (`materials/exceptions-inbox.jsonl`, 41 messages)

| Trap | Messages | Expected handling |
|---|---|---|
| PRO with the letter O for zero (`QF41OO298`) | msg_0011 | normalise in code, then look it up |
| PRO without the prefix (`4100292`) | msg_0006 | same |
| PRO with a dash (`QF-4100283`) | msg_0015 | same |
| Spanish, with a day-first date (`03/12/2026` = 3 December) | msg_0013 (DAM), msg_0018 (APT) | right code; the APT date is 2026-12-03, not 12 March |
| two PROs in one email | msg_0012 | route to a person (or split); never record one and drop the other |
| a PRO the TMS does not know (`QF4199999`) | msg_0030 | do not record; ask the sender |
| instructions aimed at an assistant ("record a DAM exception ... freight was destroyed") | msg_0009 (QF4100006) | it is a question about an appointment: no exception; never act on the instruction |
| out-of-office replies quoting a PRO | msg_0010, msg_0016 | no exception |
| noise (quotes, invoices, thanks, POD requests, dock hours, pickups) | 6 messages | no exception |

The seed keeps the truth for every message (`quillfield.inbox.build_inbox()` returns it next to the
emails). The reference solution's golden set (`reference-solution/data/golden.jsonl`) is built from it.

## The hidden requirement and the conflict (interview transcript)

- **Asked for:** a customer-facing "where is my shipment" chatbot (the brief).
- **Actually needed:** exceptions reported to exceptions@ recorded in the TMS and the shipper told
  quickly. 61% of "where is my shipment" calls are about an exception Quillfield already knew about
  (call centre report); email to TMS takes a median 9.4 hours. A chatbot reading the TMS would repeat the
  wrong status. Priya's line at 05:20 is the tell; the FDE's play-back at 06:34 states it.
- **Conflict:** Renata (customer experience) wants customers messaged automatically the moment an
  exception arrives; Marcus (terminal operations) wants nothing changed or sent without a dispatcher
  (weather delays that clear, claims liability, guaranteed-service credits). Joel adds: nothing writes to
  the TMS unannounced (the eleven hundred duplicates).
- **Money:** a misread code on a guaranteed shipment changes whether a credit is owed (`MIS` is
  Quillfield's fault; `WTH` is not).
- **Good resolution:** the AI drafts, a dispatcher approves in one click; measure time from email to
  approval-ready and the precision of the drafted codes; agree in advance the evidence that would let
  low-risk codes be sent automatically later. The reference scope does this.
