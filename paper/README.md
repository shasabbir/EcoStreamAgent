# EcoStream-Agent manuscript

The current manuscript covers all 612 assignments and 108 matched blocks. It leads with selective diagnosis and includes the recorded decision breakdown, prescribed rescale pairs, and native autoscaler coverage. The joint checks passed in 592 assignments. The 15 December interim files are historical snapshots and are excluded from the build. The PDF contains the confirmed author list and shared affiliation.

## Current files

- [Submission package](EcoStream-Agent-submission.zip) with the manuscript, source, supplement, and derived evidence.

- [Manuscript PDF](main.pdf) and [standalone LaTeX source ZIP](EcoStream-Agent-source.zip). The source archive was extracted and compiled locally.
- [Editable Markdown digest](EcoStream-Agent.md) with results and evidence links.
- [Reviewer audit](reviewer-priorities.md) with claim boundaries and follow-up options.
- [Supplement PDF](supplement.pdf) and [evidence guide](supplement.md) with frozen identifiers, the detailed development record, matched calibration pairs, and [per-trace decision data](paired-decision-evidence.csv).
- [Main source](main.tex) with the literature review, method, development results and [held-out findings](sections/held-out-results.tex).
- Editable TikZ diagrams in `figures/` and the [paired results figure](figures/paired-results.pdf).
- The bibliography has 44 cited entries, including two workload resources. Earlier standalone literature notes remain in this folder.

The official template was retrieved on 2026-10-13 from the [IEEE Access author page](https://ieeeaccess.ieee.org/authors/preparing-your-article/). Its linked LaTeX archive is `ACCESS_latex_template_20260513-1-1.zip`. The manuscript uses IEEEtran. Confirm the target journal template before submission.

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

## Completed evidence and reproduction

The [protocol](../artifacts/raw/gemma-study-20261211/main-protocol.yaml), [final tracker](../artifacts/raw/gemma-study-20261211/progress/manuscript/final-tracker-20261216.json), [snapshot](../artifacts/raw/gemma-study-20261211/main/final-results.json), and [paired analysis](../artifacts/raw/gemma-study-20261211/main/analysis-part-2.json) refer to the two completed execution parts. The [pilot](../research/runs/pilot-preparation-20261202.md) is separate.

From the repository root, use the local campaign directory and installed project environment. Matplotlib is needed to regenerate Figure 4. The LaTeX ZIP already includes that figure and needs no experimental data to compile.

```powershell
$campaign = 'artifacts/raw/gemma-study-20261211'
python research/runs/snapshot-main-results.py $campaign "$campaign/progress/manuscript/final-tracker-20261216.json" "$campaign/main/final-results.json"
.venv/Scripts/python.exe paper/decision-audit.py
python paper/figures/paired-results.py
```

The read-only [decision audit](decision-audit.py) reconstructs scores using the frozen fitted model, recorded evidence and the scenario mapping in the release fitter. It checks the logged current costs and all query values. The label comparison, recovery-weight sensitivity, and interval for median decision-time savings are post hoc. No policy is rerun. The snapshot command rewrites the derived summary and the plotting command rewrites only the PNG and PDF of Figure 4.
