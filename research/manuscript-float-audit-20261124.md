# Manuscript Float Audit — 2026-11-24

## Scope

Audited the complete 12-page IEEEtran manuscript source and rendered PDF for table/figure ownership, citation coverage, float order, caption/label structure, clipping, and final-size readability.

## Float inventory and disposition

| Float | Intended section/subsection | First explicit citation | Rendered location | Status |
|---|---|---|---|---|
| Table I, closest technical precedents | Section II, Literature Review | Literature Review opening paragraph, page 2 | Top of page 3, before Section II continues | Pass |
| Figure 1, experimental architecture | Section III-B, System Architecture and Execution Environment | Section III-B, page 6 | Top of page 7, within Proposed Methodology | Pass |
| Figure 2, evidence acquisition and guarded execution | Section III-G, Action-Sensitive Evidence Acquisition and Stopping | Section III-G, page 8 | Page 8, adjacent to the cited discussion | Pass |
| Figure 3, leakage-resistant evaluation protocol | Section III-L, Development, Calibration, and Held-Out Protocol | Section III-L, page 9 | Top of page 10, inside Section III-L and before References | Corrected; pass |

## Findings and repair

- All one table and three figures have captions, labels placed after captions, and explicit prose citations.
- Table I remains within the Literature Review; Figures 1–3 remain within Proposed Methodology.
- Figure 3 previously floated to page 11 after the References heading. Its introduction and source were moved to the start of Section III-L so the two-column float can appear at the top of page 10. A `\FloatBarrier` before the bibliography prevents future methodology floats from crossing into References.
- The latest render shows no clipped float, detached caption, unreadable label, or figure/table overlap.

## Remaining note

Page 12 contains only the final bibliography entries and therefore has unused space. This is not a float-placement defect; no table or figure is stranded on that page.
