# Deploy note: the exception desk pilot

*For Joel Ferris. What runs where, what it touches, how to turn it off.*

## What runs

| Piece | Where | Notes |
|---|---|---|
| `exception_desk` (Python 3.12) | one small VM on Quillfield's network, beside the TMS | no inbound traffic; reads the mailbox, calls the TMS API and the model |
| local model (Ollama, `qwen3:4b`) | the same VM or the GPU box Joel already has | no customer text leaves the network (scope R7); `qwen3:1.7b` is the fallback (measured: README) |
| mailbox reader | IMAP to exceptions@, read-only, marks nothing as read | the pilot reads a copy; Denise's inbox is unchanged |
| approval screen | the dispatcher's browser, inside the network | the pilot uses the terminal prompt (`python -m exception_desk`); a web screen is phase 1.5 |

## Configuration

| Setting | Value | Secret? |
|---|---|---|
| `QUILLFIELD_API_KEY` | a service key for the desk only (not the demo keys) | yes: Joel's secret store, never in the repo |
| `LLM_BASE_URL`, `LLM_MODEL` | `http://<gpu-box>:11434/v1`, `qwen3:4b` | no |
| TMS base URL | `https://tms.internal.quillfield.example.com` | no |

## What it can change

Exactly one thing: `POST /api/v1/shipments/{pro}/exceptions`, only from `Desk.approve`, only after a
dispatcher approves, with `Idempotency-Key: exception-desk:<proposal id>` and `reported_by` set to the
dispatcher. Customer notices are queued for customer service, never sent by the desk.

## Rollout

1. **Shadow week.** The desk drafts proposals for every email; nobody approves in the desk; Denise keeps
   working as today. We compare its drafts with what she typed (scope R3) and its timings (R1).
2. **Pilot, four weeks.** Denise approves in the desk. Weekly report: R1, R2, R3, R4 and R5 numbers, and
   every rejected proposal with its reason.
3. **Decision meeting** with Marcus and Renata at the end of week 4 (scope R5 resolution).

## Watch

- proposals waiting more than 15 minutes (R1); a model call over 30 s; `IncompleteSync` or repeated 429s
  from the TMS; any `report_exception` without a decision record (must be zero, R5).
- The desk logs every TMS call as a trajectory step (`Desk.trajectory`); ship them to the existing log
  store with the proposal id.

## Turn it off

Stop the service. Nothing else depends on it: proposals in the queue are not written, Denise reads
exceptions@ as before. Exceptions already approved stay in the TMS as normal events.

## Before production

- Fix or confirm the TMS issues (`tms-issues.md`), especially 3 (idempotency) and 4 (status).
- Re-record and re-run the golden set on the production model and prompt (`scripts/record.sh`).
- A second dispatcher trained on the approve screen.
