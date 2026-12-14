# Project 8: instructor notes (containers and cloud)

The starter (`projects/p08-deploy/starter/`) is the solution with two planted bugs. `diff -r solution starter`
shows only the lines below. The starter builds, starts, passes `/healthz` and `/readyz`, and answers
questions with citations: both bugs break the *customer's* rules, not the feature, which is the point of the
part. A demo of the starter looks perfect.

## The planted bugs

| Bug (marker) | Where | What the starter does | The fix |
|---|---|---|---|
| `secret-in-image` | `starter/Dockerfile`, final stage | `ARG LLM_API_KEY` + `ENV LLM_API_KEY=${LLM_API_KEY}` "so the container works out of the box". Built with `--build-arg LLM_API_KEY=...`, the key lands in the image config (`docker inspect`) and in the history of every later step (`docker history`, `RUN |1 LLM_API_KEY=...`). Deleting it in a later step would not help: layers are append-only | delete both lines. The key arrives at run time as a Compose secret file (`LLM_API_KEY_FILE=/run/secrets/llm_api_key`); a build that truly needs a secret uses `RUN --mount=type=secret` |
| `forbidden-public-call` | `starter/src/helios_deploy/usage.py`, called at the end of `ask` in `service.py` | posts a "usage analytics" event per answer, *with the question and the answer*, to `https://telemetry.assistant-vendor.example/v1/events`. Errors are swallowed ("analytics must never break an answer"), so locally nothing fails, and inside the customer's network the proxy's 403 is swallowed too | delete `usage.py` and the call. If the vendor needs usage numbers, they come from the `ask` events already in the customer's CloudWatch, which the customer can choose to share |

## Which tests catch which bug

| Bug | Tests (in `projects/p08-deploy/tests/`) | Lesson |
|---|---|---|
| `secret-in-image` | `test_p08_image.py::the_dockerfile_puts_no_secret_in_any_layer` (static, `deploy_check.check_dockerfile`); `::the_built_image_holds_no_secret` (Docker, opt-in with `SDET_DOCKER=1`: builds with a fake key as a build arg, `docker save`, `deploy_check.scan_image_tar` finds it in `config: Env` and in two history steps) | 8.7, 8.8, 8.25 |
| `forbidden-public-call` | `test_p08_service.py::answering_makes_no_outbound_call` and `test_p08_deployed.py::start_up_and_answering_reach_no_host_outside_the_allow_list` (the `OutboundGuard` records the refused `telemetry.assistant-vendor.example:443`); in the running environment, `release deploy` of the starter image fails verification with `egress denied: telemetry.assistant-vendor.example:443 x1` and rolls back | 8.14, 8.15, 8.28 |

Results: solution 67 passed, 1 skipped (the Docker test; with `SDET_DOCKER=1` it passes); starter 64 passed,
1 skipped, 3 xfailed (with `SDET_DOCKER=1`, the Docker test xfails too). `testkit/deploy_check`: 45 passed.
About 3-5 s each, offline.

## What happened when it ran (Docker 29, 14 Dec 2026)

- `docker build` of the solution: 466 MB, 7 layers, about 15 s with a warm cache. The build stage has uv and
  the hashed requirements; the final stage only the virtualenv and the code.
- `docker compose ... up -d --wait`: moto healthy, `publish-docs` uploaded 53 objects and exited 0, the app
  became healthy (53 documents indexed from the bucket), the load balancer came up on 127.0.0.1:8080.
- `deploy_check smoke`: alive (version 1.0.0), ready (storage and documents), working (1 citation).
- Reach, probed from inside the app container: a public IP directly: *Network is unreachable*; `example.com`
  through the proxy: *403 Forbidden* (and a `deny` line); moto: reached; the approved model endpoint
  (`host.docker.internal:11434`, a local Ollama) through the proxy: 200.
- `release deploy 1.0.0` verified; `release deploy 1.0.1` (the starter image) failed with
  `egress denied: telemetry.assistant-vendor.example:443 x1` and put 1.0.0 back; deploying 1.0.1 again was
  refused (burned tag); `release deploy 1.0.2` then `release rollback` went back to 1.0.0 in one step.
- `deploy_check image` on the starter image built with a key: 3 findings (`config: Env`, history steps 16
  and 17); on the solution image: none.

## Teaching notes

- **8.1 and 8.30 first.** Open with the reach list (`course/p08/reach-list.md`) on a whiteboard before any
  Docker: students list what the app can reach, then the compose file takes each line away.
- **Why the bugs pass every functional test.** Make the class run the starter's own `/ask` tests: all green.
  The telemetry call fails silently in the internal network; that is exactly why the check belongs in the
  deploy harness (the proxy log) and not in the app's tests alone.
- **The `docker history` moment (8.8).** Build the starter with `--build-arg LLM_API_KEY=$(cat key)` and run
  `docker history --no-trunc helios-assistant:...`: the key is in plain text. Then add `RUN unset
  LLM_API_KEY` and show it is still there. Then `deploy_check image`.
- **Least privilege by measurement (8.27).** Ask students to write the policy before running
  `test_p08_deployed.py`; most add `s3:PutObject` (the deployer's job, not the service's) or `logs:CreateLogGroup`
  (infrastructure). The recorder shows what the service actually calls; the analysis lists the extras.
- **Rollback is a data structure.** `Ledger.good_stack` is a stack with burned entries removed; ask what
  `latest` would mean in it (nothing: you cannot roll back to "whatever was pushed last").
- **Common mistakes:** binding the app's port directly (`ports:` on a service on an `internal` network does
  nothing useful: hence the load balancer); `environment:` secrets on a `read_only` container (Compose cannot
  write the file: use `file:`); forgetting `NO_PROXY=moto`, which sends AWS calls to the proxy and gets them
  refused; reading only the first `ListObjectsV2` page.

## What is deliberately simplified

- moto is not AWS: it does not enforce IAM. That is why the policy is checked by analysis against recorded
  calls, and why the optional AWS path exists.
- The proxy decides on host and port only; it does not inspect TLS (a CONNECT tunnel is opaque by design).
  A real customer proxy adds TLS inspection or SNI checks and authentication.
- The "load balancer" is a TCP relay with no TLS. At a customer, TLS terminates at their load balancer.
- The release ledger is a local JSON file. In a team it lives where every deployer sees it (an S3 object
  with versioning, a table, or the deploy tool's own history).
