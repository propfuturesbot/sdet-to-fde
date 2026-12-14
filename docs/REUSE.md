# Reuse: open-source code, models and data we can use

What we can take instead of building, part by part. Licences were checked on 2026-12-13 against the
project's own metadata: the GitHub licence API / `LICENSE` file (`gh api repos/<owner>/<repo>/license`),
PyPI JSON metadata (`https://pypi.org/pypi/<pkg>/json`), Hugging Face model and dataset cards
(`https://huggingface.co/api/{models|datasets}/<id>`) and the Kaggle dataset API. "Verified" means one of
those sources was read; the URL given is where to re-check. Versions are the latest on PyPI on that date.

Our rule (see `ARCHITECTURE.md`): MIT, BSD-2/3, Apache-2.0, ISC, PostgreSQL, CC0 and CC-BY-4.0 are fine and
get a line in `THIRD_PARTY_NOTICES.md`. GPL/AGPL/LGPL, CC-BY-NC/ND/SA, Elastic/SSPL/"research" licences are not
used in our code or data. Running an unmodified copyleft tool as a separate local Docker container or CLI
(Grafana, MinIO) is a different thing from shipping it; it is noted where it happens.

**Action column:** *dependency* = add to `pyproject.toml` / Docker Compose; *copy code* = vendor or adapt
snippets with attribution; *copy data* = put rows into the repo or eval sets; *reference only* = read for ideas,
copy nothing; *avoid*.

Part numbers follow `sdet-to-fde-course/outline.json` (Part 3 = APIs and integrations ... Part 9 = Production
operations).

---

## Across parts: core stack and test tooling

| Name | What we'd use it for | Licence (verified? source) | Action |
|---|---|---|---|
| FastAPI 0.168 | Helios app | MIT (yes, pypi.org/pypi/fastapi) | dependency |
| SQLAlchemy 2.1 | ORM for Helios, billing | MIT (yes, PyPI) | dependency |
| Pydantic 2 | schemas, LLM output validation | MIT (yes, github.com/pydantic/pydantic) | dependency |
| httpx 0.29 | HTTP client everywhere | BSD-3-Clause (yes, PyPI) | dependency |
| uvicorn, sse-starlette | serving, SSE streaming (Part 5) | BSD-3-Clause both (yes, PyPI) | dependency |
| Faker 40 | deterministic seed data | MIT (yes, PyPI) | dependency |
| pytest-playwright / Playwright | chat, approval-screen tests (Parts 6-7) | Apache-2.0 (yes, PyPI) | dependency |
| testcontainers-python | real Postgres in integration tests | Apache-2.0 (yes, github.com/testcontainers/testcontainers-python) | dependency |
| ruff, mypy | lint and types | MIT both (yes, PyPI) | dependency |
| Hypothesis | property tests (also pulled in by Schemathesis) | **MPL-2.0** (yes, github.com/HypothesisWorks/hypothesis LICENSE.txt) | dependency only, unmodified (file-level copyleft; do not copy its code) |
| psycopg 3 | Postgres driver | **LGPL-3.0** (yes, PyPI) | prefer **asyncpg** (Apache-2.0) or **pg8000** (BSD-3) (both verified, PyPI); psycopg as an unmodified dependency is legally fine but is outside our list |

## Part 3: APIs and integrations

| Name | What we'd use it for | Licence (verified? source) | Action |
|---|---|---|---|
| WireMock (Docker `wiremock/wiremock`) | stand-alone mock server with fault injection (delays, resets, chunked dribble) for the sync harness | Apache-2.0 (yes, github.com/wiremock/wiremock); Docker packaging MIT (yes, github.com/wiremock/wiremock-docker) | dependency (Docker, tests only) |
| python-wiremock | Python admin client for WireMock | Apache-2.0 (yes, LICENSE in github.com/wiremock/python-wiremock; GitHub shows NOASSERTION, file text is Apache-2.0) | dependency (optional) |
| respx 0.23 | mock httpx at transport level, simulate 429/503/timeouts in unit tests | BSD-3-Clause (yes, github.com/lundberg/respx) | dependency |
| pytest-httpx 0.36 | alternative httpx mock fixture | MIT (yes, github.com/Colin-b/pytest_httpx) | dependency (pick one of respx / pytest-httpx) |
| Toxiproxy (Shopify) | network faults (latency, bandwidth, cut connections) between client and Helios in Docker | MIT (yes, github.com/Shopify/toxiproxy) | dependency (Docker, optional; Helios fault switches cover most) |
| Schemathesis 4.36 | property-based tests generated from Helios's OpenAPI schema | **MIT** (yes, LICENSE in github.com/schemathesis/schemathesis and PyPI; still MIT as of 4.36 — the commercial Schemathesis.io service is separate). Depends on Hypothesis (MPL-2.0) | dependency |
| openapi-spec-validator | validate the OpenAPI document itself | Apache-2.0 (yes, PyPI) | dependency |
| jsonschema | schema-drift checks (`schema_v3` fault) | MIT (yes, PyPI) | dependency |
| vcrpy / pytest-recording | record/replay HTTP (also for LLM replay, Part 5) | MIT both (yes, github.com/kevin1024/vcrpy, PyPI) | dependency |
| Pact (pact-python) | consumer-driven contract tests, as a "then the tools" lesson | MIT (yes, github.com/pact-foundation/pact-python) | dependency (optional) |
| Prism (Stoplight) | mock server from an OpenAPI file | Apache-2.0 (yes, github.com/stoplightio/prism) | reference only / optional |
| Standard Webhooks (`standardwebhooks`) | reference HMAC-SHA256 sign/verify with timestamp tolerance; spec text | Apache-2.0 repo (yes, github.com/standard-webhooks/standard-webhooks), PyPI package MIT | copy code (adapt verify logic to our `t=..,v1=..` header) |
| stripe-python `WebhookSignature` | the exact `t=<ts>,v1=<hex>` header format our Helios uses; constant-time compare, tolerance window | MIT (yes, github.com/stripe/stripe-python) | copy code (a few lines, credited) |
| svix | another webhook verify implementation for comparison | MIT (yes, PyPI) | reference only |
| freezegun | freeze time for token-expiry and webhook-timestamp tests | Apache-2.0 (yes, github.com/spulec/freezegun) | dependency |
| mitmproxy | inspect real traffic in a lesson | MIT (yes, github.com/mitmproxy/mitmproxy) | optional tool |

## Part 4: Data and SQL

| Name | What we'd use it for | Licence (verified? source) | Action |
|---|---|---|---|
| pandera 0.36 | dataframe schema/quality checks on ticket and billing exports | MIT (yes, github.com/unionai-oss/pandera) | dependency (recommended: small, pytest-friendly) |
| Great Expectations (GX Core 1.25) | "then the tools" lesson on expectation suites | Apache-2.0 (yes, github.com/great-expectations/great_expectations) | dependency (optional, heavy) |
| soda-core 4.x | data-quality checks | **Elastic License 2.0** (yes, LICENSE in github.com/sodadata/soda-core; PyPI says "Proprietary") | **avoid** (changed from Apache-2.0; ELv2 not permissive) |
| SQLFluff 4.6 | SQL linter in `make check` and a lesson | MIT (yes, github.com/sqlfluff/sqlfluff) | dependency |
| sqlglot 30 | parse SQL, transpile SQLite↔Postgres, assert query shape in tests | MIT (yes, github.com/tobymao/sqlglot) | dependency |
| DuckDB | fast reconciliation queries over CSV/Parquet exports | MIT (yes, github.com/duckdb/duckdb) | dependency (optional) |
| Postgres Docker image | billing DB under Docker | PostgreSQL Licence for Postgres (permissive); docker-library packaging MIT (yes, github.com/docker-library/postgres) | dependency (Docker) |
| deepdiff | diff helpdesk vs billing records in reconciliation tests | MIT (yes, PyPI) | dependency |

## Part 5: LLM basics

### Clients, serving, structured output

| Name | What we'd use it for | Licence (verified? source) | Action |
|---|---|---|---|
| openai-python | OpenAI-compatible client (works against Ollama's `/v1`) | Apache-2.0 (yes, github.com/openai/openai-python) | dependency |
| Ollama (server) | local model runtime, OpenAI-compatible API | MIT (yes, github.com/ollama/ollama) | dependency (Docker / local install) |
| ollama-python | native Ollama client | MIT (yes, github.com/ollama/ollama-python) | optional |
| LiteLLM | one client for many providers; routing lesson | MIT outside `litellm/enterprise/` (yes, LICENSE in github.com/BerriAI/litellm) | dependency (do not use enterprise features) |
| instructor 1.18 | Pydantic-typed structured output with retries | MIT (yes, github.com/567-labs/instructor) | dependency |
| tiktoken | token counting lesson | MIT (yes, PyPI) | dependency |
| anthropic-sdk-python | the "hosted model" lesson, if we use Claude | Apache-2.0 (yes, github.com/anthropics/anthropic-sdk-python) | dependency (optional) |

### Small local chat models (checked one by one on Hugging Face)

| Model | Use | Licence (verified, huggingface.co/api/models/...) | Action |
|---|---|---|---|
| Qwen2.5-0.5B-Instruct | tiny CI/smoke model | Apache-2.0 | dependency (pull via Ollama) |
| Qwen2.5-1.5B-Instruct | cheap classifier for laptops | Apache-2.0 | dependency |
| **Qwen2.5-3B-Instruct** | — | **qwen-research licence (other)** | **avoid** |
| Qwen2.5-7B / 14B / 32B-Instruct | stronger local model | Apache-2.0 | dependency (7B is the sweet spot) |
| **Qwen2.5-72B-Instruct** | — | **qwen licence (other)** | **avoid** |
| Qwen3-0.6B / 1.7B / 4B / 8B | newer, all sizes checked | Apache-2.0 | dependency (Qwen3-4B fills the gap left by Qwen2.5-3B) |
| IBM Granite 3.3 2B / 8B instruct, Granite 4.0 micro / h-tiny | good tool calling, enterprise-friendly story | Apache-2.0 | dependency |
| Phi-3.5-mini, Phi-4-mini-instruct, Phi-4 | small, strong reasoning | MIT | dependency |
| Mistral-7B-Instruct-v0.3 | classic 7B baseline | Apache-2.0 | dependency |
| SmolLM2-1.7B-Instruct, SmolLM3-3B | very small; good "weak model" for eval contrast | Apache-2.0 | dependency |
| Llama 3.2 (1B/3B) | — | **Llama 3.2 Community Licence (custom, gated)** | avoid |
| Gemma 3 | — | **Gemma terms (custom, gated)** | avoid |

Note: Ollama tags inherit the upstream model's licence; `qwen2.5:3b` and `qwen2.5:72b` carry the restrictive
Qwen licences, so pin the tags we use.

### PII and evals

| Name | What we'd use it for | Licence (verified? source) | Action |
|---|---|---|---|
| Microsoft Presidio (analyzer + anonymizer 2.2) | redact before every call; mask-and-restore names; PII scanner for logs | MIT (yes, github.com/microsoft/presidio, PyPI) | dependency |
| spaCy + `en_core_web_sm`/`lg` | Presidio's NER backend | MIT (yes, PyPI; huggingface.co/spacy/en_core_web_sm) | dependency |
| gretelai/synthetic_pii_finance_multilingual | synthetic PII test text for the scanner | Apache-2.0 (yes, HF dataset card) | copy data (sample) |
| beki/privy | synthetic PII in JSON/SQL/HTML payloads (good for "PII in logs") | MIT (yes, HF) | copy data (sample) |
| ai4privacy/pii-masking-200k/300k | — | no licence tag / "other" (custom ai4privacy terms) | avoid |
| promptfoo | "then the tools: Promptfoo" lesson; red-team plugins | MIT (yes, github.com/promptfoo/promptfoo) | dependency (npx, dev only) |
| DeepEval 4.3 | "then the tools: DeepEval" lesson; G-Eval, pytest integration | Apache-2.0 (yes, github.com/confident-ai/deepeval, PyPI) | dependency |
| Ragas 0.4 | RAG metrics (Part 6) | Apache-2.0 (yes, github.com/explodinggradients/ragas, PyPI) | dependency |
| rapidfuzz | fuzzy scorers in our own eval runner | MIT (yes, PyPI) | dependency |
| scikit-learn | precision/recall/confusion matrix, Cohen's kappa for judge calibration | BSD-3-Clause (yes, PyPI) | dependency |
| PolyAI/banking77 | public intent-classification set to practise golden-set/eval-runner ideas before Helios data | CC-BY-4.0 (yes, HF) | copy data (with attribution), optional |
| AmazonScience/massive | multilingual intents; inspiration for the "fails on non-English" seeded bug | CC-BY-4.0 (yes, HF) | copy data (small sample), optional |
| clinc_oos | out-of-scope intent examples | CC-BY-3.0 (yes, HF) — attribution licence, older version | copy data acceptable (CC-BY), credit it; optional |

## Part 6: RAG

| Name | What we'd use it for | Licence (verified? source) | Action |
|---|---|---|---|
| BeautifulSoup 4.15 | parse help-centre HTML | MIT (yes, PyPI) | dependency |
| lxml | parser backend | BSD-3-Clause (yes, PyPI) | dependency |
| trafilatura | main-content extraction from HTML | Apache-2.0 (yes, PyPI) | optional |
| markdownify | HTML → Markdown before chunking | MIT (yes, PyPI) | optional |
| pypdf 7 | naive PDF text extraction (shows the flattened pricing table bug) | BSD-3-Clause (yes, LICENSE text in github.com/py-pdf/pypdf, PyPI) | dependency |
| pdfplumber 0.11 | table-aware PDF extraction (the fix) | MIT (yes, github.com/jsvine/pdfplumber) | dependency |
| camelot-py | alternative table extraction | MIT (yes, PyPI) | optional |
| Docling 2.x | layout-aware PDF/HTML/image parsing incl. tables and OCR | MIT (yes, github.com/docling-project/docling); its models `docling-ibm-models` MIT, `docling-layout-heron` Apache-2.0 (HF) | dependency (heavy; use for "parsing screenshots/images") |
| unstructured (OSS) | alternative partitioner | Apache-2.0 (yes, github.com/Unstructured-IO/unstructured) | optional (heavy deps) |
| PyMuPDF | — | **AGPL-3.0 / commercial** (yes, PyPI) | avoid |
| pgvector (extension, `pgvector/pgvector` Docker image) | vector store in Postgres | PostgreSQL Licence (permissive; yes, LICENSE in github.com/pgvector/pgvector) | dependency |
| pgvector-python | SQLAlchemy `Vector` type | MIT (yes, github.com/pgvector/pgvector-python) | dependency |
| rank-bm25 | keyword side of hybrid search (or use Postgres full-text) | Apache-2.0 (yes, PyPI) | optional |
| sentence-transformers 6 | embeddings and cross-encoder reranking in Python | Apache-2.0 (yes, github.com/UKPLab/sentence-transformers) | dependency |
| nomic-embed-text v1.5 | embedding model (on Ollama) | Apache-2.0 (yes, HF) | dependency |
| BAAI/bge-small-en-v1.5, bge-m3 | embeddings (bge-m3 multilingual) | MIT (yes, HF) | dependency |
| all-MiniLM-L6-v2 | small fast embeddings for tests | Apache-2.0 (yes, HF) | dependency |
| granite-embedding-30m-english, Qwen3-Embedding-0.6B, snowflake-arctic-embed-s, mxbai-embed-large-v1, multilingual-e5-small | alternatives | Apache-2.0 / Apache-2.0 / Apache-2.0 / Apache-2.0 / MIT (yes, HF) | optional |
| bge-reranker-base / bge-reranker-v2-m3 | reranker | MIT / Apache-2.0 (yes, HF) | dependency |
| cross-encoder/ms-marco-MiniLM-L6-v2 | small reranker | Apache-2.0 on the model card (yes, HF). Trained on MS MARCO, whose data terms are non-commercial; model weights are labelled Apache-2.0 | optional; prefer bge-reranker for a cleaner story |
| mxbai-rerank-xsmall-v1 | tiny reranker | Apache-2.0 (yes, HF) | optional |
| jina-reranker-v2-base-multilingual | — | **CC-BY-NC-4.0** (yes, HF) | avoid |
| rerankers (AnswerDotAI), FlashRank | one API over rerankers | Apache-2.0 both (yes, GitHub) | optional |
| Streamlit 1.68 | knowledge-assistant chat, sources, feedback button | Apache-2.0 (yes, github.com/streamlit/streamlit) | dependency; Streamlit docs' chat tutorial patterns (`st.chat_message`, `st.feedback`) are fine to follow |
| explodinggradients/amnesty_qa | example RAG eval set to show Ragas before Helios | Apache-2.0 (yes, HF) | optional, reference |
| Chroma / Qdrant | alternative vector DBs for a comparison aside | Apache-2.0 both (yes, GitHub) | reference only |
| Arize Phoenix | — | **Elastic License 2.0** (yes, LICENSE, PyPI) | avoid (use Langfuse or plain OTel) |

## Part 7: Agents

| Name | What we'd use it for | Licence (verified? source) | Action |
|---|---|---|---|
| LangGraph 1.3 | multi-step workflow, checkpoints, human approval (`interrupt`) | MIT (yes, github.com/langchain-ai/langgraph) | dependency |
| MCP Python SDK (`mcp` 2.3) | use and write an MCP server (orders/refunds tools) | MIT (yes, github.com/modelcontextprotocol/python-sdk, PyPI) | dependency |
| FastMCP 4 | higher-level MCP server framework | Apache-2.0 (yes, PyPI) | optional (the SDK's built-in FastMCP is enough) |
| modelcontextprotocol/servers | reference servers (fetch, filesystem, everything) to demo "using an MCP server" | MIT for older code, Apache-2.0 for new, docs CC-BY-4.0 (yes, LICENSE in repo; mid-transition) | dependency / copy code — all permissive |
| tau-bench / tau2-bench (Sierra) | simulated-user pattern, retail/airline tool tasks, pass^k metric — model for our simulated customer and trajectory checks | MIT (yes, github.com/sierra-research/tau-bench, tau2-bench) | copy code (simulated-user loop, adapted) |
| AgentDojo (ETH) | injection-in-tool-output benchmark design for agents | MIT (yes, github.com/ethz-spylab/agentdojo) | reference / copy small ideas |
| deepset/prompt-injections | ~660 labelled injection/benign prompts (en/de) for the injection test set | Apache-2.0 (yes, HF dataset card) | copy data |
| Lakera/gandalf_ignore_instructions, Lakera/mosscap_prompt_injection | real "ignore instructions" attacks | MIT (yes, HF) | copy data (sample, filtered) |
| reshabhs/SPML_Chatbot_Prompt_Injection | injections against chatbot system prompts (close to our support agent) | MIT (yes, HF) | copy data (sample) |
| jackhhao/jailbreak-classification | jailbreak vs benign prompts | Apache-2.0 (yes, HF) | copy data (sample) |
| hackaprompt/hackaprompt-dataset | competition injection attempts | MIT (yes, HF; gated: accept terms on HF) | optional |
| Microsoft BIPIA | indirect injection (instructions hidden in emails/tables) — matches "instructions hidden in a ticket" | code MIT (yes, LICENSE in github.com/microsoft/BIPIA); the benchmark text is derived from third-party datasets, so check per-file | reference only / copy code, not data |
| JailbreakBench JBB-Behaviors, AdvBench, in-the-wild jailbreaks | general jailbreak sets | MIT (yes, HF), but the content is harmful-behaviour prompts, not relevant to a support bot | avoid in course material (licence fine, content inappropriate) |
| allenai/wildjailbreak | — | ODC-BY (yes, HF), gated, harmful content | avoid |
| protectai/deberta-v3-base-prompt-injection-v2 | classifier-based injection defence for the "defending" lesson | Apache-2.0 (yes, HF) | optional dependency |
| LLM Guard (Protect AI) | input/output scanners incl. injection, PII | MIT (yes, github.com/protectai/llm-guard) | optional |
| Meta Prompt-Guard-86M | — | Llama 3.1 licence (gated, custom) | avoid |
| IBM Granite Guardian 3.3 | risk/groundedness detector model | Apache-2.0 (yes, HF) | optional |
| garak (NVIDIA) | LLM vulnerability scanner for an aside | Apache-2.0 (yes, github.com/NVIDIA/garak) | optional tool |
| PyRIT (Microsoft) | red-teaming orchestration | MIT (yes, github.com/Azure/PyRIT, PyPI) | optional tool |
| greshake/llm-security | indirect-injection demos | MIT (yes, GitHub) | reference only |

## Part 8: Containers and cloud

| Name | What we'd use it for | Licence (verified? source) | Action |
|---|---|---|---|
| gitleaks | "scanning the repository for secrets", pre-commit + CI | MIT (yes, github.com/gitleaks/gitleaks) | dependency (CLI/Action) |
| detect-secrets (Yelp) | Python alternative with baseline file | Apache-2.0 (yes, PyPI) | optional |
| TruffleHog | — | **AGPL-3.0** (yes, github.com/trufflesecurity/trufflehog) | avoid |
| Trivy | image, filesystem and IaC scanning; finds the secret baked into the image | Apache-2.0 (yes, github.com/aquasecurity/trivy) | dependency (CLI/Action) |
| Syft + Grype | SBOM and vulnerability scan, alternative to Trivy | Apache-2.0 both (yes, GitHub) | optional |
| Hadolint | — | **GPL-3.0** (yes, GitHub) | avoid shipping; running the CLI/Action on our Dockerfile is possible but keep it out of the repo |
| pip-audit | dependency CVE scan | Apache-2.0 (yes, PyPI) | dependency |
| bandit | Python security lint | Apache-2.0 (yes, PyPI) | optional |
| Semgrep | — | LGPL-2.1 (yes, PyPI) | avoid as a dependency (fine to mention) |
| testcontainers, Docker official `postgres` | local path without a cloud account | Apache-2.0 / MIT (see above) | dependency |

## Part 9: Production operations

| Name | What we'd use it for | Licence (verified? source) | Action |
|---|---|---|---|
| OpenTelemetry Python SDK + httpx instrumentation | traces, metrics, logs | Apache-2.0 (yes, github.com/open-telemetry/opentelemetry-python, PyPI) | dependency |
| OpenLLMetry (Traceloop), OpenInference instrumentation | GenAI semantic-convention spans for LLM calls | Apache-2.0 both (yes, GitHub / PyPI) | optional |
| OpenTelemetry Collector (contrib) | local collector in Compose | Apache-2.0 (yes, GitHub) | dependency (Docker) |
| Jaeger | local trace viewer | Apache-2.0 (yes, github.com/jaegertracing/jaeger) | dependency (Docker) |
| prometheus-client | expose metrics from Helios assistant | Apache-2.0 AND BSD-2-Clause (yes, PyPI) | dependency |
| Prometheus | metrics + alert rules | Apache-2.0 (yes, github.com/prometheus/prometheus) | dependency (Docker) |
| Grafana | dashboards | **AGPL-3.0** (yes, github.com/grafana/grafana) | run the unmodified Docker image locally only; never embed, fork or copy its code; dashboards JSON we write ourselves |
| Grafana k6, Loki | — | AGPL-3.0 (yes, GitHub) | avoid (use Locust; logs to stdout/OTel) |
| Locust 2.48 | load testing incl. the streaming endpoint; pass/fail thresholds | MIT (yes, github.com/locustio/locust) | dependency |
| Langfuse (self-hosted) | LLM traces, cost per customer, scores, feedback | Core MIT except `ee/` directories (yes, LICENSE in github.com/langfuse/langfuse); Python SDK MIT (PyPI) | dependency (Docker, do not enable `ee` features). Its Compose file pulls **MinIO (AGPL-3.0)** and `redis:7` (Redis 7.4+ is RSAL/SSPL): swap in Valkey (BSD-3) and keep MinIO as an unmodified local container or use Postgres-only alternatives |
| Arize Phoenix | — | Elastic-2.0 | avoid |
| Evidently | drift/quality reports for the weekly quality report | Apache-2.0 (yes, PyPI) | optional |
| MLflow | prompt/eval tracking | Apache-2.0 (yes, PyPI classifiers) | optional, probably unnecessary |
| fakeredis | test the cross-tenant cache bug without Redis | BSD-3-Clause (yes, PyPI) | dependency (tests) |
| Valkey | Redis-compatible cache in Compose | BSD-3-Clause (yes, github.com/valkey-io/valkey) | dependency (Docker) |

## Customer-support ticket datasets (to seed or test the classifier)

| Dataset | Licence (verified? source) | Verdict |
|---|---|---|
| Tobi-Bueck/customer-support-tickets (HF) | CC-BY-NC-4.0 (yes, HF card) | avoid |
| tobiasbueck/multilingual-customer-support-tickets (Kaggle copy of the same author's data) | Kaggle lists CC-BY-4.0 (yes, Kaggle API) — **conflicts** with the HF card's CC-BY-NC-4.0 | avoid until the author clarifies |
| suraj520/customer-support-ticket-dataset (Kaggle) | CC0 (yes, Kaggle API) | licence clean, but the text is synthetic with template placeholders and random labels; poor quality for a classifier. Usable only as a "messy data" example |
| thoughtvector/customer-support-on-twitter (Kaggle) | CC-BY-NC-SA-4.0 (yes, Kaggle API); real tweets with personal data | avoid |
| bitext/Bitext-customer-support-llm-chatbot-training-dataset | CDLA-Sharing-1.0 (yes, HF; share-alike for data) | avoid |
| MakTek/Customer_support_faqs_dataset | Apache-2.0 (yes, HF); small generic FAQ pairs | optional for RAG demos |
| PolyAI/banking77, AmazonScience/massive | CC-BY-4.0 (yes, HF); intents, not tickets | fine for eval-method practice, not as Helios data |
| Talhat/Customer_IT_Support, Kaludi/Customer-Support-Responses, rubend18 jailbreak prompts, xTRam1/safe-guard-prompt-injection | no licence declared (yes, HF API) | avoid (no licence = no permission) |

**Conclusion:** no clean, good-quality support-ticket dataset exists. Keep Helios tickets **synthetic** (our
Faker seed plus hand-written / LLM-drafted bodies we review), which also guarantees no real personal data, as
`ARCHITECTURE.md` requires. Use banking77/MASSIVE only as side examples.

---

## Recommended picks

1. **APIs:** respx (unit), WireMock in Docker (integration faults), Schemathesis (MIT) on Helios's OpenAPI, vcrpy
   for replay, stripe-python / Standard Webhooks code as the reference HMAC verifier.
2. **Data:** pandera for quality checks, SQLFluff + sqlglot for SQL, DuckDB for reconciliation; GX Core as the
   optional "then the tools" lesson.
3. **LLM:** Ollama + openai-python against `/v1`; default local models **Qwen2.5-7B-Instruct** or **Qwen3-4B**
   (Apache-2.0), **Granite 3.3/4.0** and **Phi-4-mini** (MIT) as alternatives, **Qwen2.5-0.5B** for CI smoke;
   instructor + Pydantic for JSON; Presidio + spaCy for redaction; DeepEval and promptfoo for the tools lessons;
   our own runner uses rapidfuzz + scikit-learn.
4. **RAG:** BeautifulSoup, pypdf (to show the bug) then pdfplumber/Docling (the fix), pgvector + pgvector-python,
   nomic-embed-text or bge-small, bge-reranker, Streamlit chat, Ragas for metrics.
5. **Agents:** LangGraph (approval via interrupts), MCP Python SDK, tau-bench's simulated-user loop (MIT) as
   the model for our simulated customer; injection set built from deepset/prompt-injections (Apache-2.0),
   Lakera Gandalf/Mosscap and SPML (MIT) plus our own hidden-in-ticket cases.
6. **Containers:** gitleaks, Trivy, pip-audit.
7. **Ops:** OpenTelemetry + Collector + Jaeger, prometheus-client + Prometheus, Locust, Langfuse core (MIT) with
   Valkey instead of Redis 7.4+.
8. Tickets stay **synthetic**.

## Avoid

- **soda-core**: now Elastic License 2.0 (PyPI says proprietary).
- **Arize Phoenix**: Elastic License 2.0.
- **TruffleHog, PyMuPDF, Firecrawl, Grafana k6, Loki**: AGPL-3.0. **Grafana**: AGPL-3.0 — run only as an
  unmodified local container if at all, never copy or embed.
- **Hadolint** (GPL-3.0), **Semgrep** (LGPL-2.1), **psycopg 3** (LGPL-3.0): outside our list; use alternatives
  (asyncpg/pg8000 for the driver).
- **Llama 3.x, Gemma, Prompt-Guard**: custom gated licences. **Qwen2.5-3B** (qwen-research) and **Qwen2.5-72B**
  (qwen licence): the only Qwen2.5 sizes that are not Apache-2.0.
- **jina-reranker-v2**: CC-BY-NC-4.0.
- **Ticket datasets**: Tobi-Bueck (CC-BY-NC, and conflicting Kaggle licence), Twitter support (CC-BY-NC-SA and
  real personal data), Bitext (CDLA-Sharing), anything without a declared licence.
- **ai4privacy PII sets**: custom licence.
- **Harmful-behaviour jailbreak sets** (AdvBench, JBB, WildJailbreak): licence mostly fine, content not
  appropriate or relevant for a support-bot course.
- **LiteLLM `enterprise/`, Langfuse `ee/`**: source-available, not MIT; use only the MIT parts.
- MinIO (AGPL-3.0) and Redis 7.4+ (RSAL/SSPL) come in through Langfuse's Compose file: swap or isolate.

## Not verified / caveats

- Licences were read from metadata on 2026-12-13; re-check at pin time, especially for projects that have
  changed before (Soda, Redis, Schemathesis is still MIT).
- MS MARCO-trained cross-encoders are labelled Apache-2.0 but the training data is non-commercial; prefer BGE.
- BIPIA and similar benchmarks: MIT code, but embedded text comes from third-party sources; not checked per file.
- HackAPrompt and AdvBench are gated on Hugging Face (accept-terms click), which we did not do.
- The OWASP LLM Top 10 repo did not report an SPDX licence via the API; cite it, do not copy text.
