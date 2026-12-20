"""Render the supervisor figure with Python 3 and matplotlib from the sealed-run summary."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    directory = Path(__file__).resolve().parent
    rows = json.loads((directory / "observed-checks-20261202.json").read_text())
    rows.sort(key=lambda row: row["seconds"])
    labels = {
        "ec-prepilot-20261202-01": "Join · sink slowdown",
        "ec-75d62972316b4f1b": "Aggregation · 100 s",
        "ec-22c22b8e95964387": "Aggregation · 165 s",
    }
    limits = {r["slo_ms"] / 1000 for r in rows}
    assert len(limits) == 1 and {r["run"] for r in rows} == set(labels)
    limit = limits.pop()
    fig, ax = plt.subplots(figsize=(11.3, 5.6))
    fig.subplots_adjust(left=.25, right=.77, bottom=.24, top=.74)
    ink, blue, red = "#163449", "#44789a", "#a13d31"
    fig.text(.055, .89, "Correct outputs across all three runs", fontsize=24, weight="bold", color=ink)
    fig.text(.055, .815, "Whole-episode p99 latency exceeded the service target in each live Kafka–Flink check.",
             fontsize=13, color=ink)
    for index, row in enumerate(rows):
        y = len(rows) - 1 - index
        latency = row["p99_ms"] / 1000
        ax.barh(y, latency, height=.32, color=blue)
        ax.text(latency + .22, y, f"{latency:.2f} s", va="center", color=ink, fontsize=12)
        ax.text(1.19, y, f"{row['outputs']:,} / {row['expected']:,}", transform=ax.get_yaxis_transform(),
                ha="center", va="center", weight="bold", color=ink, fontsize=14)
    ax.set_yticks([2, 1, 0], [labels[r["run"]] for r in rows])
    ax.set_xticks([0, 4, 8, 12, 16])
    ax.set_xlim(0, 17)
    ax.set_ylim(-.55, 2.85)
    ax.set_xlabel("Whole-episode p99 latency (seconds)", fontsize=11, color=ink)
    ax.axvline(limit, linestyle="--", color=red, linewidth=1.7)
    ax.text(limit + .2, 2.65, f"{limit:g} s target", color=red, fontsize=11, va="center")
    ax.text(1.19, 2.65, "Observed / expected\noutput records", ha="center", va="center", fontsize=10,
            color=ink, transform=ax.get_yaxis_transform())
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, labelcolor=ink, pad=7)
    ax.grid(axis="x", alpha=.18)
    ax.set_axisbelow(True)
    fig.text(.055, .105, "The join held its configuration fixed. Both aggregation checks used a prescribed checkpoint change.",
             fontsize=10.5, color=ink)
    fig.text(.055, .058, "Each row is a single run. The matched agent-policy comparison is pending.",
             fontsize=10.5, color=ink)
    for ext in ("png", "svg"):
        fig.savefig(directory / f"preliminary-checks.{ext}", dpi=180, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
