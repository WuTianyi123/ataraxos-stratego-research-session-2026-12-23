# 重要纠错与撤回（Phase 10–13，2026-12-24）

本页记录 Phase 8/12 中已被后续分析证伪或修正的结论。旧报告仍保留原文以便审计，但**凡与本页冲突处，以本页和 Phase 10–13 报告为准**。

---

## 纠错 1：`target_type=-1` 被误标成 BOMB（Phase 10）

旧脚本把 `target_type` 直接套 `PIECE_NAMES[int(t)]`。`target_type=-1` 表示非攻击/无目标，而 Python 中 `PIECE_NAMES[-1]` 恰好是 `BOMB`。

修正后最差 25 步：

| 模型 | 非攻击 `-` | 真值 target=BOMB |
|---|---:|---:|
| Phase 7 ranking | **19 / 25** | **0 / 25** |
| Phase 7 theory | **15 / 25** | **1 / 25** |
| Phase 9 on-policy | **22 / 25** | **0 / 25** |

因此：

- “hidden BOMB 是最大失分来源”“BOMB target 17/25、15/25” 等结论**作废**；
- 修正后最差步主要是高子非攻击移动；
- Phase 8 官方 398 通道全局和的负结果仍成立，但“为了解决 hidden BOMB”的动机需要改写。

### 另一个归因问题：单步 teacher value 噪声

Phase 10 双视角检查：

- 11,275 个“我方决策 → 对手下一步”中，76.9% 的对手下一步让我方 teacher value 回升；
- 我方 1-ply 最差 25 步中，24/25 的对手下一步会抬高价值；
- 1-ply 最差 25 与“我方走 + 对手实际回应”2-ply 最差 25 只重合 4/25，delta 相关系数 0.289。

单步 value head 不应被当作确定的败着归因；Phase 5–9 的 worst-move 叙事都只是诊断。

---

## 纠错 2：top2 丢失大多是双方对等交换（Phase 11）

基线 20 局真值回放：

- top2 消失事件 20 次；**18/20 由我方落子造成**，2/20 对手；
- **17/20 是双方 top2 同时消失的对等交换**，仅 3 次单方面损失；
- top2 首次丢失中位约 ply 154；top2 非攻击规则首次改变我方动作的中位约 ply 334，目标动作类型也错了（规则只罚非攻击，实际多是我方 top2 攻击）。

减少 top2 丢失的规则没有提高胜率。Phase 11 的 top2/ace/tie/2-ply 规则均为负面或持平。

---

## 纠错 3：material 指标被 wipeout 终局旗清理污染（Phase 13）

**影响范围：** 任何在 wipeout 终局后使用 `material_diff` 的数值都可能被旗清理污染；除 Phase 12 外，**Phase 11 DEEP_ANALYSIS 的 gross material 数值、旧的 Phase 8/9 `material_last` 等也应视为非权威**。clean 对照见 Phase 13。

`material_diff` 默认把旗计为 100。**wipeout 终局时引擎会移除败方旗**，于是最后一手出现 −100 的“material 损失”，实际是终局清理，不是被吃。

因此以下 Phase 12 结论撤回：

- “规则每次被吃价值 −7.6 vs teacher −4.7”；
- “规则对手 gross material −105/局 vs teacher −65/局”；
- 由这些数字推出的“我方值加权防守不足”。

排除旗值后的 clean 对照：

| 程序 | 对手单方面吃子/局 | 吃子事件/局 | 每次被吃 value | 我方攻击损失/局 | 旗胜/胜局 |
|---|---:|---:|---:|---:|---:|
| 规则 v1 safety1_def05 | **−45.4** | 13.3 | **−3.42** | **−16.3** | 0/5 |
| Phase 9 | −54.8 | 16.2 | −3.40 | −7.5 | 4/18 |
| value-head 1-ply | **−46.7** | 13.7 | **−3.41** | −9.0 | 14/33 |

结论：

- 三者每次被吃的价值几乎相同（约 −3.4），规则的对手 material 防守**不更差**；
- 真正稳健的差异是：
  1. **我方自己打亏的攻击**（规则 −16.3/局 vs value-head −9.0）；
  2. **领先 ≥10 后的胜率**（规则 30.8% vs value-head 64.4%）；
  3. **旗胜**（规则 0/5 vs value-head 14/33）；
  4. 规则 5 场胜局全部是 wipeout。

---

## 纠错 4：纯规则尝试的当前状态（Phase 11–13）

- 最强纯规则仍是 v1 `safety=1.0, defense=0.5`：dev10 .250，holdout30 .225。
- top2 规则、2-ply 规则搜索、safety 2/3、高价值 rescue、领先时 advance/flag 模式，均未超过基线；多项变差并增加 flag_capture 失局。
- Phase 9 的 .325 与 value-head .583 是 model-access（teacher/标签）参照，不是纯规则成绩。
- 2026-12-24 的新增工作**没有训练任何神经网络**。

---

## 相关文件

- Phase 10 报告：`research/phase10/REPORT.md`
- Phase 11 规则实验：`research/phase11/REPORT.md`、`research/phase11/DEEP_ANALYSIS.md`
- Phase 12 对照：`research/phase12/REPORT.md`
- Phase 13 重大纠错：`research/phase13/REPORT.md`
- 综合：`research/PHASE10_13_SYNTHESIS.md`
