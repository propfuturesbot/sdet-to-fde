"""Fault switches: the course's seeded problems on the server side (docs/ARCHITECTURE.md).

Held in memory by the running app and changed through POST /_admin/faults or `helios faults set`.
Every fault is off by default.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any


@dataclass
class Faults:
    latency_ms: int = 0
    error_rate: float = 0.0
    rate_limit_per_minute: int | None = None
    token_ttl_seconds: int | None = None
    unauthorized: bool = False
    schema_v3: bool = False
    missing_page: bool = False
    duplicate_webhooks: bool = False
    forge_webhooks: bool = False
    out_of_order_webhooks: bool = False

    def update(self, values: dict[str, Any]) -> None:
        known = {f.name: f for f in fields(self)}
        for name, value in values.items():
            if name not in known:
                raise KeyError(name)
            setattr(self, name, _coerce(getattr(self, name), value, known[name].type))

    def reset(self) -> None:
        for f in fields(self):
            setattr(self, f.name, Faults.__dataclass_fields__[f.name].default)

    def active(self) -> dict[str, Any]:
        default = Faults()
        return {k: v for k, v in asdict(self).items() if v != getattr(default, k)}

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _coerce(current: Any, value: Any, annotation: Any) -> Any:
    if value is None:
        return None
    text = str(annotation)
    if "bool" in text:
        return value if isinstance(value, bool) else str(value).lower() in {"1", "true", "yes", "on"}
    if "float" in text:
        return float(value)
    if "int" in text:
        return int(value)
    return value
