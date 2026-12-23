# THEORY OF VICTORY — 17 胜局与 81 次被偷旗的结构性规律

Phase 4 · 数据：phase-1 180 局（llm_generic / llm_openbook / llm_heuristic_oracle × 60）；真值仅用于分析。
证据：phase2/analysis/combat_events.jsonl、decision_events.jsonl、loss_metrics.json、
phase4/structures.json（本次 98 局结构重放：17 胜 + 81 次被偷旗，按 piece_id 跟踪同一枚子）、
phase4/scripts/replay_win_theory.py。

**方法**：把行动还原到「piece_id、src/dst、目标真实类型」。**突破链** = 最后吃旗的那枚子，在它自己的连续回合里
连续攻击（ply 间隔恰为 2）直到吃旗的那一段。该严格定义正好复现 lead 的数目：**10/17 = Colonel 连杀后取旗；
14/17 = 同一枚高子（Colonel/General/Marshal）连杀后取旗**。

---

## 1. 第一规律：top-2「谁先失」是分水岭；拿到对方 top2 也换不来胜利

| 首个 top2 损失方 | 局数 | 胜–和–负 | 说明 |
|---|---:|---|---|
| none（双方都没失 top2） | 22 | **13W–0D–9L** | 唯一常见胜区：双方 top2 都活着时直接偷旗 |
| same（同一事件双方各失一 top2） | 76 | **4W–0D–72L** | 4 胜都是同级平（General–General / Marshal–Marshal）之后靠旗赢 |
| us（我方先失） | 69 | **0W–1D–68L** | **从未赢过**；68 负 |
| them（对方先失） | 13 | **0W–1D–12L** | 对方先掉 top2 也没用：我们仍 12 负 1 和 |

- **胜局 17/17 都是 flag capture**；13 胜发生时双方 top2 都未失；4 胜是同级 top2 互换
  （GENERAL–GENERAL 平：openbook p0007_A@160、oracle p0020_B@181、oracle p0024_A@144；MARSHAL–MARSHAL 平：oracle p0025_A@318）。
  **没有一场「我方先失 top2 后翻盘」**。
- **领先不能豁免**：68 场 us-first 败局里 **43/68 当时 material 为正，29/68 领先 ≥+5，22/68 领先 ≥+10**，平均最终 −30.8。
  例：generic p0005_A@15 +12.5 → Marshal 被 hidden SPY 杀；generic p0016_A@121 +53 → Marshal 被 SPY 杀；
  oracle p0001_B@86 +38 → General 被 MARSHAL 杀；openbook p0009_A@235 +47.5 → General 被 MARSHAL 杀。
- **us-first 68 场首事件原因**：对手攻来 48（MARSHAL 杀 37、SPY 杀 11；其中 38 个 attacker 是隐藏子：MARSHAL 27、SPY 11）；
  **我方盲攻 hidden 20（19 个 BOMB、1 个更强）**。阵亡类型：GENERAL 48、MARSHAL 20。
- **对方先失 top2 的 12 负**里 6 场当时领先 ≥+5：openbook p0016_B@51 对方 General 失、+10 → 终局 +17.5 仍被 MINER 偷旗；
  oracle p0016_B@41 对方 General 失、+9 → 终局 +38 仍被偷旗；oracle p0008_A@207 +18 → 终局 +21.5 仍被偷旗；
  openbook p0027_A@104 对方 Marshal 失、+12 → 终局 +12 仍被偷旗。
  → **杀 top2 只是拿到许可证；许可证不是胜利，必须立刻吃旗。**

**机制**：top2 是唯一能连续突破吃旗的棋子（`2：14/17 胜由其连杀），也是旗的最终防线。失掉它时，我们往往已把
Marshal 打成了 visible（首 top2 失的 48 来自对手攻来）或拿 General/Marshal 盲攻 hidden（20）。
**推论**：评估应把「top2 对等」当近终局资源；任何会使 top2 损失风险 >0 的动作都应重罚，不能只看即时 material。

---

## 2. 第二规律：胜利 = 一枚高子的「突破链」直达旗，不是慢慢积累 material

**17 胜的共同结构**

| 类型 | 局数 | 局 |
|---|---:|---|
| Colonel 连杀（严格 ≥2 次，含吃旗） | **10** | generic p0007_B；openbook p0007_B/0011_A/0014_A/0014_B；oracle p0007_A/0014_A/0014_B/0019_A/0025_A |
| General / Marshal 连杀 | **4** | generic p0014_A、p0014_B（General）；openbook p0006_A（General）、p0025_A（Marshal） |
| 其它（链长 1 或 MINER 链） | 3 | openbook p0007_A（MINER 单吃旗）、oracle p0024_A（MINER 284→286 吃 BOMB→FLAG）、oracle p0020_B（COLONEL 单吃旗） |

- **【lead 复核修正】**严格链平均 **3.65 次攻击（含吃旗；17 局共 62 次）**，其中非吃旗击杀 45 次；链长分布 1:2、2:4、3:5、5:4、7:1、10:1；最大 10（oracle p0014_A，Colonel 66→…→74→FLAG）；
  openbook p0014_B 与 p0025_A 均为 5 连。原稿的 2.94/1.94 与 33/33 来自统计脚本的切片 bug（`actions[s0:s1+1]` 把两人交替动作都算进去），已更正。
- **【lead 复核修正】链上 45 次非吃旗击杀中 44 次的目标在攻击前是 hidden（全 62 次含吃旗中 61 hidden；17 次吃旗目标也都 hidden）**。胜局不是「打 revealed 的弱子」，而是**高子在未知目标上连胜的突破链**（openbook 有 exact belief，所以不是盲；generic 则确实是高风险概率攻击）。这修正了后文“对 hidden 不启用 combo”的建议方向。
- 6/17 链开始时我们还落后（−1 到 −20），链把 diff 翻正：generic p0014_A −6.5→+2.5（General 92→94→96）、
  openbook p0025_A −20→−9.5（Marshal 5 连）、openbook p0014_B +8→+17.5（Colonel 5 连）。
- 例：generic p0007_B（60pl，+25）：COLONEL 33 起共 7 次攻击（CAPTAIN/SCOUT/LIEUTENANT/SPY/LIEUTENANT/MINER），
  55→57→59 三连后 FLAG；全场无 high 损失。oracle p0014_A（75pl，+35）：COLONEL 共 11 攻，末段 68→70→72→74 四连。
  oracle p0024_A（287pl，+52.5）：清场后 MINER 284 吃 BOMB → 286 吃 FLAG。

**机制（已按 lead 复核修正）**：连续击杀让该子一直处于先手、占住通往旗的线；对手 policy net 来不及重新封堵；每步独立的 attack EV
会「顺路」追打前方目标（多数仍 hidden，依靠 openbook 信念或 generic 的概率）——这就是我们赢的方式。**可 scoring 化**：
combo/chain 状态：上一步刚赢一仗的同一枚 piece 下一步（不论 hidden/visible、但按信念/EV）若继续攻击，给 +bonus（2–6）并放大
朝旗的 advance；反向：敌方已连杀 ≥1 的高子距己旗近时，flag threat 加倍。注意：这个 combo 项**尚未实现**，不要把它与 v3 的
miner/tie/ace 结果混为一谈。

---

## 3. 第三规律：MINER 是「拆炸弹 + 偷旗」的资本，不是普通攻击手

**先纠正分母**：lead 的「我们 MINER 89 攻 / 21 BOMB / 49 死」是 **generic 单条件**；「对手 357 / 211 / 70 旗」是
**三条件合并**。同口径如下：

| 条件 | 我方 MINER 攻 | 打 BOMB | 死 | 取旗 | 对手 MINER 攻 | 打 BOMB | 死 | 取旗 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| generic | 89 | 21 (23.6%) | 49 (55.1%) | 0 | 113 | 68 (60.2%) | 8 (7.1%) | 24 |
| openbook | 85 | 30 (35.3%) | 23 (27.1%) | 1 | 95 | 54 (56.8%) | 4 (4.2%) | 19 |
| oracle | 79 | 30 (38.0%) | 12 (15.2%) | 1 | 149 | 89 (59.7%) | 8 (5.4%) | 27 |
| **合并** | **253** | **81 (32.0%)** | **84 (33.2%)** | **2** | **357** | **211 (59.1%)** | **20 (5.6%)** | **70** |

- **对手 MINER 是攻城锤**：59% 的攻击在拆 BOMB，20% 直接吃旗（70/81 次偷旗 = 86.4% 是 MINER），只死 20 次 (5.6%)。
- **我们的 MINER 是散兵**：只 32% 的活是拆 BOMB。非 BOMB 的 170 次 = 53W（**全是 SCOUT 48 + SPY 5**）/84L/33T；
  阵亡目标：COLONEL 20、SERGEANT 13、LIEUTENANT 12、CAPTAIN 11、MAJOR 10、MARSHAL 10、GENERAL 8。
  即：**拿唯一能拆弹的兵种去赚 1.5 分的 Scout，然后 55% 概率死在更强的子上。**
- **炸弹筛子**：81 次被偷旗中 **58 局（72%）的终止链至少吃了 1 个我们 BOMB**（52 局 1 个、6 局 2 个）；链长平均 1.80
  （1:22、2:53、3:6）。70 次 MINER 偷旗里 61 次链上有 BOMB（0:9、1:53、2:8）。标准剧本：**MINER 吃 69→79→89 BOMB 链 → 99 FLAG**：
  openbook p0016_B 93pl（+17.5 仍输）；generic p0005_A 101→111（69→…→19 BOMB→9 FLAG）；generic p0016_B 164→170（59→69→79→89→99）。
- **我们几乎不还手**：81 次被偷旗中对手链进行期间我们仅 **5 局**有攻击（合计 12 次；76 局 0 次）；
  **最后一次我方走子只有 5/81 是攻击** → 76/81 局在旗死前还在走位，没有察觉/无法处理。
- 链开始前 diff 均值 −21.6（75/81 已落后）→ 多数是「已经崩了」的最后一击。6 次是领先时被偷：
  openbook p0016_B（+16→+17.5）、openbook p0027_A（+14→+12）、oracle p0008_A（+24.5→+21.5）、oracle p0015_B（+10.5→+7.5）、
  oracle p0016_B（+39→+38）、oracle p0023_A（+27→+17.5）。这 6 局才是旗防真正的漏洞。

**可 scoring 化**：我方 MINER 对 BOMB 目标大 bonus；非 BOMB 且 p_win<0.85 硬罚（−20）；info 探测换回 Scout；
给 MINER 单独的朝敌旗 advance 权重；旗防加 enemy_miner_threat = p(MINER)·f(dist≤4) 与「旗 1–2 格内可动 guard」；
对「贴旗的 MINER」给击杀/封堵的显式 bonus。

---

## 4. 领先不保与「第一次 top loss」的转折

- **领先很常见，没用**：161 负中 **122 局曾领先 ≥+5、86 曾 ≥+10、31 曾 ≥+20**（76%/53%/19%）；17 胜里只有 5 局 max diff<5。
  平均 material 轨迹：generic 前 50 手 −1、100 手 −5.9、150 手 −14.1；openbook 100 手 +2.5 → 150 手 −2.1。
- **转折点是首个 top2 丢失，不是分数由正转负**：us-first 68 负当时 43/68 仍正分、29/68 ≥+5、22/68 ≥+10（平均 +2.7 → 最终 −30.8）；
  「same」76 局当时平均 −12.1（已在崩）；「none」22 局 13 胜 9 负 = 59% —— 唯一胜率 >50% 的组。
  **没有 us-first 翻盘；也没有 them-first 的胜利**（0W–1D–12L）。
- **典型转折**：generic p0005_A +12.5@14 → t15 Marshal 被 SPY 杀 → 最终被 MINER 偷旗；generic p0016_A +53@121 → Marshal 被 SPY 杀；
  oracle p0001_B +38@86 → General 被 MARSHAL 杀；openbook p0009_A +47.5@235 → General 被 MARSHAL 杀。
  反例：openbook p0016_B +17.5、对方先失 General，却没用 top2 优势终结 → 被 MINER 偷旗。
- **机制**：lead 来自 visible 目标上的胜利/交换，但没人保护「top2 要活到吃旗」；Marshal 一攻击就 visible，被 hidden SPY/MARSHAL 杀；
  20/68 来自自己拿 General/Marshal 盲攻 hidden（19 BOMB）；领先时仍把 tie（oracle 78/80 own_visible 高损为 tie）与 advance 当收益。

---

## 5. 交给 v3 scoring 的 4 条 LAW

**LAW 1 — Top-2 不可先失（最硬约束）**。us-first 0/68 胜，them-first 0/12 胜，只有 none 13/22、same 4/76 能赢。
→ 1-ply score 加 top2_risk(a)（走完后下一手对方吃我 GENERAL/MARSHAL 的概率，含我 top2 盲攻 hidden 的 p_loss）；
score −= 60 × top2_risk；同级 tie 加 −τ·V(att)；领先 +5 时此项加倍。

**LAW 2 — 突破链：唯一主动获胜路径 = 同一枚高子对 visible 目标的连杀 → 旗**。14/17 同一枚高子严格连杀（10/17 Colonel）；
33/33 链上击杀都是 visible；平均 2.94 步、1.94 杀；6/17 落后时链式翻盘。→ 维护 last_win_attacker 状态：
它对 visible 目标的 win 攻击给 combo_bonus = 2 + 1.5×连杀数，advance 朝旗放大；hidden 目标不给（链不靠盲攻起）。
反向：敌方已连杀 ≥1 的高子在己旗 3 格内 → flag_threat 加倍。

**LAW 3 — MINER 资本：只做「拆 BOMB / 吃旗 / 必胜 Scout-Spy」**。对手 MINER 59% 攻 BOMB → 211 拆弹 + 70 吃旗；
我们 32% 攻 BOMB → 84 死（55% 当场死），非 BOMB 的 53 胜只是 48 Scout + 5 Spy。→ attacker==MINER 且目标 BOMB 大 bonus；
非 BOMB 且 p_win<0.85 hard penalty；MINER 单独朝敌旗 advance；旗防 enemy_miner_threat = p(MINER)×1(dist≤4)；
81 失旗中 58 局链上吃 BOMB、76 局链期间 0 还手、76/81 最后一步不是攻击 → 把「杀威胁矿工」当显式可执行 bonus。

**LAW 4 — 旗是唯一货币，material 领先不是胜势；领先要切防御态**。122/161 负局曾领先 ≥+5、86 曾 ≥+10；
17 胜全 flag capture，13 胜双方 top2 未失（当前 terminal 只对 vis==FLAG 生效，对 hidden flag 无）。→
diff≥+5 且 top2 对等 → 提高 flag_threat/defense、tie_aversion，降 advance/盲攻；
top2_parity>0 → flag-rush（advance→旗 + terminal 放大），不追 material；top2_parity<0 → 只剩 flag 一搏。
当前 defense=0.15 相对 advance=1.2 / material=1.0 过小。

---

## 6. 附：17 胜突破链明细（strict = 同子连续回合连杀；dStart = 链开始前 material diff）

| 条件/局 | 子 | 链（杀→FLAG） | 链长 | dStart |
|---|---|---|---:|---:|
| generic p0007_B | COLONEL | LIEUTENANT→MINER→FLAG | 3 | +6.5 |
| generic p0014_A | GENERAL | MAJOR→MINER→FLAG | 3 | −6.5 |
| generic p0014_B | GENERAL | SCOUT→SERGEANT→SCOUT→FLAG | 4 | −12 |
| openbook p0006_A | GENERAL | SERGEANT→MAJOR→FLAG | 3 | −12 |
| openbook p0007_A | MINER | FLAG | 1 | +3.5 |
| openbook p0007_B | COLONEL | MINER→FLAG | 2 | −1 |
| openbook p0011_A | COLONEL | LIEUTENANT→MAJOR→FLAG | 3 | +5.5 |
| openbook p0014_A | COLONEL | MINER→SERGEANT→SCOUT→FLAG | 4 | +9 |
| openbook p0014_B | COLONEL | MAJOR→MINER→SERGEANT→SCOUT→FLAG | 5 | +8 |
| openbook p0025_A | MARSHAL | MAJOR→SCOUT→COLONEL→MINER→FLAG | 5 | −20 |
| oracle p0007_A | COLONEL | MINER→FLAG | 2 | +8 |
| oracle p0014_A | COLONEL | LIEUTENANT→SERGEANT→SCOUT→FLAG | 4 | +2 |
| oracle p0014_B | COLONEL | SERGEANT→SCOUT→FLAG | 3 | +20 |
| oracle p0019_A | COLONEL | SERGEANT→FLAG | 2 | +0.5 |
| oracle p0020_B | COLONEL | FLAG | 1 | +6.5 |
| oracle p0024_A | MINER | BOMB→FLAG | 2 | +49.5 |
| oracle p0025_A | COLONEL | MAJOR→MINER→FLAG | 3 | −17.5 |

**限制**：phase-1 同一批 180 局的观察规律，非预注册因果；top2 先失 0 胜可能有「局面本已差」的共因。
突破链用 truth piece_id 判同一枚子（仅分析）。them-first 0W–1D–12L 说明「top2 优势→胜」转换率差，本身就是 v3 要修的策略 gap。
逐局数据见 phase4/structures.json。
