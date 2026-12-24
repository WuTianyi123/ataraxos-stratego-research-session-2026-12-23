# Phase 7：候选 Q 排序蒸馏（飞书简版）

日期：2026-12-24  
完整报告：`REPORT.md`（Phase 6 背景：`../phase6/DECISION_METRICS.md`）

## 一句话结论

把损失从“候选 Q 的 MSE”换成 pairwise ranking，离线决策指标显著变好；但相对状态价值
theory 的 20 局 CV 提升不显著，在线 holdout30 也没有改善。**目前最好的纯程序仍是状态
价值 theory（在线 0.308）；ranking 模型在线 0.217。**

## 1. 这次做了什么

- 在 dev10 教师 value-head agent 的真实 20 局 occupancy 上，收集候选级 mean feature：
  **3,820 个决策 / 44,030 个候选 / 166 维理论特征**（16 个含终局候选的决策排除）。
- 5 折游戏级 CV（每折 4 局验证、16 局训练）。
- 同一特征、同一线性模型容量、同一数据，比较：
  - 候选 Q MSE（`mse_q`）
  - pairwise all / pairwise margin / pairwise top
  - listnet / top1
  - 状态价值 theory（Phase 1，166 维）
  - 状态价值 MLP（1486 维）

## 2. 离线 CV（3,820 决策）

| 方法 | top1 | mean regret | captured | within-Q R² |
|---|---:|---:|---:|---:|
| theory（状态价值） | 0.296 | 0.01054 | 0.361 | −0.109 |
| MLP（状态价值） | 0.217 | 0.01305 | 0.209 | −1.279 |
| 候选 Q MSE | 0.214 | 0.01386 | 0.160 | −0.220 |
| **pairwise all** | **0.324** | **0.00883** | **0.465** | **+0.053** |
| pairwise margin | 0.318 | 0.00956 | 0.421 | +0.006 |
| pairwise top | 0.327 | 0.00990 | 0.400 | −0.209 |
| listnet | 0.304 | 0.01090 | 0.339 | −0.003 |
| top1 | 0.265 | 0.01207 | 0.269 | −0.005 |

关键：
- 候选 Q MSE 相对 theory 显著变差：top1 −0.082（p=0.0008），regret +0.0033（p=0.0021）。
- pairwise all 相对候选 Q MSE 显著变好：top1 +0.110（p=0.0001），regret −0.00503（p<0.0001）。
- pairwise all 相对 theory：top1 +0.028（CI [−0.007,+0.055]，p=0.149），regret −0.00171
  （p=0.190）——点估计更好，但 20 局游戏级 CV 不显著。
- 只有 pairwise 模型把 within-decision Q R² 做到正数；候选 Q MSE 仍为负。
- 从 theory 初始化再 pairwise 微调（theory-init）：top1 0.323、regret 0.00903，与
  pairwise all 几乎相同——初始化不是关键，损失/数据才是。

## 3. 在线 holdout30（30 对 = 60 局）

| 条件 | 战绩 | score |
|---|---:|---:|
| v1 openbook | 11–1–48 | 0.192 |
| **ranking pairwise all** | **11–4–45** | **0.217** |
| 状态价值 theory | 16–5–39 | **0.308** |
| value head teacher | 33–4–23 | 0.583 |
| policy mirror | 16–30–14 | 0.517 |

- ranking − theory = **−0.092**，95% CI [−0.217,+0.033]，p=0.217（不显著）
- ranking − openbook = **+0.025**，95% CI [−0.092,+0.150]，p=0.792（不显著）
- ranking − teacher = −0.367（p=0.00005）
- ranking 在线略高于 openbook，但明显低于 theory 和 teacher；没有复现教师收益。

## 4. 解读

这次结果把两件事分开了：

1. **损失本身是重要的**：候选 Q MSE 显著差于状态价值；pairwise ranking 显著优于候选 Q
   MSE，并在离线 top1/regret/captured/within-Q R² 上超过 theory 的点估计。
2. **teacher-occupancy 的离线决策指标仍不等于在线 P&L**：ranking 模型在教师的候选
   状态上排得更好，但它自己下棋时访问的状态/候选分布不同；离线点估计提升没有转化为
   在线收益。20 局 CV 对 theory 的提升本来就不显著，在线结果与之一致。

可能瓶颈：
- occupancy shift：训练在教师轨迹上，在线是排序模型自己的轨迹；
- teacher Q 标签依赖教师策略，off-policy 目标不覆盖自己的状态；
- mean feature + 线性模型容量有限，无法表达教师对真实隐藏类型的非线性依赖；
- 20 局教师数据较少；教师候选 Q 的差分只有约 0.001 量级。

## 5. 下一步

1. **on-policy Q 数据 / DAgger**：用排序模型自己的 occupancy 采候选 Q；这是解释/修复
   离线→在线落差的直接下一步。
2. 官方 tactical 通道/history（threatened/evaded/actively_adj/deathstatus/protected）
   替代/补充 166 维手写特征。
3. 非线性 ranker（per-world 特征，而不是 mean feature）用 pairwise/listwise 训练。
4. theory-init 模型在线验证；以及 pairwise_all/pairwise_margin 集成、更多游戏。

**当前结论：** 候选 Q 排序损失是对的方向（显著优于候选 Q MSE），但 teacher-occupancy
的 Q 排序还不足以提升在线搜索；目前最好的纯程序仍是状态价值 theory（0.308），value
head teacher 是 0.583。
