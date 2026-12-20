# EcoStream-Agent submission files

The manuscript presents the completed 612-assignment study. The numbered results, figures, and evidence tables describe the recorded episodes.

| File | Contents |
|---|---|
| main.pdf | Main manuscript with the confirmed authors and affiliation |
| EcoStream-Agent-source.zip | LaTeX sources for the manuscript and supplement, figures, bibliography, and IEEEtran files |
| supplement.pdf | Evidence guide, shared interpretation prompt, calibration pairs, diagnostic schemas, execution safeguards, and detailed development results |
| evidence/paired-decision-evidence.csv | Derived timing, model-attempt, and cost data for the 108 matched blocks |
| evidence/conventional-probe-audit.csv | Before and after evidence for the 106 conventional traces with a recorded probe |
| evidence/held-out-episode-evidence.csv | Derived service and resource outcomes for all 612 assignments |
| evidence/paired-resource-analysis.json | Six recorded paired resource and service comparisons |
| evidence/frozen-protocol.yaml | Frozen study matrix and settings |
| evidence/interpreter-prompt.txt | Verified system instruction shared by the language-model policies |

The package uses IEEEtran journal formatting. Check the destination journal's template, author visibility rules, and corresponding-author and declaration fields before uploading. Upload the manuscript and supplement through their respective portal fields. The authors retain the execution repository and sealed raw run records.

To build from the source archive, extract it into one directory. Run pdfLaTeX on main.tex, BibTeX on main, and pdfLaTeX twice more. Run pdfLaTeX twice on supplement.tex to resolve the supplement's references.
