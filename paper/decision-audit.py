"""Reproduce the manuscript's post hoc decision analysis without running a policy."""
import json
from collections import Counter
from math import isclose, log
from pathlib import Path
from random import Random
from statistics import mean, median, quantiles

from ecostream.study_model import StudyModel


root = Path(__file__).resolve().parents[1] / "artifacts/raw/gemma-study-20261211"
bundle = json.loads((root / "main-model.json").read_bytes())
model = StudyModel(bundle)
rows = json.loads((root / "main/final-results.json").read_bytes())["rows"]
assert len(rows) == 612 and bundle["weights"]["recovery_seconds"] == 1
hold, scale = "no-change", "parallelism-4"
changed = probes = 0
delta, recovery, expected, residual = [], [], [], []
break_even = []
switch = Counter()
times = {}
# Use the release fitter's scenario proxies only for retrospective scoring.
labels = {"nominal": "unsupported_or_unknown", "traffic_burst": "capacity_pressure"}
scores = {"initial": [], "interpreted": []}
for row in rows:
    if row["ablation"] or not row["audit"]:
        continue
    times.setdefault((row["query"], row["seed"]), {})[row["policy"]] = row["audit"]["elapsed_seconds"]
    if row["policy"] != "ecostream":
        continue
    decision, = json.loads((root / row["evidence"] / "decisions.json").read_bytes())
    prior, post = decision["initial_posterior"], decision["interpreted_posterior"]
    assert all(list(dist.values()).count(max(dist.values())) == 1 for dist in (prior, post))
    changed += max(prior, key=prior.get) != max(post, key=post.get)
    target = labels.get(row["scenario"], row["scenario"])
    for stage, dist in [("initial", prior), ("interpreted", post)]:
        first = max(dist, key=dist.get)
        scores[stage].append((first, target, sum((prob - (h == target)) ** 2
                                               for h, prob in dist.items()), -log(dist[target])))
    effects = model.effects(decision["observation"]["metrics"])
    costs = model.costs(set(decision["effect_basis"]), post, 180, effects=effects)
    assert set(costs) == {hold, scale} and len(post) == 6
    current = sum(post[h] * costs[hold][h] for h in post)
    for item in decision["terminal_query_values"]:
        assert isclose(current, item["current_cost"], abs_tol=1e-9)
        assert isclose(item["value"], -item["collection_cost"], abs_tol=1e-9) and item["value"] < 0
        probes += 1
    gap = cost = 0
    for h, p in post.items():
        diff = costs[scale][h] - costs[hold][h]
        component = (effects[scale][h]["estimate"]["recovery_seconds"]
                     - effects[hold][h]["estimate"]["recovery_seconds"]) / bundle["scales"]["recovery_seconds"]
        assert component > 0
        delta.append(diff)
        recovery.append(component)
        break_even.append(1 - diff / component)
        if diff < component:
            switch[h] += 1
        gap += p * diff
        cost += p * component
    expected.append(gap)
    residual.append(gap - cost)

saved = [pair["conventional-diagnostic"] - pair["ecostream"] for pair in times.values()
         if {"conventional-diagnostic", "ecostream"} <= pair.keys()]
assert len(expected) == 108 and len(saved) == 107 and probes == 540
print("Changed leading hypothesis, negative probe values:", changed, probes)
for name, values in [("Cost difference", delta), ("Recovery term", recovery),
                     ("Posterior mean difference", expected), ("Break-even recovery weight", break_even),
                     ("Posterior mean difference without recovery", residual)]:
    print(name, len(values), min(values), max(values), "positive:", sum(x > 0 for x in values))
print("Hypotheses favoring rescale at zero recovery weight:", switch)
print("Faster, median seconds saved and quartiles:", sum(x > 0 for x in saved),
      median(saved), quantiles(saved, method="inclusive"))

rng = Random(104729)
boot = [median(rng.choices(saved, k=len(saved))) for _ in range(2000)]
cuts = quantiles(boot, n=40, method="inclusive")
print("Post hoc 95% percentile interval for median seconds saved:", cuts[0], cuts[-1])

for stage, entries in scores.items():
    first, target, brier, loss = zip(*entries)
    assert len(set(Counter(target).values())) == 1 and len(set(target)) == 6
    print(stage, "top predictions", Counter(first), "matches", Counter(a for a,b in zip(first,target) if a == b),
          "Brier and log loss", mean(brier), mean(loss))
