"""The planted problems, as switches. As shipped, Quillfield has every one of them (that is the customer).

Turning one off gives the system as it would be after the customer fixed it. Tests use both: a probe that
reports a problem on the shipped system and nothing on the fixed one is a probe that really detects it,
not one that always says "found". What each problem is and how to find it: capstone/quillfield/PLANTED.md
(instructors only).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, fields, replace


@dataclass(frozen=True)
class Planted:
    page_cap: bool = True
    status_by_event_id: bool = True
    idempotency_ignores_body: bool = True
    retry_after_ms: bool = True
    terminal_local_time: bool = True
    duplicate_events: bool = True
    weight_in_pounds: bool = True

    @classmethod
    def none(cls) -> Planted:
        """The system with every planted problem fixed."""
        return cls(**{f.name: False for f in fields(cls)})

    @classmethod
    def only(cls, *names: str) -> Planted:
        """The fixed system with only the named problems planted: one problem, nothing to confuse it with."""
        return replace(cls.none(), **dict.fromkeys(names, True))

    def without(self, *names: str) -> Planted:
        """This system with only the named problems fixed."""
        return replace(self, **{name: False for name in names})

    @classmethod
    def from_env(cls) -> Planted:
        """QUILLFIELD_FIXED=all, or a comma list of names: what an instructor demo turns off."""
        fixed = os.environ.get("QUILLFIELD_FIXED", "").strip()
        if fixed == "all":
            return cls.none()
        names = [n.strip() for n in fixed.split(",") if n.strip()]
        unknown = set(names) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"unknown planted problem(s): {', '.join(sorted(unknown))}")
        return cls().without(*names)


PLANTED_NAMES: tuple[str, ...] = tuple(f.name for f in fields(Planted))
