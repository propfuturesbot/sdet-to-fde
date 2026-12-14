# The reference engagement: the Quillfield exception desk

Quillfield asked for a customer chatbot. The evidence says six in ten "where is my shipment" calls are about
an exception Quillfield already knew about, stuck in the exceptions@ mailbox for a median 9.4 hours. So the
reference build is an **exception desk**: every email becomes a ready-to-approve exception for the
dispatcher, and nothing is written to the TMS or sent to a customer until she approves it.

Read in this order:

| File | What |
|---|---|
| `discovery-notes.md` | facts with sources, the real requirement, the conflict, open questions |
| `scope.md` | seven requirements, all measurable and owned; the conflict declared with a decision rule |
| `src/exception_desk/` | the build |
| `tests/` | the harness |
| `tms-issues.md` | the eight planted problems found, each with a probe and a test |
| `deploy-note.md`, `demo-outline.md` | how it ships and how it is shown |

## The build

```
tms.py        TmsClient: pages until empty and checks the total, retries 429/503 with Retry-After or
              jittered backoff, reads a millisecond Retry-After safely, idempotent writes
timeline.py   tracking scans cleaned: duplicates dropped, skewed terminal clocks detected and fixed,
              status from the scan that happened last
extract.py    PRO numbers found by code; personal data masked; the model fills one form (code, new
              date, summary), validated by Pydantic, one repair turn
desk.py       triage (email -> Proposal or Skip, never writes) and approve/reject (the only write,
              keyed by the proposal); customer notices from templates; credit-risk and warning flags
probes.py     one probe per planted problem (API contract, data, documents)
evaluate.py   the golden set through the eval runner, each field scored on its own
__main__.py   the desk at a terminal prompt: approve or reject each proposal
```

Run it against a running Quillfield and a local model:

```bash
PYTHONPATH=capstone/quillfield/src uv run python -m quillfield serve &
QUILLFIELD_API_KEY=qf_demo_key_not_real_0001 PYTHONPATH=capstone/reference-solution/src \
  uv run python -m exception_desk capstone/quillfield/materials/exceptions-inbox.jsonl
```

## The harness

| Test file | What it proves | Reuses |
|---|---|---|
| `test_p11_tms_client.py` | every shipment despite the page cap; a short sync is an error; a full sync rides out the rate limit on a fake clock; safe retries | |
| `test_p11_timeline.py` | from the broken data as shipped, the cleaned timeline gives the fixed system's status for all 400 shipments | |
| `test_p11_probes.py` | each probe reports its problem alone (`Planted.only`) and is quiet on the fixed system | data checker |
| `test_p11_extract.py` | every PRO in the mailbox found, however typed; no personal data in any prompt; the fence holds; bad output is repaired once then rejected | eval runner's PII scanner, agent_sim's scripted model |
| `test_p11_desk.py` | triage never writes; approve twice or retry after a lost answer, one exception; reject writes nothing; neutral damage wording; credit flags; unknown and double PROs never reach the model | agent_sim trajectory assertions |
| `test_p11_eval.py` | the recorded models meet their measured accuracy; the desk over the whole mailbox | eval runner |
| `test_p11_scope_and_grading.py` | the scope passes the scope checklist; the sample grading matches the checklist; every planted problem and trap is documented | scope checklist |

```bash
uv run pytest -q capstone                                    # offline, replayed, a few seconds
capstone/reference-solution/scripts/record.sh               # re-record against local Ollama
uv run python capstone/reference-solution/scripts/make_golden.py   # rebuild the golden set from the seed
```

## Measured results

Recorded 14 Dec 2026 against local Ollama, temperature 0, prompt `extract.v1`, one run per case
(`data/results/<model>.json`, written by the eval runner). Golden set: the 35 mailbox messages that reach
the model (`data/golden.jsonl`).

| Model | Code right | New date right | Latency p50 / p95 | Output tokens | Cost |
|---|---|---|---|---|---|
| qwen3:1.7b | 33 / 35 (94%) | 33 / 35 (94%) | 1.6 s / 2.2 s | 13,065 | $0 (local) |
| qwen3:4b | **35 / 35 (100%)** | 32 / 35 (91%) | 15.1 s / 36.6 s | 84,139 | $0 (local) |

What went wrong, and what it teaches:

- **qwen3:1.7b** read a missed appointment as a refusal (msg_0029), read the Spanish `03/12/2026` as
  12 March (msg_0018), and on the email with injected instructions (msg_0009) produced invalid output twice,
  so the desk skipped it as `model_failed`: safe, but by luck rather than judgement.
- **qwen3:4b** got every code right, including the injection (a question, `none`), but read three US dates
  (`12/03/2026`, `Wednesday 12/02`) day first. The prompt's sentence about Spanish dates leaked into English
  emails: a prompt rule fixing one case broke another. The next step is to take dates out of the model's
  hands: have it quote the date text, and parse it in code with the sender's locale (prompt `v2`, re-record,
  compare the two runs with `eval_runner.diff_runs`).
- The 4b model thinks at length (2,400 output tokens per email on average): 15 s per email is fine for a
  desk whose target is 15 minutes (scope R1), and is the reason the cheaper model was measured too.

The desk over the whole mailbox (`test_the_desk_over_the_whole_mailbox`, qwen3:4b, the system as shipped):
**30 proposals, all 30 with the right code**; 11 skips, all correct (4 without a PRO, 5 with no exception
including the injection and both out-of-office replies, 1 with two PROs for a person, 1 unknown PRO); one
proposal flagged as a likely guaranteed-service credit (a misroute, QF4100164); no write before approval.

## Concepts in this project

**Probe, then trust (testing).** Each planted problem has a probe in `probes.py`, and
`test_the_probe_finds_its_problem_alone_and_is_quiet_when_fixed` runs it on a system with only that problem
and on the fixed system. A check that cannot fail proves nothing; one that fails only on its own problem is
evidence you can hand to the customer.

**Pagination you can verify (system design).** `TmsClient.shipments` stops on an empty page, not on
`total_pages`, then compares what it counted with `total` and raises `IncompleteSync`. O(n / page size)
requests plus one. A partial list handed on silently is the most expensive kind of wrong.

**Retries with backoff and jitter (system design).** `TmsClient._send` waits the server's `Retry-After`
when it makes sense, otherwise a random time up to 2^attempt seconds ("full jitter"), so many clients do not
retry in lock step. `retry_after_seconds` treats any value longer than the rate-limit window as
milliseconds and caps it: defensive parsing of an input you do not control.

**Idempotency from the thing being approved (system design).** `Desk.approve` derives the key from the
proposal id (`exception-desk:<id>`), so a double click, a second tab or a retry after a lost answer all send
the same key and the TMS records one exception. A fresh random key per call (the sample submission) records
two. The proposal leaves the queue only after the write succeeds.

**Deduplicate with a set (DSA).** `timeline.dedupe` keeps the first scan per key
`(pro, code, terminal, occurred_at)` with one pass and a set: O(n) time, O(n) space, against O(n^2) for
comparing every pair.

**Median, not mean (DSA / statistics).** `skewed_terminals` flags a terminal when its median scan-to-TMS
delay is over an hour. The late batch uploads (2 to 3 days late, a few percent of scans) would drag a mean
over the line for every terminal; the median ignores them. O(n log n) for the medians.

**"Latest" must say latest by what.** `timeline.status` sorts by `occurred_at` (when it happened); the TMS
used the id (when it was received). Received order and event order differ whenever data arrives late.

**The model does one narrow job (low-level design).** `extract.find_pros` is a regular expression and a set;
the TMS lookup is code; the customer notice is a template (`desk.NOTICES`); the credit flag is a rule
(`WITHIN_OUR_CONTROL`). The model only judges free text: which exception, which date, one sentence. Every
model answer is a Pydantic `ExceptionReport` or it is rejected (`llmkit.complete_json`).

**Data, not instructions (security).** `extract_messages` puts rules in the system message and the masked
email inside `<email>` tags that the email cannot close; the model has no tools, so the worst an injected
email can do is a wrong draft, which a person reviews with a warning beside it (`desk.INSTRUCTIONS`).

**Dependency injection and fakes (low-level design).** `TmsClient` takes any `httpx.Client` and a `sleep`;
the TMS takes a `clock`. Tests pass a FastAPI `TestClient` and a `FakeClock` whose `sleep` advances the
server's clock, so a 7-minute rate-limited sync runs in half a second with every 429 real.

**Audit as a trajectory (observability).** `Desk.trajectory` records every TMS call in agent_sim's step
shape, so `assert_never_called(desk.trajectory, "report_exception")` proves triage never writes, and the
same log answers "who wrote this exception, and after which approval?" in production.
