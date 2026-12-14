"""The secret scanner: a secret needs a secret-shaped name AND a random-looking value."""

from __future__ import annotations

from pathlib import Path

import pytest
from deploy_check.secrets import looks_random, scan_repo, scan_text, shannon_entropy

# Built at run time, so this file holds no secret-shaped literal (gitleaks and our own scan stay quiet).
FAKE_KEY = "fake" + "Q7m2Xv9LpR4tZ8wN3bY6cH1d"


def test_entropy_tells_random_from_words() -> None:
    assert shannon_entropy("") == 0.0
    assert shannon_entropy("aaaaaaaaaaaaaaaa") == 0.0
    assert shannon_entropy("changeme-placeholder") < shannon_entropy(FAKE_KEY)
    assert looks_random(FAKE_KEY)
    assert not looks_random("demo-secret-not-real-0001")  # high entropy, but only words and numbers


@pytest.mark.parametrize(
    "line",
    [
        f"LLM_API_KEY={FAKE_KEY}",
        f'api_key = "{FAKE_KEY}"',
        f'{{"client_secret": "{FAKE_KEY}"}}',
        f"  password: {FAKE_KEY}",
    ],
)
def test_a_secret_name_with_a_random_value_is_found(line: str) -> None:
    [finding] = scan_text(line, "x")
    assert finding.preview.startswith("fake") and FAKE_KEY not in finding.preview


@pytest.mark.parametrize(
    "line",
    [
        "LLM_API_KEY=${LLM_API_KEY}",  # a reference, not a value
        'api_key = "changeme-placeholder"',  # long enough, but words
        "secret=webhooks.new_secret(),",  # code
        "sha256 = 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",  # no secret name
        "token: str",  # a type hint
    ],
)
def test_references_placeholders_and_hashes_are_not_secrets(line: str) -> None:
    assert scan_text(line, "x") == []


def test_unmistakable_shapes_need_no_entropy() -> None:
    header = "-----BEGIN " + "RSA PRIVATE KEY-----"
    access_key_id = "AK" + "IA" + "Z" * 16
    rules = {f.rule for f in scan_text(f"{header}\nid = {access_key_id}", "x")}
    assert rules == {"private-key", "aws-access-key-id"}


def test_repo_scan_flags_secret_files_and_values_and_skips_caches(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("A=1\n")
    (tmp_path / ".env.example").write_text("LLM_API_KEY=\n")
    (tmp_path / "app.py").write_text(f'TOKEN = "{FAKE_KEY}"\n')
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "lib.py").write_text(f'TOKEN = "{FAKE_KEY}"\n')
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\xff\xfe")
    findings = scan_repo(tmp_path)
    assert sorted((f.source, f.rule) for f in findings) == [
        (".env", "secret-file"),
        ("app.py", "high-entropy TOKEN"),
    ]
    assert scan_repo(tmp_path, allow=("app.py", ".env")) == []


def test_this_repository_has_no_secrets() -> None:
    """The scanner on the course repo itself: what CI runs, so a leaked key fails the build."""
    root = Path(__file__).resolve().parents[3]
    assert scan_repo(root, allow=("data/generated/*",)) == []
