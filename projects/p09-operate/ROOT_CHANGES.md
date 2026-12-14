# Root changes Part 9 needs (for the maintainer to apply)

Part 9 only added files under `projects/p09-operate/`, `testkit/ops_check/`, `course/p09/` and
`.github/workflows/nightly-regression.yml`, plus two shared edits already made: the `ops_check` line in
`testkit/pyproject.toml` and two dev dependencies in the root `pyproject.toml` / `uv.lock`
(`uv add --dev opentelemetry-sdk locust`). The files below are not mine to edit.

## 1. THIRD_PARTY_NOTICES.md

Regenerate the package table: `uv run python scripts/notices.py`. New packages, with the licences from their
installed metadata:

| Package | Licence | Pulled in by |
|---|---|---|
| opentelemetry-sdk, opentelemetry-semantic-conventions | Apache-2.0 | direct (telemetry) |
| locust | MIT | direct (load testing) |
| gevent, geventhttpclient, python-engineio, python-socketio, simple-websocket, wsproto, flask-cors, flask-login, configargparse | MIT | locust |
| msgpack, websocket-client | Apache-2.0 | locust |
| psutil, pyzmq | BSD-3-Clause | locust |
| zope.event, zope.interface | ZPL-2.1 (permissive) | gevent |
| **bidict** | **MPL-2.0** | python-socketio (locust) |

bidict is a third MPL-2.0 package, so the sentence above the table ("Two are MPL-2.0 (certifi, pathspec)")
becomes "Three are MPL-2.0 (bidict, certifi, pathspec)". Used unmodified as a dependency, like the others.
Locust's web UI is not used (always `--headless`).

## 2. Makefile (optional)

`make types` checks only `helios/src`. To type-check Part 9 too (from inside each src folder, because of the
llmkit namespace quirk at the repo root):

```make
	cd projects/p09-operate/solution/src && uv run mypy --ignore-missing-imports helios_ops
	cd testkit/ops_check/src && uv run mypy --ignore-missing-imports ops_check
```

## 3. Nothing else

- `.github/workflows/ci.yml`: no change needed. The default test run never opens a socket: the API is tested
  in-process (TestClient, httpx.ASGITransport), and the one real load run (`-m load`) is skipped unless
  `P09_LOAD=1`. It binds 127.0.0.1 only. The nightly workflow runs it.
- Root `conftest.py`: no change. The `load` marker and its skip live in `projects/p09-operate/tests/conftest.py`.
- `docs/REUSE.md` already lists OpenTelemetry (Apache-2.0) and Locust (MIT) for Part 9.
