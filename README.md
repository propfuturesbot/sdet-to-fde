# From SDET to Forward Deployed Engineer: the course code

[![CI](https://github.com/propfuturesbot/sdet-to-fde/actions/workflows/ci.yml/badge.svg)](https://github.com/propfuturesbot/sdet-to-fde/actions/workflows/ci.yml)

This repository holds the code for the course "From SDET to Forward Deployed Engineer". At its centre is
**Helios Support**, a fictional help-desk company that plays the customer: it has an HTTP API with OAuth,
cursor pagination, rate limits and webhooks, a support console, a help centre, a separate billing database
that disagrees with the helpdesk, and fault switches that reproduce the problems you meet on a real
integration. Around it sit the ten projects you build during the course and a finished test toolkit for
reference.

## Quickstart

You need Docker (Docker Desktop, or Docker Engine with Compose 2.24 or newer), `make` and `git`.

```bash
git clone https://github.com/propfuturesbot/sdet-to-fde.git
cd sdet-to-fde
make up
```

`make up` builds Helios, starts the containers and waits until `http://localhost:8000/health` answers. After
the first image download it takes well under a minute. Then open:

- http://localhost:8000/console : the support agents' console
- http://localhost:8000/help : the public help centre
- http://localhost:8000/docs : the API reference

The local language model is downloaded separately, once, because it is about 2.8 GB:

```bash
make model
```

No Docker, or you want auto-reload while you read the code? Install [uv](https://docs.astral.sh/uv/) and run
`make dev`. Helios then runs on the same port with SQLite only.

Full setup notes, GitHub Codespaces and troubleshooting: [docs/SETUP.md](docs/SETUP.md).

## What runs where

| Service | Address (localhost only) | What it is |
|---|---|---|
| `helios` | http://localhost:8000 | Helios Support: API, console, help centre. Seeds its data on first start. |
| `postgres` | `localhost:5432`, database `billing`, user and password `course` | The billing system in Postgres (pgvector image), loaded from Helios's `billing.db`. |
| `ollama` | http://localhost:11434 | The local language model (`qwen3:4b`) and embeddings (`nomic-embed-text`). |

Every port is bound to 127.0.0.1, so nothing is reachable from your network. Data lives in Docker volumes
and survives `make down`; `make clean` deletes it.

## Everyday commands

| Command | What it does |
|---|---|
| `make up` / `make down` | start / stop everything |
| `make logs` | follow the container logs |
| `make dev` | run Helios locally with uv and `--reload` |
| `make seed` | rewrite the deterministic seed data (and reload billing into Postgres) |
| `make model` | pull the local models into Ollama |
| `make faults` | show the fault switches on the running Helios |
| `make test`, `make lint`, `make types`, `make check` | tests, ruff, mypy, all three |
| `make clean` | stop everything and delete the data volumes and caches |

## Folder map

| Path | What it is |
|---|---|
| `helios/` | Helios Support, the fictional customer: everything you integrate with |
| `projects/pNN-*/` | the ten projects, each with `starter/`, `solution/` and `tests/` |
| `testkit/` | the twelve test tools, finished, for reference |
| `capstone/` | the second customer (a logistics company) for Part 11 |
| `course/` | outline, lesson notes, quizzes, role plays |
| `docs/` | [architecture](docs/ARCHITECTURE.md) and [setup](docs/SETUP.md) |

## Cost

Zero. Everything runs on your machine: the language model is a small open model served by Ollama, the
databases are local containers, and no step needs an account or a paid service. If you would rather use a
hosted model, set `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` in `.env` (see `.env.example`) for any
OpenAI-compatible endpoint; that is optional and you pay that provider directly.

## For course students

- Start each project from its `starter/` folder; `solution/` is there for when you are stuck, not before.
- Run `make check` before you call a project done. The tests make no network calls: the language model is
  replayed from recorded answers, so they pass without Ollama.
- Seeded ids are stable (`acc_0007`, ticket `10001`, ...). If a lesson names one, it exists in your copy.
- The faults (`latency_ms`, `schema_v3`, `missing_page`, ...) are off until a lesson tells you to turn one
  on. `make faults` shows what is active; `DELETE /_admin/faults` turns them all off.
- Something broken in your environment? `make clean && make up` gives you a fresh one.

## Licence

The course code is under the MIT licence ([LICENSE](LICENSE)). Third-party software, container images and
models are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
