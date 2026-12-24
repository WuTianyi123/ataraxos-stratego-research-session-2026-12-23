# Phase 9 — on-policy Q / DAgger at the ranking model's occupancy

> **Correction (2026-12-24, Phase 10/13):** The `target_type=-1`→BOMB label bug invalidates the target=BOMB counts and hidden-BOMB conclusions in this report; the Phase 12 material-per-capture conclusion is also superseded by the wipeout terminal-flag-cleanup correction. See [`../CORRECTIONS.md`](../CORRECTIONS.md), [`../phase10/REPORT.md`](../phase10/REPORT.md), and [`../phase13/REPORT.md`](../phase13/REPORT.md). Historical text below is retained for audit.


Main report: [`REPORT.md`](REPORT.md). Feishu summary:
[`SUMMARY_FOR_FEISHU.md`](SUMMARY_FOR_FEISHU.md). Phase 8 loss analysis:
[`../phase8/LOSS_ANALYSIS.md`](../phase8/LOSS_ANALYSIS.md).

Short version:

- **Occupancy shift is real.** The Phase 7 ranking student's top-1 agreement with
  the teacher falls from 0.324 on teacher-occupancy CV states to **0.209** on its
  own occupancy. The theory state-value model still gets **0.261** on those same
  student states.
- **On-policy Q data:** 5,554 decisions / 65,029 candidates from the student's
  own 20 dev10 games, with teacher Q labels and 166 theory mean features.
- **Offline fine-tune:** student-init pairwise fine-tune raises top-1 to 0.233;
  theory-init fine-tune is 0.234 (below the untuned theory's 0.261 on those states).
- **Online holdout30:** the student-init on-policy fine-tuned ranker scores
  **0.325 (18–3–39)**:
  - +0.108 vs Phase 7 student 0.217 (p=0.099);
  - +0.017 vs theory 0.308 (p=0.924, not significant);
  - −0.192 vs policy mirror 0.517 (p=0.019) and −0.258 vs teacher 0.583 (p=0.0016);
  - best point estimate among the distilled/ranking pure programs, but 30 pairs
    only; not significant over theory.
- **Implication:** on-policy DAgger at the student's own occupancy is a successful
  program improvement; offline top-1 on behavior states is not a sufficient
  predictor of the fine-tuned policy's online play. The loss analysis (Phase 8)
  still identifies hidden BOMB/top-2/flag as the remaining failure modes.
- **Next:** more pairs/seeds; theory-behavior DAgger; local spatial/per-world
  nonlinear ranker; merge teacher-occupancy and on-policy Q; failure replay of the
  fine-tuned model's holdout losses.

Layout:

- `REPORT.md` — diagnostic, fine-tune, online results, implications, limitations.
- `code/` — on-policy probe, diagnostic agent, analysis, fine-tune training.
- `models/` — on-policy fine-tuned ranker (student-init) and theory-init variant.
- `results/` — on-policy Q dataset, holdout JSONL.
- `analysis/` — diagnostic/CV/online stats.
- `figures/` — on-policy model comparison.
