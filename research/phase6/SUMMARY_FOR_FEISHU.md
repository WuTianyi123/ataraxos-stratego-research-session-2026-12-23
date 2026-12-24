# Phase 6 决策指标分析（飞书简版）

日期：2026-12-24  
详细版：`REPORT.md`、`DECISION_METRICS.md`

## 一句话结论

value head 的状态价值可以被小模型蒸馏，但 R²/AUC 衡量的是“预测值像不像教师”，不是“蒸馏后能不能下对棋”。在 3,836 个教师决策的 Q 数据集上，决策指标（top1、regret、captured）和在线 score 的排序一致；状态 R²/AUC、Q overall R² 的排序不一致。MLP 的状态 R²/AUC 最高，但决策指标和在线表现最差。

## 1. Q 数据集

- 让教师 value-head agent 在 dev10 的 10 对 = 20 局上按自己的策略下棋。
- 共 3,836 个决策，平均 11.5 个候选。
- 每个决策记录：候选动作、教师 Q（world average）、v1 base、6 个蒸馏模型在同一批候选/世界上的预测。
- 20 局的 outcome/plies 与 Phase 5 的 dev10_value_openbook.jsonl 完全一致，0 mismatch。这是教师真实 occupancy。

## 2. 教师的候选 margin

- top1–top2 margin 中位数：0.00105
- margin < 0.01：85.6%
- margin < 0.05：96.8%
- margin < 0.14：99.1%
- v1 base top1–top2 margin 中位数：0.39（不同单位，仅作对照）
- 教师选择与 v1 top1 不同的比例：88.3%
- 候选之间的 Q 差异只占总 Q 方差的 0.45%；99.55% 是局面间方差

## 3. 模型对比

| 模型 | 状态 R²/AUC | Q overall R² | Q within R² | top1 | mean regret | captured | 在线 |
|---|---:|---:|---:|---:|---:|---:|---:|
| theory 166 | .876/.948 | .825 | -0.092 | 0.298 | 0.0105 | 36.1% | 0.308 |
| core 53 | .859/.943 | .829 | -0.163 | 0.277 | 0.0112 | 31.9% | dev 早停 |
| MLP 1486 | .935/.950 | .895 | -1.238 | 0.220 | 0.0130 | 21.0% | 0.025 |
| all-linear | .802/.943 | .757 | -0.468 | 0.184 | 0.0132 | 19.7% | 未跑 |
| ultra 24 | .821/.936 | .679 | -0.432 | 0.204 | 0.0130 | 20.7% | dev 早停 |
| material 86 | .841/.936 | .753 | -0.549 | 0.147 | 0.0188 | -14.3% | 未跑 |

说明：
- theory 在线 0.308 是 holdout30；MLP 在线 0.025 是 dev10。
- captured = 相对 v1 top1 捕获了多少教师的选择增益；教师平均增益为 0.0164。
- 状态 R²/AUC 是离线状态价值指标；Q overall/within 是在 Q 数据集上的绝对/候选差分指标。

## 4. 关键发现

1. MLP 的状态 R²/AUC（.935/.950）和 Q overall R²（.895）都高于 theory（.876/.948、.825），但 Q within R² 是 -1.238，top1 只有 0.220，regret 0.0130，在线 0.025。
2. theory 的状态 R²/AUC 和 Q overall R² 都更低，但 Q within R² 是 -0.092，top1 0.298，regret 0.0105，在线 0.308。
3. 决策指标（top1、regret、captured）与在线 score 排序一致；状态 R²/AUC、Q overall R² 与在线排序不一致。
4. 所有模型的 Q within R² 都是负的：它们能拟合“局面有多好”的绝对水平，却几乎不能预测“同一局面下哪个候选更好”的差分。
5. 绝对 R² 被 99.55% 的局面间方差主导；候选间差异只占 0.45%。这是“预测准 ≠ 决策对”的数学原因。

## 5. 误差与 margin

- 模型 within-Q RMSE：theory 0.0264，MLP 0.0378。
- 中位 margin 只有 0.00105，约为误差的 1/25–1/36。
- 约 94%（theory）/95.5%（MLP）的决策 margin 小于各自的 within-Q RMSE。
- 教师 value head 在做高精度、微小差分的 reranking；蒸馏模型的精度不够。

## 6. 指标结论

不能单独当最终指标：
- 状态价值 R²/AUC/Brier
- Q overall R²
- pooled pairwise accuracy / Kendall（会被大量“容易的、差距大的候选对”主导；MLP 的 pooled pairwise 0.604 高于 theory 0.495，但 top1/regret/在线更差；material 的 no-tie pairwise 0.737、Kendall 0.423 最高，但 top1 只有 0.147、captured 为负）

应该报：
- top1 agreement
- decision regret（mean/median/尾部；>0.01、>0.05 比例）
- captured value gain
- margin 分桶的 top1/regret
- selected-action value
- within-decision Q R²/RMSE
- 最终：在线 score

训练目标：
- 用教师 top-K 候选 afterstate 的 Q 标签
- pairwise/listwise ranking 或 SPO/regret surrogate
- 重点权重放在 top 候选对和 margin 分桶
- on-policy DAgger，补官方 tactical 通道与 history

## 7. 下一步

当前 Q 数据集只存了候选动作、教师 Q、6 个模型预测，还没存每个候选的 1,486 维特征；所以这一轮是诊断，还没训练新的排序模型。

下一步：
1. 在 q_dataset_probe.py 中把候选特征按决策存成 npz。
2. 用 top-K 候选的教师 Q 训练 pairwise/listwise/regret 损失。
3. 用 top1/regret/captured 选模型，不再用 R²/AUC。
4. 在 holdout30 上做在线配对验证。

## 8. 文件

- 主报告：phase6/REPORT.md
- 决策指标专论：phase6/DECISION_METRICS.md
- Q 数据集指标：phase6/analysis/q_metrics.json
- Q 数据集：phase6/results/q_dataset_dev.jsonl
- 图：phase6/figures/decision_metric_reversal.png、decision_margins.png
- 完整包：work/phase6_ataraxos_stratego_2026-12-23.zip
