# Phase 8：从逐局失败复盘到官方战术通道特征

> **Correction (2026-12-24, Phase 10/13):** The `target_type=-1`→BOMB label bug invalidates the target=BOMB counts and hidden-BOMB conclusions in this report; the Phase 12 material-per-capture conclusion is also superseded by the wipeout terminal-flag-cleanup correction. See [`../CORRECTIONS.md`](../CORRECTIONS.md), [`../phase10/REPORT.md`](../phase10/REPORT.md), and [`../phase13/REPORT.md`](../phase13/REPORT.md). Historical text below is retained for audit.


**日期：** 2026-12-24  


**Phase 9 后续（on-policy Q/DAgger）：** [`../phase9/REPORT.md`](../phase9/REPORT.md) — 在 Phase 7 ranking 学生自己的 occupancy 上采 5,554 决策 teacher Q，微调后在线 holdout **0.325（18–3–39）**，高于学生 0.217 和 theory 0.308（+0.017 不显著）。
**前作：** Phase 7（`../phase7/REPORT.md`）；失败复盘专文：[`LOSS_ANALYSIS.md`](LOSS_ANALYSIS.md)

**一句话结论：** 逐局复盘确认了共同的失败结构——**中长局、top2 丢失、物质/阵形耗尽；
最大单步失分集中在高子攻击 hidden/unknown BOMB**；ranking 还额外存在"物质不差但旗失"
的问题。基于此，本阶段把官方 infostate 的 398 个战术/战斗历史通道和 summarize 成
候选 mean features，重训 pairwise ranker。**全局 channel sum 没有改善 CV：**
official pairwise margin top1 0.3047、regret 0.01005、captured 0.3908，与 theory
（0.2961/0.01054/0.3612）无显著差异，但低于 Phase 7 166-feature pairwise
（0.3243/0.00883/0.4647）。官方特征在线 holdout 未完成（该模型对局极长；见 §4）。**局部的 hidden-cell 风险/保护关系
需要 spatial/per-world 非线性表示，而不是全局 channel 求和；on-policy Q/DAgger 仍是
另一条必需路径。**

![official CV](figures/official_cv.png)

---

## 1. 逐局失败复盘（指导本阶段改进）

用 teacher value head 重放 Phase 7 holdout 的 ranking 和 theory 两套纯程序（45/39 个输局）：

| loss 指标 | ranking | theory |
|---|---:|---:|
| 输局数（wipe_out / flag_capture） | 45（29 / 16） | 39（25 / 14） |
| 输局 plies 中位数 | 739 | 590 |
| top2 丢失 | 37/45（82%） | 38/39（97%） |
| top2 丢失 ply 中位数 | 237 | 107.5 |
| material_diff 末次均值 | −17.5 | −22.9 |
| first<0.25 中位 ply | 188 | 128 |
| 最差 25 步 target=BOMB | **17/25** | **15/25** |
| 最差 25 步 Major+ attacker | 15/25 | 21/25 |
| flag_capture 且 material≥0 | **4/16** | **0/14** |

- **不是"一着偷旗"**：64% 输局是 wipe_out；输在长局物质/阵形消耗。
- **top2 是核心**：几乎每局输局都曾丢掉 top2；ranking 的 top2 保持更久但仍被磨死。
- **最大单步失分是 high piece → hidden BOMB**：两套程序共享，说明是 166 维全局
  theory 特征对局部 hidden cell 风险刻画的缺口，而非 ranking loss 独有。
- **ranking 的额外问题**：输局更长、更多，且有 4 局 material 不差但旗被抓；这是旗防/
  信息/局部安全问题。

完整逐局表（45 个 ranking 输局）和 theory 的 39 局表见 [`LOSS_ANALYSIS.md`](LOSS_ANALYSIS.md)
及 `analysis/losses_*_loss_table.md`。**失败复盘给出的下一步是：补局部战术信息 +
继续 on-policy；本阶段先实现前者。**

## 2. 本阶段改进：官方战术/历史通道

Phase 6 已发现官方 infostate 有 355 个 board-state 通道 + 86 个 move-memory 通道，
手写 166 维 theory 特征只近似了其中一部分。本阶段加入：

- **channels 43–354**：`we/they_threatened/evaded/actively_adj_*`、`dead_*`、
  `deathstatus_*`、`protected_* / was_protected_*`；
- **channels 355–440**：86 个 move-memory 通道；
- 对每个通道做 10×10 求和（398 维），与 166 维 theory 特征拼接，得到 **564 维
  候选 mean feature**（8 个采样世界平均）。
- 数据：教师 value-head agent 在 dev10 的 20 局真实 occupancy；3,836 决策 / 44,196
  候选（与 Phase 7 决策、teacher、base 完全对齐；16 个含终局候选的决策排除）。
- 模型：同一线性 pairwise ranker；`mse_q` / `pairwise_all` / `pairwise_margin`；
  5 折游戏级 CV（`pair_id % 5`），200 epoch，从候选 Q Ridge 初始化。
- 部署：`DistilledValueSearchAgent` 自动根据模型 feature 长度（1884）切换到
  `extract_features_extended`（166 theory + 398 official）；部署仍不加载 value head。

## 3. 官方特征 CV 结果（3,820 决策）

| 模型 | top1 | mean regret | captured | within-Q R² |
|---|---:|---:|---:|---:|
| theory（166 状态价值） | 0.2961 | 0.01054 | 0.3612 | −0.109 |
| MLP（1486 状态价值） | 0.2170 | 0.01305 | 0.2094 | −1.279 |
| official mse_q | 0.2264 | 0.01201 | 0.2719 | −0.148 |
| official pairwise all | 0.3045 | 0.01099 | 0.3340 | +0.016 |
| official pairwise margin | 0.3047 | 0.01005 | 0.3908 | −0.134 |
| **Phase 7 pairwise all（166）** | **0.3243** | **0.00883** | **0.4647** | **+0.053** |

配对（game-clustered）：

- official pairwise margin vs theory：top1 +0.0086（p=0.45），regret +0.00049（p=0.64）——**无显著提升**。
- official pairwise all vs theory：top1 +0.0084（p=0.63），regret −0.00045（p=0.70）——无显著提升。
- official pairwise margin vs Phase 7 pairwise：top1 −0.0196（p=0.162），regret −0.00122（p=0.225）。
- official pairwise all vs Phase 7 pairwise：top1 −0.0199（p=0.137），regret −0.00216（p=0.060）。
- official pairwise margin vs official mse_q：top1 +0.0783（p=0.0008），regret +0.00196（p=0.0036）——
  ranking 损失在官方特征内部仍显著优于 MSE。

**解读：** 398 个全局 channel sum 没有捕获 hidden BOMB/top2/flag 的**局部结构**；
它们与 166 维理论特征高度冗余/稀疏，增加特征数后反而稀释了 pairwise 的排序信号。
"损失对了"（官方特征内部 ranking > MSE）仍然成立；但"表示对了"还没有：hidden cell
风险需要 per-cell/局部空间特征、per-world 非线性交互，而不是通道求和。

## 4. 在线 holdout30

**未完成。** 官方特征 pairwise_margin 模型已开始跑 holdout30，但对局显著更长
（pair 0：1152/743 plies，2 局约 110 s；约 2.5 分钟只完成 3 局）。在 CV 中
official pairwise_margin 没有超过 theory、且明显低于 Phase 7 pairwise；继续等待
一小时量级的在线评测信息增益低，所以本轮没有官方特征的在线 score。Phase 7
pairwise_all 的在线 **0.217**（vs theory 0.308、openbook 0.192、teacher 0.583）
仍是当前纯程序在线参考。**这是本阶段的限制；如后续要验证，应先做局部/非线性特征，
或用更短的模型/并行分片。**

## 5. 失败复盘与本阶段结果的关系

1. **复盘指出 hidden BOMB/top2/flag，本阶段尝试用官方 channel sum 补战术信息。**
   结果：global sum 未改善；说明"官方通道存在"不等于"把通道求和就能用"。这些通道
   是 10×10 空间图，value head 通过卷积/attention 使用局部关系；线性模型 + 全局求和
   把空间结构抹掉了。
2. **ranking 模型的旗防问题（4 局 material≥0 却失旗）** 也没有被 channel sum 修复；
   `protected`/`threatened` 通道可能需要保留在目标格/旗周边的空间位置。
3. **长局物质消耗**需要历史/episode 级信用分配；move-memory 的全局 sum 同样不足。
4. **on-policy Q/DAgger** 仍未做；ranking 自己下棋时的状态分布与教师不同，这是
   Phase 7 在线失败的另一半原因。下一步应把"局部空间/非线性 ranker"和"on-policy
   Q 数据"结合起来。

## 6. 下一步

1. **per-world 非线性 ranker + 局部空间特征**：保留 official channels 的 10×10 图
   （而不是 sum），至少在候选目标格、旗周边、top2 周边做局部聚合；用 pairwise/
   listwise loss 训练 MLP/小 transformer。
2. **on-policy Q/DAgger**：用 ranking 模型自己的 occupancy 采 teacher Q；把局部特征
   与 on-policy 数据一起训练。这是解决 Phase 7 distribution shift 的直接路径。
3. **特征选择/降维**：398 个 channel sum 中有大量零/稀疏特征；做方差筛选/分组正则，
   避免稀释 166 维信号。
4. **继续用决策指标选模型**：top1/regret/captured/within-Q R²；不要回到状态 R²/AUC。
5. 训练更多教师对局；当前 20 局 dev10 的 CV 提升本来就不显著。

## 7. 限制

- loss 复盘使用 teacher value head 重放**已记录动作**；它测量教师对局面的判断，不是
  ranking 模型自己的候选 Q。hidden target 真值类型仅用于诊断；少数编码未知。
- 官方特征用公开 infostate channels 的**全局和**；丢失了空间/局部结构。
- 20 局教师数据；16 个含终局候选决策排除；CV 相对 theory 的提升不显著。
- 官方特征 ranker 的在线 holdout 未完成（对局过长）；本阶段的 CV 结论基于 20 局教师数据。
- ranking/theory 都是线性模型、mean feature（8 世界平均）；没有 on-policy 数据。
- 在线对手是 policy-only Ataraxos；openbook 信念仍为 T2；教师仅训练时使用。

## 8. 文件与复现

- 失败复盘：[`LOSS_ANALYSIS.md`](LOSS_ANALYSIS.md)、逐局表 `analysis/losses_*_loss_table.md`、
  `analysis/loss_timeline.json`、图 `figures/loss_timeline.png`。
- 官方特征数据：`experiments/new/q_features_official_dev.npz` / `_meta.json`。
- 代码：`scripts_new/q_features_official_probe.py`、`phase8/train_ranking_official.py`、
  `phase8/analyze_cv_paired_official.py`、`phase8/loss_timeline.py`、
  `scripts_new/value_trajectory.py`（修复 absolute POV).
- CV：`phase8/analysis/ranking_official_cv.json`、`ranking_official_cv_preds.npz`、
  `official_cv_paired.json`。
- 模型：`phase8/models/ranking_*_official_linear.npz`。
- 在线：官方特征 ranker 的 holdout run 未完成；Phase 7 pairwise_all 的在线结果仍为参考。
