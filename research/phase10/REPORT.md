# Phase 10：败局复盘纠错 + 对手为什么赢

> **Correction (2026-12-24, Phase 13):** The `material_diff` final/last means in this report include the wipeout terminal flag-cleanup artifact (the loser's flag is removed at game end, creating a phantom −100). The top2/flag/target-label corrections and game-structure findings below are retained, but the material amounts should not be used; use the clean non-flag analysis in [`../phase13/REPORT.md`](../phase13/REPORT.md).


**日期：** 2026-12-24  
**前作：** Phase 8/9 的失败复盘与 on-policy Q/DAgger  
**数据：** Phase 9 微调模型 holdout30（60 局：18–3–39）、teacher value head 双视角重放、Phase 7 ranking/theory 的旧轨迹。

---

## 0. 重要纠错：之前的“hidden BOMB”结论是标签 bug 造成的

Phase 8 的 `analyze_losses.py` 和 Phase 10 初版分析用 `PIECE_NAMES[int(t)]` 把 `target_type` 转成名词。**`target_type = -1` 表示“非攻击/无目标”**；Python 中 `PIECE_NAMES[-1]` 恰好是最后一项 **BOMB**。于是大量“非攻击走子”被误标成“攻击 hidden BOMB”。

修正后（`t < 0 or t >= len(PIECE_NAMES)` 显示为 `-`）的结果：

| 模型 | 最差 25 步里“非攻击” | 真值 target=BOMB |
|---|---:|---:|
| Phase 7 ranking 45 负局 | **19 / 25** | **0 / 25** |
| Phase 7 theory 39 负局 | **15 / 25** | **1 / 25** |
| Phase 9 on-policy 39 负局 | **22 / 25** | **0 / 25** |

因此：

- **不能说** “最大单步失分集中在高子攻击 hidden/unknown BOMB”。
- 正确描述是：最差单步大多是**高级棋子的非攻击移动**（General/Colonel/Marshal 走到空/未知格，进入危险位置）；高子作为 attacker 仍然占多数，但目标是 `-`（非攻击），不是 BOMB。
- 真值 hidden target 仍有一部分（Phase 7 ranking 24%、theory 32%、Phase 9 20%），但这些并非以 BOMB 为主；少数隐藏目标类型编码仍是未知。
- Phase 8 的官方 channel sum 实验仍然是一个有效的“全局和/线性特征不够”的负结果，但 **“hidden BOMB 主导失败”的动机不再成立**；需要按修正后的失败模式重新解释。

修正后的 Phase 7/9 逐局表：

- `phase10/analysis/losses_onpolicy_loss_table.md`
- `phase7/analysis/losses_ranking_loss_table.md`（已修正；Phase 8 目录需同步）
- `phase7/analysis/losses_theory_loss_table.md`

---

## 1. Phase 9 模型的真实败局结构

Phase 9 微调模型 holdout30：18 胜 3 平 39 负（score .325）。

| 指标（39 个负局） | 值 |
|---|---:|
| wipe_out / flag_capture | 29 / 10 |
| 负局 plies 中位数 | 519 |
| top2 丢失 | **35 / 39** |
| top2 丢失 ply 中位数 | 169 |
| material_diff 末次均值 | **−20.7** |
| 对手最后一步 | **38 / 39** 局是对手落子 |
| flag_capture 负局 | 10 |

与 Phase 7 对照：

- Phase 7 ranking：45 负（29 wipeout / 16 flag），中位 739 plies，top2 37/45，material −17.5；
- Phase 9：39 负（29 wipeout / 10 flag），中位 519 plies，top2 35/39，material −20.7。
- 微调后的模型**负局更短、flag 失更少、top2 丢失比例更高**；它不再是“拖长后被磨死”，而是更快地在 top2/物质上崩掉。

**可靠结论：** 负局结构仍是“top2 丢失 + 物质消耗 + 对手关门/偷旗”；flag 失局仍有 10 个，其中 2/10 在最后决策时 material≥0（Phase 9 的修正签名）。这些不依赖 target-type 标签。

---

## 2. 单步 teacher value 归因并不可靠

原分析的“最差单步”只看了 teacher value 的**一步 afterstate**。用双视角重放检查对手的真实下一步：

- 11,275 个“我方决策 → 对手下一步”转移中，**8,666（76.9%）** 的对手下一步把 **我方 teacher value 抬高**；
- 在我方最差的 25 个 1-ply 单步里，**24/25** 的对手下一步会抬高我方 value；
- 1-ply 最差 25 与“我方走 + 对手实际回应”的 2-ply 最差 25 **只重合 4/25**；
- 1-ply 与 2-ply 的 delta 相关系数只有 **0.289**。

这说明：

1. **teacher value head 的一步 afterstate 存在较大噪声/短期效应**；不能把“最负的一步”当成确定的战术败着。
2. 对手真实回应通常并不直接惩罚该步；很多所谓“最大失分”会在对手下一步后回弹。
3. 需要 **2-ply/多步/long-horizon** 的归因和决策，而不是单步 value head 排序。这个结论对 Phase 5–9 的“worst move”叙事都适用（Phase 8 的 table 应降级为诊断，不是因果）。

---

## 3. 对手视角：它是怎么赢的？

对手是 policy-only Ataraxos-42400 EMA。对 39 个负局，双视角轨迹显示：

- **对手几乎总是最后落子**（38/39）；10 个 flag_capture 负局中，对手最后一步直接拿旗；29 个 wipeout 负局中，对手完成最后一击。
- 对手给我方造成最大 value 变化的 25 步里：
  - 目标类型：20 个非攻击 `-`、2 个 BOMB、2 个 FLAG、1 个 MAJOR；
  - 高子（Major+）作为 attacker 较多，但 most moves 也是**非攻击重定位**；隐藏目标比例约 20%。
- 这些“对手最厉害的一步”同样受 1-ply teacher value 噪声影响；不能把某一步解释成对手的必胜战术。可靠的对手赢法是：**中长局积累 top2/物质优势，最后以 flag capture 或 wipeout 关门**；不是一着 hidden BOMB。

**对我们有直接含义：** 我们的程序在长期局面/关门阶段打不过对手，且我们的高子经常被移位到危险位置；要学的是**位置纪律、保护/威胁关系、旗防和对手的关门方式**，而不是只补“识别 BOMB”。

---

## 4. 方法学结论

1. **先修标签，再谈模式。** `-1` 作为“无目标”也必须显式处理；所有 `PIECE_NAMES[int(t)]` 都要做越界检查。
2. **单步 value delta 不能做败着归因。** 用固定 ply 的 value、material/top2/flag、最终结果和 2-ply/多步回报交叉验证。
3. **teacher value 的尾部/短期偏差会误导程序改进。** Phase 5 报告已提示 value 不是“开局算命”，现在有更直接证据：76.9% 的对手下一步会让我们的 value 回升；1-ply 最差步与 2-ply 最差步重合仅 4/25。
4. **“状态 R²/AUC / 单步 value”与“决策 P&L”再次出现错位。** 这支持 Phase 7 的结论：用决策级/多步指标评估，而不是用单步 value。

---

## 5. 下一步：程序该怎么升级

用户允许程序规模变大；但当前证据说明**瓶颈是 horizon/labels，不只是模型容量**。建议按以下优先级：

### A. 先做 2-ply / 对手回应感知的搜索（最高优先）

- 当前 1-ply afterstate 只看到“我的动作之后”，看不到对手的回应；这正是高子非攻击走入危险位置最容易出问题的地方。
- 用公开对手 policy 做一个 **oracle 诊断**：对我方 top-K 候选，模拟对手回应并重新评估 teacher value；先在 holdout 的若干位置看是否改变选择。这个结果会告诉我们“把 horizon 从 1 提到 2”是否值得。
- 得到正向结果后，训练一个**学生对手回应模型**（policy clone 或用其 logits 做行为克隆），部署时只加载学生，不加载对手网络。

### B. 行为克隆对手策略（学习对方）

- 对手 policy mirror 在线 .517，远高于我们的 .325；它的策略本身有强信号。
- 从 dev10/额外对局收集状态 → 对手动作（以及 logits）数据；训练更大的 MLP/Transformer（程序规模放宽）来模仿对手。
- 部署时作为：
  - 独立 policy（接近 policy mirror）；
  - 或者 2-ply 搜索中的 opponent model / 先验。
- 注意信息边界：这是 teacher/model-access 条件（对手 policy 只用于训练/诊断），需要与“纯程序”结果分开报告。

### C. 更大的空间/非线性模型

- 之前 398 个 channel **全局和**没有改善 CV；这不能说明官方通道无用，只说明“求和 + 线性”丢失了空间结构。
- 下一步可以在候选目标格、旗周边、top2 周边做**局部空间聚合**，或直接用 10×10 官方通道图训练 small CNN/Transformer；容量不是问题，关键是输入保留局部关系。
- 训练目标优先用 **2-ply/多步 teacher Q**，而不是单步 value；把“输不起的 top2/旗防”作为重点。

### D. 高子安全/旗防（可靠指标）

- 对已修正的失败结构（top2 丢失、flag capture、material attrition）加入：
  - 高子进入对方威胁范围的显式 safety 特征；
  - 旗周边保护和对方 flag-runner 的路径特征；
  - 以 2-ply 验证这些特征确实降低 top2/flag 失分。

---

## 6. 本轮没有做、但需要做

- 没有训练 2-ply 搜索或对手 policy clone；本轮是修正归因 + 对手分析，避免继续在错误目标上加重模型。
- 没有重跑 Phase 8 的 official channel 实验；其负结果仍有效，但动机需要按修正后的失败结构重写。
- 没有重训在线模型；当前最好的在线纯程序仍是 Phase 9 的 .325（vs policy-only），not a full Ataraxos result。

---

## 7. 文件与复现

- 修正后的双视角轨迹：`experiments/new/duel_traj_onpolicy_finetune.jsonl`（27,762 行）
- Phase 9 失败表：`phase10/analysis/losses_onpolicy_loss_table.md`
- 双视角分析：`phase10/analysis/duel_onpolicy_summary.json`
- 代码：`scripts_new/duel_value_trajectory.py`、`phase10/analyze_duel.py`、`phase10/analyze_losses_onpolicy.py`、`scripts_new/value_trajectory.py`
- 旧轨迹/旧报告：`experiments/new/traj_holdout_onpolicy_finetune.jsonl`、`phase8/`、`phase9/`

**重要：** 旧 Phase 8/9 报告中的“target=BOMB 17/25/15/25”“hidden BOMB 主导失败”应视为已作废；以本报告和修正后的逐局表为准。
