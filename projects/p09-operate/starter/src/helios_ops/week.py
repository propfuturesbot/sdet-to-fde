"""One simulated production week, run through the real stack, for the weekly quality report.

What is real and what is simulated, so nobody reads more into the numbers than they hold:
- **real code**: every request goes through `Assistant` (router, cache, spend guard, telemetry), the alert
  rules, the feedback store and the golden-case pipeline;
- **recorded model answers**: tags are project 5's recorded answers on its golden tickets (labels, tokens,
  latencies of qwen3:1.7b and qwen3:4b); drafts take the tokens and latencies of its six recorded qwen3:4b
  summaries. The recordings were made while other jobs shared the GPU, so latencies are high;
- **simulated**: the traffic mix (each golden ticket tagged once a day; 60 draft requests a day from 12
  accounts over 20 common questions, the popular ones asked most, seeded) and the agents' feedback (seeded:
  most drafts sent as written, some edited, a few rewritten). Agents correct a tag when it differs from the
  golden label, which is what a careful agent would do.

Prices are the placeholder hosted rates of `costs.DEFAULT_PRICES`. The eval score is project 5's routed run.
"""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from eval_runner import load_run
from ops_check import AlertEvaluator, AlertRule, FeatureWeek, WeeklyReport

from helios_ops.assistant import Account, Assistant
from helios_ops.cache import AnswerCache
from helios_ops.costs import Budget, CostLedger, SpendGuard
from helios_ops.feedback import FeedbackStore, ProductionFailure, append_cases, to_golden_case
from helios_ops.sim import RUNS, GoldenTicket, RecordedDrafter, golden_tickets, recorded_taggers
from helios_ops.telemetry import CallEvent, Telemetry

DAY = 24 * 3600
DRAFTS_PER_DAY = 60
PLANS = {"starter": 24, "team": 8, "business": 1}  # plan -> first-response SLA in hours
QUESTIONS = [
    "What is my first-response SLA?",
    "How do I reset my password?",
    "Can I get a refund for last month?",
    "How do I add an agent to my team?",
    "Why was I charged twice this month?",
    "How do I set up SSO with Okta?",
    "Where do I find my invoices?",
    "How do I export all our tickets?",
    "Can I change the card on file?",
    "How long do you keep closed tickets?",
    "How do I connect the Slack integration?",
    "Why is the API returning 429?",
    "Can I downgrade my plan mid-cycle?",
    "How do I turn on two-factor authentication?",
    "How do webhooks retry failed deliveries?",
    "Can I merge two duplicate customers?",
    "How do I restore a deleted ticket?",
    "Is there a sandbox for testing the API?",
    "How do I change the language of the help centre?",
    "Who can see internal notes?",
]
# Rules for this service. Latency is watched on drafts only: an agent waits for a draft, a tag is batch work.
RULES = (
    AlertRule("spend-spike", "cost_usd", "sum", ">", 5.0, window_s=3600),
    AlertRule("slow-drafts", "draft_latency_ms", "p95", ">", 8000, window_s=3600, min_samples=5),
    AlertRule("errors", "error", "mean", ">", 0.05, window_s=3600, min_samples=20),
    AlertRule("quality-drop", "eval_score", "mean", "<", 0.93, window_s=DAY, severity="ticket"),
)


def default_accounts(ids: list[str]) -> dict[str, Account]:
    """A plan per account, spread evenly (the plan only changes what the drafts say)."""
    plans = list(PLANS)
    return {
        acc: Account(acc, plans[i % len(plans)], PLANS[plans[i % len(plans)]])
        for i, acc in enumerate(sorted(ids))
    }


class SimClock:
    def __init__(self) -> None:
        self.t = 0.0

    def now(self) -> float:
        return self.t


@dataclass
class AlertLog:
    """Each rule's first firing and how many evaluations it was firing for."""

    first: dict[str, float] = field(default_factory=dict)
    count: dict[str, int] = field(default_factory=lambda: defaultdict(int))

    def lines(self) -> list[str]:
        return [
            f"{rule}: firing at {self.count[rule]} checks, first on day {int(t // DAY) + 1} at "
            f"{int(t % DAY // 3600):02d}:{int(t % 3600 // 60):02d}"
            for rule, t in sorted(self.first.items(), key=lambda pair: pair[1])
        ]


@dataclass
class WeekResult:
    report: WeeklyReport
    events: list[CallEvent]
    new_cases: int


def _percentile(values: list[float], pct: int) -> float:
    ordered = sorted(values)
    return ordered[max(1, round(pct / 100 * len(ordered))) - 1] if ordered else 0.0


def _agent_reply(draft: str, rng: random.Random) -> str:
    """Simulated agent: 70% send the draft as written, 20% add a line, 10% rewrite it."""
    roll = rng.random()
    if roll < 0.7:
        return draft
    if roll < 0.9:
        return draft + " Let me know if anything else comes up."
    return "Sorry for the trouble. I have passed this to our billing team, who will reply today."


def simulate_week(golden_out: Path | None = None, seed: int = 9, days: int = 7) -> WeekResult:
    rng = random.Random(seed)
    clock = SimClock()
    telemetry = Telemetry(clock=clock.now)
    events: list[CallEvent] = []
    alerts = AlertEvaluator(RULES)
    alert_log = AlertLog()

    def on_call(e: CallEvent) -> None:
        events.append(e)
        alerts.observe("cost_usd", e.t, e.cost_usd)
        alerts.observe("error", e.t, float(e.error))
        if e.feature == "draft":
            alerts.observe("draft_latency_ms", e.t, e.latency_ms)

    telemetry.listeners.append(on_call)
    tickets = golden_tickets()
    small, strong = recorded_taggers()
    ledger = CostLedger()
    assistant = Assistant(
        small=small,
        strong=strong,
        drafter=RecordedDrafter(),
        accounts=default_accounts([t.account_id for t in tickets]),
        telemetry=telemetry,
        guard=SpendGuard(ledger, {}, default=Budget(limit_usd=50.0)),
        cache=AnswerCache(ttl_s=DAY, clock=clock.now),
        feedback=FeedbackStore(),
    )
    busiest = sorted(assistant.accounts, key=lambda a: -sum(t.account_id == a for t in tickets))[:12]
    weights = [1 / rank for rank in range(1, len(QUESTIONS) + 1)]  # a few questions are most of the traffic
    failures: list[ProductionFailure] = []
    eval_score = float(load_run(RUNS / "routed.json").summary()["mean_exact"])

    requests: list[GoldenTicket | None] = [*tickets, *[None] * DRAFTS_PER_DAY]  # None: a draft request
    requests_by_feature = {"tag": len(tickets) * days, "draft": DRAFTS_PER_DAY * days}
    for day in range(days):
        rng.shuffle(requests)
        step = DAY / len(requests)
        for i, ticket in enumerate(requests):
            clock.t = day * DAY + i * step
            if ticket is not None:
                tagged = assistant.tag(ticket.account_id, ticket.subject, ticket.body)
                if tagged.label != ticket.expected:  # the agent fixes the tag
                    ticket_input: dict[str, str | int] = {
                        "id": int(ticket.case_id.lstrip("t")),
                        "account_id": ticket.account_id,
                        "subject": ticket.subject,
                        "body": ticket.body,
                    }
                    failures.append(ProductionFailure("tag", ticket_input, tagged.label, ticket.expected))
            else:
                customer = rng.choice(busiest)
                draft = assistant.draft(customer, rng.choices(QUESTIONS, weights)[0])
                assistant.feedback.sent(draft.id, _agent_reply(draft.text, rng))
                if rng.random() < 0.25:
                    ratio = assistant.feedback.outcomes[draft.id].edit_ratio or 0.0
                    assistant.feedback.rate(draft.id, thumbs_up=ratio < 0.5)
            for alert in alerts.evaluate(clock.t):
                alert_log.first.setdefault(alert.rule, alert.at)
                alert_log.count[alert.rule] += 1
        clock.t = (day + 1) * DAY - 1  # the nightly eval
        alerts.observe("eval_score", clock.t, eval_score)

    # A corrected tag has an unambiguous expected answer: it goes straight into the golden set. A rewritten
    # draft only says the draft was bad; the agent's reply is one good answer of many, so it waits for review.
    cases = [to_golden_case(f) for f in failures]
    new_cases = len({c.id for c in cases})
    if golden_out is not None:
        new_cases = append_cases(golden_out, cases)
    to_review = len({to_golden_case(f).id for f in assistant.feedback.failures()})

    by_trace: dict[tuple[str, str], float] = defaultdict(float)
    for e in events:
        by_trace[(e.feature, e.trace_id)] += e.latency_ms
    features = []
    for name in ("tag", "draft"):
        latencies = [ms for (f, _), ms in by_trace.items() if f == name]
        feature_events = [e for e in events if e.feature == name]
        features.append(
            FeatureWeek(
                feature=name,
                requests=requests_by_feature[name],
                errors=sum(e.error for e in feature_events),
                p50_ms=_percentile(latencies, 50),
                p95_ms=_percentile(latencies, 95),
                cost_usd=round(sum(e.cost_usd for e in feature_events), 4),
            )
        )
    fb = assistant.feedback.summary()
    stats = assistant.cache.stats
    report = WeeklyReport(
        service="Helios ticket assistant",
        period=f"simulated week of {days} days",
        features=features,
        eval_score=eval_score,
        eval_baseline=eval_score,
        eval_cases=57,
        thumbs_up=fb.thumbs_up,
        thumbs_down=fb.thumbs_down,
        drafts_sent=fb.sent,
        mean_edit_ratio=fb.mean_edit_ratio,
        heavy_edits=fb.heavy_edits,
        escalated=assistant.routing.escalated,
        tagged=assistant.routing.tagged,
        routing_savings_usd=round(assistant.routing.savings_usd, 4),
        cache_hits=stats.hits,
        cache_lookups=stats.lookups,
        cache_saved_usd=round(stats.saved_usd, 4),
        top_customers=[(c, round(usd, 4)) for c, usd in ledger.top_customers(5)],
        alerts=alert_log.lines(),
        new_golden_cases=new_cases,
        notes=[
            "Traffic and agent feedback are simulated (seeded); model answers, tokens and latencies are "
            "project 5's recordings; prices are placeholder hosted rates. See helios_ops/week.py.",
            f"{to_review} distinct rejected drafts (thumbs down or rewritten) are queued for review as "
            "draft golden cases; corrected tags go into the golden set directly.",
            "Draft latency is the recorded qwen3:4b summaries' (43-76 s, thinking on, shared GPU): far over "
            "an interactive budget. Cached drafts answer at once and are not in the latency columns.",
        ],
    )
    return WeekResult(report, events, new_cases)
