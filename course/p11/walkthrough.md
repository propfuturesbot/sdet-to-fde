# Walkthrough notes: the reference solution (lessons 11.9 to 11.12)

Speaker notes for the four walkthrough lessons. Show the files named; run the commands live. Everything
runs offline: `uv run pytest -q capstone` takes a few seconds.

---

## 11.9 The reference solution: discovery and scope (7 min)

**Goal:** show how the engagement turned a chatbot request into an exception desk, using only the
materials the learners had.

1. Open `capstone/quillfield/materials/brief.md`. Read the ask aloud: a "where is my shipment" assistant.
   Note what it does not say: no number, no problem statement, "fast and accurate".
2. Open `call-centre-report.md`, the sample table: 61% of tracking calls are about an exception that was
   already in exceptions@. Then the timing: median 9.4 hours. "The chatbot would read the TMS and say
   'in transit' to six in ten of the calls it exists to remove."
3. The transcript: Priya at 05:20 ("If customers heard from us first ..."), then Renata at 05:30 and Marcus
   at 05:38-06:02. Point out what they agree on at 06:28-06:31: the customer should hear first, from us,
   checked. The FDE's play-back at 06:34 is the move to copy: say it back, get "fair" from everyone.
4. Open `capstone/reference-solution/discovery-notes.md`: every fact has its source; the real requirement
   is one paragraph; the conflict is written as two reasonable positions, not as an obstacle.
5. Open `scope.md` and run the checklist live:

   ```bash
   uv run python -m scope_checklist capstone/reference-solution/scope.md
   ```

   All seven requirements pass. Show R5 and R6: the conflict is *declared* (`Conflicts with`) and resolved
   with a rule: approval for everything in the pilot; after four weeks, a code whose drafts were right 98%
   of the time may skip approval if Marcus and Renata both sign. Neither of them "wins"; the evidence
   decides, and they agreed in advance what evidence.
6. Then run it on the sample submission's scope (`capstone/grading/sample-submission/scope.md`): the
   hidden-conflict finding R2 vs R5 is the same disagreement, hidden in two requirements that cannot both
   hold.

**Takeaway:** the brief is a hypothesis. The materials and the interview test it.

---

## 11.10 The reference solution: build and harness (8 min)

**Goal:** the key build choices and how each is tested.

1. The shape (`src/exception_desk/`): `triage` turns an email into a `Proposal` or a `Skip` and never
   writes; `approve` is the only write. Show `desk.py` top to bottom: it is short.
2. **What the model does, and what it does not.** `extract.py`: PRO numbers are a regular expression
   (`find_pros`, four spellings), checked against the TMS; personal data is masked (`redact`, the eval
   runner's own patterns); the model fills one Pydantic form: code, new date, summary. Customer notices are
   templates. Ask the room: why not let the model find the PRO? (A regex is free, exact and testable; the
   model is none of these.)
3. **Idempotency.** `Desk.approve`: the key is `exception-desk:<proposal id>`. Run
   `test_p11_desk.py::test_approving_writes_once_however_often_it_is_clicked` and
   `test_an_approval_retried_after_a_lost_answer_writes_once`. Contrast the sample submission's `uuid4`.
4. **The client.** `tms.py`: pages until an empty page and checks `total`; backoff with jitter; the
   `Retry-After` guard. Show `test_a_full_sync_rides_out_the_rate_limit`: 400+ requests, 60 a minute,
   about 7 minutes of fake time in half a second, because the client's `sleep` moves the server's clock.
5. **The harness**, one row per tool reused (README table): the scope checklist on the scope, the data
   checker inside the probes, the eval runner on the golden set (and its PII scanner on every prompt),
   agent_sim's scripted model and trajectory assertions on the desk.
6. **The numbers.** Run `uv run pytest -q capstone/reference-solution/tests/test_p11_eval.py` and open
   `data/results/qwen3-4b.json`. qwen3:4b: codes 35/35, dates 32/35; qwen3:1.7b: 33/35 and 33/35, ten times
   faster. Then the misses: the 4b model read three US dates day first, because the prompt's rule about
   Spanish dates leaked into English emails. A fix for one case broke another, and only a per-field eval
   showed it. Every number in the write-up is reproducible from a file in the repository.

**Takeaway:** the model gets the one job only it can do; everything around it is ordinary, testable code.

---

## 11.11 The reference solution: the planted bugs (8 min)

**Goal:** every planted problem, how it was found, and how it is proved.

Open `capstone/reference-solution/tms-issues.md` beside `capstone/quillfield/PLANTED.md`.

| Problem | How it was found | Show |
|---|---|---|
| page cap | Joel's "two hundred shipments"; ask for 100, count | `test_trusting_total_pages_loses_half_the_shipments` |
| Retry-After in ms | read the header you got | `test_retry_after_is_read_safely` |
| idempotency ignores the body | Joel's "we dedupe on the key"; try two bodies | the `idempotency_ignores_body` probe |
| status by event id | Priya's "sitting in my warehouse"; recompute from scan times | `test_the_cleaned_shipped_data_gives_the_fixed_systems_status_for_every_shipment` |
| Memphis local time | Marcus's "hours off"; median delay per terminal | `test_skew_is_judged_by_the_median_so_a_late_batch_is_not_skew` |
| duplicate scans | Joel's "harmless"; a uniqueness check | the data checker's `Unique` |
| pounds as kg | the service guide's 1,000 kg limit | the data checker's `InRange` |
| binder codes | compare the CSV with `/exception-codes` | `test_the_operations_binder_uses_codes_the_tms_rejects` |

Then the method: run `test_p11_probes.py` and explain the two-sided check. Each probe runs on
`Planted.only(name)` (it must report) and `Planted.none()` (it must stay quiet). Demo it live:

```bash
QUILLFIELD_FIXED=page_cap PYTHONPATH=capstone/quillfield/src uv run python -m quillfield serve
```

and show the page cap gone. Point out the interaction in PLANTED.md: fixing the status bug alone still
leaves one wrong status, because of the Memphis clock. Real systems have overlapping causes; a probe
reports the symptom, the write-up separates the causes.

**Takeaway:** every hint was in the transcript. "Harmless", "I think his loop was wrong" and "everyone
knows to ignore it" are where the bugs live.

---

## 11.12 The reference solution: deploy and demo (6 min)

**Goal:** the finished system, how it ships, and how it is shown.

1. `deploy-note.md`: one VM, a local model, read-only mailbox access, exactly one write path. Shadow week
   first (drafts compared with what Denise typed), then a four-week pilot, then the decision meeting.
   "Turn it off" is one line, because nothing depends on it.
2. Run the desk live over the mailbox (with Quillfield serving and a local model), or replay the recorded
   run if the GPU is busy:

   ```bash
   QUILLFIELD_API_KEY=qf_demo_key_not_real_0001 PYTHONPATH=capstone/reference-solution/src \
     uv run python -m exception_desk capstone/quillfield/materials/exceptions-inbox.jsonl
   ```

   Approve a weather delay (no notice), a damage report (the neutral notice), reject one. Show the
   injection email being skipped, and the two-PRO email going to a person.
3. `demo-outline.md`: twenty minutes, opening with Quillfield's own numbers, a failure case shown on
   purpose, and a decision asked for at the end. Compare with the sample submission's "show the mailbox,
   run it, questions".

**Takeaway:** a demo is an argument for a decision, made with the customer's own numbers.
