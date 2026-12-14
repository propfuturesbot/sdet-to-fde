"""The evidence chart: one horizontal bar per setup, split into right / wrong / no answer.

The Graphite look: one neutral ramp and one amber accent, which marks the setup we recommend; no gradients,
no glow. Every bar is a share of the whole golden set, so a setup that skipped cases shows the gap instead of
hiding it. The chart's title is the same sentence the report leads with.
"""

from __future__ import annotations

import textwrap
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")  # files only, no window: works on CI and servers

import matplotlib.pyplot as plt  # noqa: E402  (the backend must be chosen first)
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.typing import RcKeyType  # noqa: E402

from handoff.evidence import Outcome, sentence  # noqa: E402

ACCENT = "#F2A93B"
INK, STRONG, MID, SOFT, FAINT, RULE = "#1F2024", "#3B3D42", "#5E6168", "#B9BBC0", "#E3E4E6", "#EDEEF0"
FONTS = ["IBM Plex Sans", "DejaVu Sans"]  # Plex when installed; SVG text names it either way

STYLE: dict[RcKeyType, Any] = {
    "font.family": "sans-serif",
    "font.sans-serif": FONTS,
    "svg.fonttype": "none",  # keep text as text: readable, searchable, Plex in the viewer's browser
    "svg.hashsalt": "p10-handoff",  # stable ids, so the committed SVG only changes when the data does
    "axes.edgecolor": SOFT,
    "axes.labelcolor": MID,
    "xtick.color": MID,
    "ytick.color": STRONG,
    "text.color": INK,
}


def draw(outcomes: Sequence[Outcome], focus: Outcome, out: Path, note: str = "") -> Path:
    """Write the chart to `out` (.svg or .png). `focus` is the setup the sentence is about."""
    if not outcomes:
        raise ValueError("nothing to chart")
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(8, 1.4 + 0.55 * len(outcomes)), dpi=150)
        rows = list(reversed(outcomes))  # matplotlib draws bottom-up; readers read top-down
        y = range(len(rows))
        right = [100 * o.right / o.total for o in rows]
        wrong = [100 * o.wrong / o.total for o in rows]
        none_ = [100 * o.no_answer / o.total for o in rows]
        colours = [ACCENT if o is focus else MID for o in rows]
        ax.barh(y, right, color=colours, height=0.56)
        ax.barh(y, wrong, left=right, color=SOFT, height=0.56)
        ax.barh(
            y,
            none_,
            left=[r + w for r, w in zip(right, wrong, strict=True)],
            color=FAINT,
            edgecolor=SOFT,
            hatch="////",
            linewidth=0,
            height=0.56,
        )
        for row, o in zip(y, rows, strict=True):
            ax.text(101.5, row, f"{o.right} of {o.total} right", va="center", fontsize=9.5, color=INK)

        ax.set_yticks(list(y), [o.label for o in rows], fontsize=10)
        ax.set_xlim(0, 100)
        ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"], fontsize=8.5)
        ax.tick_params(length=0)
        ax.grid(axis="x", color=RULE, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        keys = [
            Patch(color=MID, label="Right"),
            Patch(color=SOFT, label="Wrong"),
            Patch(facecolor=FAINT, edgecolor=SOFT, hatch="////", linewidth=0, label="No answer"),
        ]
        ax.legend(
            handles=keys,
            loc="lower left",
            bbox_to_anchor=(0, 1.0),
            ncols=3,
            frameon=False,
            fontsize=8.5,
            handlelength=1.2,
            labelcolor=MID,
        )
        fig.suptitle(textwrap.fill(sentence(focus), 90), x=0.02, ha="left", fontsize=12, color=INK)
        if note:
            fig.text(0.02, 0.02, note, fontsize=8, color=MID)
        fig.tight_layout(rect=(0, 0.06 if note else 0, 0.9, 1))
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(
            out, metadata={"Date": None, "Creator": None} if out.suffix == ".svg" else None, facecolor="white"
        )
        plt.close(fig)
    return out
