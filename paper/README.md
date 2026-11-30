# EcoStream-Agent manuscript

This is an **unpublished pre-experiment manuscript**. Its study methodology is submission-ready as a preregistered design, but the empirical results and conclusions remain pending.

## Files

- `main.tex`: main manuscript, using the official IEEE Transactions class (`IEEEtran.cls`). It contains the expanded introduction, literature review, and complete study methodology.
- `sections/proposed-methodology.tex`: fourteen-part methodology covering problem formulation, architecture, evidence and action models, decision rule, safeguards, workloads, baselines, ablations, metrics, calibration, analysis, and provenance.
- `figures/*.tex`: editable TikZ figures for the controller architecture, action-sensitive decision mechanism, and leakage-resistant evaluation protocol.
- `sections/literature-review.tex`: thematic literature review of 41 published papers; one selective table positions the ten closest technical precedents, while the remaining foundation and cross-cutting papers are integrated in the prose.
- `references.bib`: 44 references, including the decision-theory source for the action and query rules, the official Nexmark documentation, and the pinned Yahoo Streaming Benchmark repository used to define workload provenance.
- `main.pdf`: compiled manuscript, generated after source, citation, log, and rendered-page checks.
- `title-and-15-paper-review.md` and `.pdf`: the earlier standalone review, preserved unchanged.
- `additional-15-paper-review.md`: additions 16-30, with summaries, comparative roles and access qualifications. Fourteen are conventional journal articles and one is a PVLDB journal-style proceedings article.
- `ieeeaccess.cls`, `IEEEtran.cls`, `IEEEtran.bst`, fonts, maps, and required logo assets: copied without modification from the official template.

The official template was retrieved on 2026-10-13 from the [IEEE Access author page](https://ieeeaccess.ieee.org/authors/preparing-your-article/). Its linked LaTeX archive is `ACCESS_latex_template_20260513-1-1.zip`. Vendor class/font files are unchanged; the main source replaces publication-volume footers with an explicit draft footer and does not invent a manuscript DOI, authors, or funding.

## Build

Run in `paper/` with a LaTeX installation providing pdfLaTeX and BibTeX:

```powershell
pdflatex -interaction=nonstopmode -halt-on-error -file-line-error -no-shell-escape main.tex
bibtex main
pdflatex -interaction=nonstopmode -halt-on-error -file-line-error -no-shell-escape main.tex
pdflatex -interaction=nonstopmode -halt-on-error -file-line-error -no-shell-escape main.tex
```

These commands intentionally keep the auxiliary files beside `main.tex`, avoiding stale root/output-directory auxiliary collisions. On Overleaf, upload the files together with `sections/` and `figures/`, then select `main.tex` as the main document. An Overleaf build has not been tested.

## Evidence status

Publication metadata and access qualifications are recorded in `../research/literature/doi-metadata.json`, `doi-metadata-additional-20261026.json`, and `reference-ledger.csv`; the dated expansion notes list unfinished checks. Some full texts and final-version comparisons remain unavailable, and the notice audit is incomplete. TAMO's published identity is verified but only title-level scope is used because its final methods were inaccessible. The 2026 topology-aware scheduling paper is likewise used only for the mechanism established by its published title/metadata pending fuller access. Issue years are retained where they differ from online-first or DOI years. No current quartile classification is certified by this bibliography update.

The expanded introduction frames the background, problem, research questions, and planned contributions. The methodology fixes the controller boundary, intervention semantics, safeguards, workloads, baselines, ablations, metrics, calibration protocol, statistical analysis, and provenance for the main study. The decision schemas, action catalogue, query-value calculation, guarded in-memory executor, accounting utilities, and manifest validation are implemented and unit-tested; live workload validation and all empirical results remain pending. No resource saving, physical-energy reduction, or live-agent benefit is claimed. AI drafting assistance remains recorded in the project history; any submission must satisfy the selected venue's actual disclosure requirements.
