"""Where this tree's scope documents live. The tests import this module so that `--tree` decides which
scope they read, the same way it decides which code the other projects' tests import."""

from pathlib import Path

SCOPE_DIR = Path(__file__).resolve().parents[2] / "scope"
SCOPE = SCOPE_DIR / "helios-scope.md"
FOLLOW_UP_EMAIL = SCOPE_DIR / "follow-up-email.md"
