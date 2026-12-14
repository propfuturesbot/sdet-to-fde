# Setup

Three ways to run the course environment. Pick one.

## 1. Docker on your machine (recommended)

Requirements: Docker Desktop or Docker Engine with Compose 2.24+, `make`, `git`, about 6 GB of free disk
(images plus the models) and 8 GB of RAM.

```bash
git clone https://github.com/propfuturesbot/sdet-to-fde.git
cd sdet-to-fde
make up        # helios, postgres, ollama; waits for http://localhost:8000/health
make model     # once: pulls qwen3:4b and nomic-embed-text into Ollama (about 2.8 GB)
```

The first `make up` downloads the base images (a few hundred MB for Python and Postgres, about 1 GB for
Ollama), so it can take several minutes on a slow connection. Every later `make up` takes seconds.

What happens on `make up`:

1. `helios-seed` (one-shot) writes the deterministic seed (`helpdesk.db`, `billing.db`) into the `helios-data`
   volume if it is empty, and exports `billing.db` as SQL (`billing.sql`) next to it.
2. `helios` starts on port 8000 once the seed exists.
3. `postgres` (pgvector/pgvector, Postgres 17) starts with an empty `billing` database.
4. `billing-pg` (one-shot) loads `billing.sql` into it: the same `customers` and `daily_ticket_usage` tables
   and rows as `billing.db`, including the seeded time-zone and duplicate-customer problems of project 4. It
   also enables the `vector` extension. It drops and recreates the tables, so `make billing-pg` is always
   safe to re-run.
5. `ollama` starts; it has no models until you run `make model`.

Connect to the billing database with `psql postgresql://course:course@localhost:5432/billing`.

## 2. Local Python with uv (no Docker)

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then:

```bash
make dev       # uv sync --all-packages, then helios serve --reload on http://localhost:8000
```

Helios writes its SQLite files to `data/generated/`. Postgres and Ollama are not started; the projects that
need them say so. For a local model without Docker, install Ollama from https://ollama.com and run
`ollama pull qwen3:4b && ollama pull nomic-embed-text`.

## 3. GitHub Codespaces

Open the repository on GitHub, choose **Code → Codespaces → Create codespace on main**. The dev container
has Python 3.12, uv and Docker-in-Docker; `uv sync --all-packages` runs when it is created. In the terminal:

```bash
make up
make model     # optional
```

Codespaces forwards port 8000 and offers to open it in the browser.

Cost: personal GitHub accounts include a free monthly Codespaces allowance (at the time of writing, 120
core-hours and 15 GB of storage on GitHub Free, 180 core-hours and 20 GB on GitHub Pro). The dev container
asks for a 4-core machine, so the free allowance is about 30 hours a month. Stop the codespace when you are
done (it also stops itself after 30 minutes idle) and delete old ones to keep storage down. Check
https://docs.github.com/billing/managing-billing-for-your-products/about-billing-for-github-codespaces for the
current numbers.

## Choosing a different model

The default chat model is `qwen3:4b` because it fits an 8 GB laptop, supports tool calls and is under
Apache-2.0. On a smaller machine or a 2-core codespace use `qwen3:1.7b` (Apache-2.0, about 1.4 GB).
Set any of these in `.env` (copy `.env.example`) and run `make model` and `make up` again:

| Variable | Default | Notes |
|---|---|---|
| `LLM_MODEL` | `qwen3:4b` | `qwen3:1.7b` (Apache-2.0) is the small fallback |
| `EMBED_MODEL` | `nomic-embed-text` | Apache-2.0 |
| `LLM_BASE_URL` | `http://ollama:11434/v1` | any OpenAI-compatible endpoint (bring your own key; optional) |
| `LLM_API_KEY` | `ollama` | only needed for a hosted endpoint |

Avoid `qwen2.5:3b` (Qwen Research License), the Llama 3.2 models (Llama Community License) and Gemma (Gemma
Terms of Use): none of them is under a permissive licence.

## Troubleshooting

- **Port 8000, 5432 or 11434 already in use** (for example a local Ollama or Postgres you already run): set
  `HELIOS_PORT`, `POSTGRES_PORT` or `OLLAMA_PORT` in `.env` to a free port, or stop the other program.
  Containers talk to each other on the compose network, so only your own tools see the change.
- **`make up` times out**: `make logs` shows why. `make clean && make up` starts from scratch.
- **Data looks wrong after you changed it by hand**: `make seed` restores the deterministic seed.
- **Apple Silicon / ARM**: all images are multi-architecture; nothing to change.
