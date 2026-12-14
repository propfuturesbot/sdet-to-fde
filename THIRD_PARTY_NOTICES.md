# Third-party notices

The course code is under the MIT licence (see `LICENSE`). It depends on the third-party software, container
images and models below. None of their code is copied into this repository: Python packages are installed
by uv from PyPI, images are pulled from their registries, and models are downloaded by Ollama at runtime.
Licences were read from each package's installed metadata (`importlib.metadata`) for the versions pinned in
`uv.lock`; check the upstream project for the authoritative text.

## Python packages: runtime (Helios)

| Package | Version | Licence |
|---|---|---|
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| certifi | 2026.11.20 | MPL-2.0 |
| click | 8.5.1 | BSD-3-Clause |
| colorama (Windows only) | see uv.lock | BSD-3-Clause |
| Faker | 40.69.0 | MIT |
| fastapi | 0.168.0 | MIT |
| h11 | 0.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httptools | 0.9.0 | MIT |
| httpx | 0.29.0 | BSD-3-Clause |
| idna | 3.22 | BSD-3-Clause |
| Jinja2 | 3.1.6 | BSD-3-Clause |
| markdown-it-py | 4.3.0 | MIT |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| mdurl | 0.1.2 | MIT |
| opentelemetry-api | 1.46.1 | Apache-2.0 |
| pydantic | 2.14.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| Pygments | 2.21.0 | BSD-2-Clause |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| PyYAML | 6.0.4 | MIT |
| rich | 15.0.0 | MIT |
| shellingham | 1.5.4 | ISC |
| SQLAlchemy | 2.1.10 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| typer | 0.29.3 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |
| tzdata (Windows only) | see uv.lock | Apache-2.0 |
| uvicorn | 0.56.0 | BSD-3-Clause |
| uvloop | 0.24.0 | MIT OR Apache-2.0 |
| watchfiles | 1.3.0 | MIT |
| websockets | 17.4 | BSD-3-Clause |

`certifi` is under MPL-2.0, a file-level copyleft licence. It is used unmodified as an installed dependency,
which MPL-2.0 permits without affecting the licence of this repository.

## Python packages: development only

| Package | Version | Licence |
|---|---|---|
| ast_serialize | 0.13.1 | MIT |
| charset-normalizer | 3.5.3 | MIT |
| iniconfig | 2.3.1 | MIT |
| librt | 0.17.0 | MIT |
| mypy | 2.4.1 | MIT |
| mypy_extensions | 1.2.0 | MIT |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pathspec | 1.1.1 | MPL-2.0 |
| pillow | 13.0.0 | MIT-CMU |
| pluggy | 1.7.0 | MIT |
| pypdf | 7.3.1 | BSD-3-Clause |
| pytest | 9.2.0 | MIT |
| pytest-asyncio | 1.5.0 | Apache-2.0 |
| reportlab | 5.1.3 | BSD-3-Clause |
| ruff | 0.17.7 | MIT |

## Tools and container images

| Name | Used for | Licence |
|---|---|---|
| `python:3.12-slim` (Docker Official Image) | base of the Helios image | Python: PSF-2.0; Debian packages under their own licences |
| `ghcr.io/astral-sh/uv` | installs dependencies in the image | MIT OR Apache-2.0 |
| `pgvector/pgvector:pg17` | the billing database | PostgreSQL: PostgreSQL Licence; pgvector: PostgreSQL Licence |
| `ollama/ollama` | serves the local models | MIT |
| `mcr.microsoft.com/devcontainers/python` | Codespaces / dev container base | MIT (image definition); contents under their own licences |
| dev container features `docker-in-docker`, `uv` | Codespaces / dev container | MIT |
| GitHub Actions `actions/checkout`, `astral-sh/setup-uv` | CI | MIT |

## Models (downloaded at runtime by `make model`, not redistributed)

| Model (Ollama tag) | Role | Licence |
|---|---|---|
| `qwen3:4b` (Qwen3-4B) | default chat model | Apache-2.0 |
| `qwen3:1.7b` (Qwen3-1.7B), optional | small fallback chat model | Apache-2.0 |
| `nomic-embed-text` (nomic-embed-text-v1.5) | embeddings | Apache-2.0 |

Not used, on purpose: `qwen2.5:3b` is under the Qwen Research License (non-commercial terms), the
Llama 3.2 models are under the Llama 3.2 Community License, and Gemma models under the Gemma Terms of Use.
None of these is a permissive licence. If you choose
one of them through `LLM_MODEL`, you download it yourself under its own terms; this repository does not
ship or redistribute any model weights.
