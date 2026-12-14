"""The declarative spec and the command line, on the Helios seed (built fresh into a temp folder)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from data_checker.cli import main
from data_checker.spec import checks_from_spec, load_spec
from helios.seed import build

SPEC = Path(__file__).resolve().parents[1] / "specs" / "helios.json"


@pytest.fixture(scope="module")
def seed(tmp_path_factory):
    d = tmp_path_factory.mktemp("seed")
    build(d)
    return d


def _args(seed, *extra):
    return [
        "--spec",
        str(SPEC),
        "--sqlite",
        str(seed / "helpdesk.db"),
        "--sqlite",
        str(seed / "billing.db"),
        *extra,
    ]


def test_spec_becomes_checks():
    spec = {
        "tables": {"t": {"rows": [1, 2], "unique": [["a"], ["b", "c"]], "references": {"p": "parent.id"}}}
    }
    kinds = [type(c).__name__ for c in checks_from_spec(spec)]
    assert kinds == ["RowCount", "Unique", "Unique", "References"]
    assert [type(c).__name__ for c in checks_from_spec(spec, previous={})] == [*kinds, "Drift"]


def test_seed_fails_only_on_the_unlinked_billing_customers(seed, capsys):
    assert main(_args(seed)) == 1
    out = capsys.readouterr().out
    assert "1 failed" in out
    assert "customers.helpdesk_account_id" in out
    assert "cus_9107" in out


def test_drift_round_trip(seed, tmp_path, capsys):
    snap = tmp_path / "snapshot.json"
    main(_args(seed, "--save-snapshot", str(snap)))
    assert json.loads(snap.read_text())["tickets"]["rows"] == 2500
    capsys.readouterr()
    main(_args(seed, "--previous", str(snap)))
    out = capsys.readouterr().out
    assert out.count("drift") == len(load_spec(SPEC)["tables"])
    assert "1 failed" in out  # the same run again: no drift, only the known null link
