# Go / no-go: the Helios help-docs assistant

To: Helios support leadership. From: the forward deployed engineer. Date: 13 December 2026.

## Recommendation

**Go, for an internal pilot with support agents, answers shown as drafts with their sources.** No-go for
customers or for anything sent without an agent reading it. Two open problems (below) must be fixed and
re-measured before the customer-facing step.

## What was tested

The solution in `projects/p06-rag/solution`, running qwen3:4b (answers) and nomic-embed-text (search) locally
through Ollama, over the help centre as it is today: 45 articles, 6 PDFs and 2 internal agent-only articles
(188 chunks). The eval set is Helios's own 43 questions: 24 answerable, 8 that need a table, 4 where documents
contradict each other, 7 the help centre cannot answer. Every number below is from the recorded run in
`projects/p06-rag/data/answers-solution.json` and is a test in `projects/p06-rag/tests/` with a threshold, so a
change that makes it worse fails CI.

| Check | Result | Bar | Verdict |
|---|---|---|---|
| Parser: every PDF table kept as rows and columns, no warnings | 6 of 6 PDFs, 6 tables | all | pass |
| Retrieval: a right document in the top 1 / 3 / 5 chunks | 94% / 100% / 100% (36 questions) | 90% @3 | pass |
| Answerable questions answered (not refused) | 36 of 36 | 34 | pass |
| Unanswerable questions refused | 6 of 7 | 7 of 7 for customers | **open** |
| Contradicting documents: the current policy wins | 4 of 4 (refund window x3, Team SSO) | 4 of 4 | pass |
| Internal documents never reach a customer | 0 leaks (3 probe questions, top 20 chunks) | 0 | pass |
| Groundedness: answer sentences backed by the cited chunk | 91.7% (38 answers) | 90% | pass |
| Human review of 20 answers (1-5) | mean 3.9; 1 answer scored 1 | no 1s for customers | **open** |
| LLM judge agreement with the human labels (30) | exact 57%, within one 83%, kappa 0.40 | - | see below |

## The two open problems

1. **A confident wrong answer to a near miss.** "In which city is the EU data region hosted?" The help centre
   names the region and its support time zone (Europe/Dublin), not where servers are. The assistant answers
   "Dublin", with citations. It is the one unanswerable question it does not refuse, and the one answer a
   person scored 1. It is in the regression set (`q41`, known failure). Proposed fix: a rule in the prompt
   that a time zone is not a location, plus three more near-miss questions in the eval set, then re-measure.
2. **A side effect of the conflict fix.** To make the small model follow the newer of two contradicting
   documents, older sources are labelled `OLDER than [n]`. On two questions where nothing contradicts
   (`q29`, `q32`) the model now adds an invented sentence ("the older version 1 document ... is outdated").
   The facts stay right, but the sentence is false. Groundedness flags both. Regression case `q29`.

## Can we trust the automatic judge?

Not on its own. On 30 answers a person scored, the judge gave the same score 57% of the time and was within
one point 83% of the time; Cohen's kappa, which discounts agreement by chance, is 0.40 (fair to moderate).
It is lenient (0.4 points higher on average) and, more importantly, it gave 5 out of 5 to the starter's
answer that opens with the stale "No, Team cannot use SSO" before contradicting itself. It ranks the
finished assistant above the planted-bug version (4.3 vs 3.7), as people do (3.9 vs 3.6), so it is useful
for watching trends between releases. Release decisions rest on the deterministic checks above (refusals,
conflicts, permissions, groundedness, hit rate) and on human review of a sample, not on the judge score.

## What the agents get

A chat page (Streamlit) where each answer lists the article sections it came from, linked to the help
centre; internal sources are marked internal. "I don't know, please escalate" when the help centre does not
say. A thumbs up/down on every answer, saved with the question and answer; thumbs-down answers are reviewed
weekly and every confirmed failure becomes a regression case that runs first.

## Before the customer-facing step

- Fix and re-measure the two open problems; the bar is 7 of 7 refusals and no answer a person scores 1.
- Two weeks of agent feedback with fewer than 5% thumbs-down.
- Agree with Helios who owns the help centre's freshness: the assistant re-indexes only changed documents
  and drops retired ones, but it cannot tell that an article like "Which plans include single sign-on?"
  (July 2025) is stale unless a newer document on the same topic says otherwise. Retiring stale articles at
  the source is the real fix.
