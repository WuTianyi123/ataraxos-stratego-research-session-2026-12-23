# Phase 2 损失诊断：LLM 启发式 vs Ataraxos 的失败机制

日期：2026-12-23 · 数据：experiments/results/final 的 180 局 LLM 对局（llm_generic / llm_openbook / llm_heuristic_oracle，各 60 局）
重放：phase2/scripts/replay_analysis.py（+ postprocess_metrics.py）· 指标：phase2/analysis/loss_metrics.json

> 真值（truth board）只用于事后分析，从不进入任何 agent。所有 “oracle score” 都是把真值 one-hot 交给同一个
> HeuristicAgent(mode="oracle") 评分结构得到的 **一步 hindsight（1-ply）** 量，不是搜索值，也不是对局价值。

## 0. 结论先行（TL;DR）

1. **重放 180/180 全部通过**：outcome、plies、termination 与 JSONL 全等；比对 797,279 个公开可见性字段 0 不一致；
   oracle 条件下的 11,218 个决策 oracle regret 恰好全为 0（评分器/重放正确性的强校验）。
2. **先纠一个 phase-1 的标签错误**：JSONL 的 termination 字段把 “蓝方/player 1 偷到旗” 记成 wipe_out。
   按最后一步是否真的走到 FLAG 修正后：**98 flag_capture / 80 wipe_out / 2 battle_timeout**（原记录 50/128/2）。
   48/180 局被重标。**全部 17 场胜利都是 flag capture；80 场 wipe_out 全部是败局。**
   因而是 **被偷旗**（81 次，其中 70 次是 MINER）而非 “打光可走子” 才是第一终局方式。
3. **generic 的头号失败机制是「高价值子自己盲攻 unknown」**：359 次 Major+ 损失中
   **163 次 (45.4%) 来自我方主动攻击隐藏格**（另有 58 次 own attack visible / 138 次对手攻来）。
   其中 **74 次是未知 BOMB**（attacked_bomb），此外 Colonel 36 / General 21 / Marshal 17 / Major 15。
   Marshal 54 次失中 39 次是我方自己走子（21 hidden + 18 visible）；General 47 次失中 34 次（24 + 10）。
   hidden 攻击按真值：BOMB 133 次仅 6 胜，127 次阵亡；MARSHAL 27 次 0 胜 24 负；GENERAL 36 次 0 胜 32 负。
4. **openbook 把「信息/一步决策」这一层几乎修好**：mean oracle regret 0.671 → 0.023，blunder>2 13.06% → 0.34%，
   hidden attack loss 45.5% → 15.2%，own-attack-hidden 高损 163 → 53，最终 material diff −33.3 → −19.6（配对 +13.7）。
   但它仍 51 负；**oracle 条件（regret 恒 0）也只有 7-0-53** —— 1-ply oracle 评分本身才是下一个天花板。
5. **信息不是全部：openbook/oracle 的主要高损变成 “对手攻来”**（193 / 211 次，占 59.0% / 62.8%）。
   同时三条件都有大量 **同级平换**（own_attack_visible 中 tie：generic 55/58、openbook 79/81、oracle 78/80）
   —— 即使知道全部真值，评分器仍然会拿高子去 1 换 1。
6. **旗防是结构性空洞**：对手 81 次偷旗中 **70 次 (86.4%) 由 MINER 完成**；且三个案例里旗旁只剩炸弹线，
   Miner 沿 9 列 59→69→79→89→99 一路吃穿。openbook p0016_B 在 **+17.5 material** 下被偷旗；
   generic p0005_A 在 +12.5 后 Marshal 被 Spy 偷，最后同一列被 Miner 吃旗。
7. **领先不会收尾**：generic 有 37/60 局曾领先 ≥+5（其中仅 1 胜）、19/60 曾 ≥+10（1 胜）；openbook 46/60 曾 ≥+5 仅 5 胜。
   平均 material 轨迹：generic 前 50 手约 −1，100 手 −5.9，150 手 −14.1；openbook 100 手仍 +2.5，150 手 −2.1。
8. 颜色：pooled P0 11-1-78 (score .128) 比 P1 6-1-83 (.072) 好；openbook/oracle 的 P0 优势明显（5W vs 2W），
   generic 相反（1W vs 2W，n 极小）。描述性结论，不构成因果。

## 1. 方法、定义与校验

### 1.1 重放

- 输入：experiments/results/final 下 6 个 llm_*_vs_ataraxos_s{0,1}.jsonl（agent ∈ {llm_generic, llm_openbook, llm_heuristic_oracle}，
  opponent = ataraxos_ema_policy），共 180 条、30 对 × 2 色。
- 每局：env.change_reset_behavior_to_random_initial_arrangement([[p0_setup],[p1_setup]]) → env.reset() →
  按记录顺序 apply_actions；不消耗 RNG（记录动作是确定的）。
- 逐 ply 读 truth board（read_truth_board，get_board_tensor view），并在 challenger 的每个决策点用
  states_from_env 取公开状态（与 agent 实际看到的一致）→ 重算 oracle belief 与 oracle score。
- **校验**：180/180 outcome、plies、termination 相等；公共可见性字段（public opp_hidden 与 truth visible 逐格对比）
  797,279 次检查 0 次不一致；oracle 条件 11,218 个决策的 oracle regret 全为 0。
- 规模：32,631 个 challenger 决策（generic 10,489；openbook 10,924；oracle 11,218）；约 63k plies。

### 1.2 口径（完整定义亦见 loss_metrics.json meta.definitions）

- **material**：heuristic 的 DEFAULT_MATERIAL 对非 FLAG 棋子求和（SPY 2, SCOUT 1.5, MINER 3.5, SERGEANT 2.5,
  LIEUTENANT 3.5, CAPTAIN 4.5, MAJOR 5.5, COLONEL 7, GENERAL 9, MARSHAL 11, BOMB 3；FLAG 不算材料，作为终局目标）。
  双方开局均为 53.0。material diff = challenger − opponent。
- **高价值子 (high)**：MAJOR, COLONEL, GENERAL, MARSHAL；**top-2**：GENERAL, MARSHAL。
- **oracle belief**：对公开隐藏格（state.hidden_cells）填 truth 的 one-hot 敌方类型；可见格仍用公开类型。
- **oracle score**：score_legal_actions(state, oracle_belief, legal_actions, effective_values(state), DEFAULT_WEIGHTS)
  —— 与 HeuristicAgent(mode="oracle") 的评分完全同构。**oracle regret** = max_a oracle_score(a) − oracle_score(实际选择)。
  它是 **一步 hindsight gap**（不是搜索价值；不模拟对手应手）。
- **blunder**：oracle regret > 2.0；**severe**：> 5.0（1 分 ≈ 1 个 material 单位；MAJOR=5.5）。
- **material regret** = max_a 即时 material delta(a) − 实际选择 delta（FLAG=100；>3.0 记为 mat_blunder）。
  注意：oracle 条件下该值也很大（343 次，3.06%）——它度量的是 “评分器为安全/推进而放弃的即时吃子”，**不是决策错误**。
- **missed flag capture**：存在合法动作一步吃真 FLAG 且实际没选（visible 版本：FLAG 已公开可见）。
- **winning attack**：true combat outcome 为 attacker win 的合法非 FLAG 攻击。**“missed winning attack” 不等于“免费吃子”**：
  很多 winning attack 会被反杀，或 oracle 评分认为别的走位更好（见 §5）。
- **walked into danger**：我方走完后，被移动的棋子在正交相邻格上有真值可杀/平它的敌子；
  **exposed_high_after**：我走完后，Major+ 中处于这种相邻威胁的个数（均值）。
  该定义只用**正交相邻**（与 heuristic safety 项一致），不含 Scout 长程。
- **first_high_loss_side**：谁先失去第一个 Major+（us / them / same / none）。
- **termination**：见 §1.3 修正。**recorded_termination** 保留 phase-1 JSONL 原值。

### 1.3 终止标签修正（重要，phase-1 报表需更新）

官方 env 的 termination_reason（repos/ataraxos/pyengine/core/env.py:296）为：

    is_flag_capture = is_newly_terminal & flag_captured & is_non_zero_reward
    is_wipe_out     = is_newly_terminal & ~flag_captured & is_non_zero_reward

其中 is_newly_terminal 是 torch.bool（True→1），flag_captured 是 uint8（1=红/pl0 偷到，2=蓝/pl1 偷到）。
**当 flag_captured==2 时 1 & 2 == 0**，于是 is_flag_capture 为 0，而 ~2=253 为真 → 被记为 wipe_out。
所以：**所有“蓝方/player 1 偷到旗”的局都被标成 wipe_out**。我们用重放得到的最后一步目标（是否 FLAG）修正：

| 条件 | 原 recorded flag / wipe / BT | 修正后 true flag / wipe / BT |
|---|---:|---:|
| generic | 13 / 47 / 0 | **32 / 28 / 0** |
| openbook | 16 / 42 / 2 | **31 / 27 / 2** |
| oracle | 21 / 39 / 0 | **35 / 25 / 0** |
| 合计 | 50 / 128 / 2 | **98 / 80 / 2** |

48/180 局被重新标记（全部是 flag_captured=2）。修正后：17 胜全部是 flag_capture（3+7+7），
80 场 wipe_out 全部是败局；败局中 flag capture 81 场 / wipe_out 80 场。
**phase-1 报告 §5.2 的 “终局方式：generic 47 wipe_out / 13 flag_capture” 等必须按上表更新。**

由终局动作看偷旗者：我方 17 次偷旗 = COLONEL 11、GENERAL 3、MINER 2、MARSHAL 1；
对手 81 次偷旗 = **MINER 70 (86.4%)**、SCOUT 5、MAJOR 3、GENERAL 1、COLONEL 1、CAPTAIN 1。

## 2. 条件总览

| 条件 | N | W–D–L | score | plies 均值 | true flag / wipe / BT | final diff 均值 ±SD（中位） | time-avg diff | max diff 均值 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| generic | 60 | 3–0–57 | .050 | 350 | 32 / 28 / 0 | −33.3 ± 14.1 (−34.0) | −14.7 | +8.2 |
| openbook | 60 | 7–2–51 | .133 | 364 | 31 / 27 / 2 | −19.6 ± 18.6 (−23.5) | −7.3 | +14.8 |
| oracle | 60 | 7–0–53 | .117 | 374 | 35 / 25 / 0 | −19.0 ± 21.1 (−24.0) | −7.3 | +15.6 |

（time-avg diff = 每局逐 ply material diff 的均值；max diff = 局内最大领先。oracle 是信息上界、非合法 agent。）

| 条件 | 我方高价值损失（每局） | 对方高价值损失 | first high 失: us / them / same / none | first top2 失: us / them / same / none | first high 均值/中位 ply | 失 Marshal 局数 | 失 General 局数 |
|---|---:|---:|---|---|---|---:|---:|
| generic | 359 (5.98) | 186 (3.10) | 33 / 15 / 11 / 1 | 34 / 2 / 20 / 4 | 45.2 / 38 | 54 | 47 |
| openbook | 327 (5.45) | 253 (4.22) | 25 / 21 / 13 / 1 | 16 / 7 / 28 / 9 | 51.2 / 42 | 38 | 43 |
| oracle | 336 (5.60) | 254 (4.23) | 29 / 17 / 14 / 0 | 19 / 4 / 28 / 9 | 54.2 / 51 | 39 | 44 |

另有 Colonel 失局数（us/them）generic 54/42、openbook 54/52、oracle 55/48；Major 失局数 59/50、57/54、58/54。

**Material 轨迹（按 ply 的平均 diff；括号为该 ply 仍存活的局数 n）**

| ply | generic | openbook | oracle |
|---:|---:|---:|---:|
| 10 | −0.8 (60) | −0.1 (60) | +0.4 (60) |
| 20 | −1.2 (60) | +0.3 (60) | +1.4 (60) |
| 30 | −1.0 (60) | +0.3 (60) | +2.6 (60) |
| 50 | −1.1 (60) | +1.4 (60) | +4.2 (60) |
| 100 | −5.9 (57) | +2.5 (54) | +2.1 (58) |
| 150 | −14.1 (56) | −2.1 (52) | −4.9 (55) |
| 200 | −20.6 (49) | −11.7 (51) | −10.4 (54) |
| 250 | −25.3 (47) | −18.4 (49) | −16.7 (50) |
| 300 | −28.5 (37) | −19.2 (39) | −20.7 (41) |

（后段 n 有存活者偏差：只统计还活到该 ply 的局。）generic 前 50 手大致持平，100 手后开始被拉开 —— 不是开局崩，
而是 **中盘被慢慢磨死**；openbook 撑到 100 手仍 +2.5，150 手转负。

**“一度领先但收不了尾”**

| 条件 | 曾 max diff ≥ +5 | 其中胜 | 曾 ≥ +10 | 其中胜 |
|---|---:|---:|---:|---:|
| generic | 37 / 60 | 1 | 19 / 60 | 1 |
| openbook | 46 / 60 | 5 | 41 / 60 | 4 |
| oracle | 53 / 60 | 6 | 38 / 60 | 5 |

## 3. 高价值损失从哪里来（核心表）

**3.1 按“谁发起”分类（我方 Major+ 损失；括号为占比）**

| 条件 | 合计 | 我方攻击 → hidden 目标 | 我方攻击 → visible 目标 | 对手攻来 |
|---|---:|---:|---:|---:|
| generic | 359 | **163 (45.4%)** | 58 (16.2%) | 138 (38.4%) |
| openbook | 327 | 53 (16.2%) | 81 (24.8%) | 193 (59.0%) |
| oracle | 336 | 45 (13.4%) | 80 (23.8%) | 211 (62.8%) |

**3.2 generic 按棋子类型 × 原因**

| 棋子 | 损失数 | 我方攻 hidden | 我方攻 visible | 对手攻来 |
|---|---:|---:|---:|---:|
| MARSHAL | 54 | 21 (38.9%) | 18 (33.3%) | 15 (27.8%) |
| GENERAL | 47 | 24 (51.1%) | 10 (21.3%) | 13 (27.7%) |
| COLONEL | 100 | 49 (49.0%) | 16 (16.0%) | 35 (35.0%) |
| MAJOR | 158 | 69 (43.7%) | 14 (8.9%) | 75 (47.5%) |

（openbook 对应：MARSHAL 38 = 5 / 22 / 11；GENERAL 43 = 2 / 19 / 22；COLONEL 101 = 17 / 25 / 59；MAJOR 145 = 29 / 15 / 101。
oracle：MARSHAL 39 = 4 / 26 / 9；GENERAL 44 = 4 / 19 / 21；COLONEL 101 = 11 / 24 / 66；MAJOR 152 = 26 / 11 / 115。）

**3.3 generic 高价值损失的细节**

| 高损类别 | n | 细节（次数） | hidden 目标真类型（次数） |
|---|---:|---|---|
| 我方攻 hidden（163） | 163 | attacked_bomb 74、attacked_stronger 54、tie 35 | BOMB 74、COLONEL 36、GENERAL 21、MARSHAL 17、MAJOR 15 |
| 我方攻 visible（58） | 58 | tie 55、attacked_stronger 2、attacked_bomb 1 | — |
| 对手攻来（138） | 138 | killed 115、killed_by_spy 14、tie 9 | 攻方类型：GENERAL 46、MARSHAL 44、COLONEL 31、SPY 14、MAJOR 3（其中 59 次攻方是隐藏子） |

- **炸弹/间谍**：全量 359 次高损中，attacked_bomb 75 次（20.9%）、killed_by_spy 14 次（全是 Marshal 被 Spy 杀）。
- **按类型看隐藏目标**：Marshal 的 hidden 攻击 21 次 = BOMB 18 + MARSHAL 3；General 24 = BOMB 17 + GENERAL 4 + MARSHAL 3；
  Colonel 49 = BOMB 23 + COLONEL 13 + MARSHAL 8 + GENERAL 5；Major 69 = COLONEL 23 + BOMB 16 + MAJOR 15 + GENERAL 12 + MARSHAL 3。
- **openbook / oracle 的 own_attack_visible 几乎全是 tie**（openbook 79/81；oracle 78/80）：即 “明知同级，仍用高子 1 换 1”。
  oracle 的 own_attack_hidden 45 次里也有 42 次 tie、3 次 attacked_bomb —— 没有信息问题后，剩下的高损变成 “平换 + 被对手先手吃”。

## 4. 攻击账本

**4.1 双方攻击次数与结果（非 FLAG 攻击的 W/T/L%；flag capture 单列）**

| 条件 | 我方攻击（每局） | 我方 hidden 攻击 W/T/L% | 我方 visible 攻击 W/T/L% | 对手攻击（每局） | 对手攻我 hidden W/T/L%（+flag） | 对手攻我 visible W/T/L% |
|---|---:|---|---|---:|---|---|
| generic | 1618 (27.0) | 1155: 42.5 / 11.7 / **45.5** | 463: 48.2 / 20.9 / 30.9 | 1182 (19.7) | 796: 58.5 / 3.4 / 38.1 (+29 flag) | 386: 87.3 / 2.3 / 10.4 |
| openbook | 1332 (22.2) | 930: 70.6 / 13.4 / **15.2** | 402: 41.3 / 29.1 / 29.6 | 1560 (26.0) | 989: 69.0 / 3.4 / 27.6 (+24) | 571: 87.2 / 4.7 / 8.1 |
| oracle | 1296 (21.6) | 877: 73.3 / 16.0 / **9.9** | 419: 45.8 / 27.9 / 26.3 | 1699 (28.3) | 1061: 68.4 / 2.4 / 29.1 (+28) | 638: 87.3 / 4.4 / 8.3 |

（W/T/L% 以该 hidden/visible 子集的全部攻击为分母，含 flag capture；如 generic 我方 hidden：491W + 135T + 526L + 3 flag = 1155。）
- 我方 hidden 攻击占比：generic 71.4%、openbook 69.8%、oracle 67.7% —— **我们绝大多数攻击是盲攻**。
- 对手攻击命中率极高：visible 目标 87% 胜；hidden 目标 58–69% 胜。我方攻击的 hidden 胜率在 generic 只有 42.5%。
- long-range 攻击（Scout，2 格以上）：我方 553 次、对手 536 次；我方 long-range 胜 11 次、0 flag；对手 long-range 胜 13 次、**3 flag**。
  高价值损失 **0/1022** 来自 long-range（Scout 杀不了高子），所以它主要是偷旗/侦察问题，不是高损来源。

**4.2 generic 的 hidden 攻击按真值目标（最刺眼的一行）**

| 目标真类型 | 攻击数 | W | T | L | 说明 |
|---|---:|---:|---:|---:|---|
| BOMB | 133 | 6 | 0 | 127 | 95.5% 阵亡（多为 Marshal/General/Colonel） |
| MARSHAL | 27 | 0 | 3 | 24 | 只有 Spy 能赢，但我们仍拿高子攻 |
| GENERAL | 36 | 0 | 4 | 32 | |
| COLONEL | 78 | 7 | 13 | 58 | |
| MAJOR | 116 | 11 | 15 | 90 | |
| CAPTAIN | 154 | 55 | 27 | 72 | |
| LIEUTENANT | 142 | 69 | 17 | 56 | |
| SERGEANT | 144 | 94 | 18 | 32 | |
| MINER | 124 | 90 | 4 | 30 | |
| SCOUT | 178 | 139 | 34 | 5 | |
| SPY | 20 | 20 | 0 | 0 | |
| FLAG | 3 | flag 3 | | | |

（openbook 的 BOMB 行：48 次 27W/21L；MARSHAL 7 次 2W/3T/2L；oracle 的 BOMB 48 次 30W/18L。）

## 5. 决策质量：oracle regret

**5.1 per-condition（每个 challenger 决策）**

| 条件 | 决策数 | regret 均值 | 中位 | p90 | p99 | max | 至少 1 次 regret % | blunder >2 n (%) | severe >5 n (%) | regret 总和/局 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| generic | 10,489 | 0.671 | 0 | 2.4 | 6.0 | 22.92 | 35.42% | 1370 (13.06%) | 187 (1.78%) | 117.4 |
| openbook | 10,924 | 0.023 | 0 | 0 | 1.15 | 6.08 | 1.67% | 37 (0.34%) | 3 (0.03%) | 4.2 |
| oracle | 11,218 | **0** | 0 | 0 | 0 | 0 | 0% | 0 | 0 | 0 |

- oracle 的 regret 恒 0 是构造性的（它就是对 oracle belief 取 argmax）→ 同时验证了重放与评分器。
- generic 的 regret 是长尾：top 20 全部是 generic 的决策，其中 **19/20 是「用高子攻击 hidden BOMB」**（chosen_target_type=11），
  最大 22.92（p0027_A ply164：Marshal 攻 hidden BOMB，mat regret 22.0）。
- **generic 1370 个 blunder 的构成**：chosen 是攻击 368 次（其中 304 次 chosen_mat_delta < 0、13 tie、51 win；354 次目标 hidden），
  chosen 是走位 1002 次；oracle 最优是攻击的只有 102 次 (7.4%，其中 best hidden 62)。→ **绝大多数 blunder 不是「漏吃子」，
  而是「打错/盲攻（送子）或走位比 oracle 差」。** 只有 61 个 blunder 属于 “有 winning attack 而没选”（see 5.2）。
- **mat_regret**（纯即时 material 差）：generic 0.283、openbook 0.411、oracle 0.312；mat_blunder>3：354 / 625 / 343。
  oracle 也有 3.06% → 表明 oracle 评分本身常为 safety/advance 放弃即时吃子。它 **不是** 决策错误的度量。

**5.2 机会与暴露**

| 条件 | flag capture 可用 | missed flag | winning attack 可用 | missed win attack（其中 regret>2） | visible win attack 可用 | missed visible（其中 regret>2） | walked into danger n (%) | 其中 high | exposed_high_after 均值 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| generic | 3 | **0** | 970 | 256 (61) | 268 | 45 (7) | 738 (7.03%) | 133 (1.27%) | 0.040 |
| openbook | 7 | **0** | 2217 | 1394 (5) | 334 | 168 (0) | 858 (7.85%) | 101 (0.92%) | 0.079 |
| oracle | 7 | **0** | 2244 | 1409 (0) | 297 | 105 (0) | 787 (7.01%) | 97 (0.86%) | 0.087 |

- **immediate flag capture 从未错过**：三条件合计 17 次可用，17 次都立即吃了（就是 17 场胜利）。generic 的 3 次就是它的 3 胜。
- “winning attack 可用却未选”很多（generic 256，openbook 1394），但其中能让 oracle score 后悔 >2 的只有 61 / 5 / 0；
  oracle 自己也有 1409 次 “未选的 winning attack”（regret 0）。→ **“有一步能赢的子” ≠ “免费吃子”**：多数 winning attack 会被
  反杀，或评分器认为别的走位/安全/推进更好。真正该吃而未吃的（missing a better-than-chosen 的 winning attack）极少。
- **walked into danger 三条件几乎相同（7.0–7.9%）**，oracle 也不例外 → 这不是信息不足，是评分器的 safety 项太弱/只能看相邻。
  exposed_high_after 反而 oracle 更高（0.087 vs generic 0.040），说明高子更积极上前、更常暴露。
- 我方 10,489 决策的 chosen 结果：走位 8,871、攻击 win 717、tie 232、loss 669（generic；openbook 9592/830/242/260；oracle 9922/842/257/197）。

## 6. 差异分析

### 6.1 胜 vs 负（三条件合并；17 胜 vs 161 负；2 和棋不计）

| 指标 | 胜 (17) | 负 (161) |
|---|---:|---:|
| plies 均值 | 136 | 383 |
| true termination | flag 17 / wipe 0 | flag 81 / wipe 80 |
| final material diff | +11.2 | −28.2 |
| 我方 high loss / 局 | 1.76 | 6.11 |
| 对方 high loss / 局 | 1.94 | 4.02 |
| first high: us / them / same / none | 9 / 3 / 3 / 2 | 78 / 48 / 35 / 0 |
| first top2: us / them / same / none | 0 / 0 / 4 / 13 | 68 / 12 / 72 / 9 |
| mean oracle regret | 0.04 | 0.24 |
| blunder >2 % | 0.52% | 4.54% |
| 我方 hidden 攻击 nonflag 胜率 | 77.1% | 59.4% |
| 我方 hidden 攻击 loss % | 11.7% | 26.8% |
| walked into danger % | 5.92% | 7.47% |
| attacked 次数/局 | 15.6 | 24.3 |
| 其中 hidden | 12.1 | 16.8 |

- 胜局短、且 **17/17 都是 flag capture**；13/17 胜局里双方都没失去 top-2（先偷旗结束）；负局里 68/161 先失 top-2、72 同时。
- 按 first top2 看胜率：先失 top2：0/80 胜；同时：4/76；都没失：13/22。这更多是「胜局结束早、没打到高子交换」的
  confounding，不能读作因果。
- 负局的 hidden 攻击 loss 是胜局的 2.3 倍；blunder 率 9 倍。**打法相同，只是胜局里 hidden 赌对了（或早早偷旗）。**

### 6.2 openbook vs generic（60 对配对；bootstrap 95% CI，5000 次，pair 重抽）

| 指标 | generic | openbook | 配对差（openbook − generic）[95% CI] |
|---|---:|---:|---:|
| score | .050 | .133 | +.083（phase-1 配对 CI [+.025,+.150]） |
| final material diff | −33.3 | −19.6 | **+13.7 [+9.2, +18.4]** |
| mean oracle regret | 0.671 | 0.023 | **−0.648 [−0.736, −0.564]** |
| regret 总和/局 | 117.4 | 4.2 | **−113.2 [−136.2, −94.5]** |
| blunder >2 rate | 13.06% | 0.34% | **−11.95pp [−14.31, −9.75]** |
| 我方 high loss / 局 | 5.98 | 5.45 | −0.53 [−1.05, −0.03] |
| 对方 high loss / 局 | 3.10 | 4.22 | +1.12 [+0.67, +1.57] |
| 我方 hidden 攻击 loss / 局 | 8.77 | 2.35 | **−6.42 [−7.08, −5.73]** |
| plies | 349.9 | 364.3 | +14.4 [−31.4, +59.4] |

- 胜负转移（generic→openbook，同一 game）：−1→−1 51 局、−1→0 2 局、−1→1 4 局、1→1 3 局。无回退。
- 机制：openbook 的公开 setup 池过滤很快把候选收到 1（本报告 probe 复核：p0005_A ply14 / p0016_B ply73 等
  关键局面 n_kept=1，belief 已精确到 1.0）。所以它的 regret 几乎为 0，行为 ≈ oracle 条件；
  own_attack_hidden 高损 163→53，attacked_bomb 75→5。
- **openbook 仍然输的 51 局，主要高损变成对手攻来（193/327，59%）**，以及 own_attack_visible tie（79/81）。它把「信息层」
  修到了 oracle 水平，但 **oracle 也只有 7-0-53**。→ 信息/一步 argmax 不是终极瓶颈。

### 6.3 颜色（challenger_color 0 = 红/pl0 先手；1 = 蓝/pl1）

| 分组 | P0 | P1 |
|---|---:|---:|
| pooled（90 局/色） | 11–1–78, score .128 | 6–1–83, .072 |
| generic | 1–0–29, .033 | 2–0–28, .067 |
| openbook | 5–1–24, .183 | 2–1–27, .083 |
| oracle | 5–0–25, .167 | 2–0–28, .067 |

（final diff 均值：generic P0 −31.8 / P1 −34.8；openbook −17.8 / −21.4；oracle −17.3 / −20.6。
mean regret：generic P0 .58 / P1 .77；openbook .02 / .03。）
P0 整体明显好（11 胜 vs 6 胜），但这主要来自 openbook/oracle 的 P0（各 5 胜）；generic 反而 P1 略好。
每格 n=30，color 与 setup/对局走向 confounded（每对的 A/B 局颜色互换），**只能作描述，不能当因果**。

## 7. Case studies

### 7.1 generic p0005_A — 112 plies；P0（红）；修正终局 flag_capture；final diff −24.0

**过程**（diff = 我方−对方；省略走位，列战斗/关键）：
t0 侦察兵盲攻 MINER 死 (−1.5)；t2 平；t6 Marshal 攻 hidden CAPTAIN 胜 +4.5；t8 Major 攻 visible MINER +3.5；
t12 Marshal 攻 hidden MINER +3.5；t14 **Marshal 攻 hidden SERGEANT +2.5 → 领先 +12.5**。
t15 **对手 hidden SPY 杀我 Marshal（刚攻击过、已 visible）−11 → +1.5**。
t19 对手 Scout 撞我 Sergeant 死 (+1.5)；t28 我 Captain 盲攻 hidden GENERAL 死 (−4.5)；t30 Scout 盲攻 hidden LIEUTENANT 死；
t31 我 hidden Colonel 被对手 GENERAL 杀 (−7)；t40 Lieutenant 盲攻 hidden CAPTAIN 死 (−3.5)；
t56 Miner 吃 visible SPY (+2)；t67 我 hidden Major 被对手 COLONEL 杀 (−5.5)；t71 对手 Scout 撞我 BOMB 死 (+1.5)；
t81 GENERAL 杀我 MINER；t99 GENERAL 杀我 SPY；t109 对手 MINER 吃我 BOMB（19 格）；**t111 同一 MINER 19→9 吃 FLAG**。
最后 11 步：对手 MINER 101:69→59、103:59→49、105:49→39、107:39→29、109:29→19(吃 BOMB)、111:19→9(FLAG)；
我方插在中间的走子只有 MAJOR 1↔2（100/102/104/110）和 MINER 27↔28（106/108），**没有任何一步去挡/杀这个 Miner**。

**诊断**：把一把好牌打输。我们靠 Marshal 前三轮攻击拿到 +12.5（t14）。但 Marshal 攻击后公开可见（reveal 代价只在
评分里 0.04×value），t15 被隐藏 Spy 一刀 −11。之后用 Captain/Lieutenant 盲攻 GENERAL 等继续送子。
最后阶段旗旁只剩一个 BOMB，被对手 Miner 沿 9 列吃穿。
决策质量：56 决策，mean regret 0.696，9 次 blunder>2（16.1%），最大 12.4 在 ply14（选 Marshal→hidden SERGEANT +2.5
而不是 oracle 的 hidden COLONEL +7）；ply28 的盲攻 GENERAL 也 regret 2.43。t100–110 的走位 regret 0–2.4，**没有一步能
防住已到 19 格的 Miner** —— 防线在更早就空了。

### 7.2 generic p0016_B — 171 plies；P1（蓝）；flag_capture；final diff −31.5

**过程**：t1 侦察兵盲攻 CAPTAIN 死；t3 平；t13 Major 与 hidden Major 平（双方各失 Major，first high=same）。
t22 对手 Scout 撞 Marshal 死；t27 我 Spy 盲攻 Scout 死；t33 General 攻 visible Captain 胜（+4.5，diff +4）；
t41 Sergeant 盲攻 hidden Colonel 死；t59 Captain 平；t60 对手 Sergeant 撞 BOMB 死 (+2.5)；t64 对手 Colonel 杀我 Lieutenant (−3.5)；
**t73 我 Marshal 34→33 盲攻 hidden BOMB 死（−11，diff −10.5；oracle regret 11.0，oracle 最优=走位；当时 generic 对 66 格的
belief：SCOUT/MINER 各 18%、BOMB 9.45%、FLAG 0.75%）**。
t87/t93 Major 吃 hidden MINER/LIEUTENANT +3.5+3.5；t105/107 General 吃 2 子（+5）；t108 对手 Spy 撞 General 死（+2）；
t116/t126 对手 GENERAL 连续吃我 MINER/CAPTAIN；**t147 我 General 盲攻 hidden MARSHAL 死（−9，regret 9.0）**；
t148/t168 对手 MINER 吃 BOMB；**t155 Major 盲攻 hidden COLONEL 死（−5.5，regret 5.15）**；t163 Lieutenant 盲攻 Major 死；
**t170 对手 MINER 89→99 吃 FLAG**（164:59→69、166:69→79、168:79→89 吃 BOMB、170:89→99）。

**诊断**：把比分保持在 ±1 直到 ply 70 左右，然后被 **三次 high-value 盲攻**（Marshal→BOMB、General→MARSHAL、
Major→COLONEL）直接打穿：−11 + −9 + −5.5 = −25.5。top regret 全在这几步（11.0、9.0、5.15、3.64、4.0）。
本局我方 hidden 攻击 15 次仅 4W/3T/8L。对手只失 1 个 Major；我方失 4 个 high。终局同样是被 MINER 沿 9 列吃旗，
但那时 −31.5 已是垃圾时间。

### 7.3 openbook p0016_B — 93 plies；P1（蓝）；flag_capture；**final diff +17.5**

**过程**：t8 对手 Captain 撞我 Major 死 (+4.5) → +3；t41 Major→hidden MINER +3.5；t45 Major→hidden LIEUTENANT +3.5；
t51 **Marshal→hidden GENERAL +9**（belief 精确 GENERAL=1.0）；t60 已 +18.5；t65 Colonel 平（both）；
t80 对手 Marshal 杀我 Lieutenant；t84 对手 **MINER 59→69 吃 BOMB**（开始）；t87 Marshal→SCOUT +1.5；
t88 对手 MINER 69→79；t89 我 Marshal 24→14 吃另一只 MINER（+3.5，regret 0）；t90 对手 MINER 79→89 吃 BOMB；
t91 我 Marshal 14→13 吃 CAPTAIN（+4.5，regret 0）；**t92 对手 MINER 89→99 吃 FLAG**。

**诊断**：**全报告最刺眼的“赢了子力、输了棋”**。我方 93 手 final +17.5，对手 81 次偷旗中这一局是典型。
本局 openbook 决策 46 个，mean regret 0.02，最大 0.39，blunder 0 —— 每一步都是 oracle-score 最优（包括 t89/t91 的
抓子）。高损 3 个：t17/t47 Major 平、t65 Colonel 平（都是 tie）。
但旗子 99 周围能动的守卫为 0：炸弹 98、89、69 依次被同一只 MINER 吃掉；从 t84 到 t92，我们没有任何可攻到 Miner
的棋子（t89 之后 Miner 在 79：69 是 BOMB、78 是敌方 Marshal、88 空；到 89 后邻格 79/88 空、98 BOMB、99 FLAG）。
实际失守点更早：t84 之前旗旁就只有炸弹。**信息满分、即时决策满分，仍因“旗防结构”输掉。**

### 7.4 对照：两场 generic 胜局

- **p0007_B（60 plies，P1 蓝，flag_capture，final +25）**：开局 t5 Captain 吃 MINER +3.5；t19 Major 吃 CAPTAIN；
  t33–t57 **Colonel 连续吃 CAPTAIN/SCOUT/LIEUTENANT/SPY/LIEUTENANT/MINER**（+4.5+1.5+3.5+2+3.5+3.5），
  一路走到 t59 **COLONEL 12→2 吃 FLAG** → 胜。双方无 high 损失，全场只 12 次攻击（hidden 12: 8W 2T 1L）。
  → 一旦我方一个高子链式吃子成功，很快就 flag capture 结束；胜局短（60）。
- **p0014_A（97 plies，P0 红，flag_capture，final +2.5）**：t19 Major 被对手 Colonel 杀，长期落后（t90 仍 −6.5）；
  但 t90–96 **GENERAL 55→65→75（吃 MAJOR +5.5）→85（吃 MINER +3.5）→95 吃 FLAG**，四步翻盘。
  → 胜局也常依赖 “一个高子末段连吃 + 偷旗”，而不是 material 全面占优。

## 8. 可操作假设（按可操作性排序；观察 vs 推测）

> 标注：**【观察】** = 本次重放直接统计；**【推测】** = 机制解释/建议，需要 heuristic_v2 实测验证。
> 建议的权重均在 study/agents/heuristic.py 的 DEFAULT_WEIGHTS 数值范围内调（material 1.0, terminal 500,
> info .25, reveal .04, advance 1.2, safety .5, defense .15）。

### H1（最高优先）禁止/重罚「高价值子主动攻击 hidden target」，并给 BOMB 风险单独定价
- **【观察】** generic 359 次 Major+ 失中 163 次（45.4%）来自 own attack hidden；其中 attacked_bomb 74、
  attacked_stronger 54、tie 35。hidden 目标真值 BOMB 133 攻→127 死；MARSHAL 27→24 死；GENERAL 36→32 死。
  Marshal 54 失中 21 次 hidden（18 BOMB），General 47 失中 24 次 hidden（17 BOMB）。
  top 20 regret 决策中 19 个是 “高子攻 hidden BOMB”；最大 22.92。
- **【推测】** 线性 attack_ev 没有惩罚「一击输掉 9–11 分」的尾部；p(flag)×100 的期望贡献会把小概率旗子放大成正 EV
  （例如 p0016_B ply73：p(flag)=0.75%、p(BOMB)=9.45%，仍被选）。safety 只惩罚邻格威胁，不惩罚“这一击自身”的风险。
- **补丁**：(a) 对 attacker ∈ {GENERAL, MARSHAL} 且目标 hidden：要求 p_win ≥ 0.8 / p_loss ≤ 0.05 的 hard gate，
  或加 −λ_risk · V(attacker) · p_loss（λ_risk 1–3）；(b) bomb_tax: 目标 hidden 且 attacker≠MINER 时
  额外 −β·p_bomb·V(attacker)（β 1–2）；(c) 把 hidden 目标的 flag EV 折扣（如 p_flag 平方 / 仅 p_flag>0.3 才用 100），
  并让 flag 攻击优先用低值子/已确认路径；(d) 先用 Scout/Miner 探测，info 权重只对低值 attacker 生效。
- **验证**：用 heuristic_v2 重跑同 180 局，看 own_attack_hidden 高损、BOMB 攻死数、mean oracle regret 是否下降；
  同时检查胜局数不下降；若 oracle regret 下降而胜率不动 → H4。

### H2 旗防：把「对手 MINER 逼近旗」变成显式、加权的威胁项，并常驻一名可动守卫
- **【观察】** 修正后 98 次 flag capture；对手 81 次中 70 次（86.4%）由 MINER 完成；17 场胜利也 17/17 靠 flag capture。
  openbook p0016_B 在 +17.5 时被 MINER 沿 9 列 59→69→79→89→99（吃 3 个 BOMB 后吃旗），期间我方没有任何棋子能碰到它。
  generic p0005_A 的 MINER 走 69→59→…→19(BOMB)→9(FLAG)；中间我方只走了 MAJOR 1↔2、MINER 27↔28。
  defense 权重仅 0.15、只看“与旗相邻”；KILL_MATRIX 威胁只看相邻。
- **【推测】** 现有评估完全没有 “距旗 2–4 格、且有 path 的敌方 MINER” 概念；炸弹线会被一只 MINER 吃穿。
- **补丁**：(a) 加 flag_threat：用敌方 belief 的 p(MINER) × 到己方 FLAG 的 Manhattan 距离（≤4）做惩罚，
  权重 0.5–1.5（大于当前 defense .15）；(b) defense 提升至 0.5–1.0，并加入“旗 1–2 格内至少 1 个可动子（非 BOMB/FLAG）”
  的 hard bonus/penalty；(c) 对已知所在 Miner 在旗 2 格内：加 must_attack/2-ply 检查；(d) 旗位不要只用一排 BOMB 守，
  flag 旁保留 Scout/Miner 能追矿工。
- **验证**：flag_capture 败局数（81）↓；被 MINER 偷旗数（70）↓；openbook 的 +17.5 局不再发生。

### H3 同归于尽的 tie 厌恶：不要用 Marshal/General 去平换同级的子
- **【观察】** own_attack_visible 高损里几乎全是 tie：generic 55/58、openbook 79/81、oracle 78/80；
  oracle 的 high loss 里 own_attack_visible 80（78 tie）—— 即使全知，评分器也在拿高子 1 换 1。
  _outcome_payoff 的 tie = V(def)−V(att) = 0，不亏 material，但消耗了高子。
- **【推测】** 平换在 material 上中性，但把“仅有的高子”耗掉，且在领先时是负价值；评分器为 advance/safety 的小额正项
  会把这步推成 argmax。openbook 的 own_attack_visible 从 58 升到 81，说明这是它 “更会下” 之后的次生问题。
- **补丁**：(a) tie 分支加 −τ·V(attacker)（τ 0.2–0.5）或显式 tie_aversion 项；(b) 对 Marshal/General 的同级 trade
  加 hard 限制（除非正在落后或能直接得旗）；(c) 当 material diff > +3 时，tie_aversion 权重提高（“领先别换”）。
- **验证**：own_attack_visible 的 tie 高损↓；胜率/最终 diff 是否改善（oracle 条件也能测，无需信息变化）。

### H4 一步评分已到天花板：加 2-ply 应手 / PIMC（评估函数而不是信息）
- **【观察】** oracle 条件 oracle regret 恒 0（11,218 决策）但 7–0–53；openbook mean regret 0.023、blunder 0.34%、
  基本等于 oracle；两者仍 ~12–13% score。walked into danger 在三条件同为 ~7%（oracle 7.01%）；
  generic 100 手 −5.9、150 手 −14.1，openbook 100 手 +2.5→150 手 −2.1。
  同时 “missed winning attack”：oracle 1409/2244（regret 0）——说明 oracle-score 的最优不是吃子。
- **【推测】** 1-ply 线性评估看不出两步后的反杀/对手应手；需要 opponent-response 搜索或用 PIMC/rollout 做价值。
  由于 openbook 常已锁定唯一布阵（n_kept=1），对 openbook 做 2-ply 的代价很小。
- **补丁（搜索）**：(a) 仅对 top-k 候选（1-ply score 前 5–15）做 1 层对手最佳应手：score2 = s(a) − λ·max_b reply_gain
  （或 negamax 2 ply）；(b) 加 “攻击后是否被反杀/反吃” 的显式项（当前 safety 只对相邻 kill 做静态概率）；
  (c) 改善静态评估：威胁 horizon=2、护旗距离项（H2）、棋子活性/可动子数（wipeout 相关）。
- **验证**：oracle regret 已无用（已是 0）；看 win rate、final diff、oracle-condition score 是否 >13%。

### H5 Scout 长程与侦察盲区（威胁图只看相邻）
- **【观察】** 我方 553 / 对手 536 次 long-range 攻击（均为 SCOUT；2 格以上）；对手 long-range 有 3 次 flag capture，
  共 5 次 flag capture 由 SCOUT 完成（对手：SCOUT 5；我方 0）。
  高价值损失 0/1022 来自 long-range（Scout 杀不了高子）→ 不是高损主因。
  但 heuristic 文档明确 “Scout long-range attacks are not part of the threat map”。
- **【推测】** 在残局/无子可动时 Scout 长程偷旗、逼退是可被利用的；对我方 threat/safety 的漏算也可能夸大某些走位价值。
- **补丁**：把同一行列、路径无阻、距离≥2 的敌方 SCOUT 加入威胁地图；旗防 threat 也包含 scout 2 步到达。
  （优先级低于 H1–H4：影响面小，但是低风险改动。）
- **验证**：对局中 Scout 偷旗数、被 long-range 标志事件。

### H6 提升 generic 的信念质量（把 openbook 的收益做成通用 belief 修正）
- **【观察】** 配对 openbook−generic：mean regret −0.648、blunder −11.95pp、hidden attack loss −6.42/局、
  final diff +13.7。openbook 的公开 arrangement 过滤在关键局面 n_kept=1（真值 100%）；generic 在 p0016_B ply73
  仍把 BOMB 只当 9.45%、FLAG 0.75%。openbook 的高损 = 对手攻来 59% / own visible tie。
- **【推测】** generic 的最直接提升是把 “moved 约束、unknown counts、combat 后可见、对手 move 似然” 用得更狠；
  无需 arrangement 池也能把 bomb/flag 后验校准（如区分“久未动的后排子” 与 “一直没动但曾被经过的”）。
- **补丁**：generic belief 加 opponent-move likelihood（从 rival movable piece 的 reach 结构）与 “被吃/存活信息”；
  对 hidden attack EV 用校准后 p_bomb/p_flag；可以先用 openbook 的候选分布离线校准 generic 的先验（analysis only）。
- **验证**：generic 的 regret/blunder 与 hidden attack loss 下降。**注意 openbook 是 T2 开卷，不能当作合法通用假设。**

### H7 领先保护 & 磨血期的动态权重
- **【观察】** generic 37/60 曾 ≥+5 仅 1 胜；19/60 曾 ≥+10 仍只 1 胜；openbook 46/60 曾 ≥+5 仅 5 胜。
  我方 high loss 359 vs 对手 186；对手攻击命中率 66.5%（visible 87.3%）；mean 轨迹在 100→150 手从 −5.9 到 −14.1。
  defense 权重仅 0.15。
- **【推测】** 领先时仍然用同样的 aggressiveness（advance、追旗、盲攻）导致“优势被翻”；中盘换子亏。
- **补丁**：当 material diff 为正时，动态提高 defense/tie_aversion、降低 advance；或增加 “leading → 保守” 的
  phase 系数；当高损交换落后时优先保子而非抢攻。
- **验证**：conditional 分层（领先≥5 的局）胜率、final diff 是否上升。

**（补充观察，非独立假设）** 颜色：pooled P0 .128 > P1 .072；openbook/oracle P0 5 胜 vs P1 2 胜；generic 相反。
每格 n=30，且 color 与 setup 配对耦合，**不应据此调参**。

## 9. 限制

- 这是 **1-ply hindsight**：oracle regret 不是搜索价值，也不模拟对手应手；regret=0 不代表该步在博弈上最优。
- “高价值” tier（Major+）是事后定义；first-high 与胜负相关但不含因果（胜局结束早）。
- 只覆盖 3 个 LLM 条件、30 对 / 60 局、官方 EMA move net（no search）；CI 很宽，不做确证性推断。
- exposure 的 “可杀” 只看正交相邻（与 heuristic safety 同口径）；不含 Scout 长程（但我们另算了 0/1022 高损来自 long-range）。
- walked_into_danger / exposed_high_after 是静态；没算对手的合法 mask/两格规则等细节（近似，用于横向比较）。
- termination 修正依赖“最后一步目标=FLAG”这一定义；battle_timeout 仍用原记录。修正后“全部胜局=flag capture”这一点与
  phase-1 的旧汇总不一致——**请以本报告修正后的口径为准**。
- 上面的 “观察” 数字均可在 loss_metrics.json / decision_events.jsonl / combat_events.jsonl 复核；机制推断均为 **推测**。

## 10. 产物与复现

- phase2/scripts/replay_analysis.py — 180 局重放 + 逐决策 oracle regret + 指标聚合（WSL torch env；--workers 4）。
- phase2/scripts/postprocess_metrics.py — 终止标签修正 + 派生交叉表（幂等；纯标准库，无需 torch）。
- phase2/scripts/run_replay_analysis.sh — WSL 启动脚本（PATH/PYTHONPATH/CUDA）。
- phase2/analysis/loss_metrics.json — 条件表、比较、per_game 全量 summary、top_regret_decisions、meta.definitions。
- phase2/analysis/decision_events.jsonl — 32,631 条 challenger 决策（regret/机会/暴露等）。
- phase2/analysis/combat_events.jsonl — 全部攻击事件（attacker/defender/outcome/hidden/long_range）。
- phase2/analysis/material_trajectories.csv — 逐 ply our/opp material 与 diff（180 局）。
- phase2/analysis/per_game_summary.csv — 每局一行关键指标。
- phase2/analysis/case_studies.json — 5 个案例的逐 ply trace（含决策 regret）与 material series。
- 校验：180/180 replay_ok；可见性比对 797,279 次 0 mismatch；oracle regret 全 0。

> 备注：数量级与 phase-1 报告一致的结论（score、W-D-L、配对 bootstrap）没有改变；改变的是 termination 口径。
> 旧的 “generic 47 wipe_out / 13 flag_capture” 等应按 §1.3 替换。
