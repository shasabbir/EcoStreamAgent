"""Plot the findings from the exported records of the completed study."""

from collections import defaultdict
from csv import DictReader
import json
from pathlib import Path
from random import Random
from statistics import mean, median

import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator


HERE = Path(__file__).resolve().parent
PAPER = HERE.parent


def read_csv(filename):
    with (PAPER / filename).open(encoding="utf-8", newline="") as file:
        return list(DictReader(file))


decisions = read_csv("paired-decision-evidence.csv")
audit = read_csv("conventional-probe-audit.csv")
resources = json.loads((PAPER / "paired-resource-analysis.json").read_bytes())
contrasts = {row["contrast"][1]: row for row in resources["contrasts"]}
assert len(decisions) == 108 and len(audit) == 106 and resources["attempted"] == 612

savings = defaultdict(list)
for row in decisions:
    if row["conventional_decision_s"]:
        saved = float(row["conventional_decision_s"]) - float(row["eco_decision_s"])
        savings[row["workload"]].append(saved)
assert sum(map(len, savings.values())) == 107

hypotheses = [
    ("capacity_pressure", "Capacity pressure"),
    ("load_skew", "Load skew"),
    ("sink_throttling", "Sink throttling"),
    ("worker_degradation", "Worker degradation"),
    ("checkpoint_pressure", "Checkpoint pressure"),
    ("unsupported_or_unknown", "Unknown"),
]
baselines = [
    ("conventional-diagnostic", "Conventional"),
    ("fixed", "Fixed"),
    ("flink-autoscaler", "Flink autoscaler"),
    ("numerical", "Numerical"),
    ("ecostream/deterministic_interpretation", "Deterministic"),
    ("ecostream/average_transition_cost", "Pooled cost"),
]
brier_delta = [float(row["brier_after_probes"]) - float(row["brier_before_probes"]) for row in audit]

ink = "#182a37"
teal = "#087080"
orange = "#b24418"
border = "#98a9b3"
grid = "#dce5ea"
plt.rcParams.update({
    "font.size": 8, "pdf.fonttype": 42, "ps.fonttype": 42,
    "text.color": ink, "axes.labelcolor": ink, "xtick.color": ink, "ytick.color": ink,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
})
fig, axs = plt.subplots(2, 2, figsize=(7.1, 4.1), layout="constrained")
fig.get_layout_engine().set(w_pad=0.05, h_pad=0.055, wspace=0.10, hspace=0.14)
time_ax, cost_ax, probe_ax, cpu_ax = axs.flat
for ax in axs.flat:
    ax.set_axisbelow(True)
    ax.grid(axis="x", color=grid, linewidth=0.6)
    ax.axvline(0, linewidth=0.85, color="#425768")
    ax.tick_params(axis="both", which="major", labelsize=7.6)
    ax.tick_params(axis="y", length=0)
    ax.spines["bottom"].set_color(border)


def title(ax, text):
    ax.set_title(text, loc="left", fontsize=9.3, fontweight="bold", pad=7)


def rows(ax, labels):
    ax.set_yticks(range(len(labels)), labels)
    ax.set_ylim(len(labels)-0.52, -0.48)


jitter = Random(104729)
workload_names = [("join", "Join"), ("aggregation", "Aggregation"), ("stateful-window", "Stateful window")]
labels = []
for i, (key, name) in enumerate(workload_names):
    values = sorted(savings[key])
    labels.append(f"{name} ({len(values)})")
    # Offsets separate observations on the categorical axis.
    y = [i + jitter.uniform(-0.25, 0.25) for _ in values]
    time_ax.scatter(values, y, s=14, color=teal, alpha=0.63, edgecolor="none")
    time_ax.plot(median(values), i, marker="D", ms=5.5, color=orange,
                 markeredgecolor="white", markeredgewidth=0.65, zorder=5)
rows(time_ax, labels)
time_ax.set_xlim(-0.56, 3.16)
time_ax.xaxis.set_major_locator(MultipleLocator(1))
time_ax.set_xlabel("Time saved (s)")
title(time_ax, "(a) Decision time saved")

for i, (key, name) in enumerate(hypotheses):
    vals = [float(d[f"rescale_minus_hold_{key}"]) for d in decisions]
    assert min(vals)>0
    center = median(vals)
    cost_ax.hlines(i, 0, center, linewidth=1.6, color="#c1d8dd")
    cost_ax.plot(center, i, marker="D", ms=4.7, color=teal, zorder=4)
rows(cost_ax, [name for _, name in hypotheses])
cost_ax.set_xlim(-0.035, 1.04)
cost_ax.xaxis.set_major_locator(MultipleLocator(0.25))
cost_ax.set_xlabel("Rescale minus hold (normalized cost)")
title(cost_ax, "(b) Fitted cost gap")

edges = [step / 40 for step in range(-23, 5)]
assert min(edges)<=min(brier_delta) and max(edges)>=max(brier_delta)
_, bins, bars = probe_ax.hist(brier_delta, bins=edges, color=teal, rwidth=0.94)
for left, bar in zip(bins, bars):
    if left>=0:
        bar.set_facecolor(orange)
probe_ax.tick_params(axis="y", length=2.5)
probe_ax.yaxis.set_major_locator(MultipleLocator(15))
probe_ax.set_xlim(edges[0], edges[-1])
probe_ax.xaxis.set_major_locator(MultipleLocator(0.15))
probe_ax.axvline(mean(brier_delta), linestyle=(0,(3,2)), color=ink, linewidth=1.1, zorder=4)
probe_ax.set_xlabel("Brier score change after probing")
probe_ax.set_ylabel("Traces")
title(probe_ax, "(c) Brier score after probing")

for i,(key,name) in enumerate(baselines):
    row = contrasts[key]
    low, high = row["bootstrap_95"]
    center = row["mean_difference"]
    cpu_ax.errorbar(center*1000, i, xerr=[[(center-low)*1000],[(high-center)*1000]],
                    fmt="o", color=teal, ms=4.4, lw=1.25, capsize=2.5)
rows(cpu_ax,[name for _,name in baselines])
cpu_ax.set_xlim(-3.8, 1.58)
cpu_ax.xaxis.set_major_locator(MultipleLocator(1))
cpu_ax.set_xlabel("Paired difference (core-ms/input event)")
title(cpu_ax, "(d) Requested CPU allocation")

for extension in ("pdf","png"):
    fig.savefig(HERE/f"paired-results.{extension}",dpi=350)
