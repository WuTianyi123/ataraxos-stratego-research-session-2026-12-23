# Phase 11 深挖：规则为什么无效？是对手太强/变招吗？

> **Correction (2026-12-24, Phase 13):** The `material_diff` totals and per-event material figures in this file include the wipeout terminal flag-cleanup artifact (the loser's flag is removed at game end, creating a phantom −100). Use the clean non-flag analysis in [`../phase13/REPORT.md`](../phase13/REPORT.md) / [`../phase12/analysis/clean_material.log`](../phase12/analysis/clean_material.log) for material conclusions. The stationary-share observation and the general strategic discussion below are retained, but the material amounts are not authoritative.


**日期：** 2026-12-24  
**问题：** 上一轮的 top2 规则、2-ply 规则搜索都没有提高胜率；是 Ataraxos 太强、会针对我方变招，还是规则本身的问题？

**结论先说：** 目前证据**不支持“对手适应/变招”解释**。Ataraxos 是固定策略网络，不会跨局学习。规则无效的主因是：

1. **规则改的是错误动作类型**：真正让 top2 消失的是我方 top2 的**攻击**（且多数是双方 top2 互杀的同归于尽），上一版却惩罚“top2 非攻击移动”。
2. **优化了错误指标**：top2“丢失”大多是**双方 top2 对等交换**，净 material 为 0；减少这个指标不改变胜负。
3. **规则启动太晚**：top2 首次丢失中位约 ply 154；top2 规则首次改变我方动作的中位约 ply 334。
4. **真正的缺口是单方面 material 损失/旗**：基线 20 局中，对手攻击造成我方 gross material −2108.5；我方攻击造成的 gross loss 只有 −326.5。规则没有针对对手对我的攻击。
5. **换弱对手也无效**：把对手换成更弱的 v1 openbook，基线和规则变体都是 6–6–8（.45），规则仍没有提高。

---

## 1. 规则有没有真的改变动作？

有。基线 vs top2 规则（v1 `safety=1, defense=.5` 对 Ataraxos）：

| 变体 | 与基线动作不同的局 | 平均动作差异率 | 首次差异 ply 中位 | dev score |
|---|---:|---:|---:|---:|
| top2 delta 0.25 | 10/20 | 19.3% | 336 | .250 |
| top2 delta 0.5 | 12/20 | 23.6% | 334 | .250 |
| top2 delta 1.0 | 13/20 | 25.7% | 330 | .200 |
| tie_aversion 0.5 | 11/20 | 20.9% | 338 | .250 |
| 2-ply 规则搜索 | 20/20 | 95.2% | 3.5 | .200 |

所以不是“规则没生效”或“对手无视规则”。规则确实改了大量中后盘决策；但胜率没有变化。

---

## 2. top2 丢失到底是怎么发生的？

用真值回放基线 20 局（不是 value head）：

- top2 消失事件共 **20** 次；
- 我方落子造成 **18 / 20**，对手落子造成 **2 / 20**；
- **17 / 20 是双方 top2 同时消失的对等交换**（例如 General 攻 General、Marshal 攻 Marshal）；
- 只有 **3 / 20 是单方面损失**，其中 2 个还是对手主动攻击；
- 目标 hidden 只有 7 / 20，visible 13 / 20；
- top2 消失事件中位 ply 252.5；**首次** top2 丢失中位 ply 约 154。

这有三个直接含义：

1. 上一轮的“top2 非攻击暴露”规则瞄错了：top2 主要是**我方主动攻击**时死的，不是非攻击走子后被对手吃。
2. top2“丢失”大多不是净损失，而是**对等交换**；它和输高度相关，但不是净 material 的来源。
3. 规则第一次改动作在 ply ~334，而 top2 在 ply ~154 已经先掉了，**太晚**。

### 修正后的 top2 攻击规则也无效

按上述发现，我把规则改成：

- `ace_risk`：我方 General/Marshal 攻击 hidden 目标时，惩罚 `p_loss × 价值`（只覆盖隐藏目标）；
- `tie_aversion`：惩罚同 rank 的交换；
- 基座仍是 v1 `safety=1.0, defense=0.5`，不使用任何网络。

结果：

| 变体 | 与基线动作不同 | top2 丢失局数 | material_last 均值 | dev score |
|---|---:|---:|---:|---:|
| 基线 | — | 12/20 | −42.95 | .250 |
| ace 0.5 | 1/20 | 12/20 | −37.05 | .250 |
| tie 0.5 | 11/20 | 11/20 | −42.40 | .250 |
| ace+tie 0.5 | 11/20 | 11/20 | −42.48 | .250 |

- `ace` 只改了 1 局：hidden 的 top2 攻击本来就少（visible 13/20）。
- `tie` 确实把 top2 丢失从 12 局降到 11 局，但胜率没变。
- 因此“减少 top2 丢失”本身没有带来胜利；top2 对等交换不是主要因果变量。

---

## 3. 真正丢分的地方：单方面 material 损失

同样用真值回放基线 20 局，逐手计算我方 material 变化：

- gross 负变化：**−2435.0**；
  - 其中对手落子造成：**−2108.5（86.6%）**；
  - 我方落子造成：**−326.5（13.4%）**；
- gross 正变化：+1576.0；
- 最终 material 合计：−859.0，等于 −42.95/局（与末次 material 均值一致，校验通过）。

这意味着：

- 对手的强大之处不是“偷旗”或“逼我 top2 对换”，而是**持续地单方面吃掉我的子**；
- 我方规则一直在优化 top2 丢失这个（大多是对等交换的）指标，没有针对“对手攻击造成的单方面 material 损失”；
- 这也能解释为什么规则改了 20% 动作却完全不改变终局结构（16 wipeout / 4 flag_capture）。

对手当然是强；但这个事实并不等于“它的变招使规则失效”。更准确地说：**规则的靶子选错了，且改得太晚；对手的强度设了一个上界。**

---

## 4. 对手会不会“变招”？

Ataraxos 在这里是一个**固定的 policy network（EMA 权重）**，没有在线更新；它不会跨对局学习我们的规则。它在不同局面下选择不同动作，是**状态依赖**，不是“对手适应了我们的规则”。

验证：把对手换成更弱的 **v1 openbook**：

| 挑战者（对 v1 openbook 对手） | W–D–L | score |
|---|---:|---:|
| v1 safety1_def05（基线） | 6–6–8 | .45 |
| + top2 exposure 0.5 | 6–6–8 | .45 |
| + ace 0.5 / tie 0.5 | 6–6–8 | .45 |

**对手变弱了，规则仍然没有效果。** 因此“对手太强/变招导致规则无效”不是本次 null result 的主要解释；规则本身没有抓住可迁移的因果因素。

（注意：20 局样本的标准误约 .10；这里的 null 不能排除小的真实效应。但动作时机、top2 互换、material 分解三项机制证据一致。）

---

## 5. 为什么 2-ply 规则搜索也更差？

- SearchAgent 的对手回应模型是“**最佳即时 material 捕获**”；
- Ataraxos 并不按这个模型走：它会做旗防、位置和长期交换；
- 搜索把所有动作都改掉（95%），但 leaf 仍主要是 material，结果把原来的 v1 位置/安全优势也破坏了；
- 这属于**对手模型 + 叶评估错误**，不是对手适应。

---

## 6. 这轮对“对手怎么赢”的更新

对手的赢法可以更具体地写成：

1. 用连续攻击制造**单方面 material 损失**（占 gross 负变化的 86.6%）；
2. 在残局/旗局关门（本样本 4 个 flag_capture；另 16 个 wipe_out）；
3. 我方 top2 大多是在我方主动攻击时发生对等交换，这不是主要净损失，但会放大我方后续的防守压力；
4. 对手并非针对某条规则“变招”；它只是一个强的状态策略。

---

## 7. 下一步（仍然只写可解释规则）

不建议继续加“保护 top2 / 避免 top2 丢失”的规则——它们优化了错误指标。建议：

1. **以“对手下一步能单方面吃我哪个子”为直接目标**  
   目前 v1 safety 只评“我刚移动的这枚子”的暴露；需要全局评估：走上一步后，对手所有可见/高概率子能对我方哪些子形成正 material 捕获。优先惩罚会让对手**净赚 material** 的走法。

2. **防守/阵列优先，而非 top2 交换优先**  
   资源价值不只看“我剩几个 top2”，而看 `material`、受保护子、旗周边和单边损失率。可以把“单边总损失事件”作为新的主指标。

3. **旗防/关门规则**  
   本样本 4 个 flag_capture；更早的 Phase 9 是 10/39。对手最后落子 38/39。需要显式的“旗被威胁时别动最后防线/先用低子挡/优先吃敌方 MINER”规则。

4. **2-ply 搜索要有更好的规则对手模型和完整叶评估**  
   不要把 leaf 简化为 material；对手应至少有“拿旗、吃关键子、守旗、推进”的规则优先级；否则搜索会用错误的对手模型误导 v1。

5. **扩大样本**  
   20 局只适合机制验证；后续规则筛选至少 40–60 局/条件，并报告配对 bootstrap/CI。

---

## 8. 文件

- 规则实现：`study/agents/heuristic_v5.py`（v1 基座 + top2 exposure / hidden attack / tie 规则）
- 运行器：`scripts_new/run_rule_v5.py`、`scripts_new/run_rule_search.py`
- 结果：
  - `experiments/new/rule_v5_dev_*.jsonl`（Ataraxos 对手）
  - `experiments/new/rule_v5_vs_openbook_*.jsonl`（v1 openbook 弱对手）
- 分析：
  - `phase11/analysis/rule_effects.json`（动作差异、终局结构）
  - `phase11/analysis/top2_loss_causes.log`、`top2_trades.log`、`top2_loss_details.log`
  - `phase11/analysis/material_losses.log`、`material_total_check.log`
- 上一轮报告：`phase11/REPORT.md`
