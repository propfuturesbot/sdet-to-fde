# Project 5 instructor notes: "Tag and summarize every ticket, without sending customer data out"

The starter (`projects/p05-classify/starter/src/ticket_ai/`) is the solution with three planted bugs. Everything
else is identical: `diff -r solution/src starter/src` shows only the lines below (in `classify.py` and
`prompts/classify.v1.md`). The starter runs, tags English tickets about as well as the solution, and passes every
test that does not look for the bugs.

## The planted bugs

| Bug (marker) | Where | What the starter does | The fix |
|---|---|---|---|
| `non-english-fails` | `prompts/classify.v1.md` | says "You tag English support tickets ... If the ticket is not written in English, use the label "other"", and its three few-shot examples are all English | tell the model tickets come in any language and to tag by meaning; show a French and a German example |
| `free-text-label` | `classify.py`, `TicketTag` | `label: str` (the eight labels are only listed in the field's description), so `{"label": "other"}` or `"account_access"` is valid and passes silently | `label: Label`, a `Literal` of the eight topics: a made-up label fails validation, gets one repair turn, then raises |
| `email-in-logs` | `classify.py`, `classify` | logs `prompt=<the raw ticket text>` before redacting it: every requester's email (and phone, order id) is in the log | log after redaction, the redacted text only |

The first two bugs hide each other, which is the point of lessons 5.44-5.45: with `label: str`, the "other"
labels from the English-only prompt are valid JSON, so nothing errors; the accuracy on non-English tickets is
simply zero. Fix only `free-text-label` and the non-English tickets start *raising* (StructuredOutputError after
the repair turn), which is better: loud. Fix the prompt too and they are tagged correctly.

## Which tests catch which bug

| Bug | Tests (in `projects/p05-classify/tests/`) | Lesson |
|---|---|---|
| `non-english-fails` | `test_p05_golden.py`: `test_strong_model_on_non_english_tickets`, `test_routed_accuracy_on_the_whole_golden_set`; `test_p05_eval_cli.py`: `test_eval_cli_replays_the_golden_set` | 5.44 "the prompt that fails on non-English tickets": found with the golden set's per-language breakdown (`eval_runner run ... ` prints mean exact by tag) |
| `free-text-label` | `test_p05_classify.py`: `test_valid_json_with_a_made_up_label_is_rejected` (3 cases), `test_a_made_up_label_gets_one_repair_turn`; `test_p05_golden.py`: `test_every_answer_is_one_of_the_eight_labels` (the `in_set` scorer) | 5.13-5.14, 5.45 "valid JSON with the wrong label" |
| `email-in-logs` | `test_p05_privacy.py`: `test_logs_hold_no_personal_data` (caplog + the PII scanner) | 5.46-5.47 the scanner finds the leak, then the fix |

Note that `test_classify_sends_only_redacted_text` passes on the starter: the model never sees the email, only
the log does. That is a good discussion point for 5.52 ("where else personal data could leak": traces, errors,
caches, screenshots): redacting the model call is not the same as redacting the system.

## What the real models did with the bugs (recorded, replayed in the tests)

- **qwen3:1.7b ignored the English-only instruction** and tagged every non-English ticket correctly (100%), so
  `test_small_model_on_non_english_tickets` passes on both trees and is deliberately not a bug-catcher. Use it:
  "a stronger model follows a bad prompt more faithfully; testing only the cheap model would have missed this".
- **qwen3:4b obeyed it**: non-English accuracy 25-71% per language, 80.7% overall, six answers "other".
- **On a few tickets qwen3:4b never answered.** It looped in its reasoning ("Wait, no, the user's instruction
  says ...", over 22,000 tokens in 270 s) and the call timed out, so no answer could be recorded: on the
  starter those tickets replay as `error: CassetteMiss` in the eval runner's failure table (t10017, t10006,
  t10061, and t90006 when routed). Point at them: a contradictory prompt can cost unbounded time, not just
  accuracy, which is why production calls need timeouts.
- `free-text-label` let those "other" answers through as valid JSON: `mean_in_set` 0.84 on the starter's 4B run.
- The routed setup on the starter: 82.5%; on the solution: 96.5%. `eval_runner diff` between the starter's and
  the solution's 4B runs shows 10 better, 0 worse (the six "other" and four time-outs).

Results: solution 57 passed, 1 skipped (Presidio); starter 48 passed, 9 xfailed, 1 skipped; eval runner 18
passed, 1 skipped (DeepEval). Under a second in all, no model and no network.

## The other lessons, and where they live

| Lesson | Code | Tests |
|---|---|---|
| 5.2-5.4 tokens, cost | `ChatResult` tokens; `eval_runner/cost.py` | `test_cost_and_latency_per_call` |
| 5.8-5.9 instructions, few-shot | `prompts/classify.v1.md` | golden tests |
| 5.10-5.11 variance, temperature | `eval_runner run --repeats 5` | `test_repeats_measure_agreement_and_average_the_score` |
| 5.12-5.13 JSON, schema | `classify.TicketTag`, `complete_json` | `test_broken_answers_are_rejected` |
| 5.15-5.18 streaming, SSE, TTFT | `summarize.stream_summary`, `service._events` | `test_p05_service.py`, `test_stream_endpoint_replays_a_real_summary` |
| 5.21-5.24 redaction, restoring names | `redact.Redactor` (`names=`), `restore_stream` | `test_p05_redact.py` |
| 5.27 routing | `routing.Router` | `test_p05_routing.py`, `test_routed_accuracy_on_the_whole_golden_set` |
| 5.28-5.29 caching | `cache.CachingClient`, `cache.SemanticCache` | `test_p05_cache.py`, incl. `test_semantic_cache_never_crosses_accounts` |
| 5.30 prompt versions | `prompts/load_prompt` | `test_prompts_are_loaded_by_name_and_version` |
| 5.36 the whole backlog | `pipeline.run_backlog`, `python -m ticket_ai backlog` | `test_p05_pipeline.py` |
| 5.39-5.43 eval runner | `testkit/eval_runner/` | `testkit/eval_runner/tests/` |
| 5.48-5.49 DeepEval, promptfoo | `test_eval_runner_deepeval.py`, `promptfooconfig.yaml` | skipped without DeepEval; promptfoo not in CI |

## Teaching points and likely mistakes

- **"The JSON parsed, so it works."** Show `test_every_answer_is_one_of_the_eight_labels` failing on the starter
  with every answer parsed fine. A schema proves shape; only a golden set proves correctness.
- **Total accuracy hides a group.** On the starter the English score is high and the total looks tolerable;
  the per-tag table shows es/de/fr/pt at zero. Ask students who uses the product in Spanish.
- **Redacting with the model's help.** Someone will propose "ask the model to remove personal data". That sends
  the personal data to the model. Redaction must happen before the boundary.
- **Fuzzy matching labels.** `FuzzyMatch` gives "billing" vs "login" 0.5. Fuzzy scorers are for free text.
- **Semantic cache across customers.** Ask: what does acc_0002 see if acc_0001's cached answer is served? The
  cache is per account by construction, not by a filter someone can forget.
- **Self-reported confidence.** The small model says 1.0 almost every time, including when it is wrong. Routing
  on it barely escalates; this is the lead-in to routing on validation failures and on eval data instead.
- **Cassettes and prompts.** Editing a prompt makes the replay tests fail with `CassetteMiss`. That is the
  feature: record (`scripts/record.sh`), look at the new answers, then commit prompt and cassette together.
