# Phase 2：逐局复盘、战术理论与针对性补丁

**接续 [report.md](report.md) 的深化研究** · 2026-12-23 · 同一 RTX 2060 本地环境

> **这一轮做了什么：** 把 phase-1 的 180 场 LLM 对局逐 ply 重放（真值只用于事后诊断），量化每一种“怎么输”；结合旧式强 Stratego bot 的源码与 v1 评分器公式，提出 7 条机制假设（H1–H7）；实现 6-feature 的 `HeuristicV2Agent`、单因子消融、`safety` 权重的全量验证，以及 2-ply PIMC 浅搜索 `SearchAgent`；最后在**崭新的 20-pair 留出集**上比较 v1 基线与候选补丁。
>
> **一句话结论：** 这一轮让我们第一次说清楚了输棋的机制（高子盲攻未知、旗的 Bomb/Miner 防守空洞、领先不会收尾、1-ply 评分天花板），也找到了若干弱信号补丁，但**没有发现能稳定把 score 提到 50% 附近的补丁**；仍远未战胜 Ataraxos。最强的探索性信号是 openbook 上的 2-ply search，需要更多样本确认。

---

## 0. 先修 phase-1 的一个标签 bug（重要）

phase-2 重放发现了官方 `pyengine/core/env.py::termination_reason` 的一个 bool/uint8 位运算 bug：

```python
is_flag_capture = is_newly_terminal & flag_captured & is_non_zero_reward
# 当 flag_captured == 2（蓝方/player 1 偷旗）时：1 & 2 == 0 → 被归为 wipe_out
```

因此 phase-1 JSONL 的 `termination` 字段把**所有 P1 偷旗**记成了 `wipe_out`。按“最后一步是否走到 FLAG”重标后：

| 条件 | 原 recorded flag/wipe | **重标后 flag/wipe/battle_timeout** |
|---|---:|---:|
| llm_generic | 13 / 47 | **32 / 28 / 0** |
| llm_openbook | 16 / 42 | **31 / 27 / 2** |
| llm_heuristic_oracle | 21 / 39 | **35 / 25 / 0** |
| 合计 | 50 / 128 / 2 | **98 / 80 / 2** |

**48/180 局被重标。全部 17 场胜利都是 flag capture；80 场 wipe_out 全部是败局。** 对手 81 次偷旗中 **70 次（86.4%）由 MINER 完成**；我方 17 次偷旗由 COLONEL 11、GENERAL 3、MINER 2、MARSHAL 1 完成。

我们已经修正 [report.md](report.md) `5.2 的相应段落；自动生成的 [experiments/analysis/final_report.md](experiments/analysis/final_report.md) 的 termination 列仍是 recorded 原值，**请以 [loss_diagnostics.md](phase2/analysis/loss_diagnostics.md) `1.3 的修正表为准**。这是一个官方 env 的诊断标签 bug，不是对局结果出错（outcome 全部正确）。

---

## 1. 逐局重放的校验与规模

- 重放 180 局：`outcome`、`plies`、`termination` 全部与 JSONL 一致（180/180）。
- 每次决策比对公开可见性字段：797,279 次检查 0 mismatch。
- oracle 条件 11,218 个决策的 oracle-regret 全为 0 → 证明重放/评分器实现对齐。
- 32,631 个 challenger 决策、约 63k plies、8,687 次战斗事件全部入表。
- 真值仅用于事后诊断；所有 agent 仍只读公开 infostate。详见 [phase2/scripts/replay_analysis.py](phase2/scripts/replay_analysis.py)、[loss_metrics.json](phase2/analysis/loss_metrics.json)。

---

## 2. 失败机制：数据说是什么在杀死我们

### 2.1 总览（phase-1 重标后）

| 条件 | W–D–L | score | 平均 plies | 最终 material diff | 我方 Major+ 损失/局 | 对方 Major+ 损失/局 |
|---|---:|---:|---:|---:|---:|---:|
| generic | 3–0–57 | .050 | 350 | −33.3 | 5.98 | 3.10 |
| openbook | 7–2–51 | .133 | 364 | −19.6 | 5.45 | 4.22 |
| oracle（仅上界） | 7–0–53 | .117 | 374 | −19.0 | 5.60 | 4.23 |

（material 不含 FLAG：FLAG 作为终局目标单独计分；双方开局各 **142.0**——这是非 FLAG 12 种棋的 DEFAULT_MATERIAL 之和；loss_metrics.meta 里的 “53.0” 是笔误。）

Material 轨迹（按 ply 平均 diff）显示：generic 前 50 手大致打平，100 手 −5.9，150 手 −14.1；openbook 100 手仍 +2.5，150 手转 −2.1。**不是开局崩，是 100–150 手间被慢慢磨死。**

![Loss anatomy](phase2/figures/loss_anatomy.png)

### 2.2 头号机制：generic 用高价值子盲攻 hidden（H1）

- 359 次 Major+ 损失中 **163 次（45.4%）来自我方主动攻击 hidden target**；own_attack_visible 58 次；对手攻来 138 次。
- 其中 74 次是未知 BOMB（hidden 真值 BOMB 被攻 133 次 → 127 次死）；还有 attacked_stronger 54、tie 35。
- **Marshal 54 次失中 39 次是我方走子（21 hidden + 18 visible）**；General 47 次失中 34 次（24 + 10）。
- hidden 攻击按真值：BOMB 133 攻 → 127 死；敌方 MARSHAL 27 攻 → 24 死；GENERAL 36 攻 → 32 死。
- 例：generic p0005_A 第 15 ply 被 hidden SPY 杀 visible Marshal；generic p0016_B 第 73 ply Marshal→hidden BOMB（−11），第147 ply General→hidden MARSHAL（−9），第155 ply Major→hidden COLONEL（−5.5）。
- 攻击账本：generic 对 hidden 总攻 1155 次（win 491 / tie 135 / **loss 526**），对 visible 463 次（loss 143）。总体上 **hidden 攻击损失率 45.5%**，visible 30.9%。

**解读**：v1 的 attack EV 是风险中性的，且 hidden 目标的 `p(flag)=5%` 尾巴会被 `FLAG=100` 放大，使“盲撞后排”看起来是正 EV（强 bot 报告合成的 S1/S2 示例：Marshal 打 hidden 得 5.97，即使 p_loss~24%）。此外 v1 的 safety 只算邻格可以杀/平自己的概率（0.5×），**不单独惩罚这一击本身输掉 11 分**。

### 2.3 二号机制：旗防被 MINER 吃穿（H2）

- 对手 81 次偷旗，**70 次（86.4%）是 MINER**；我方 17 次偷旗也 17/17 是 flag capture。
- openbook p0016_B 在 **final material +17.5** 时仍输：对手 MINER 沿 9 列 59→69→79→89（吃 BOMB）→99（FLAG），期间我方没有任何棋子能杀到它。该局 46 个我方决策的最大 oracle regret 只有 0.39，blunder 0 —— 信息/一步决策已接近完美，仍输。
- generic p0005_A 同样：t101–111 对手 MINER 沿 69→…→19（吃 BOMB）→9（FLAG）；我方在下半盘只走了 Major 1↔2 / Miner 27↔28。
- 原因：v1 `defense` 权重仅 0.15，且只对“与旗相邻”的己方格给分；没有“敌方 MINER 距旗 2–4 格且有路”的威胁场，也不强制保留一个可动守卫。炸弹线天然会被一只 MINER 吃穿。

### 2.4 三号机制：领先不会收尾（H7）；1-ply 评分天花板（H4）

- generic：37/60 局曾领先 ≥+5，只有 1 胜；19/60 曾 ≥+10，也只有 1 胜。openbook：46/60 曾 ≥+5，仅 5 胜。
- 17 场胜利平均 136 plies（全部 flag capture）；失败平均 383 plies。胜利靠早期偷旗，失败是“领先被磨掉”。
- **oracle 条件 mean oracle-regret 恒 0（11,218 决策），也只有 7–0–53。** openbook 的 mean regret 0.023、blunder>2 0.34%——几乎等于 oracle，但仍只有 13.3%。→ **信息/一步决策已不是瓶颈，1-ply 评分本身是天花板；需要搜索/更深的评估。**
- own_attack_visible 高损里几乎全是同级 tie（generic 55/58、openbook 79/81、oracle 78/80）——明知同级仍用高子 1 换 1。tie 的材料 EV=0，但消耗了仅有的高子；领先时尤其负。
- “walked into danger” 在三个条件均约 7%（oracle 7.01%）→ 静态 safety 对多步后续/对手应手不敏感。
- 此外“missed flag capture”全为 0（17 次可用全吃，即 17 胜）；不是漏吃子，而是造不出/守不住机会。

### 2.5 一个对照：openbook 到底修好了什么

openbook−generic（60 对配对）：final material diff **+13.7 [9.2, 18.4]**；mean oracle regret −0.648；blunder>2 −11.95pp；hidden attack loss −6.42 次/局（45.5% → 15.2%）；own-attack-hidden 高损 163 → 53。  
但 openbook 的 327 次 Major+ 损失里，**193 次（59%）已是对手攻来**；且 own_attack_visible 的 81 次里 79 次是 tie。**信息修好之后，下一步瓶颈是搜索/防守/交易纪律。**

### 2.6 三个代表性 case（详见 [loss_diagnostics.md](phase2/analysis/loss_diagnostics.md) §7）

| 案例 | 结局 | 关键过程 |
|---|---|---|
| generic p0005_A，112 plies，P0 | 实际 flag_capture 败 | +12.5 领先后 t15 被 hidden SPY 杀 visible Marshal（−11）；随后盲攻送子；t101–111 对手 MINER 沿列吃 BOMB 到 FLAG，我方还在 Major 1↔2 |
| generic p0016_B，171 plies，P1 | 败 | 前70手±1；t73 Marshal→hidden BOMB（−11），t147 General→hidden MARSHAL（−9），t155 Major→hidden COLONEL（−5.5） |
| openbook p0016_B，93 plies，P1 | 胜→败，final +17.5 | 46 决策 max regret 0.39、blunder 0；t84–92 对手 MINER 59→69→79→89→99，旗旁只剩炸弹，无人可杀 |

---

## 3. 旧式强 bot 给我们的理论镜子

[strong_bot_lessons.md](phase2/analysis/strong_bot_lessons.md) 从 2012 Stratego Evaluator 的 agents 与 Demon of Ignorance 源码中提取了经验：

- **它们大多是精工 1-ply 评估器，不是搜索器**；唯一真搜索 Demon of Ignorance 用 iterative deepening + αβ + TT + quiescence，1 s ≈ 6 ply，DeepNash 800 局下非失利率 2.9% 仍是传统 bot 最高。AI 的护城河是评估（stealth、疑似 rank、bluff、flag-bomb 结构、计划），不是深度本身。
- **未知目标纪律**：Peternlewis 的 `IsLowlyRank`、Hunter 的 `scaleFactor` 会按 attacker 等级显式降低对未动未知的试探；Demon 的 `riskOfLoss`、`stealthValue` 把高阶子的风险/隐身价值算进估值。v1 的 reveal 只有 0.04×11=0.44 分，远不够。
- **回吃/交换**：v1 的 safety=0.5 只抵一半邻格回吃；强 bot 的 quiescence 或 recapture-aware 评估会把回吃算作真实损失（我们 v2 的 safety_prob 1.0 就是这一思路）。
- **动态价值**：Demon 用指数层级（6400→60），并把 stealth / suspected rank / flag-bomb structure 放进值；v1 只有线性 material，只有 SPY/MINER 两个动态开关。
- **不要复制旧 bot 的规则变体**：2012 评测允许重复等，和官方 env 的 two-square + continuous chasing 不同；我们只用其设计思想，不搬运代码。

---

## 4. 针对性补丁：实现了什么，屏幕结果如何

### 4.1 v2 特性套件（6 features）

[study/agents/heuristic_v2.py](study/agents/heuristic_v2.py)（新文件，v1 未动）加入了：`flag_prior_strong`（从公开 setup 统计重标 FLAG 后排行）、`advance_cap`（Scout 长跳的 advance 封顶 1 格）、`safety_prob`（P(≥1 邻格 killer)×1.0）、`reach_threat`（Scout 线视）、`bfs_flag_distance`、`tie_break`；以及可选 `risk`（hidden 攻击 −p_loss·V）、`risk_high`、`bomb_risk`、`reveal=0.10`。`feature_preset="v1"` 可逐位复现 v1（25 个测试，WSL 全套 153 tests OK，FakeEnv 禁止 truth 访问）。

**屏幕（phase-1 pairs 0–9，即 20 局/条件；v1 generic=1W，v1 openbook=3W）**

| 配置 | W–D–L | 备注 |
|---|---:|---|
| v1 generic（基准） | 1–0–19 | p0007_B |
| v1 + safety=1.0（count 版） | **2–0–18** | p0007_A + p0007_B |
| v1 + safety_prob（1.0） | 2–0–18 | 同上，两个胜局 |
| v1 + safety1 + reach_threat | 1–0–19 | 无增益 |
| v1 + safety1 + advance_cap | 1–0–19 | 无增益 |
| v1 + safety1 + bfs_flag_distance | 1–0–19 | 无增益 |
| v1 + advance_cap 或 tie_break | 1–0–19 | 中性 |
| v1 + risk=1.0 only | 0–0–20 | 负信号 |
| v1 + flag_prior_strong only | 0–0–20 | 负信号 |
| v2core（6 feat，risk=0）generic / openbook | 0–0–20 / 1–0–19 | 不如 v1 |
| v2 默认（risk=1,reveal=.10）generic / openbook | 0–0–20 / 0–0–20 | 太保守 |
| v1 safety1 openbook | 1–1–18 | 比 v1 openbook 3W 差 |
| SearchAgent(generic), 8 worlds ×6 top-k | 0–0–20 | 不如 v1 generic 1W |
| **SearchAgent(openbook), 8×6** | **3–2–15** | score .200 vs v1 openbook .150；唯一正向 search 信号 |

**全 30 对验证 v1+safety1 generic**：pairs0–9 2W；pairs10–19 1W；pairs20–29 0W1D；合计 **3W1D56L，score .058** vs v1 generic 3W0D57L（.050）。**差距只有 +0.8pp，远不能称为确定提升**。所以它只是“弱正向信号”，不是成功的补丁。

---

## 5. 新留出集 final2：两个“正面信号”都没有复现

**设计**：在候选代码冻结之后生成的新 20-pair / 40-game 条件集（seed `224203020566978968`，scenario hash `fdbc77a3…`；[design.json](phase2/final2/design.json)、[freeze_manifest.json](phase2/freeze_manifest.json)）。四个条件各 40 局：v1_generic、v1_safety1、v1_openbook、search_openbook；同场景/同 per-(pair,color) 种子、配对换色。160 局 0 error。完整统计：[phase2/final2/report.md](phase2/final2/report.md)。

### 5.1 结果

| 条件（各 40 局，20 对） | W–D–L | score | pair-bootstrap 95% CI | Wilson 95% CI (W vs 非W) |
|---|---:|---:|---|---|
| v1_generic（基准） | 1–0–39 | .025 | [.000, .075] | [.004, .129] |
| v1_safety1（候选） | 0–0–40 | .000 | [.000, .000] | [.000, .088] |
| v1_openbook（基准） | 11–1–28 | .287 | [.150, .438] | [.161, .428] |
| search_openbook（候选） | 8–1–31 | .212 | [.075, .350] | [.105, .348] |

**配对比较（同 20 对）**

| A − B | Δscore | paired bootstrap 95% CI | sign-flip p (2-sided) |
|---|---:|---|---:|
| v1_safety1 − v1_generic | −0.025 | [−0.075, 0.000] | 1.000 |
| search_openbook − v1_openbook | −0.075 | [−0.225, 0.050] | 0.422 |
| v1_openbook − v1_generic | **+0.262** | **[+0.125, +0.412]** | **0.0039** |

**读法**：
- **safety1 失败**：phase-1 30 对 3W1D56L（.058）vs baseline 3W（.050）本来只是很弱的正向；fresh final2 上 0W/40，比 v1_generic 的 1W/40 还差。不能把 safety1 当成有效补丁。
- **search_openbook 失败**：phase-1 screen 3W2D/20（.20）vs v1 openbook 3W/20（.15）是正向；fresh final2 上 **21.2% vs openbook 28.7%**，差 −7.5pp（CI 跨 0，p=.42）。它没有复现“提升”，更不能说超过 openbook。
- **唯一稳健的仍是 openbook**：final2 上 v1_openbook − v1_generic = +26.2pp（CI 12.5–41.2pp，p=.0039）。这个差距比任何新补丁的候选信号都大——**对手建模/信念带来的信息优势是真正的大杠杆**；但它来自 phase-1 已经发现的公开 setup 池（T2），不是这一轮的新程序补丁。
- **巨大的场景集方差**：v1_openbook 在 phase-1 30 对是 13.3%，在 final2 20 对是 28.7%；两者合计 100 局（60+40）为 18W3D79L = **19.5% score**。v1_generic 合计 4W0D96L = 4.0%。这说明“30 对样本的绝对 score”本身很不稳定（setup 抽样方差大）；以后比较必须 pair 配对、不只看单集数字。我们先前的 95% CI 也低估了这种 setup 层面的波动。
- **fresh 数据没有给出新的有效补丁。** 这是本轮最重要的负面结论。

### 5.2 为什么没有“提高性能”

1. 我们的 v1 已经是一个可解释的 1-ply 评估器；单因子 patch 改变了一两个 term 的权重，但没改“缺少对手应手搜索”这个根本。
2. 说明里列出的 H2（Miner 旗防）、H3（tie 厌恶）、H7（领先保护动态权重）**还没有实现**；我们只验证了 H1 的若干 weight 形式（risk、safety）和 H4 的一个小规模 PIMC。H4 的 PIMC 又被 v1 的 openbook belief 和高方差评估拖累，最终没有超过 openbook。
3. 失败说明：**先要有更好的评估/搜索，再谈小权重微调**；把 material 差从 −40 改到 −24（v2 core）不等于会赢——它只让“输得好看”，没有转成 flag capture。
4. 这次真正解决的是**诊断**：我们知道下一版该做的是 H2（MINER 威胁/常驻守卫）、H3（同级 tie 厌恶）、H7（领先保护）、以及**真正的 belief-aware 2–4 ply 搜索**，而不是再调一个 safety 权重。

---

## 6. 结论：这轮到底提高了多少？

**严格说：没有把现有最强条件下的胜率可靠地提高。** 我们得到的最强合法条件仍是 openbook 信息模式（phase-1 .133；fresh final2 .287；合并 .195）；新补丁 safety1 与 search_openbook 在 fresh holdout 上都没有超过各自 baseline。v2 特征套件（6 features / risk=1）更差。

但本轮研究有明确的收获：

1. **修正了 phase-1 的终局结论**：98/180 是 flag_capture（不是 wipe_out 为主）；17 胜全为 flag capture；对手 81 次偷旗 70 次由 MINER 完成。
2. **给出了逐局可证伪的失败机制**：generic 的 163/359 高价值损失来自自己盲攻 hidden；openbook/oracle 的 high loss 59–63% 来自对手攻来；oracle 在 regret 恒 0 时仍 7–53 → 1-ply 评估是天花板；领先局只有极少数转化为胜利。
3. **把“theory/旧 bot”落到了可执行补丁上**：safety/risk/advance_cap/flag_prior/reach_threat/bfs/tie_break 全部作了单因子消融；2-ply PIMC 搜索原型可运行（~0.1 s/decision）并完成 20 局 vs Ataraxos 的正式评测。
4. **留下了明确的下一步**：H2 旗防（MINER 威胁场/常驻守卫）、H3 tie 厌恶、H7 领先保护、以及真正的 2–4 ply 搜索。这些问题比“再加几个权重”更根本。

**对“是否可能”的更新**：这一轮没有改变 phase-1 的答案（本轮仍远未战胜）；它把“为什么难”说得更具体了。若继续投入，最值得做的是用 H2/H3 加回、再做搜索/rollout 或者学习；继续手调 v1 的阈值、加几个 material 权重（v2 的 negative 结果已经说明）收益很低。

---

## 7. 限制

- 筛选集只用了 phase-1 的 pairs0–9（20 局/条件）与部分全 30 对；样本小、多重比较，多个“正向信号”在 fresh final2 上消失——这正是我们保留 fresh set 的原因，也说明 screen 结果不能当结论。
- final2 只有 20 对（40 局/条件）；CI 仍宽（openbook [.150,.438]）。方差大来自 1000 个 setup 池的 pairing 抽样；单个 30-pair 集的 score 可能离真实均值很远（phase-1 .133 vs final2 .287）。
- 对手仍只是 **Ataraxos-42400 EMA policy-only**（no search、无 belief、无 setup net search）；不是完整 2218 系统。setup 仍由官方 RL setup 池给出（T2）；openbook 使用公开 setup 池，不是一般防泄漏的 closed-book。
- 搜索原型只是 2-ply 的“对手最佳即时 material reply”，n_worlds=8/top_k=6，不是完整 PIMC/IS-MCTS；没有做 opponent-response 的 value/搜索树。search_weight=1.0 未调。
- H2/H3/H7 只有诊断和设计，**没有实现测试**；safety=1.0 是唯一被完整 30 对+20 对 fresh 验过的权重补丁，且结果失败。
- termination 字段仍有已知 env bug；本报告用重放修正。final2 的原始 recorded termination 也有同样问题，我们未对其做重标统计（但 outcome 与 score 不受影响）。time_seed 的 common random number 只是同 seed coupling，不是样本级配对。
- 这仍不是完整预注册研究；所有 p 值需当探索性。时间/算力有限；没测人类、没测 DeepNash、没做 self-play 训练（T3 不在本轮）。

---

## 8. 文件与复现

**主要产物**

- [report.md](report.md)（phase-1 主报告；已修正 §5.2 的 termination 描述并链接本报告）
- [loss_diagnostics.md](phase2/analysis/loss_diagnostics.md) — 逐局复盘、H1–H7、3 case studies（39KB）
- [loss_metrics.json](phase2/analysis/loss_metrics.json) / [decision_events.jsonl](phase2/analysis/decision_events.jsonl) / [combat_events.jsonl](phase2/analysis/combat_events.jsonl) / [material_trajectories.csv](phase2/analysis/material_trajectories.csv) / [per_game_summary.csv](phase2/analysis/per_game_summary.csv)
- [strong_bot_lessons.md](phase2/analysis/strong_bot_lessons.md) — 旧强 bot 评估/搜索经验（72KB）
- [heuristic_v2.py](study/agents/heuristic_v2.py)、[search_v2.py](study/agents/search_v2.py)、[run_phase2_eval.py](phase2/eval/run_phase2_eval.py)、[run_search_eval.py](phase2/search/run_search_eval.py)
- [phase2/patches/README.md](phase2/patches/README.md) — v2 设计、消融、negative results
- [phase2/final2/report.md](phase2/final2/report.md) — fresh holdout 全统计
- [phase2/figures/loss_anatomy.png](phase2/figures/loss_anatomy.png) — 三面板图：Major+ 损失来源 / material 轨迹 / 领先转化
- [phase2/freeze_manifest.json](phase2/freeze_manifest.json)、[phase2/final2/design.json](phase2/final2/design.json)、[experiments/scenarios/final2.json](experiments/scenarios/final2.json)

**复现**

```bash
# WSL, cwd=/mnt/e/project/双陆棋研究
python phase2/scripts/replay_analysis.py --workers 4 --out-dir phase2/analysis   # 180 games, ~4 min
python -m unittest discover -s study/tests -v                                  # 153 tests
# final2 (seed frozen): see phase2/final2/run_final2.sh
python -m study.analyze phase2/final2/results --compare v1_generic v1_safety1 --compare v1_openbook search_openbook ...
```

**关键数字**：final2 seed `224203020566978968`；scenario SHA-256 `fdbc77a3e16660b75c590a865e044e4f288271cdac74d645272b4d9007e11bf3`；候选冻结清单 [phase2/freeze_manifest.json](phase2/freeze_manifest.json)。`HeuristicV2Agent` 的 v1 preset 与冻结 v1 逐位一致（25 tests）。

---

**后续（2026-12-23 晚）：** [report_phase3.md](report_phase3.md) — 检验“对手太强/会换招”假说：Ataraxos 是固定 EMA 策略、不会跨局适应；直接对决中 safety1 对 v1 打平 (.500)，search_openbook 仅 .575 且不显著；safety1 的防守收益被进攻代价抵消。
