"""Find secrets in text and in a repository: a regex for where a secret sits, entropy for what it looks like.

Neither is enough alone. The regex `api_key = <value>` also matches `api_key = "changeme"`,
`API_KEY=${API_KEY}` and `secret=config.webhook_secret` (a placeholder, a reference, code). Entropy alone
flags every SHA-256 in a lock file and every base64 image. A finding needs both: a secret-shaped *name* and a
random-looking *value* (high entropy, and not just lowercase words and numbers). Two kinds of secret need no
entropy test because their shape is unmistakable: private key blocks and AWS access key ids.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

# name = value, name: value, "name": "value", NAME=value (env files, YAML, JSON, Python, Dockerfiles).
_ASSIGNMENT = re.compile(
    r"""(?ix)
    (?P<name>[a-z0-9_.-]*(?:api[_-]?key|secret|token|passw(?:or)?d|private[_-]?key|access[_-]?key)[a-z0-9_]*)
    ["']?\s*[:=]\s*["']?
    (?P<value>[a-z0-9+/_.~-]{16,})
    """
)
_SHAPES: dict[str, re.Pattern[str]] = {
    "private-key": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"),
    "aws-access-key-id": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
}
# Bits per character. Random base62 tends to 5.95 on long strings; English words and placeholders sit near 3.
MIN_ENTROPY = 3.5
# Lowercase words and numbers joined by - _ . or / ("demo-secret-not-real-0001", "config.webhook_secret",
# "/run/secrets/llm_api_key"): a placeholder, a code reference or a path, however high its entropy. Real keys
# mix cases and digits inside a token.
_WORDS = re.compile(r"/?(?:[a-z]+|\d+)(?:[-_./](?:[a-z]+|\d+))*")
SECRET_FILE_NAMES = frozenset({".env", "id_rsa", "id_ed25519", "credentials", ".npmrc", ".pypirc", ".netrc"})
SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx")
SKIP_DIRS = frozenset(
    {".git", ".venv", "node_modules", ".mypy_cache", ".ruff_cache", ".pytest_cache", "__pycache__"}
)
MAX_FILE_BYTES = 1_000_000


@dataclass(frozen=True)
class Finding:
    source: str
    line: int
    rule: str
    preview: str
    """The first characters only: a scanner's own report must not leak the secret it found."""
    note: str = ""


def shannon_entropy(value: str) -> float:
    """H = -sum(p * log2 p) over the characters of `value`: how unpredictable each character is. O(n)."""
    if not value:
        return 0.0
    n = len(value)
    return -sum(c / n * math.log2(c / n) for c in Counter(value).values())


def looks_random(value: str) -> bool:
    return shannon_entropy(value) >= MIN_ENTROPY and not _WORDS.fullmatch(value)


def mask(value: str) -> str:
    return f"{value[:4]}...({len(value)} chars)"


def scan_text(text: str, source: str) -> list[Finding]:
    """Every secret in `text`, one finding per hit. O(n) in the text length (each regex is linear here)."""
    findings: list[Finding] = []
    for number, line in enumerate(text.splitlines(), start=1):
        for rule, shape in _SHAPES.items():
            if match := shape.search(line):
                findings.append(Finding(source, number, rule, mask(match.group())))
        for match in _ASSIGNMENT.finditer(line):
            value = match.group("value")
            if looks_random(value):
                findings.append(Finding(source, number, f"high-entropy {match.group('name')}", mask(value)))
    return findings


def is_secret_file(name: str) -> bool:
    """A file whose name says it holds secrets (`.env`, `.env.production`, `id_rsa`, `server.pem`)."""
    lowered = name.lower()
    if lowered.endswith(".example") or lowered.endswith(".template"):
        return False
    return lowered in SECRET_FILE_NAMES or lowered.startswith(".env.") or lowered.endswith(SECRET_SUFFIXES)


def repo_files(root: Path) -> Iterator[Path]:
    for path in sorted(root.rglob("*")):
        if path.is_file() and not SKIP_DIRS.intersection(path.relative_to(root).parts):
            yield path


def scan_repo(root: Path, allow: tuple[str, ...] = ()) -> list[Finding]:
    """Scan every text file under `root` (skipping caches and virtualenvs, and paths matching `allow` globs).

    A secret file name is a finding even when its content looks harmless: `.env` should never be committed.
    """
    findings: list[Finding] = []
    for path in repo_files(root):
        rel = path.relative_to(root).as_posix()
        if any(Path(rel).match(pattern) for pattern in allow):
            continue
        if is_secret_file(path.name):
            findings.append(Finding(rel, 0, "secret-file", path.name))
        if path.stat().st_size > MAX_FILE_BYTES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # binary
        findings.extend(scan_text(text, rel))
    return findings
