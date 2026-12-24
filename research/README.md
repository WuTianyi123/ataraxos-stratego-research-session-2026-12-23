# 双陆棋研究 → 实际上是 Stratego/Ataraxos 研究

> **2026-12-24 后续更正（Phase 10–13）：** 本目录新增 Phase 10–13。Phase 8 的 `target=BOMB` 统计因 `target_type=-1` 标签 bug 撤回；Phase 11/12 的 material 值因 wipeout 终局旗清理被污染，相关“每次被吃价值”结论撤回。以 [`CORRECTIONS.md`](CORRECTIONS.md) 与 [`PHASE10_13_SYNTHESIS.md`](PHASE10_13_SYNTHESIS.md) 为准。新工作不训练神经网络。

> **先看结论：** Ataraxos 是 **Stratego（西洋陆军棋）** 的 RL 系统，不是双陆棋（Backgammon）。
> 本工作区已完成 Ataraxos 文献/权重审计、本地官方引擎/评测环境搭建，
> 以及一个 LLM-authored 无训练启发式对 Ataraxos-42400 EMA 策略网络的 360 局探索性评测。
> **最好合法条件 score 13.3%，主条件 5.0%，远未战胜 Ataraxos。**

**2026-12-24 更新：** 本目录已追加 Phase 5–13（value-head 蒸馏、候选 Q 排序、逐局失败复盘、on-policy Q/DAgger、规则/2-ply 实验、纠错与 clean 对照）。
综合整理：[PHASE5_9_SYNTHESIS.md](PHASE5_9_SYNTHESIS.md) / [PHASE10_13_SYNTHESIS.md](PHASE10_13_SYNTHESIS.md)；纠错汇总：[CORRECTIONS.md](CORRECTIONS.md)；详细报告在 `phase5/` … `phase13/`。

- 主报告：[report.md](report.md)（约 34 KB，中文，含结果、图表、限制）
- **Phase 2 深化研究**：[report_phase2.md](report_phase2.md)（逐局复盘、失败机制、补丁/搜索实验与 fresh holdout；含 termination 标签修正）
- Phase 2 报告图：[loss_anatomy.png](phase2/figures/loss_anatomy.png)
- **Phase 3 后续：对手是否会适应？**：[report_phase3.md](report_phase3.md)（直接对决 + final2 机制重放）
- 一键包/完整归档：[../ataraxos_research_session_2026-12-23.zip](../ataraxos_research_session_2026-12-23.zip)（Phase 1–4 完整会话归档；含 research + session；不含官方 repo 与论文快照）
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


## Phase 5–9（2026-12-24 追加）

| 阶段 | 内容 | 关键结果 |
|---|---|---|
| Phase 5 | 公开 Ataraxos value head 的 1 步 afterstate 评估 | teacher **0.583**；同信念 openbook 0.192 |
| Phase 6 | value head 状态价值蒸馏 | theory R² .876/AUC .948；MLP .935/.950；在线 theory 0.308、teacher 0.583；状态指标不是决策质量 |
| Phase 7 | 候选 Q 排序蒸馏 | CV pairwise_all top1 **.3243**/regret **.00883**；在线 0.217 vs theory 0.308 |
| Phase 8 | 逐局失败复盘 + 官方通道求和 | 输局 45 vs 39；top2/flag；official channel sum CV 无改善。**旧 target=BOMB 统计已撤回；修正后见 Phase 10** |
| Phase 9 | 学生自己 occupancy 的 on-policy Q/DAgger | 在线 **0.325（18–3–39）**；vs theory .308 +.017（p=.924） |

- [PHASE5_9_SYNTHESIS.md](PHASE5_9_SYNTHESIS.md) — 综合整理与下一步
- [phase5/REPORT.md](phase5/REPORT.md) — afterstate 价值；0.192→0.583
- [phase6/REPORT.md](phase6/REPORT.md) — 状态价值蒸馏与决策指标
- [phase7/REPORT.md](phase7/REPORT.md) — 候选 Q 排序蒸馏
- [phase8/REPORT.md](phase8/REPORT.md) / [LOSS_ANALYSIS.md](phase8/LOSS_ANALYSIS.md) — 逐局失败复盘与官方通道实验
- [phase9/REPORT.md](phase9/REPORT.md) — on-policy Q/DAgger；在线 0.325

**边界：** Phase 5–9 的 teacher/标签来自公开 value head（model access），部署模型不加载 value head；对手是 Ataraxos-42400 EMA policy-only；openbook 使用公开 setup 池（T2）；holdout 30 对/60 局，多个差异不显著。

## Phase 10–13（2026-12-24 后续）

| 阶段 | 内容 | 关键结果 |
|---|---|---|
| Phase 10 | `target_type=-1` 标签纠错、Phase 9 败局与 2-ply 归因 | 旧 hidden BOMB 统计作废；单步 teacher value 归因噪声大（1-ply/2-ply top25 重合 4/25） |
| Phase 11 | 纯规则/可解释 2-ply 规则实验 | top2、safety、高价值 rescue、2-ply 等均未超过基线；纯规则基线仍 .225 |
| Phase 12 | 规则 / Phase 9 / value-head 跨水平对照 | 先得出“值加权防守”结论；后经 Phase 13 发现 material 被终局旗清理污染 |
| Phase 13 | 重大纠错与 clean 对照 | 撤回“每次被吃价值”；clean 后三者每次被吃价值约 −3.4；真正差异是我方攻击损失（−16.3 vs −9.0）与领先局收尾/旗胜（30.8% vs 64.4%；旗胜 0/5 vs 14/33） |

- [CORRECTIONS.md](CORRECTIONS.md) — 纠错汇总
- [PHASE10_13_SYNTHESIS.md](PHASE10_13_SYNTHESIS.md) — 综合
- [phase10/REPORT.md](phase10/REPORT.md) / [phase11/REPORT.md](phase11/REPORT.md) / [phase11/DEEP_ANALYSIS.md](phase11/DEEP_ANALYSIS.md)
- [phase12/REPORT.md](phase12/REPORT.md)（注意顶部纠错）/ [phase13/REPORT.md](phase13/REPORT.md)
