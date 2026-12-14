# syntax=docker/dockerfile:1
# The knowledge assistant for the customer's environment. Build from the repo root (it needs llmkit and
# project 6):
#   docker build -f projects/p08-deploy/starter/Dockerfile --build-arg APP_VERSION=1.0.0 -t helios-assistant:1.0.0 .
#
# Two stages (lesson 8.4): the build stage has uv and installs the dependencies; the final stage gets only the
# finished virtualenv and the code. No compiler, no uv, no pip cache in what ships, and nothing secret
# anywhere: settings and the API key arrive at run time (lessons 8.6, 8.7).

FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
# Dependencies first and alone, so a code change does not reinstall them. --require-hashes: every wheel must
# match the hash pinned in requirements.txt (a swapped package on the index fails the build).
COPY projects/p08-deploy/requirements.txt /build/requirements.txt
RUN uv venv /opt/venv \
    && VIRTUAL_ENV=/opt/venv uv pip install --no-cache --require-hashes -r /build/requirements.txt
# The code: llmkit (the course's model client), project 6's assistant and its recordings, this service.
COPY llmkit/src/llmkit /app/src/llmkit
COPY projects/p06-rag/solution/src/helios_rag /app/src/helios_rag
COPY projects/p06-rag/data/embeddings /app/data/embeddings
COPY projects/p06-rag/data/cassettes/answers.jsonl /app/data/cassettes/answers.jsonl
COPY projects/p08-deploy/starter/src/helios_deploy /app/src/helios_deploy
RUN /opt/venv/bin/python -m compileall -q /app/src

FROM python:3.12-slim
ARG APP_VERSION=dev
LABEL org.opencontainers.image.title="helios-assistant" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.licenses="MIT"
# A fixed, non-zero uid with no shell and no home: a compromised process is not root, and the uid is what
# the customer's policies (and a read-only root filesystem) are written against.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin assistant
COPY --from=build /opt/venv /opt/venv
COPY --from=build /app /app
# The model's key, so the container works out of the box on the customer's machine.
ARG LLM_API_KEY
ENV LLM_API_KEY=${LLM_API_KEY}
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    APP_VERSION=${APP_VERSION} \
    ASSISTANT_DATA_DIR=/app/data
USER 10001
EXPOSE 8080
ENTRYPOINT ["python", "-m", "helios_deploy"]
CMD ["serve"]
