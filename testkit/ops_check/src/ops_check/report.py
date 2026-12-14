"""The weekly quality report: one page a customer's support lead reads in two minutes.

The numbers come from the caller (a production metrics export, or project 9's simulated week); this module
only lays them out, so the same report works for any service. Every number carries its denominator: "2%
thumbs down" means nothing without "of 240 ratings".
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class FeatureWeek:
    feature: str
    requests: int
    errors: int
    p50_ms: float
    p95_ms: float
    cost_usd: float


@dataclass(frozen=True)
class WeeklyReport:
    service: str
    period: str
    features: list[FeatureWeek]
    eval_score: float
    eval_baseline: float
    eval_cases: int
    thumbs_up: int
    thumbs_down: int
    drafts_sent: int
    mean_edit_ratio: float
    heavy_edits: int  # drafts the agent rewrote more than half of
    escalated: int  # tag requests the small model passed to the strong one
    tagged: int
    routing_savings_usd: float
    cache_hits: int
    cache_lookups: int
    cache_saved_usd: float
    top_customers: list[tuple[str, float]] = field(default_factory=list)
    alerts: list[str] = field(default_factory=list)
    new_golden_cases: int = 0
    notes: list[str] = field(default_factory=list)


def _pct(part: float, whole: float) -> str:
    return f"{part / whole:.1%}" if whole else "n/a"


def render(r: WeeklyReport) -> str:
    total_cost = sum(f.cost_usd for f in r.features)
    ratings = r.thumbs_up + r.thumbs_down
    lines = [
        f"# Weekly quality report: {r.service}, {r.period}",
        "",
        "## Headline",
        "",
        f"- Eval score {r.eval_score:.1%} on {r.eval_cases} golden cases (baseline {r.eval_baseline:.1%}).",
        f"- Thumbs down on {_pct(r.thumbs_down, ratings)} of {ratings} ratings. Agents rewrote "
        f"{r.heavy_edits} of {r.drafts_sent} drafts sent (over half the words changed); mean edit "
        f"{r.mean_edit_ratio:.1%}.",
        f"- Spend ${total_cost:,.2f}; routing saved ${r.routing_savings_usd:,.2f}, the cache "
        f"${r.cache_saved_usd:,.2f}.",
        f"- Alerts fired: {len(r.alerts)}. New golden-set cases from production: {r.new_golden_cases}.",
        "",
        "## Traffic, latency and cost by feature",
        "",
        "| Feature | Requests | Errors | p50 | p95 | Cost |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for f in r.features:
        lines.append(
            f"| {f.feature} | {f.requests:,} | {f.errors} ({_pct(f.errors, f.requests)}) | "
            f"{f.p50_ms / 1000:.1f} s | {f.p95_ms / 1000:.1f} s | ${f.cost_usd:,.2f} |"
        )
    lines += [
        "",
        "## Routing and caching",
        "",
        f"- Tagging: {r.tagged - r.escalated:,} of {r.tagged:,} tickets answered by the small model; "
        f"{r.escalated:,} ({_pct(r.escalated, r.tagged)}) escalated to the strong one.",
        f"- Draft cache: {r.cache_hits:,} hits of {r.cache_lookups:,} lookups "
        f"({_pct(r.cache_hits, r.cache_lookups)}), ${r.cache_saved_usd:,.2f} of model calls not made.",
    ]
    if r.top_customers:
        lines += ["", "## Spend by customer (top)", "", "| Customer | Spend |", "|---|---:|"]
        lines += [f"| {name} | ${usd:,.2f} |" for name, usd in r.top_customers]
    lines += ["", "## Alerts", ""]
    lines += [f"- {a}" for a in r.alerts] or ["- none"]
    if r.notes:
        lines += ["", "## Notes", "", *(f"- {n}" for n in r.notes)]
    return "\n".join(lines) + "\n"
