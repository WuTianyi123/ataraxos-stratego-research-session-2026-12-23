# heuristic v1 静态战术审查 → v2 补丁设计（phase 2）

> 作者：heuristic-v2-author · 写作用域：`phase2/patches/`、`study/agents/heuristic_v2.py`、`study/tests/test_heuristic_v2.py`。
> v1 `study/agents/heuristic.py` 未修改（SHA 不变）。

## 0. 方法与证据来源

- 代码级审查：`study/agents/heuristic.py`（1296 行）的 `score_legal_actions` / `HeuristicAgent.act` / belief 代码。
- 重放审计：`phase2/patches/audit_v1_replay.py` 重放 8 局 phase-1 `llm_generic` 对局（1515 个我方决策），
  逐步分解 v1 分数项、用真值只做事后校准测量。输出 `phase2/patches/audit_v1_replay.json`。
- 汇总数据：`phase2/analysis/loss_metrics.json`（loss-analyst，180 局）与 `strong_bot_lessons.md`（strong-bot-scout）。
- 排列池先验核对：`ema_arrangements42400.pkl` 1000 个 setup 的逐行统计。

重放样本（8 局，1 胜 7 负全 wipe_out，1515 决策）：**226 次攻击**（hidden 167 / visible 59），
attack result 106W-25T-95L；hidden 73W-17T-77L。下列“实测”均为该样本的测量（不是全部 60 局，
60 局口径见 `loss_metrics.json`）。

---

## 1. 最可疑的评分行为（按“可修 + 影响”排序）

| # | 可疑点（v1 行号） | 机制 / 实测证据 | 影响 | v2 补丁 |
|---|---|---|---|---|
| **S1** | **safety 只按「邻格期望个数 × 0.5 × V」**（1040–1045） | `threat = ADJACENCY @ (mass @ KILL_MATRIX.T)` 是邻格可杀概率之和；再乘 0.5。Captain(54) 吃已知 Lt(55)、邻格已知 Major(65)：v1 给 `(54,55)` = **1.07** 且是 top（真 2-ply 材料 = 3.5−4.5=−1.0；safety=1.0 得 −1.0）。实测 safety 平均贡献 −0.14、`abs` 0.34，且 54% 的攻击落点 `threat_dst>0`。 | 回吃/交换风险被系统性低估一半；`attack_ev` 的“赢”没扣回吃 | **`safety_prob`**：P(至少一个邻格能杀)（概率 OR，非计数），weight 1.0 → recapture 场景 v2 = −1.45，不再选 |
| **S2** | **hidden 攻击风险中性；EV 被 p(flag)×100 尾部撑起**（1020–1027） | 实测 hidden 攻击：预测 p_win 0.56 / 实际 0.437，预测 p_loss 0.331 / 实际 0.461；mean EV 2.16 vs 实际材料 delta 0.58。`loss_metrics` generic：hidden 攻击 1155 次（W491 T135 **L526**，≈ −549 材料；visible +563）；high 损失 `own_attack_hidden` 163；attacked_bomb 75。strong-bot S2：Marshal 打未知 top move +5.97（p(bomb)=0.220、p_loss≈0.24）。 | 高子/炸弹无差别试探；低阶也被信息项与 advance 推去送 | **risk=1.0**：hidden 目标加 `−p_loss·V(att)`；可选 `risk_high`（Major+ 再乘）、`bomb_risk`；`reveal` 0.04→**0.10** |
| **S3** | **`advance` 按 Manhattan 距离逐格给钱，无上限**（1047–1051, 465） | `pot = FLAG_POTENTIAL @ pflag`, `FLAG_POTENTIAL = 18−Manhattan`（不绕湖）。scout 可走任意格（`stratego.h:22`：只有 scout >1 格）→ v1 给 6 格长跳 **+7.2**。实测低阶攻击（38 次：37 负 1 和，0 胜）平均 advance **+3.92**、info +0.51、safety +0.77 → 平均 EV **−0.48** 仍被选中。 | scout 长距离自杀冲锋；全子无差别向旗海 | **`advance_cap`**：Δ 封顶 1 格（默认 `advance_max_delta=1.0`）；**`bfs_flag_distance`**：湖感知 BFS 距离 |
| **S4** | **generic flag 先验严重失准**（677–678, 746–757） | 池：FLAG 行 6..9 = **[0.000, 0.000, 0.016, 0.984]**；v1 先验 = `[0.55,0.25,0.15,0.05]`(行9→6)。初始 40 hidden 的 v1 后验 flag 逐行 = [0.06, 0.166, 0.257, 0.518] vs 真值 [0,0,0.016,0.984]。BOMB 真值行6..9 = [.13,.08,.31,.48]，v1 给 [.10,.20,.30,.40]。 | 攻旗梯度 48% 指向敌前排（敌强子区）；hidden EV 也偏 | **`flag_prior_strong`**：FLAG [.94,.04,.015,.005]，BOMB [.48,.31,.08,.13]（行9→6） |
| **S5** | **threat 只看正交邻格，无视 scout 线视**（1042） | 本引擎只有 scout 能走 >1 格（`stratego.h:22`）；KILL[SCOUT] 对 SPY/SCOUT 为 1。v1 的 threat 图完全不看 scout 的整行/列线视（含被己子挡住的线）。 | 被 scout 长手偷 SPY/SCOUT；逃不开线 | **`reach_threat`**：从每个可能 scout 位置沿 4 向射线（占用/湖挡住）累加 P(至少 1 个 scout 可打) |
| **S6** | **32% 的决策 top score 有 exact tie，`np.argmax` 选最小 action id**（1284） | 实测 1515 决策：ties>1 占 **31.9%**，mean ties 1.62。`np.argmax` 恒取最小 id → 系统性偏向最小 src/最小 nc。 | 确定性位置偏差 / 可预测 / 可选面被压缩 | **`tie_break`**：在 score ≥ max−1e−9 的并列集合中按 seed 均匀抽 |
| **S7** | **`defense` 项几乎恒为 0（0.15×V×邻旗变化）**（1053–1059） | 实测 1515 决策 defense 平均 **−0.00025**、abs 0.00025；`own_flag_adjacent_decisions` **1/1515**。己旗无“危险场”，无到旗路径/炸弹环；`threat[flag,FLAG]` 从不被用。 | 护旗/防 scout 偷旗没有实质信号；12/60 flag_capture 败 | 未在 v2-core 做（待做）；loss 显示 87% 败局是 wipe_out → 优先级低于 S1–S4 |
| **S8** | **`info`（0.25×entropy）与 `reveal`（仅 0.04×V）尺度错配**（1032–1038） | hidden 探针 info 最高 ~0.9 分；低阶攻击 info=0.51。reveal 只扣 0.04×11=0.44（strong-bot S3）。 | 给 suicide probe 发“信息奖金”，亮高子太便宜 | reveal 0.04→0.10；info 未改（可作为权重消融） |
| **S9** | **无追击/目标势；非攻击走子只有朝 flag 的 gradient** | 实测非攻击 1289 步的分数几乎全靠 advance（mean +0.69）、safety（abs 0.34）；无“朝可吃弱子/可探未知”的势。strong-bot R3。 | 走子方向单调，不能逼近可吃目标 | 未做（R3，下一步候选）；可用现有 BFS/概率场直接加 `pursuit` 项 |
| **S10** | **无 material-lead / 阶段自适应；dynamic values 只有 SPY/MINER 二开关**（330–344） | 落后/领先同权重；没有 mobility/重复/历史。 | 终局转换差，可能过度/不足保守 | 未做（下一步） |

### 1.1 关键实测补充（8 局 replay 审计）

| 指标 | 值 |
|---|---|
| decisions / attacks / hidden attacks | 1515 / 226 / 167 |
| mean chosen EV_material (attack) | 2.16（realized 0.58） |
| mean term: material / advance / safety / info / reveal | 0.322 / 0.787 / −0.143 / 0.078 / −0.014 |
| mean abs term: advance / safety | 0.939 / 0.339 |
| top-score tie decisions | 31.9% (mean 1.62 ties) |
| 低阶（spy/scout）攻击 | 38 次：37L-1T-0W；mean EV −0.48，advance +3.92 |
| 中阶攻击 | 114：49W-49L-16T；mean EV 1.86 → realized −0.28 |
| 高阶攻击 | 74：57W-9L-8T；mean EV 3.98 → realized 2.97 |
| hidden 攻击预测 vs 实际 | p_win .56→.437；p_loss .331→.461 |
| own flag 邻敌决策 | 1 / 1515 |
| generic 60 局（loss_metrics） | 对 hidden 攻击 1155 次 W491/T135/L526；visible 463 W223/T97/L143 |
| 60 局 hidden 攻击材料 delta | **−549**（visible +563；对手打我们 −2007） |
| 60 局 high 损失原因 | own_attack_hidden 163 / opponent_attack 138 / own_attack_visible 58 |

按 attacker type 的 generic hidden-attack 材料 delta（60 局，loss_metrics combat_events）：
SCOUT −233（194 次）、LIEUTENANT −154（107）、SERGEANT −140（110）、MINER −139（62）、
CAPTAIN −33（144）、SPY −18.6（10）、MAJOR +13.5（168）、COLONEL +28（147）、
GENERAL +41（97）、MARSHAL +86（113）。→ 问题不是“所有高子打未知都差”（MARSHAL/GENERAL 仍是净正），
而是**低/中阶 hidden 攻击大面积送子** + 一部分高子 bad tail（attacked_bomb 75 / tie 99）。
因此 v2 先用 **p_loss·V(att) 的 loss-aversion**（对大子自动更贵），而不是一刀切禁止大子打未知。

---

## 2. v2 接口与 feature flags

`study/agents/heuristic_v2.py`：`HeuristicV2Agent(mode="generic"|"openbook"|"oracle", seed=0, *,
feature_preset="v2"|"v1", features={...}, weights={...}, values=..., name=...)`。
`reset(env)` / `on_episode_start(env)` / `act(env)` / `last_diagnostics` 与 v1 同形。
`feature_preset="v1"` + 默认 weights 时与 v1 **逐位等价**（单测 `TestV1Equivalence`）。

| flag | 默认 | 作用 |
|---|---|---|
| `flag_prior_strong` | on | 校准 generic 的 FLAG/BOMB 行先验（见 S4） |
| `advance_cap` | on | 每步 advance Δ 封顶 `advance_max_delta`（默认 1.0 格） |
| `safety_prob` | on | 邻格 killer 用概率 OR，`safety` 默认 1.0 |
| `reach_threat` | on | scout 线视 threat 加入 safety 图 |
| `bfs_flag_distance` | on | BFS（绕湖）flag 势 |
| `tie_break` | on | 并列 top 按 seed 均匀抽 |

weights 新增（v2 默认）：`safety=1.0`（v1 .5）、`reveal=0.10`（v1 .04）、`advance_max_delta=1.0`、
`risk=1.0`（hidden 攻击 `−risk·p_loss·V(att)`）、`risk_high=0.0`、`risk_high_threshold=5.5`、
`bomb_risk=0.0`（`−bomb_risk·p_bomb·V(att)` on hidden）、`bomb_hunt=0.0`。

消融：`--preset v1`（完全退化）、`--features '{"advance_cap":false}'`、`--weights '{"risk":0}'`。

### 2.1 诊断（`agent.last_diagnostics`）

每 env：`belief`（generic/openbook/oracle/…）、`chosen`、`chosen_score`、`ties`、`top_margin`、
`terms = {material, terminal, info, reveal, advance, safety, defense, risk, bomb_hunt, ev_material}`。

---

## 3. 已有 v2 候选（DEV ONLY 评估记录）

- 场景：`experiments/scenarios/dev.json`（4 pairs = 8 局；seed 20261224）——phase-1 dev 场景。
- v1 generic 同场景 baseline：`experiments/results/dev/dev2_llm_generic_vs_ataraxos.jsonl` = **0W-0D-8L**。
- 运行：`phase2/patches/eval_v2_dev.py --tag <tag> [--weights JSON] [--features JSON]`；
  输出 `phase2/patches/results/dev_<tag>.jsonl` + `.summary.json`。
- 结果见 `phase2/patches/v2_dev_results.md`（随跑随更）。
