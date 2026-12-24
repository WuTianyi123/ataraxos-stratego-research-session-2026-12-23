# Phase 8：每局失败复盘 + 官方战术通道实验（飞书简版）

> **Correction (2026-12-24, Phase 10/13):** The `target_type=-1`→BOMB label bug invalidates the target=BOMB counts and hidden-BOMB conclusions in this report; the Phase 12 material-per-capture conclusion is also superseded by the wipeout terminal-flag-cleanup correction. See [`../CORRECTIONS.md`](../CORRECTIONS.md), [`../phase10/REPORT.md`](../phase10/REPORT.md), and [`../phase13/REPORT.md`](../phase13/REPORT.md). Historical text below is retained for audit.


日期：2026-12-24  
完整报告：`REPORT.md`；逐局表：`LOSS_ANALYSIS.md`

## 1. 每局怎么输（Phase 7 holdout；teacher value head 重放）

| 指标（输局） | ranking 45 局 | theory 39 局 |
|---|---:|---:|
| 终局 wipe_out / flag_capture | 29 / 16 | 25 / 14 |
| 输局 plies 中位数 | **739** | 590 |
| top2 丢失局数 | 37/45（82%） | 38/39（97%） |
| top2 丢失 ply 中位数 | 237 | 107.5 |
| 末次 material_diff 均值 | −17.5 | −22.9 |
| first<0.25 中位 ply | 188 | 128 |
| 最差 25 步 target=BOMB | **17/25** | **15/25** |
| 最差 25 步 Major+ attacker | 15/25 | 21/25 |
| flag_capture 且 material≥0 | **4/16** | **0/14** |

- 输法不是“一着偷旗”：64% 是 wipe_out，长局物质/阵形消耗。
- 几乎每局都丢过 top2；ranking 保持更久但被磨死。
- 最大单步失分集中在**高子攻击 hidden/unknown BOMB**：General/Colonel/Marshal
  一次性损失 0.2–0.5 value；两套程序共有。
- ranking 额外有 4 局“物质不差但旗被拿”，旗防/信息/局部安全问题。

完整 45 + 39 局逐局表见 `LOSS_ANALYSIS.md`（含 v_start/v_min/v_last、首次<0.25、
top2_loss、material、最差我方/对方一步）。

## 2. 下一步改进：官方战术通道

加入官方 infostate 398 个通道的全局和（threatened/evaded/actively_adj/dead/
deathstatus/protected + 86 move-memory），与 166 理论特征拼成 564 维 mean feature，
重训 pairwise ranker，5 折游戏级 CV。

| 模型 | top1 | regret | captured | within-Q R² |
|---|---:|---:|---:|---:|
| theory（166 状态价值） | 0.2961 | 0.01054 | 0.3612 | −0.109 |
| official Q-MSE | 0.2264 | 0.01201 | 0.2719 | −0.148 |
| official pairwise all | 0.3045 | 0.01099 | 0.3340 | +0.016 |
| official pairwise margin | 0.3047 | 0.01005 | 0.3908 | −0.134 |
| Phase 7 pairwise all（166） | **0.3243** | **0.00883** | **0.4647** | **+0.053** |

- official vs theory 无显著提升（top1 p=0.45/0.63；regret p=0.64/0.70）。
- official vs Phase 7 pairwise 更差（top1 −0.020，regret 更差；p≈0.14/0.06）。
- ranking 损失在 official 特征内部仍显著优于 Q-MSE（top1 +0.078，p=0.0008）。
- 结论：**全局 channel sum 没有解决 hidden BOMB/top2/flag 的局部问题；**
  需要 per-cell/per-world 非线性表示，而不是把 398 个空间图求和。
- 官方特征的在线 holdout **未完成**：该模型对局极长（pair 0 两局约 110s；2.5 分钟只完成 3 局），且 CV 已无提升；Phase 7 pairwise_all 在线 0.217 仍是纯程序参考。

## 3. 下一步

1. 保留 official channels 的 10×10 空间结构，至少在候选目标格/旗周边/top2 周边做
   局部聚合；训练 per-world 非线性 ranker。
2. on-policy Q/DAgger：用 ranking 模型自己的 occupancy 采 teacher Q，解决 distribution shift。
3. 特征选择/分组正则，避免 398 个稀疏 sum 稀释 166 维信号。
4. 继续用 top1/regret/captured/within-Q R² 选模型，不用状态 R²/AUC。
