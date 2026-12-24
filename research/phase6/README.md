# Phase 6 — distilling the Ataraxos value head into programs

Main report: [`REPORT.md`](REPORT.md). Decision-metrics note: [`DECISION_METRICS.md`](DECISION_METRICS.md). Feishu-friendly summary: [`SUMMARY_FOR_FEISHU.md`](SUMMARY_FOR_FEISHU.md).

**Phase 7 follow-up (candidate-Q ranking distillation):** [`../phase7/REPORT.md`](../phase7/REPORT.md) — pairwise ranking beats candidate-Q MSE; relative to the state-value theory baseline the CV improvement is not significant and online holdout does not improve (0.217 vs theory 0.308, p=0.217).

Short version:

- **Offline distillation works.** On 28,292 dev states, a 166-feature theory linear
  program reaches R²=0.876 vs the value-head teacher and AUC=0.948 vs actual
  outcomes (teacher: AUC=0.959). A 24-feature theory program still has AUC=0.936;
  a 41万-parameter MLP reaches R²=0.935/AUC=0.950. The value head is largely
  material + top-2 + flag + mobility + threat — theory features explain most of
  its state value.
- **Online, distillation only partially transfers.** On the 30-pair holdout the
  theory-linear program scores **0.308** vs `llm_openbook` **0.192**
  (+0.117, 95% CI [0.000, 0.233], p=0.087; dev+holdout pooled 40 pairs +0.094,
  p=0.116). The teacher (value head in the same afterstate search) scores
  **0.583**. The MLP, despite the best offline fit, scores only 0.025 on dev.
- **Decision metrics (Q dataset) explain the reversal.** On 3,836 teacher
  decisions, state R²/AUC and Q *overall* R² rank the MLP above the theory
  linear, but decision metrics reverse it: theory top1=0.298, mean regret=0.0105,
  captured=36.1%, online=0.308; MLP top1=0.220, regret=0.0130, captured=21.0%,
  online=0.025. Within-decision Q R² is -0.092 (theory) vs -1.238 (MLP);
  candidate differences are only 0.45% of total Q variance. The teacher's
  top1–top2 margin median is 0.00105 vs within-Q RMSE 0.026/0.038.
- **Why:** the search needs local Q-values / rankings of **counterfactual
  candidate afterstates**, not absolute state-value predictions trained on
  actual game states. The value-agent states are also harder: the teacher's
  own AUC drops from 0.977 (generic) to 0.911 (value-openbook) there. Next step:
  Q/ranking distillation, on-policy DAgger, and the official Ataraxos
  tactical channels (threatened/evaded/actively_adj/deathstatus/protected).

Layout:

- `REPORT.md` — full methods, offline + online results, theory analysis,
  limitations, reproduction.
- `SUMMARY_FOR_FEISHU.md` — compact Chinese summary of the latest decision-metric
  analysis for chat/Feishu reading.
- `models/` — trained deployable programs (`distilled_*.npz`, `distilled_mlp.pt`)
  and offline metrics.
- `code/` — feature extractor, distilled agent, data collector, training and
  analysis scripts (snapshot; runnable entry points are in the working tree
  under `scripts_new/`).
- `results/` — dev/holdout online JSONLs and the Q dataset (`q_dataset_dev.jsonl`, `q_dataset_games.json`).
- `scenarios/` — frozen dev10/holdout30 scenario files.
- `analysis/` — summaries, per-agent AUC, `q_metrics.json` (decision metrics), margin summaries.
- `figures/` — offline model comparison, group ablations, per-agent AUC,
  dev/holdout online bars, teacher candidate-margin distribution (Q dataset),
  and the state-R² vs top1 reversal scatter.
- `DECISION_METRICS.md` — theory + Q-dataset evidence that R²/AUC is not the
  right metric; top1 agreement/regret/captured/within-Q R² results and ranking losses.
- `code/diagnostic_value.py`, `code/q_dataset_probe.py`, `code/analyze_q_metrics.py` —
  teacher-occupancy Q-data collection and decision-metric analysis.

The teacher is the public Ataraxos `model42400.pthm` value head; the deployed
distilled program does **not** load it. The teacher is used only during data
collection/training (model access). The opponent remains the policy-only
Ataraxos network; the openbook setup pool is T2.
