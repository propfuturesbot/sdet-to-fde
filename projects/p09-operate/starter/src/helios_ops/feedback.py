"""What agents think of the AI's work, and how a production failure becomes a golden-set case.

Two signals, both from people who know the right answer:
- **thumbs up / down** on a draft. Cheap to give, so few give it, and mostly when annoyed: read the rate next
  to the number of ratings, never alone;
- **edits**: the agent sends the reply, and how much of the draft they changed is a rating nobody had to
  click. `edit_ratio` is 1 minus difflib's similarity over the two word lists (0 = sent as drafted, 1 =
  rewritten). difflib's matcher is O(n·m) in the worst case for n and m words: fine for replies of a few
  hundred words, not for whole documents.

**From failure to golden case.** A wrong tag an agent corrected, a thumbs-down with the agent's own reply,
or a heavily edited draft is a labelled example of where the model fails: exactly what the golden set
lacks. `to_golden_case` turns one into an eval_runner `Case`: personal data masked (and checked with the
PII scanner: the golden set lives in git), tagged `production`, with an id derived from its content so the
same failure reported twice becomes one case (`append_cases` keeps a set of known ids: O(1) per check).
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from eval_runner import Case
from eval_runner.pii_scanner import PATTERNS, scan_text

HEAVY_EDIT = 0.5


def edit_ratio(draft: str, final: str) -> float:
    matcher = SequenceMatcher(None, draft.split(), final.split(), autojunk=False)
    return round(1 - matcher.ratio(), 4)


@dataclass(frozen=True)
class DraftRecord:
    id: str
    customer: str
    question: str
    text: str
    model: str
    cached: bool


@dataclass
class Outcome:
    thumbs_up: bool | None = None
    final_text: str | None = None
    edit_ratio: float | None = None


@dataclass(frozen=True)
class FeedbackSummary:
    thumbs_up: int
    thumbs_down: int
    sent: int
    mean_edit_ratio: float
    heavy_edits: int


@dataclass(frozen=True)
class ProductionFailure:
    feature: str  # "tag" or "draft"
    input: dict[str, str | int]
    observed: str  # what the AI produced
    expected: str  # what the agent corrected it to


class FeedbackStore:
    def __init__(self) -> None:
        self.drafts: dict[str, DraftRecord] = {}
        self.outcomes: dict[str, Outcome] = {}
        self._lock = threading.Lock()

    def register(self, draft: DraftRecord) -> None:
        with self._lock:
            self.drafts[draft.id] = draft
            self.outcomes[draft.id] = Outcome()

    def rate(self, draft_id: str, thumbs_up: bool) -> None:
        self.outcomes[draft_id].thumbs_up = thumbs_up  # KeyError: an unknown draft

    def sent(self, draft_id: str, final_text: str) -> float:
        outcome = self.outcomes[draft_id]
        outcome.final_text = final_text
        outcome.edit_ratio = edit_ratio(self.drafts[draft_id].text, final_text)
        return outcome.edit_ratio

    def summary(self) -> FeedbackSummary:
        ratings = [o.thumbs_up for o in self.outcomes.values() if o.thumbs_up is not None]
        edits = [o.edit_ratio for o in self.outcomes.values() if o.edit_ratio is not None]
        return FeedbackSummary(
            thumbs_up=sum(ratings),
            thumbs_down=len(ratings) - sum(ratings),
            sent=len(edits),
            mean_edit_ratio=round(sum(edits) / len(edits), 4) if edits else 0.0,
            heavy_edits=sum(e >= HEAVY_EDIT for e in edits),
        )

    def failures(self) -> list[ProductionFailure]:
        """Drafts rated down or rewritten by more than half, that the agent replaced with their own text."""
        found = []
        for draft_id, outcome in self.outcomes.items():
            bad = outcome.thumbs_up is False or (outcome.edit_ratio or 0.0) >= HEAVY_EDIT
            if bad and outcome.final_text:
                draft = self.drafts[draft_id]
                found.append(
                    ProductionFailure(
                        "draft",
                        {"customer": draft.customer, "question": draft.question},
                        draft.text,
                        outcome.final_text,
                    )
                )
        return found


def mask(text: str) -> str:
    for kind, pattern in PATTERNS.items():
        text = pattern.sub(f"[{kind}]", text)
    return text


def to_golden_case(failure: ProductionFailure) -> Case:
    masked = {k: mask(v) if isinstance(v, str) else v for k, v in failure.input.items()}
    expected = mask(failure.expected)
    leftovers = scan_text(json.dumps(masked, ensure_ascii=False) + "\n" + expected)
    if leftovers:
        raise ValueError(f"personal data survived masking: {', '.join(str(f) for f in leftovers)}")
    content = json.dumps([failure.feature, masked], sort_keys=True, ensure_ascii=False)
    case_id = "prod-" + hashlib.sha256(content.encode()).hexdigest()[:10]
    return Case(id=case_id, input=masked, expected=expected, tags=("production", failure.feature))


def append_cases(path: Path, cases: list[Case]) -> int:
    """Append the cases not already in the file; returns how many were added."""
    known: set[str] = set()
    if path.exists():
        known = {
            json.loads(line)["id"] for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
        }
    added = 0
    with path.open("a", encoding="utf-8") as f:
        for case in cases:
            if case.id in known:
                continue
            known.add(case.id)
            f.write(json.dumps(case.model_dump(mode="json"), ensure_ascii=False) + "\n")
            added += 1
    return added
