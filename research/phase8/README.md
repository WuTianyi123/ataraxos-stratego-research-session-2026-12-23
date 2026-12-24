# Phase 8 — loss analysis → official tactical channels

> **Correction (2026-12-24, Phase 10/13):** The `target_type=-1`→BOMB label bug invalidates the target=BOMB counts and hidden-BOMB conclusions in this report; the Phase 12 material-per-capture conclusion is also superseded by the wipeout terminal-flag-cleanup correction. See [`../CORRECTIONS.md`](../CORRECTIONS.md), [`../phase10/REPORT.md`](../phase10/REPORT.md), and [`../phase13/REPORT.md`](../phase13/REPORT.md). Historical text below is retained for audit.


Main report: [`REPORT.md`](REPORT.md). Per-game loss analysis:
[`LOSS_ANALYSIS.md`](LOSS_ANALYSIS.md). Feishu summary:
[`SUMMARY_FOR_FEISHU.md`](SUMMARY_FOR_FEISHU.md).

Short version:

- **Deep loss analysis (Phase 7 holdout):** 45 ranking losses vs 39 theory losses;
  64% of losses are wipe-outs, not one-move flag steals. Ranking losses are longer
  (median 739 vs 590 plies); top-2 is lost in 37/45 and 38/39; the largest single
  value drops are high pieces attacking hidden/unknown BOMBs (17/25 ranking and
  15/25 theory worst moves). Ranking also has 4/16 flag-capture losses with
  material >= 0 (theory: 0/14), a flag-defence/information problem.
- **Next improvement tested:** add 398 official infostate channel sums
  (threatened/evaded/actively_adj/dead/deathstatus/protected + 86 move-memory
  channels) to the 166 theory features; retrain the pairwise ranker.
- **Result (CV):** official channel sums did **not** improve; official pairwise
  margin: top1 0.3047, regret 0.01005, captured 0.3908; official pairwise all:
  0.3045/0.01099/0.3340; theory: 0.2961/0.01054/0.3612; Phase 7 pairwise all:
  **0.3243/0.00883/0.4647**. Official vs theory is not significant; official vs
  Phase 7 is worse. Ranking loss still beats candidate-Q MSE within official
  features (top1 +0.078, p=0.0008).
- **Why:** global channel sums erase the local spatial structure; hidden BOMB/top-2/
  flag issues need per-cell/per-world nonlinear features. On-policy Q/DAgger is still
  the missing occupancy fix.
- Official pairwise-margin holdout run: **not completed** (games much longer; CV already no improvement); see `REPORT.md` §4. The Phase 7 pairwise-all online score 0.217 remains the pure-program reference.

Layout:

- `REPORT.md` — loss analysis summary, official-feature method, CV, online, next steps.
- `LOSS_ANALYSIS.md` — per-game failure table + timeline.
- `code/` — official feature probe, ranking training, loss analysis, trajectory replay.
- `models/` — official-feature rankers (`ranking_*_official_linear.npz`).
- `results/` — official Q feature dataset, value trajectories; no official online score.
- `analysis/` — CV metrics/predictions, paired stats, loss tables/summaries.
- `figures/` — loss timeline and official CV comparison.


**Phase 9 follow-up (on-policy Q/DAgger):** [`../phase9/REPORT.md`](../phase9/REPORT.md) — student-occupancy teacher Q; fine-tuned ranker online **0.325** vs Phase 7 student 0.217 and theory 0.308.
