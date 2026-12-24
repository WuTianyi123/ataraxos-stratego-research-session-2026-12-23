# Phase 7 — candidate-Q ranking distillation

Main report: [`REPORT.md`](REPORT.md). Feishu summary: [`SUMMARY_FOR_FEISHU.md`](SUMMARY_FOR_FEISHU.md).

**Phase 8 follow-up (loss analysis + official tactical channels):** [`../phase8/REPORT.md`](../phase8/REPORT.md) — per-game loss analysis; global official-channel sums did not improve CV; online not completed. Phase 6 context:
[`../phase6/REPORT.md`](../phase6/REPORT.md) and
[`../phase6/DECISION_METRICS.md`](../phase6/DECISION_METRICS.md).

Short version:

- Phase 6 showed that state-value R²/AUC is the wrong decision metric: the teacher's
  candidate values are nearly tied (median top1–top2 margin 0.00105), and all
  state-value models had negative within-decision Q R².
- This phase trains candidate-Q **ranking** models on teacher occupancy
  (3,820 non-terminal dev10 decisions / 44,030 candidates, 166 theory mean features,
  20 games, 5-fold game-level CV).
- **Candidate-Q MSE alone is significantly worse than the state-value theory
  baseline** (top1 0.214 vs 0.296; regret 0.01386 vs 0.01054; p≈0.001–0.002).
- **Pairwise-all ranking** gives top1 0.324, mean regret 0.00883, captured value
  gain 0.465, and within-Q R² +0.053 (the only positive one); relative to
  candidate-Q MSE the gain is highly significant (top1 +0.110, regret −0.00503,
  p<0.0001). Relative to the state-value theory baseline the point estimate is
  better but **not statistically significant under 20-game clustered CV**
  (p≈0.15–0.19).
- **Online holdout30 (fresh, 30 pairs):** ranking pairwise_all scores **0.217**
  (11–4–45) vs `llm_openbook` 0.192 and `distilled_theory` 0.308
  (paired Δ vs theory −0.092, 95% CI [−0.217, +0.033], p=0.217;
  vs openbook +0.025, p=0.792). The ranking loss fixes the offline
  teacher-occupancy decision metrics vs candidate-Q MSE, but it does **not**
  improve online search; the state-value theory program remains the best pure
  program online (0.308). The teacher value head is 0.583.

Layout:

- `REPORT.md` — methods, CV results, paired/clustered statistics, theory, limitations.
- `code/` — feature probe, ranking training, paired analysis, plotting scripts.
- `models/` — final deployable linear rankers (`ranking_*_linear.npz`).
- `results/` — candidate mean-feature Q dataset (`q_features_dev.npz`/meta) and online holdout JSONL.
- `analysis/` — CV metrics, CV predictions, paired comparisons.
- `figures/` — CV model comparison.

The teacher is the public Ataraxos value head (model access); the deployed ranker
never loads it. The opponent is policy-only Ataraxos; the openbook setup pool is T2.


**Phase 9 follow-up (on-policy Q/DAgger):** [`../phase9/REPORT.md`](../phase9/REPORT.md) — online **0.325** (18–3–39) after fine-tuning on the student's own occupancy; vs Phase 7 0.217, theory 0.308.
