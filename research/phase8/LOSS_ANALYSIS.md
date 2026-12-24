# Phase 8：每局失败复盘（ranking pairwise_all vs theory）

> **Correction (2026-12-24, Phase 10/13):** The `target_type=-1`→BOMB label bug invalidates the target=BOMB counts and hidden-BOMB conclusions in this report; the Phase 12 material-per-capture conclusion is also superseded by the wipeout terminal-flag-cleanup correction. See [`../CORRECTIONS.md`](../CORRECTIONS.md), [`../phase10/REPORT.md`](../phase10/REPORT.md), and [`../phase13/REPORT.md`](../phase13/REPORT.md). Historical text below is retained for audit.


**日期：** 2026-12-24  
**数据：** Phase 7 的 holdout30（30 对 = 60 局）两套纯程序：
- `ranking pairwise_all`（166 维理论特征 + pairwise ranking）：11–4–45，score 0.217
- `theory`（Phase 6 状态价值 166 维）：16–5–39，score 0.308

**方法：** 用 Phase 5 的 `scripts_new/value_trajectory.py` 重放两套对局的**已记录动作**
（不再让代理决策），在每个我方决策处查询官方 value head，记录 teacher 的 our_value、
material_diff、top2，以及该决策前后的 value 变化；同时用真值棋盘诊断该步的
attacker/target 类型（hidden target 的类型仅作诊断，不是公开信息）。报告中的
"我方最大失分/对方回应最大失分"是该局中 `value_delta`/`value_delta_next` 最负的一步。
`first<0.5` 在开局 value 靠近 0.5 时会受噪声影响，因此主要使用**固定 ply 的
value 时间线**和 `first<0.25`。

**图：**

![loss timeline](figures/loss_timeline.png)

---

## 1. 总体：输在哪、输多长

| 指标（loss 组） | ranking | theory |
|---|---:|---:|
| 输局数 | 45 | 39 |
| wipe_out / flag_capture | 29 / 16 | 25 / 14 |
| 输局 plies 中位数 | **739** | 590 |
| top2 在某时点丢失 | 37 / 45（82%） | 38 / 39（97%） |
| top2 丢失 ply 中位数 | 237 | 107.5 |
| 输局 material_diff 均值（最后决策） | **−17.5** | −22.9 |
| 输局 material_diff 中位数 | −22 | −23.5 |
| 输局 first<0.25 中位 ply | **188** | 128 |

**结论：两套程序的主要失败都不是"一着被偷旗"，而是中长局的物质/阵形消耗。**
- 输局中 wipe_out 占 64%（两套都是 29/45 和 25/39）；flag_capture 只占约 1/3。
- 绝大多数输局都曾丢掉 top2（General/Marshal）；theory 的 top2 丢得更早（107.5 对 237），
  ranking 的 top2 保持更久，但最终仍被物质耗尽。
- ranking 的输局明显更长（中位 739 plies vs 590），material 亏损略小，但输得更多；
  它更像"拖长后被磨死"，theory 更像"较早失去 top2 后快速崩塌"。

## 2. Value 时间线：不是突然崩，是缓慢下沉

固定 ply 的 teacher our_value 均值（只统计到达该 ply 的输局）：

| ply | 50 | 100 | 200 | 300 | 400 | 600 | 800 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ranking losses | 0.476 | 0.440 | 0.369 | 0.228 | 0.126 | 0.057 | 0.022 |
| theory losses | 0.440 | 0.389 | 0.257 | 0.178 | 0.127 | 0.024 | 0.020 |

- ranking 输局在早期（50–200）value 略高于 theory，但中段（200–300）开始快速下沉；
- 到 ply 600 两套都已低于 0.06；输局不是突然被翻盘，而是**长期物质/阵形劣势的累积**。
- surface-level `first<0.5` 在开局附近是噪声；`first<0.25` 更适合看崩点。

## 3. 最大单步失分：hidden BOMB / unknown 攻击

在两套输局中，最负的 25 个 `value_delta`：

| 指标 | ranking | theory |
|---|---:|---:|
| target 类型为 BOMB 的最差 25 步 | **17 / 25** | **15 / 25** |
| 最差 25 步中 hidden target 比例 | 24% | 32% |
| 最差 25 步中高子（Major+）作为 attacker | 15 / 25 | 21 / 25 |
| 代表例子 | Marshal→BOMB、General→BOMB、Colonel→BOMB | Major→BOMB、Marshal→BOMB、General→BOMB |

- 最负的单步经常是**高级棋子攻击 hidden/unknown cell，真相是 BOMB**：我方损失一枚
  General/Colonel/Marshal，teacher value 一次性下降 0.2–0.5。
- 这类失误**两套程序共享**，说明不是 ranking loss 独有；是当前 166 维 theory 特征
  对局部 hidden-cell 风险、保护/威胁/战斗历史刻画不足。
- 少数 hidden target 的真值类型编码为未知（诊断接口的边界）；但 BOMB 计数和
  高子 attacker 的占比足以说明模式。`MINER→BOMB` 等个别步可能是 value 估计/世界
  噪声，整体结论以 BOMB 目标聚集和高子损失为准。

## 4. Flag capture 与 material

- ranking 的 16 个 flag_capture 输局中，**4 局在最后决策时 material_diff ≥ 0**；
  theory 的 14 个 flag_capture 输局中 **0 局** material_diff ≥ 0。
- 即 ranking 有时"物质不差但旗被拿"：这是**旗防/信息/局部安全**问题，不是纯物质问题。
- ranking 的 flag_capture 输局 median 705 plies，wipe_out 814 plies；均不是早期快攻。
- 两套程序在 flag_capture 输局中 material_last 均值为 −8.6（ranking）/−26.1（theory）；
  ranking 的旗失更常发生在物质仍可战的状态。

## 5. 逐局失败表

ranking 45 个输局的逐局表见下方（并列文件
[`analysis/losses_ranking_loss_table.md`](analysis/losses_ranking_loss_table.md)）；
theory 的 39 局见
[`analysis/losses_theory_loss_table.md`](analysis/losses_theory_loss_table.md)。
表中列：
- `v_start/v_min/v_last`：teacher value 的起始/最低/最后（我方决策视角）
- `首次<0.5/首次<0.25`：第一次 teacher value 低于该阈值时的 ply
- `top2_loss`：top2 第一次低于 2 的 ply；`-` 表示整局未丢
- `mat_last`：最后一个我方决策的 material_diff
- `失败签名`：`终局|material 符号|top2|崩点`
- 我方最大失分 / 对方回应最大失分：该局最负的 value_delta / value_delta_next
  （attacker→target，hidden 标 `(h)`）

### ranking pairwise_all：逐局失败表（45 局）

| game | pair | c | 终局 | plies | v_start | v_min | v_last | 首次<0.5 | 首次<0.25 | top2_loss | mat_last | 失败签名 | 我方最大失分 | 对方回应最大失分 |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| p0000_A | 0 | 0 | wipe_out | 1176 | 0.53 | 0.00 | 0.00 | 70 | 456 | 440 | -20 | wipe_out / mat- / top2_lost / lt.25_300_600 | p144 COLONEL→BOMB -0.167 | p524 MAJOR→BOMB -0.056 |
| p0000_B | 0 | 1 | wipe_out | 1477 | 0.52 | 0.00 | 0.00 | 21 | 165 | 165 | -24 | wipe_out / mat- / top2_lost / lt.25_100_300 | p87 COLONEL→BOMB -0.199 | p163 MAJOR→BOMB -0.236 |
| p0001_A | 1 | 0 | wipe_out | 612 | 0.54 | 0.01 | 0.01 | 26 | 102 | 218 | -16 | wipe_out / mat- / top2_lost / lt.25_100_300 | p20 CAPTAIN→BOMB -0.062 | p204 SCOUT→BOMB -0.209 |
| p0002_A | 2 | 0 | wipe_out | 404 | 0.52 | 0.00 | 0.00 | 30 | 148 | 140 | -42 | wipe_out / mat- / top2_lost / lt.25_100_300 | p146 CAPTAIN→BOMB -0.189 | p138 CAPTAIN→BOMB -0.140 |
| p0002_B | 2 | 1 | flag_capture | 335 | 0.52 | 0.03 | 0.07 | 7 | 155 | 283 | +3 | flag_capture / mat+ / top2_lost / lt.25_100_300 | p43 MAJOR→MARSHAL -0.084 | p333 COLONEL→BOMB -0.636 |
| p0003_A | 3 | 0 | wipe_out | 580 | 0.53 | 0.00 | 0.00 | 36 | 300 | 278 | -24 | wipe_out / mat- / top2_lost / lt.25_100_300 | p154 GENERAL→BOMB -0.127 | p296 MARSHAL→BOMB -0.301 |
| p0003_B | 3 | 1 | flag_capture | 1129 | 0.54 | 0.00 | 0.00 | 33 | 245 | 413 | -17 | flag_capture / mat- / top2_lost / lt.25_100_300 | p11 LIEUTENANT→13(h) -0.055 | p245 MINER→BOMB -0.179 |
| p0005_A | 5 | 0 | wipe_out | 908 | 0.51 | 0.00 | 0.00 | 2 | 240 | 150 | -30 | wipe_out / mat- / top2_lost / lt.25_100_300 | p220 SCOUT→BOMB -0.126 | p22 MAJOR→BOMB -0.080 |
| p0005_B | 5 | 1 | flag_capture | 539 | 0.51 | 0.16 | 0.35 | 7 | 511 | - | +46 | flag_capture / mat+ / top2_kept / lt.25_300_600 | p423 SERGEANT→BOMB -0.147 | p189 LIEUTENANT→BOMB -0.640 |
| p0006_A | 6 | 0 | wipe_out | 1436 | 0.51 | 0.00 | 0.00 | 10 | 318 | 318 | -20 | wipe_out / mat- / top2_lost / lt.25_300_600 | p316 GENERAL→MARSHAL -0.298 | p86 COLONEL→LIEUTENANT(h) -0.172 |
| p0006_B | 6 | 1 | wipe_out | 1027 | 0.51 | 0.00 | 0.00 | 5 | 83 | 233 | -22 | wipe_out / mat- / top2_lost / lt.25_by100 | p83 CAPTAIN→GENERAL(h) -0.055 | p95 SERGEANT→LIEUTENANT(h) -0.182 |
| p0007_B | 7 | 1 | flag_capture | 671 | 0.51 | 0.00 | 0.00 | 29 | 45 | 209 | -32 | flag_capture / mat- / top2_lost / lt.25_by100 | p35 SPY→CAPTAIN -0.183 | p207 MARSHAL→CAPTAIN(h) -0.107 |
| p0008_A | 8 | 0 | wipe_out | 310 | 0.51 | 0.00 | 0.00 | 4 | 40 | - | -36 | wipe_out / mat- / top2_kept / lt.25_by100 | p176 SCOUT→BOMB -0.052 | p28 MAJOR→BOMB -0.170 |
| p0008_B | 8 | 1 | flag_capture | 115 | 0.51 | 0.07 | 0.07 | 7 | 87 | - | -4 | flag_capture / mat- / top2_kept / lt.25_by100 | p35 CAPTAIN→BOMB -0.035 | p113 SCOUT→BOMB -0.277 |
| p0009_A | 9 | 0 | wipe_out | 814 | 0.52 | 0.00 | 0.00 | 12 | 158 | 334 | -27 | wipe_out / mat- / top2_lost / lt.25_100_300 | p182 COLONEL→GENERAL(h) -0.229 | p812 LIEUTENANT→BOMB -0.005 |
| p0009_B | 9 | 1 | flag_capture | 1361 | 0.52 | 0.00 | 0.00 | 5 | 105 | 303 | -17 | flag_capture / mat- / top2_lost / lt.25_100_300 | p5 MAJOR→COLONEL(h) -0.121 | p75 SCOUT→BOMB -0.113 |
| p0010_A | 10 | 0 | wipe_out | 490 | 0.53 | 0.00 | 0.00 | 22 | 174 | 294 | -25 | wipe_out / mat- / top2_lost / lt.25_100_300 | p114 COLONEL→BOMB -0.131 | p218 GENERAL→BOMB -0.188 |
| p0010_B | 10 | 1 | wipe_out | 623 | 0.52 | 0.01 | 0.01 | 41 | 353 | 377 | -22 | wipe_out / mat- / top2_lost / lt.25_300_600 | p145 COLONEL→BOMB -0.163 | p591 SCOUT→BOMB -0.011 |
| p0011_A | 11 | 0 | wipe_out | 658 | 0.51 | 0.00 | 0.00 | 8 | 124 | - | -30 | wipe_out / mat- / top2_kept / lt.25_100_300 | p122 COLONEL→MARSHAL(h) -0.121 | p190 SPY→BOMB -0.072 |
| p0011_B | 11 | 1 | flag_capture | 1663 | 0.50 | 0.00 | 0.00 | 1 | 221 | 839 | -29 | flag_capture / mat- / top2_lost / lt.25_100_300 | p219 COLONEL→13(h) -0.070 | p217 CAPTAIN→BOMB -0.049 |
| p0012_A | 12 | 0 | wipe_out | 900 | 0.54 | 0.00 | 0.00 | 32 | 48 | 94 | -15 | wipe_out / mat- / top2_lost / lt.25_by100 | p92 MINER→BOMB -0.117 | p46 MARSHAL→BOMB -0.096 |
| p0012_B | 12 | 1 | flag_capture | 601 | 0.54 | 0.00 | 0.00 | 15 | 165 | 593 | -26 | flag_capture / mat- / top2_lost / lt.25_100_300 | p127 MARSHAL→SERGEANT(h) -0.131 | p227 CAPTAIN→BOMB -0.299 |
| p0013_A | 13 | 0 | wipe_out | 510 | 0.52 | 0.00 | 0.00 | 10 | 116 | 76 | -36 | wipe_out / mat- / top2_lost / lt.25_100_300 | p40 GENERAL→CAPTAIN(h) -0.291 | p114 LIEUTENANT→BOMB -0.236 |
| p0013_B | 13 | 1 | flag_capture | 1375 | 0.51 | 0.00 | 0.00 | 29 | 63 | 63 | -17 | flag_capture / mat- / top2_lost / lt.25_by100 | p61 COLONEL→BOMB -0.293 | p167 COLONEL→BOMB -0.021 |
| p0014_A | 14 | 0 | wipe_out | 846 | 0.53 | 0.00 | 0.00 | 16 | 20 | 436 | -26 | wipe_out / mat- / top2_lost / lt.25_by100 | p596 SCOUT→BOMB -0.210 | p36 GENERAL→BOMB -0.399 |
| p0014_B | 14 | 1 | flag_capture | 1283 | 0.52 | 0.01 | 0.01 | 3 | 5 | 7 | -20 | flag_capture / mat- / top2_lost / lt.25_by100 | p3 GENERAL→BOMB -0.114 | p3 GENERAL→BOMB -0.220 |
| p0015_B | 15 | 1 | wipe_out | 955 | 0.53 | 0.00 | 0.00 | 23 | 63 | 207 | -35 | wipe_out / mat- / top2_lost / lt.25_by100 | p61 GENERAL→13(h) -0.209 | p23 CAPTAIN→BOMB -0.047 |
| p0018_B | 18 | 1 | flag_capture | 739 | 0.52 | 0.00 | 0.00 | 33 | 103 | 131 | -24 | flag_capture / mat- / top2_lost / lt.25_100_300 | p31 LIEUTENANT→SERGEANT(h) -0.084 | p57 SPY→BOMB -0.128 |
| p0019_A | 19 | 0 | wipe_out | 2128 | 0.52 | 0.00 | 0.00 | 36 | 242 | 552 | -24 | wipe_out / mat- / top2_lost / lt.25_100_300 | p216 SERGEANT→BOMB -0.208 | p314 SERGEANT→BOMB -0.137 |
| p0019_B | 19 | 1 | flag_capture | 1251 | 0.50 | 0.00 | 0.00 | 11 | 221 | 383 | -44 | flag_capture / mat- / top2_lost / lt.25_100_300 | p219 COLONEL→LIEUTENANT(h) -0.251 | p1249 SERGEANT→BOMB -0.003 |
| p0020_A | 20 | 0 | wipe_out | 1084 | 0.54 | 0.00 | 0.00 | 34 | 212 | 232 | -30 | wipe_out / mat- / top2_lost / lt.25_100_300 | p32 SERGEANT→CAPTAIN(h) -0.087 | p210 LIEUTENANT→BOMB -0.148 |
| p0020_B | 20 | 1 | wipe_out | 509 | 0.53 | 0.00 | 0.00 | 43 | 295 | 403 | -29 | wipe_out / mat- / top2_lost / lt.25_100_300 | p153 LIEUTENANT→BOMB -0.178 | p279 SPY→BOMB -0.156 |
| p0021_B | 21 | 1 | wipe_out | 541 | 0.53 | 0.00 | 0.00 | 21 | 351 | 221 | -18 | wipe_out / mat- / top2_lost / lt.25_300_600 | p131 GENERAL→13(h) -0.335 | p109 MARSHAL→CAPTAIN(h) -0.296 |
| p0022_A | 22 | 0 | wipe_out | 444 | 0.52 | 0.21 | 0.34 | 172 | 348 | - | +18 | wipe_out / mat+ / top2_kept / lt.25_300_600 | p138 MARSHAL→BOMB -0.042 | p442 MAJOR→BOMB -0.511 |
| p0022_B | 22 | 1 | flag_capture | 359 | 0.52 | 0.02 | 0.02 | 21 | 181 | - | +2 | flag_capture / mat+ / top2_kept / lt.25_100_300 | p195 GENERAL→BOMB -0.070 | p357 MAJOR→BOMB -0.157 |
| p0023_B | 23 | 1 | flag_capture | 1193 | 0.52 | 0.00 | 0.00 | 5 | 219 | 237 | -24 | flag_capture / mat- / top2_lost / lt.25_100_300 | p73 LIEUTENANT→BOMB -0.147 | p231 CAPTAIN→BOMB -0.135 |
| p0024_A | 24 | 0 | wipe_out | 1698 | 0.52 | 0.00 | 0.00 | 20 | 236 | 120 | -17 | wipe_out / mat- / top2_lost / lt.25_100_300 | p24 CAPTAIN→BOMB -0.179 | p108 LIEUTENANT→BOMB -0.116 |
| p0025_A | 25 | 0 | wipe_out | 496 | 0.51 | 0.00 | 0.00 | 110 | 362 | 486 | -8 | wipe_out / mat- / top2_lost / lt.25_300_600 | p276 MARSHAL→BOMB -0.120 | p452 CAPTAIN→BOMB -0.287 |
| p0025_B | 25 | 1 | flag_capture | 213 | 0.51 | 0.42 | 0.57 | 207 | - | - | +76 | flag_capture / mat+ / top2_kept / never_lt.25 | p29 LIEUTENANT→BOMB -0.130 | p211 MAJOR→BOMB -0.978 |
| p0026_A | 26 | 0 | wipe_out | 1974 | 0.50 | 0.00 | 0.00 | 2 | 382 | 310 | -21 | wipe_out / mat- / top2_lost / lt.25_300_600 | p548 SCOUT→BOMB -0.063 | p306 LIEUTENANT→BOMB -0.436 |
| p0027_A | 27 | 0 | wipe_out | 956 | 0.53 | 0.00 | 0.00 | 42 | 212 | 224 | -29 | wipe_out / mat- / top2_lost / lt.25_100_300 | p206 COLONEL→BOMB -0.224 | p182 CAPTAIN→BOMB -0.047 |
| p0027_B | 27 | 1 | flag_capture | 457 | 0.54 | 0.00 | 0.00 | 121 | 151 | 19 | -11 | flag_capture / mat- / top2_lost / lt.25_100_300 | p41 SCOUT→BOMB -0.174 | p141 SPY→BOMB -0.263 |
| p0028_A | 28 | 0 | wipe_out | 496 | 0.52 | 0.01 | 0.01 | 442 | 484 | - | -6 | wipe_out / mat- / top2_kept / lt.25_300_600 | p430 MINER→BOMB -0.186 | p488 MARSHAL→BOMB -0.383 |
| p0028_B | 28 | 1 | wipe_out | 925 | 0.52 | 0.00 | 0.00 | 17 | 195 | 183 | -20 | wipe_out / mat- / top2_lost / lt.25_100_300 | p183 LIEUTENANT→BOMB -0.110 | p181 LIEUTENANT→BOMB -0.371 |
| p0029_A | 29 | 0 | wipe_out | 694 | 0.52 | 0.00 | 0.00 | 28 | 268 | 398 | -14 | wipe_out / mat- / top2_lost / lt.25_100_300 | p74 SCOUT→BOMB -0.088 | p358 MARSHAL→BOMB -0.149 |
---

## 6. 这些失败对下一步程序的直接含义

1. **优先补局部战术信息，而不是只加更多训练局。**  
   最差的单步集中在 hidden/unknown cell 的 BOMB 风险、top2 保护和 flag 安全；
   166 维 theory 特征的全局计数/统一先验不足。官方 infostate 的
   `threatened/evaded/actively_adj/dead/deathstatus/protected` 和 move-memory 通道
   正是这些量；Phase 8 已实现它们的 398 个 board-sum 特征并重训 pairwise ranker。
2. **ranking loss 本身不足以弥补局部特征缺失。**  
   Phase 7 已证明 pairwise ranking 相对候选 Q MSE 显著提升离线决策指标；但相对
   theory 的 20 局 CV 提升不显著，在线也没有改善（0.217 vs 0.308）。本次失败复盘
   显示 hidden BOMB/top2 的失误两套模型共享，说明"损失对了但表示还不够"。
3. **需要 on-policy Q/DAgger。**  
   ranking 的输局更长、更多、旗失时物质仍可战；它自己的 occupancy 与教师不同。
   在自己 occupancy 上采集 teacher Q、继续 DAgger，是解决 distribution shift 的
   直接下一步；与官方特征互补。
4. **非线性/per-world 特征。**  
   mean feature + 线性模型无法表达"这个 hidden cell 是 BOMB 的条件概率 × 高子价值"
   这样的局部交互；下一步应尝试 per-world 的非线性 ranker（MLP/transformer）或
   保留空间通道，而不是只做全局 channel sum。

**总的说：** 每局输法的共同结构是——**中长局、top2 丢失、物质/阵形逐渐劣势；
最大单步失分来自高子攻击 hidden/unknown BOMB；ranking 还额外存在"物质不差但旗失"
的旗防问题。** 这些正是官方战术通道/局部特征与 on-policy 数据要解决的。
