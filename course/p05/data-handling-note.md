# Data-handling note: ticket tagging and summaries

**For:** Helios Support's security reviewer
**System:** the ticket classifier and summariser (`projects/p05-classify`), version classify.v1 / summarize.v1
**Status:** proposed for launch on the existing backlog (2,500 tickets) and on new tickets as they arrive

## What the system does

For each support ticket it suggests a topic (one of eight), a priority and the language, and writes a one-to-two
sentence summary for the agent. A person still reads and answers every ticket; nothing is sent to a customer.

## What personal data is involved

Ticket subjects and bodies are written by your customers' end users. In the seeded backlog, every ticket body
contains the requester's email address, 745 of 2,500 also a phone number, and refund tickets name order ids.
Card numbers and names can appear in free text.

## Where the data goes

| Step | Where it runs | What it sees |
|---|---|---|
| Read the ticket | the service, inside your network | the full ticket |
| **Redact** | the service, before any model call | the full ticket; replaces emails, phone numbers, order ids and card-shaped numbers with placeholders such as `[EMAIL_1]` |
| Tag and summarise | the model: by default a local model (Qwen3 1.7B and 4B, Apache-2.0) on the same host, through Ollama; nothing leaves the host | **only the redacted text** |
| Restore | the service | puts the real values back into the summary shown to the agent |
| Store results | `results/backlog.jsonl` | labels and the **redacted** summary; no personal data |
| Logs | the service's log | ticket id, account id and the **redacted** text; never the raw ticket |

The mapping from placeholder to real value exists only in memory for the duration of one request. It is never
sent, logged or stored.

## How we know

These are automated tests that run on every change (`projects/p05-classify/tests/`):

- **Nothing raw reaches the model.** A spy model client records every message it is sent while tickets with an
  email, a phone number and an order id are tagged, summarised and streamed; the test fails if any of them
  appears (`test_p05_privacy.py`).
- **Nothing raw reaches the logs.** Logs captured during tagging and summarising are scanned with the personal-
  data scanner; any hit fails the build. It exists because the classic leak is not the model call but a debug log
  line that prints the prompt before it is redacted.
- **Nothing raw reaches the results file.** The backlog output is scanned the same way (`test_p05_pipeline.py`).
- **The redactor and the scanner agree** on every ticket of the 57-ticket golden set: each kind the scanner
  finds in the raw ticket is masked, and the redacted ticket scans clean.
- **The cache never crosses customers.** Answers reused for similar tickets are stored per customer account, and
  a test checks that the identical ticket text from another account is not served a cached answer.

The scanner is also a command for your own checks: `python -m eval_runner scan-pii <log folder>` exits non-zero
on any finding and prints masked values only (`d***@example.com`).

## Known limits

- The redactor recognises fixed shapes: emails, North-American phone formats, Helios order ids and 13-19 digit
  card-like numbers. It does not recognise **person names, postal addresses or other countries' phone formats**
  in free text. The seeded tickets contain none of these; real tickets will. Before launch on live data, either
  pass known names (requester and account names) to the redactor, which supports them, or add a named-entity
  detector such as Microsoft Presidio (an optional integration exists, `with_presidio.py`).
- Placeholders keep their type, so the model still learns that a ticket mentions "an order" or "a phone number".
- If a hosted model is used instead of the local one, the redacted text leaves your network. Check the provider's
  terms for retention of prompts and outputs, use of data for training (opt out), the processing region, and
  sub-processors, and record the decision here before switching.

## Retention

The service keeps no ticket text. Results files hold redacted summaries and can follow your normal retention for
ticket metadata. Model calls to the local model leave no copy outside the service's host.

**Contact:** the forward deployed engineer on the Helios account.
