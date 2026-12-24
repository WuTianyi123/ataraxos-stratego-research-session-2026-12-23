# Phase 9：On-policy Q/DAgger 结果（飞书简版）

> **Correction (2026-12-24, Phase 10/13):** The `target_type=-1`→BOMB label bug invalidates the target=BOMB counts and hidden-BOMB conclusions in this report; the Phase 12 material-per-capture conclusion is also superseded by the wipeout terminal-flag-cleanup correction. See [`../CORRECTIONS.md`](../CORRECTIONS.md), [`../phase10/REPORT.md`](../phase10/REPORT.md), and [`../phase13/REPORT.md`](../phase13/REPORT.md). Historical text below is retained for audit.


日期：2026-12-24  
完整报告：`REPORT.md`；失败复盘：`../phase8/LOSS_ANALYSIS.md`

## 1. 诊断：ranking 学生被 occupancy shift 打崩

在 Phase 7 `ranking_pairwise_all`（在线 0.217）**自己下的 20 局 dev10** 上，
逐决策采 teacher Q（5,554 决策 / 65,029 候选）：

| 指标（学生自己 occupancy） | top1 | mean regret |
|---|---:|---:|
| **student（学生行为）** | **0.2087** | **0.01176** |
| theory 状态价值（同一批状态） | **0.2614** | **0.00900** |
| on-policy fine-tuned（student init，5 折 CV） | **0.2327** | **0.01092** |
| on-policy fine-tuned（theory init，5 折 CV） | **0.2339** | **0.01087** |

- 同一个学生从 teacher-occupancy 的 top1 **0.324** 掉到自己的 **0.209**；
  theory 只从 0.296 掉到 0.261。**ranking 模型对 occupancy 更敏感。**
- on-policy 微调把 student 提升到 0.233，但离线仍低于同状态 theory。
- 从 theory 参数初始化再微调也只有 0.234，低于微调前 theory 的 0.261；
  说明这批 on-policy 数据本身还不足以把 theory 的排序优势保留/放大。

## 2. 在线 holdout30（关键结果）

on-policy 微调后的 student-init ranker（166 维 theory 特征、线性模型，部署不加载
value head）：

| 程序 | 记录 | score |
|---|---|---:|
| **on-policy fine-tuned** | **18–3–39** | **0.325** |
| theory | 16–5–39 | 0.308 |
| openbook | 11–1–48 | 0.192 |
| Phase 7 pairwise_all（学生） | 11–4–45 | 0.217 |
| policy mirror | 31–0–29 | 0.517 |
| teacher value head（model access） | 35–0–25 | 0.583 |

- vs theory：+0.0167（p=0.924）——点估计更高，**不显著**。
- vs Phase 7 学生：+0.1083（p=0.099）——接近显著。
- vs policy mirror：−0.192（p=0.019）；vs teacher：−0.258（p=0.0016）。
- 60 局 Wilson 95% CI 0.199–0.425；30 对样本；训练只用 dev10，holdout 未参与。
- **结论：** on-policy Q/DAgger 把 Phase 7 学生从 0.217 提到 0.325；是当前
  蒸馏/ranking 纯程序的最好点估计，但相对 theory 的 +1.7pp 不显著。
- 重要方法学发现：离线在"行为策略状态"上的 top1 不能充分预测微调后策略的在线
  表现；必须做在线策略评估。

## 3. 与失败复盘的关系

Phase 8 逐局复盘（45 vs 39 负局）显示：长局 wipe-out、top2 丢失、最大单步失分
集中在高子攻击 hidden/unknown BOMB；ranking 额外有 4 局 material≥0 但旗失。
本阶段用学生自己的 occupancy 数据直接修复 distribution shift，在线提升 10.8pp；
但 hidden BOMB/top2/flag 仍未被专门解决。

## 4. 下一步

1. 更多 holdout 对/多种子，确认 0.325 与 +1.7pp vs theory 是否稳定。
2. 以 **theory 为行为策略**采 on-policy Q，再微调；或合并 teacher-occupancy 与
   on-policy Q。
3. 局部空间/per-world 非线性 ranker，专门解决 hidden BOMB/top2/flag。
4. 对新模型自己的 holdout 输局再做一次逐局复盘。
