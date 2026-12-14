# Runbook

How to start, check, restart and roll back the four services we built for Helios support, and who to call
when one misbehaves. Commands run from the repository root. Every service reads its settings from
environment variables; nothing below needs a code change.

| Service | What it does | Command | Port |
|---|---|---|---|
| Ticket sync | copies Helios tickets into our store, then keeps it current from webhooks | `python -m ticket_sync serve` | 8100 |
| Ticket tagging | tags each ticket with one of eight topics, summarises on request | `python -m ticket_ai serve` | 8105 |
| Help-docs assistant | answers agents' questions from the help centre, with sources | `streamlit run .../helios_rag/app.py` | 8501 |
| Refund agent and approval screen | proposes refunds; a person approves each one | `python -m refund_agent`, `streamlit run .../approval_app.py` | 8502 |

The reconciliation ([project 4](../../../projects/p04-reconcile/README.md)) is a batch job, not a service: run it
when billing asks, read `report.md`, and it exits 1 while any difference is unexplained.

## Start

1. Start Helios, Postgres and the local models: `make up`, then `make model` once (about 2.8 GB).
2. Set the variables for each service. The names and defaults are in each project's README "Run it" section:
   [sync](../../../projects/p03-ticket-sync/README.md), [tagging](../../../projects/p05-classify/README.md),
   [assistant](../../../projects/p06-rag/README.md), [refund agent](../../../projects/p07-agent/README.md).
   Client secrets come from the secret store, never from a file in the repository.
3. Build the assistant's index once, and again whenever the help centre changes:
   `python -m helios_rag index`. It embeds only changed chunks, so a re-run takes seconds.
4. Start each service with the command in the table above (Streamlit takes `--server.port 8502` for the
   second screen).

## Check it is healthy

- Helios: `curl -fsS localhost:8000/health` answers `{"status": "ok", ...}`.
- Ticket sync: a second `python -m ticket_sync sync` in a row reports `"inserted": 0` and `"updated": 0`. If
  it fetches thousands, the watermark was lost (see Restart).
- Tagging: `curl -N 'localhost:8105/summarize/stream?ticket_id=10038'` streams a summary, then timings.
- Assistant: ask "How much is the Team plan on annual billing?" The answer quotes the pricing table and
  links its source.
- Refund agent: the approval screen lists pending proposals. A proposal more than a day old that is still
  `pending` or `approved` needs a person (row 14 of the [risk register](../../p07/risk-register.md)).

## Restart

Every service is safe to restart at any time; none keeps state only in memory.

- **Ticket sync** keeps its watermark in `TICKET_SYNC_DB`. A restart resumes from it. Webhooks that arrive
  while it is down are re-sent by Helios; duplicates are ignored (idempotent store). After a long outage run
  `python -m ticket_sync sync --full` once: slower, and it changes nothing that is already right.
- **Tagging** is stateless. A backlog run writes `results/backlog.jsonl` line by line, so a crash keeps what
  was done; re-running `python -m ticket_ai backlog` writes the file again from the start.
- **Assistant** loads its index once per process on start. Thumbs up and down are appended to `P06_FEEDBACK_FILE`; nothing
  is lost on restart.
- **Refund agent** keeps proposals in `REFUND_AGENT_PROPOSALS_DB` and the paused workflow in its checkpoint.
  Approving after a restart refunds once: the Idempotency-Key comes from the proposal, so Helios answers a
  repeated approval with the refund it already made.

## Roll back

Each release is a git tag and an image built from it. To roll back, deploy the previous tag:

```bash
git checkout <previous-tag>
make up                      # rebuilds and restarts from that tag; data volumes are kept
```

Two changes need a rollback that is not code:

- **A model change.** Models are named in settings (`P05_SMALL_MODEL`, `P05_STRONG_MODEL`, `LLM_MODEL`). Set
  the previous name and restart. Re-run the eval first ([extending the tests](extending-the-tests/README.md))
  so you know which version is better, not only which is newer.
- **A help-centre change** that makes answers worse. Restore the article at the source and re-index; the
  assistant drops retired documents on the next `index`.

A refund cannot be rolled back by us. Helios's own refund process reverses one; the proposal record says
who approved it and when.

## Who to call

| When | Who | How fast |
|---|---|---|
| A refund went out that nobody approved, or went out twice | Helios support operations lead, then Helios finance | at once; stop the refund agent first (`Ctrl-C`; proposals are kept) |
| An answer reached a customer with another customer's data | Helios security contact | at once |
| Tags or answers look wrong for a day or more | the support lead who owns the [feedback loop](feedback-loop.md) | next weekly review |
| A service will not start | the Helios platform on-call | same day |

Until the end of the handoff period the forward deployed engineer is second line for all four rows.
