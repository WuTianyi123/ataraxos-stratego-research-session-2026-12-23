# 双陆棋研究 → 实际上是 Stratego/Ataraxos 研究

> **先看结论：** Ataraxos 是 **Stratego（西洋陆军棋）** 的 RL 系统，不是双陆棋（Backgammon）。
> 本工作区已完成 Ataraxos 文献/权重审计、本地官方引擎/评测环境搭建，
> 以及一个 LLM-authored 无训练启发式对 Ataraxos-42400 EMA 策略网络的 360 局探索性评测。
> **最好合法条件 score 13.3%，主条件 5.0%，远未战胜 Ataraxos。**

- 主报告：[report.md](report.md)（约 34 KB，中文，含结果、图表、限制）
- **Phase 2 深化研究**：[report_phase2.md](report_phase2.md)（逐局复盘、失败机制、补丁/搜索实验与 fresh holdout；含 termination 标签修正）
- Phase 2 报告图：[loss_anatomy.png](phase2/figures/loss_anatomy.png)
- **Phase 3 后续：对手是否会适应？**：[report_phase3.md](report_phase3.md)（直接对决 + final2 机制重放）
- 一键包：[deliverables.zip](deliverables.zip)（报告+代码+结果+图；不含大体积官方 repo 与论文快照）
- 复现说明：[study/README.md](study/README.md)、[env/engine_build.md](env/engine_build.md)
- 论文/模型审计：[research/ataraxos_dossier.md](research/ataraxos_dossier.md)
- 策略与评测方法：[research/methods_dossier.md](research/methods_dossier.md)
- 审计：[study/AUDIT.md](study/AUDIT.md)
- 统计全表：[experiments/analysis/final_report.md](experiments/analysis/final_report.md)
- 图：[figures/final_score_summary.png](figures/final_score_summary.png)

## 最快的读表

| 条件（各 60 局，30 对换色） | W–D–L | score | 95% CI（pair bootstrap） |
|---|---:|---:|---|
| random vs Ataraxos | 0–0–60 | 0.000 | [0.000, 0.000] |
| greedy vs Ataraxos | 1–0–59 | 0.017 | [0.000, 0.050] |
| **llm_generic vs Ataraxos** | **3–0–57** | **0.050** | **[0.000, 0.133]** |
| **llm_openbook vs Ataraxos** | **7–2–51** | **0.133** | **[0.042, 0.242]** |
| **llm_oracle vs Ataraxos**（作弊上界） | 7–0–53 | 0.117 | [0.033, 0.217] |
| llm_generic vs random（正对照） | 56–3–1 | 0.958 | [0.908, 1.000] |

Ataraxos 对手是官方公开的 EMA move network（policy-only；no search/no belief）。
完整 Ataraxos 的 belief 权重未公开，本地也算力不足，因此本结果**不是**对 2218 Elo 完整系统的结论。
- **Phase 4 理论驱动的 v3：** [report_phase4.md](report_phase4.md) — 17 胜/81 被偷旗的突破链、top2 分水岭、Miner 资本规律；[THEORY_OF_VICTORY.md](phase4/THEORY_OF_VICTORY.md)
