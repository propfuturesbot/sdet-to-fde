"""The CLI: every command exits 1 on a problem, so it can gate a pipeline step."""

from __future__ import annotations

import json
from pathlib import Path

from deploy_check.cli import app
from typer.testing import CliRunner

runner = CliRunner()


def test_permissions(tmp_path: Path) -> None:
    needed = tmp_path / "needed.json"
    needed.write_text(json.dumps([{"action": "s3:GetObject", "resource": "arn:aws:s3:::docs/a"}]))
    tight = {"Statement": [{"Effect": "Allow", "Action": "s3:GetObject", "Resource": "arn:aws:s3:::docs/*"}]}
    loose = {"Statement": [{"Effect": "Allow", "Action": "s3:*", "Resource": "*"}]}
    (tmp_path / "tight.json").write_text(json.dumps(tight))
    (tmp_path / "loose.json").write_text(json.dumps(loose))
    assert runner.invoke(app, ["permissions", str(tmp_path / "tight.json"), str(needed)]).exit_code == 0
    result = runner.invoke(app, ["permissions", str(tmp_path / "loose.json"), str(needed)])
    assert result.exit_code == 1 and "Wildcards" in result.output


def test_egress_reads_a_log_file_or_stdin(tmp_path: Path) -> None:
    allow = tmp_path / "allow.txt"
    allow.write_text("model.internal:443\n")
    ok = json.dumps({"event": "egress", "decision": "allow", "host": "model.internal", "port": 443})
    bad = json.dumps({"event": "egress", "decision": "deny", "host": "telemetry.vendor.example", "port": 443})
    log = tmp_path / "proxy.log"
    log.write_text(ok + "\n")
    assert runner.invoke(app, ["egress", str(log), "--allow", str(allow)]).exit_code == 0
    result = runner.invoke(app, ["egress", "-", "--allow", str(allow)], input=f"{ok}\n{bad}\n")
    assert result.exit_code == 1 and "telemetry.vendor.example" in result.output


def test_secrets_and_dockerfile(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("nothing here\n")
    assert runner.invoke(app, ["secrets", str(tmp_path)]).exit_code == 0
    (tmp_path / ".env").write_text("X=1\n")
    assert runner.invoke(app, ["secrets", str(tmp_path)]).exit_code == 1
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text("FROM python:3.12-slim\nUSER 10001\n")
    assert runner.invoke(app, ["dockerfile", str(dockerfile)]).exit_code == 0
