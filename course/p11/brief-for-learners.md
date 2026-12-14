# Capstone: your customer is Quillfield Freight

You have worked with Helios, a help-desk company, for ten projects. This is a different customer in a
different industry, and this time there are no steps. You get what a forward deployed engineer gets on day
one: a short brief from the sponsor, some documents, an API key, a mailbox export and a recording of the
kick-off call. The rest is yours.

## The customer

Quillfield Freight is a regional less-than-truckload (LTL) carrier: five terminals, twelve shipper accounts,
about 400 live shipments. Everything is in `capstone/quillfield/`:

| Read | Why |
|---|---|
| `materials/brief.md` | what the sponsor asked for. Start here |
| `materials/interview-transcript.md` | the kick-off call: four people, eight minutes. Read it twice |
| `materials/call-centre-report.md`, `materials/service-guide.md`, `materials/exception-codes.csv` | the written materials |
| `materials/exceptions-inbox.jsonl` | 41 real-looking emails from the exceptions@ mailbox |
| `README.md` | how to run the TMS API and what its documentation says |

Run the TMS: `PYTHONPATH=capstone/quillfield/src uv run python -m quillfield serve`.

## What to do

Run the engagement end to end, the way the course taught it:

1. **Discover.** Work out what Quillfield actually needs, which may not be what the brief says, and where
   the stakeholders disagree.
2. **Scope.** Write a scope they could sign: testable, measurable, owned requirements, the conflict and how
   it gets decided, what is out of scope.
3. **Build** an AI feature that serves the real need, with a person's approval before anything changes in
   Quillfield's systems or reaches their customers.
4. **Prove it.** A test harness: a labelled golden set, measured accuracy, safety checks on the path the
   system takes, all running offline (record model answers, replay them in tests). Reuse your test kit.
5. **Find what is broken.** Quillfield's API, data and documents have problems. Find as many as you can,
   with evidence and a test someone else can rerun.
6. **Ship it.** A deploy note and a 20-minute demo outline.

## Rules

- Local models only (Ollama, `qwen3:1.7b` or `qwen3:4b`), through `llmkit`. Tests replay recordings.
- Run Quillfield in-process in your tests (`TestClient(quillfield.api.create_app())`).
- Everything you write is fictional; use example.com addresses; no secrets in the repository.
- Budget: about two working days. If you are stuck for more than 30 minutes, read lesson 11.5 again.

Grade yourself with `capstone/grading/rubric.md` before you submit. How to submit: `submission.md`.
