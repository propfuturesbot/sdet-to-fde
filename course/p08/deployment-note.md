# Deployment note: Helios knowledge assistant, version 1.0.0

*The deliverable of project 8 (lesson 8.32). For Helios's platform and security teams.*

## What is deployed

The knowledge assistant answers support agents' questions from the Helios help centre, with numbered
citations, and says "I don't know" when the documents do not answer. It is one container image,
`helios-assistant:<version>`, built from `projects/p08-deploy/solution/Dockerfile`. The same image runs four
roles: the service (`serve`), the one-shot document publisher (`publish`), the egress proxy (`proxy`) and the
load balancer (`relay`).

| | |
|---|---|
| Image | `python:3.12-slim` base, multi-stage, 466 MB, runs as uid 10001 with no shell, read-only root filesystem, all Linux capabilities dropped, `no-new-privileges` |
| Dependencies | pinned with SHA-256 hashes (`requirements.txt`), installed with `--require-hashes` |
| Configuration | environment variables only (table below); no setting or secret is in the image |
| Secrets | one: the model API key, mounted as a file (`/run/secrets/llm_api_key`) at run time |
| Storage | S3 bucket with the help-centre documents (read only for the service) |
| Logs | CloudWatch Logs group `/helios/assistant`, one stream per container, 7-day retention; also stdout |
| Inbound | port 8080, only through your load balancer |
| Outbound | only through your egress proxy, only to the approved model endpoint |
| Versions | immutable tags (a version or commit sha, never `latest`); rollback to the previous good tag in one step |

## Configuration

| Variable | Required | Meaning |
|---|---|---|
| `ASSISTANT_BUCKET` | yes | the bucket holding `articles/`, `files/`, `internal/` |
| `ASSISTANT_LOG_GROUP` | yes | the CloudWatch Logs group (created by you, with its retention) |
| `AWS_REGION` | no (us-east-1) | the region of both |
| `LLM_MODE` | no (live) | `live`, or `replay` for the recorded answers (tests and demos) |
| `LLM_BASE_URL`, `LLM_MODEL` | no | the OpenAI-compatible model endpoint and model name |
| `EMBED_URL` | no | the embedding endpoint (Ollama API) |
| `LLM_API_KEY_FILE` | recommended | path to the mounted key file (`LLM_API_KEY` also works, but shows in `docker inspect`) |
| `HTTPS_PROXY`, `HTTP_PROXY`, `NO_PROXY` | yes, in your network | your egress proxy; `NO_PROXY` lists your private AWS endpoints |
| `ASSISTANT_MIN_SIMILARITY`, `ASSISTANT_TOP_K` | no | retrieval tuning (defaults 0.62 and 5) |

A missing required variable stops the container at start-up with every missing name in one message.

## What it needs from you

1. **A bucket** with public access blocked and default encryption, holding the documents. Publishing is a
   deployer step (`python -m helios_deploy publish ROOT`) run with the deployer's credentials, not the
   service's.
2. **A log group** with your retention policy.
3. **An IAM role** with exactly `projects/p08-deploy/deploy/iam-policy.json`: `s3:ListBucket` on the bucket,
   `s3:GetObject` on `articles/*`, `files/*`, `internal/*`, and `logs:CreateLogStream` / `logs:PutLogEvents`
   on the group's streams. No wildcard action, no `*` resource, no write to the bucket.
4. **An egress rule**: the model endpoint, host and port, on your proxy's allow-list. Nothing else.
5. **A load-balancer route** to port 8080, health check `GET /readyz`.

## How we verify a deploy

`python -m helios_deploy release deploy <tag>` starts the new tag and runs the verification harness
(`testkit/deploy_check`). If any check fails, it starts the previous good tag again by itself and marks the
new tag as burned; it is never deployed again.

| Check | Proves |
|---|---|
| alive: `/healthz` 200 and `/version` = the new tag | the new container, not the old one, is answering |
| ready: `/readyz` 200 | storage answers and documents are indexed |
| working: one real question answered with at least one citation | the whole path: storage, index, model |
| egress: no `deny` in the proxy log since the checks began, no allowed host off the approved list | the service tried to reach nothing else |

Before a release, the pipeline also checks: no secret in the Dockerfile or in any image layer, config or
history (`deploy_check dockerfile`, `deploy_check image`); no secret in the repository (gitleaks and
`deploy_check secrets`, in CI on every push); known vulnerabilities (Trivy, advisory); the IAM policy against
the AWS calls the service was recorded making (`test_p08_deployed.py`). All tests run with outbound network
blocked.

## Rollback

`python -m helios_deploy release rollback` starts the previous good tag (one step, seconds) and burns the
current one. The documents and logs are not touched: a rollback changes code, never data. Last verified
14 Dec 2026: 1.0.2 rolled back to 1.0.0, `/version` answered 1.0.0 straight after.

## Data

- **Stored:** the help-centre documents, in your bucket. Nothing else is stored by the service.
- **Logged:** per answer, the role, the length of the question, whether it refused, the cited document
  slugs and the latency. **Not** the question or the answer text.
- **Leaves your network:** the question and the retrieved document excerpts go to the model endpoint you
  approve, and only there. With a model inside your account or a private endpoint, nothing leaves.

## Known limits

- The service holds its index in memory and rebuilds it at start-up from the bucket (about 53 documents, a
  few seconds). Re-publishing documents takes effect at the next restart.
- One replica is enough for the expected load; more replicas are independent and need no shared state.
- The egress proxy judges host and port, not TLS content. Your proxy may add inspection.
