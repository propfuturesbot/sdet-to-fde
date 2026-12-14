# Project 8: deploy the assistant into the customer's environment

Helios asks: **"Our security team will only approve the knowledge assistant if it runs in our environment,
under our rules."** Their rules: nothing secret in an image, configuration and keys at run time only, no
calls to the public internet except an approved model endpoint, storage and logs in their AWS account, the
least access that works, and a way back to the last good version in one step.

You package the project 6 knowledge assistant as one image and run it inside a local copy of that
environment, where the rules are enforced rather than promised: a private network with no route out, an
allow-list egress proxy as the only way out, moto standing in for their AWS. Then you build the deploy
verification harness, `testkit/deploy_check/`, that proves each rule after every deploy.

**Why project 6 and not Helios?** Helios is the *customer's* system; what an FDE deploys into the customer's
environment is *our* product. The knowledge assistant also has every dependency that makes a deploy
interesting: documents (storage), a model (an outbound call), personal data in questions (what may be
logged, and where).

## What is here

| Path | What it is |
|---|---|
| `starter/` | where you start: it builds, runs and answers, but two planted bugs break the customer's rules |
| `solution/` | the finished service and its Dockerfile |
| `solution/Dockerfile` | multi-stage, hashed dependencies, non-root (uid 10001), nothing secret, one image for every role |
| `solution/src/helios_deploy/` | the service, the egress proxy and load balancer, releases and rollback, the optional AWS path |
| `deploy/compose.yaml` | the customer's environment: internal network, egress proxy, load balancer, moto, the app |
| `deploy/egress-allow.txt` | the approved outbound hosts (the proxy enforces them; the harness checks against them) |
| `deploy/iam-policy.json` | the service's least-privilege IAM policy (a template: `${Bucket}`, `${Region}` ...) |
| `deploy/app-actions.json` | the AWS calls the service makes, as recorded by the tests (the input to the permissions check) |
| `requirements.txt` | the image's dependencies, pinned with hashes (generated from `requirements.in`) |
| `tests/` | config, storage, the service, the proxy, releases, AWS, the compose rules, the workflow, the image |
| `../../testkit/deploy_check/` | the deploy verification harness (testkit tool) and its own tests |
| `../../.github/workflows/p08-deploy.yml` | the deploy pipeline: manual only, safe without secrets |

```
config.py        Settings from environment variables only; the key from a mounted secret file
storage.py       S3DocumentStore (documents), CloudWatchSink (batched log events), safe_join
knowledge.py     the project 6 assistant, built from the documents in the bucket
service.py       FastAPI: /healthz, /readyz, /version, POST /ask; build_runtime wires the real thing
egress_proxy.py  the allow-list egress proxy (CONNECT and absolute-form HTTP) and the TCP relay (way in)
release.py       Ledger, deploy (verify, roll back on failure), rollback, ComposeRunner, harness_verifier
aws.py           the optional AWS path: budget first, private bucket, short-lived logs, role; teardown
cli.py           python -m helios_deploy serve | publish | proxy | relay | release | aws
```

## Run it: the local path (free, no cloud account)

Docker is all you need. From the repo root:

```bash
docker build -f projects/p08-deploy/solution/Dockerfile --build-arg APP_VERSION=1.0.0 -t helios-assistant:1.0.0 .
export P08_IMAGE_TAG=1.0.0
docker compose -p p08-customer -f projects/p08-deploy/deploy/compose.yaml up -d --wait

uv run python -m deploy_check smoke http://127.0.0.1:8080 --version 1.0.0        # alive, ready, working
curl -s localhost:8080/ask -H 'content-type: application/json' \
  -d '{"question": "How long is a Helios API access token valid?"}'
docker compose -p p08-customer -f projects/p08-deploy/deploy/compose.yaml logs egress-proxy \
  | uv run python -m deploy_check egress - --allow projects/p08-deploy/deploy/egress-allow.txt
```

By default the app replays the recorded answers (`LLM_MODE=replay`), so the smoke question and the project 6
eval questions work with no model at all. With Ollama running on your machine, `LLM_MODE=live` sends every
model call through the egress proxy to `host.docker.internal:11434`, the one approved host.

What the app can reach, checked from inside it (`docker compose ... exec app python`): a public IP directly
fails with *Network is unreachable* (the internal network has no route); a public host through the proxy gets
*403 Forbidden* and a `deny` line in the proxy log; moto (their AWS) answers directly, like a VPC endpoint.

**Releases and rollback.** Every image has its own tag; `release deploy` starts it, runs the verification
harness (three smoke checks plus the egress log) and puts the last good tag back if anything fails:

```bash
export PYTHONPATH=projects/p08-deploy/solution/src:projects/p06-rag/solution/src
uv run python -m helios_deploy release deploy 1.0.0     # verified: 1.0.0 is running
docker build -f projects/p08-deploy/starter/Dockerfile --build-arg APP_VERSION=1.0.1 -t helios-assistant:1.0.1 .
uv run python -m helios_deploy release deploy 1.0.1     # the starter: "egress denied: telemetry...", back to 1.0.0
uv run python -m helios_deploy release rollback         # by hand: one step back to the previous good tag
uv run python -m helios_deploy release status
docker compose -p p08-customer -f projects/p08-deploy/deploy/compose.yaml down --volumes
```

## Run it: the optional AWS path

Only if you want to, on your own account's free tier. `aws up` creates a $5 monthly budget with an e-mail
alert at 80% *first*, then a private encrypted bucket, a log group that keeps logs 7 days, and a role with the
policy in `deploy/iam-policy.json`. The container keeps running locally: point it at AWS by leaving out
`AWS_ENDPOINT_URL` and giving it the role's credentials; the code does not change.

```bash
aws sts get-caller-identity                                       # the account you are about to use
uv run python -m helios_deploy aws up --budget-email you@example.com --confirm
uv run python -m helios_deploy aws down --confirm                 # removes everything; safe to run twice
```

Without `--confirm` the command stops before any AWS call. The tests run `up` and `down` against moto only.

## The pipeline

`.github/workflows/p08-deploy.yml` runs only from *Actions > p08 deploy > Run workflow*. It builds the image
with the commit as its tag, scans the Dockerfile and the image for secrets (`deploy_check`), scans for known
vulnerabilities with Trivy (advisory), optionally pushes to GHCR with the built-in token, then deploys into the
Compose environment on the runner with `release deploy`: smoke tests, egress check, automatic rollback. It
needs no secret. For a real customer, swap `ComposeRunner` for their runner (an SSH command, their ECS
service, their GitOps repo) and keep every check.

## Test it

```bash
uv run pytest -q projects/p08-deploy testkit/deploy_check          # the solution and the harness: all pass
uv run pytest -q projects/p08-deploy --tree starter                 # the starter: the bug-catching tests xfail
SDET_DOCKER=1 uv run pytest -q projects/p08-deploy -m docker        # builds the image and scans it (slow)
```

Everything runs offline in a few seconds: moto answers S3, CloudWatch Logs, IAM and Budgets inside the test
process, the model is replayed, and every socket test talks to 127.0.0.1. The one Docker test builds the tree's
image with a key passed as a build argument (the way a developer would) and scans the `docker save` tarball;
it runs only with `SDET_DOCKER=1`.

## The planted bugs

| Bug (marker) | What the starter does | Caught by |
|---|---|---|
| `secret-in-image` | `starter/Dockerfile`: `ARG LLM_API_KEY` and `ENV LLM_API_KEY=${LLM_API_KEY}` "so the container works out of the box". Any build given the key bakes it into the image config and the build history, readable with `docker inspect` / `docker history` by anyone who can pull the image | `test_p08_image.py`: `the_dockerfile_puts_no_secret_in_any_layer` (no Docker), `the_built_image_holds_no_secret` (Docker: build, `docker save`, `deploy_check image`) |
| `forbidden-public-call` | `starter/src/helios_deploy/usage.py`: one "usage analytics" event per answer, with the question and the answer, to `telemetry.assistant-vendor.example`. Fire and forget: errors are swallowed, so nothing visibly breaks | `test_p08_service.py::answering_makes_no_outbound_call` and `test_p08_deployed.py::start_up_and_answering_reach_no_host_outside_the_allow_list` (the socket guard); in the running environment, the proxy's `deny` line, which fails `release deploy` and rolls back |

## Concepts in this project

**Configuration as data, validated at start-up.** `Settings.from_env` (`config.py`, line 46) builds a frozen
dataclass from the environment and collects *every* missing variable before failing (line 48), so a bad
deploy fails at start with one clear message, not at the first request. The key field has `repr=False`
(line 36): it cannot leak through a log line or a traceback. `_secret` (line 71) prefers `NAME_FILE`, a
mounted secret, over a plain variable that `docker inspect` would show.

**Least privilege is a set difference.** `analyse_policy` (`testkit/deploy_check/.../permissions.py`, lines
85-87): *missing* = needed - granted, *extra* = granted - needed. With exact names that is two hash-set
differences, O(N + G); IAM wildcards make it pattern matching, O(N x G) (`Grant.covers`, line 36). The
"needed" side is measured, not guessed: `ApiCallRecorder` hooks boto3's `provide-client-params` event and maps
each API call to its IAM action (`IAM_ACTION`, line 23: `ListObjectsV2` is authorised as `s3:ListBucket`).
`test_p08_deployed.py` runs the real service under moto and checks the policy grants exactly what it used.

**Allow-lists are hash sets.** The proxy decides with `target not in self.allow` (`egress_proxy.py`, line
108), an O(1) lookup on (host, port), *before* any DNS lookup, so a denied name is never resolved.
`AllowList.allows` (`deploy_check/egress.py`, line 51) adds `*.domain` wildcards by looking up each parent
domain in a set (line 56): O(labels in the name), however long the list. Matching whole labels is also what
stops `evil-amazonaws.com` matching `*.amazonaws.com`.

**Defence in depth for outbound calls.** Three layers catch the forbidden call, each cheaper than the next is
slow: the socket guard in tests (`OutboundGuard`, `deploy_check/egress.py`, line 114, patching
`getaddrinfo` and `connect`), the proxy in the running environment (refuse and log), and the network itself
(`internal: true`: no route even if the proxy is bypassed). The harness reads the proxy log after each deploy
(`check_proxy_log`, line 76), so a call that fails quietly in the code still fails the deploy.

**Pagination is not optional.** `S3DocumentStore.keys` (`storage.py`, line 48) uses the `list_objects_v2`
paginator (line 50): one call returns at most 1,000 keys, and code that reads only the first page works in
every demo and silently loses documents at a large customer. `test_p08_storage.py` publishes 1,005 objects.

**Untrusted keys are paths only after a check.** `safe_join` (`storage.py`, line 76) refuses `..` and absolute
keys (line 83) before writing a downloaded object: an object key is data someone else wrote, and using it as
a path is the same traversal bug as unpacking an untrusted archive.

**Batching trades latency for durability.** `CloudWatchSink` (`storage.py`, line 88) buffers events and sends
one `PutLogEvents` per `batch_size` (line 108) instead of one network round trip per answer; events still in
the buffer would be lost if the process were killed, so the app flushes on shutdown and keeps the batch small.

**Retries with exponential backoff.** `with_retries` (`service.py`, line 55) waits 1, 2, 4 ... seconds (line
65) for storage at start-up: Compose starts containers together, and a service that crashes because its
dependency is a second late restarts in a loop. `wait_alive` in the smoke test (`deploy_check/smoke.py`, line
30) does the same while a new container starts, capped at 5 s (line 45).

**Liveness is not readiness.** `/healthz` (`service.py`, line 93) checks nothing but the process, so a slow
dependency never gets a healthy container restarted; `/readyz` (line 101) checks storage and the index, so no
question reaches a container that cannot answer. The smoke test goes one deeper: a real question with
citations.

**What may be logged.** The `ask` event carries `question_chars` (`service.py`, line 128), the role and the
cited documents, never the question: questions hold customer data, and the customer decides where it may go.
The starter's analytics bug sends exactly what the log leaves out.

**Immutable tags and a release stack.** `Ledger.good_stack` (`release.py`, line 79) derives "what is running"
and "what to roll back to" from an append-only history, walking it backwards with a `seen` set (O(n)). A tag
that failed or was rolled back is burned (line 98) and never deployed again, which is what makes "the last good
version" well defined. `deploy` (line 97) puts the previous good tag back by itself (line 111); `rollback`
(line 115) is the one-step manual version. The runner is a `Protocol` (line 30), so the logic is tested with
a fake and run with Compose.

**Idempotent teardown.** `aws.down` (`aws.py`, line 137) deletes in reverse order and treats "not found" as
done (`_gone`, line 169), so it is safe to run twice or after a half-finished `up`. A bucket must be emptied,
every version included, before it can go (`_empty_and_delete_bucket`, line 157). The budget is created first
(line 73) and deleted last, so it watches the whole time.

**Image layers are append-only.** `scan_image_tar` (`deploy_check/image.py`, line 52) reads `docker save`
output: the config and history (`_scan_config`, line 69: ENV values and ARG values used by a RUN show there)
and every layer, streamed in one pass (line 86). A file deleted in a later layer leaves only a `.wh.` whiteout
(line 89): the bytes are still in the earlier layer, and the scanner says so.

**Regex and entropy, together.** `scan_text` (`deploy_check/secrets.py`) needs a secret-shaped *name*
(`_ASSIGNMENT`, line 20) and a random-looking *value* (`looks_random`, line 63: Shannon entropy, line 55, of
at least 3.5 bits per character, and not just lowercase words, `_WORDS`, line 36). The regex alone flags
`api_key = "changeme"`; entropy alone flags every SHA-256 in a lock file. Key blocks and AWS key ids have a
shape of their own and need no entropy test (`_SHAPES`, line 27).
