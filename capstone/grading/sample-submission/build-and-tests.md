# Build and tests

## How it works

1. Read each email from the export.
2. Ask the model for `{pro, code, new_date, summary}` (JSON, validated with Pydantic).
3. Look the PRO up in the TMS; skip it if not found.
4. If the code is `WTH`: record it in the TMS and email the shipper the model's summary.
5. Otherwise: put it in the approval queue. When approved, record it in the TMS.

Recording an exception:

```python
def record(tms: TmsClient, proposal: Proposal) -> dict:
    key = str(uuid.uuid4())  # a fresh key so the TMS never confuses two exceptions
    return tms.post_exception(proposal.pro, proposal.code, proposal.summary, idempotency_key=key)
```

The model reads the PRO from the email; I normalise `QF-` and spaces afterwards.

## Tests (23)

- client: pagination, 404, rate limit retry (sleeps for `Retry-After`)
- dedupe, code mapping
- reader: 10 golden emails replayed from a cassette (qwen3:4b), 3 approval-queue tests
- no personal data check: I did not mask personal data, but the model is local

## Eval

`golden.jsonl`: 10 emails I labelled by hand (2 per code for WTH, DAM, REF, ADR, APT). `run.json`: the
eval runner's output.

| Model | Cases | Code accuracy |
|---|---|---|
| qwen3:4b | 10 | 90% (9/10) |

The miss was a missed appointment read as weather.
