# Phase 4：回到棋局——胜负的“突破链”理论，以及据此的 v3

**来自用户的批评：** “不要对着消融实验的结果说，统计数据会模糊掉很多重要的细节；应该在理论上更深入分析胜负规律，并以此指导程序。”

这个批评是对的。上一轮我以“screen/final2 有没有提升”为中心，报了很多聚合差值和 p 值，但没有回答“赢的一局在战术上到底长什么样、输的一局哪个瞬间决定了结果”。这一轮回到 180 局的逐 ply 结构：17 场胜利、81 次被偷旗，以及每个 top2/Miner 的死亡位置。然后按理论写 [heuristic_v3.py](study/agents/heuristic_v3.py) 并做了第一次 screen。

**结论先行：**

1. **胜局不是“慢慢攒 material”，而是“一枚高子的突破链”**：17 胜中 10 场由 Colonel 连续攻击后取旗、14 场由 Colonel/General/Marshal 连续攻击后取旗；62 次链上攻击有 61 次打的是 hidden（未知/未揭示）目标（详见第1节和纠错）。
2. **败局的分水岭不是分数，而是 top-2 的第一次损失**：我们自己先失 General/Marshal 的 69 局，**0 胜 1 和 68 负**；即使当时领先 ≥+5 也翻不过来。相反，即使对方先失 top2，也只有 0 胜 1 和 12 负 —— 拿到许可证不等于取旗。
3. **MINER 是“拆炸弹 + 偷旗”的资本，不是普通兵**：同条件比较，对手 MINER 的攻击 59% 是在打 BOMB（外加 70 次取旗），我们只有 32%；我们的 MINER 攻击一半以上死在普通子手里。
4. 据此实现的 v3 terms（miner discipline / tie aversion / ace risk / flag miner threat）**在 10-pair screen 上没有带来可靠提升**（tie 在 generic 2 胜 vs baseline1，却在 openbook 2 vs3；miner 两模式 0 胜）。理论有解释力，不等于这次 terms 形式正确。下面把有效与无效分开写。

---

## 1. 胜局结构：突破链（breakthrough chain）

按 **piece_id** 追踪：胜利 = 最后吃旗的那枚子，在它自己连续的回合中连续攻击，直到 FLAG。

- **17/17 胜局都是 flag capture**；吃旗者：**COLONEL 11、GENERAL 3、MINER 2、MARSHAL 1**。
- 严格连杀：**10/17 是 Colonel 连杀后取旗**，**14/17 是高子（Colonel/General/Marshal）连杀**。链长（含吃旗）分布：1:2、2:4、3:5、5:4、7:1、10:1；均长 **3.65 次攻击**；最长 10 连是 oracle p0014_A 的 Colonel（66→…→74→FLAG）。
- **62 次链上攻击有 61 次的目标在攻击前是 hidden**（45 次非旗击杀中 44 hidden）。胜局不是“专打 revealed 的弱子”，而是**同一枚可用高子在未知/未揭示目标上连续得手形成的 momentum**。（openbook 有 exact belief，所以“hidden”不是盲猜；generic 则确实是概率攻击。）——这条修正了理论稿初版的错误（见 [ERRATA_chain.md](phase4/ERRATA_chain.md)）。
- **链可以在落后时启动**：6/17 局链开始时我们落后 −1 到 −20；例：generic p0014_A（−6.5→+2.5，General 92→94→96）、openbook p0025_A（−20→−9.5，Marshal 5 连）、openbook p0014_B（+8→+17.5，Colonel 5 连）。
- 例：**generic p0007_B**（60 plies，+25）：COLONEL 从 33 起共 7 次攻击，49→51→55→57 后 59 吃 FLAG；全过程没有 Major+ 损失。**oracle p0014_A**：Colonel 连续 10 击直到旗。**openbook p0025_A**：Marshal 116→118→120→122→124，五连吃旗。

**机制**：在旗是静止的、通常被 BOMB 包围的棋盘上，决定性的不是总 material，而是“**有没有一枚足够强、还活着的子，在一条弱防守线上连续通过 1 到 10 次战斗**”。连续获胜让同一枚子一直处于先手、占据通往旗的线，固定 policy 来不及重新封堵。`material` 差在胜负上的解释力弱：p0006_A 终局 −4、generic p0014_B −3、openbook p0025_A −9.5、oracle p0025_A −8.5 都是**落后的胜局**。

**对程序的直接含义**：
- v1 的 `advance` 对所有棋子同权（Scout 和 Colonel 每格 +1.2），没有“突破子”的概念；`safety` 只按当前邻格威胁，完全看不到“我方正在连杀的 momentum”。
- 但**不要把“hidden 目标”简单解释成“应该少打 hidden”**：胜局的链 61/62 打的是 hidden。风险规避必须条件化在“**这枚子能否承受失败 tail**、当前是否在一条可突破的链上”，而不是禁掉盲攻。v2 的 risk=1 把胜负一起删掉，与这里一致。
- 下一步该实现的是 **combo/momentum 状态**（上一回合刚赢的同一枚 piece，下一步若继续攻击 visible/hidden 都给 bonus；反向敌方连杀高子接近旗时 flag threat 加倍）。这个项**尚未实现**，不是 v3 的 miner/tie/ace 结果。

---

## 2. 败局结构：top-2 先失、MINER 资本、领先是假象

### 2.1 top-2 第一次损失是分水岭

| 首个 top2 损失方 | 局数 | 胜–和–负 |
|---|---:|---:|
| none（双方都没失） | 22 | **13W–0D–9L** |
| same（同一事件双方各失一） | 76 | **4W–0D–72L** |
| **us（我方先失）** | 69 | **0W–1D–68L** |
| them（对方先失） | 13 | **0W–1D–12L** |

- 胜局**全部**落在 none 或 same；**从未在我方先失 top2 后翻盘**。但是**对方先失也不够**：12 负 1 和。
- 68 场 us-first 败局里，**43/68 当时 material 为正，29/68 领先 ≥+5，22/68 ≥+10**；平均从 +2.7 走到最终 −30.8。例：generic p0005_A@15 领先 +12.5 → Marshal 被 hidden SPY 杀；generic p0016_A@121 +53；oracle p0001_B@86 +38；openbook p0009_A@235 +47.5。
- us-first 首事件原因：**对手攻来 48**（MARSHAL 杀 37、SPY 杀 11；其中 38 个 attacker 是隐藏子） + **我方盲攻 hidden 20**（19 个 BOMB、1 个更强）。阵亡类型 GENERAL 48、MARSHAL 20。
- 对方先失 top2 的 12 负里，openbook p0016_B +10→final+17.5 被 MINER 偷旗；oracle p0016_B +9→+38、oracle p0008_A +18→+21.5、openbook p0027_A +12→+12 —— **拿到“许可证”不等于取旗**。

**含义**：不能把“领先”当作局面好；真正的时间轴是“顶子第一次损失”。领先时还要继续围绕 **flag** 做收尾，而不是继续换子。v3 的 `ace_risk` 只对 GENERAL/MARSHAL 的 hidden 攻击加了额外损失厌恶，属第一条的弱化版。

### 2.2 MINER 是资本，不是兵（同口径表）

原稿把“我们 generic 的 89 次 MINER 攻”和“对手三条件合并 357 次”直接对比，口径不一致。严格同条件：

| 条件 | 我方 MINER 攻 | 打 BOMB | 死 | 取旗 | 对手 MINER 攻 | 打 BOMB | 死 | 取旗 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| generic | 89 | 21 (23.6%) | 49 (55.1%) | 0 | 113 | 68 (60.2%) | 8 (7.1%) | 24 |
| openbook | 85 | 30 (35.3%) | 23 (27.1%) | 1 | 95 | 54 (56.8%) | 4 (4.2%) | 19 |
| oracle | 79 | 30 (38.0%) | 12 (15.2%) | 1 | 149 | 89 (59.7%) | 8 (5.4%) | 27 |
| **合并** | **253** | **81 (32.0%)** | **84 (33.2%)** | **2** | **357** | **211 (59.1%)** | **20 (5.6%)** | **70** |

- 对手 MINER 攻击的 59% 是 BOMB（并完成 70 次取旗），我们的只有 32%；我们的 MINER 以 33% 的概率死在普通战斗里，对手 5.6%。我们的 miners 的非 BOMB 攻击 170 次只有 53W（全是 Scout/Spy），84L/33T。
- 输棋的 MINER 损失（openbook）：wins 局均 1.29/5，losses 局均 4.45/5；丢 4+ miners 的 135 局只赢 2 局（且其中一个是 364 步的 long game）。在 81 次被偷旗中，**70 次是 MINER**，58 局（72%）的偷旗链上至少吃 1 个我们的 BOMB。
- 机制：BOMB 只能被 MINER 清除；MINER 若被当普通攻击手死掉，旗就永远打不穿。→ 需要 role discipline：miners 不主动打非 BOMB/FLAG；向可能 BOMB 移动；保护剩余 miners。

### 2.3 领先不是计划，flag 是唯一一种“分”

phase-1 的 161 场败局有 **122 场曾领先 ≥+5、86 场 ≥+10、31 场 ≥+20**（final2 也见：generic 34/40 领先≥5 只1胜）。材料领先只有在“能换成 flag capture”时有意义；lead 是暂时现象，**top2 丢失 + MINER 从旗后钻过去**是主要塌方方式。旗防与收尾必须独立于 material 打分。

---

## 3. 理论指导的 HeuristicV3Agent（已实现，第一次 screen）

[study/agents/heuristic_v3.py](study/agents/heuristic_v3.py) 在 v1 scoring 上增加 5 个**理论项**（默认全 0，zero 时逐位等于 v1；不修改 v1/v2）：

| term | 理论 | 公式（简） |
|---|---|---|
| `miner_discipline` | MINER 是拆弹资本 | `−λ·1[at=MINER]·P(target∉{BOMB,FLAG})·V(MINER)` |
| `bomb_hunt` | 让 MINER 靠近疑似 BOMB | `+λ·1[at=MINER]·Δ(BFS flag-potential of p_BOMB)` |
| `tie_aversion` | 别用高子同级平换（突破链需要它） | `−λ·P(def=att)·V(att)` |
| `ace_risk` | top2 不可先失 | `−λ·1[at∈{GEN,MARSHAL}]·p_loss·V(att)·1[hidden]` |
| `flag_miner_threat` | 旗的最大威胁是 MINER | `+λ·p_MINER(dst)·proximity(dst,own FLAG)·P(win)` |

**screen（phase-1 final.json 的 pairs0–9 = 20 局/臂；baseline：generic 1W，openbook 3W）**

| 臂 | generic W–D–L | openbook W–D–L | 与 baseline 比较 |
|---|---:|---:|---|
| v1 generic / openbook | 1–0–19 | 3–0–17 | baseline |
| `tie`（tie_aversion .3） | **2–0–18** | 2–0–18 | generic +1（p0007_A）; openbook −1（丢 p0006_A） |
| `ace`（ace_risk 1.0） | 1–0–19 | 3–0–17 | 不改 outcome；openbook 17/20 局动作与 baseline 完全一致 → term 很少 binding |
| `miner`（discipline1, bomb_hunt.5） | 0–0–20 | 0–0–20 | 明显伤害 |
| `all`（tie+ace+miner） | 0–0–20 | 0–0–20 | 明显伤害（被 miner 项拖累） |

**怎么读（不拿 p 值糊弄）：**
- `tie` 是唯一有正方向信号的臂，但它是 20 局内的 ±1 胜，openbook 还丢了一场：**不能宣称提升**，只是“值得在真正的 theory-guided combo 版本里继续考虑”。
- `miner_discipline` 的失败恰恰说明理论机制不够：用硬 penalty 禁掉“MINER 打非 BOMB”，会把 MINER 的合法防卫/信息攻击也一并禁掉，整体更差。下一次应改成**软 role**（只惩罚低 p_win 的 MINER 攻击 + 给打 BOMB 的明确 bonus + miner 朝向炸弹），而不是大范围扣分。
- `ace_risk` 只在 openbook 3 局改动作、outcome 不变：它只覆盖了 top2 的 hidden 攻击，而 top2 首损有 48/68 来自**对手攻来**（Marshal 37、Spy 11），不是我们的选择。要防“对手攻来”，需要的是 top2 的 **exposure/threat/见到的敌方高子**，不是攻击风险。
- 所以 v3 不是“成功补丁”：它把我从“盲调 weight”拉回了“机制假设→可证伪的 term”，也明确指出了下一步该改什么。

---

## 4. 下一步（仍由理论指导，不按 p 值）

1. **combo/momentum 项**：要从“上一步做了什么”获得状态（同一枚 piece 刚赢 → 继续攻击 visible/hidden 的 +bonus；敌方同枚连续杀人 → flag threat 加倍）。这是第1节唯一直接推出、但 v3 还没实现的东西。
2. **软 MINER role**：只罚低 p_win 的非 BOMB 攻击；给 MINER 打 BOMB 明确 bonus；给 miner→bomb 的路径 gradient；保留 miner 对 Scout 的自由？数据里我们的 miner 杀 Scout/Spy 的 53 胜并没有换旗；更可能是平白送死。要用局部录像核对再决定。
3. **防 top2 被“对手攻来”**：显式用“敌方 Marshal/Spy 位置已知/概率 + 到我们 top2 的邻接威胁”项；而非只罚我方攻击。
4. **旗防**：当敌方 MINER 的信念距离 ≤2、或旗旁只剩 BOMB 时，优先用可动守卫/攻击；把 `defense` 从 0.15 的“邻旗小分”变成条件触发项。
5. **重新评估**：继续用“直接对决 + vs Ataraxos”双指标；但每次先写理论预测（哪一局/哪个转折会变），而不是只跑完消融看均值。

**局限**：`1–`3 都来自同一组 30 对 phase-1 对局，属观察性；`1 的链结构不是因果证明（胜局也更容易被看到“链”）。`3 的 screen 只是 20 局/臂，不足以否证任何 theory；`miner` 的失败也可能只是 λ 过大或公式错。理论稿的初版链统计有 bug，已在 [ERRATA_chain.md](phase4/ERRATA_chain.md) 更正。

**文件**：[THEORY_OF_VICTORY.md](phase4/THEORY_OF_VICTORY.md) · [structures.json](phase4/structures.json) · [ERRATA_chain.md](phase4/ERRATA_chain.md) · [heuristic_v3.py](study/agents/heuristic_v3.py) · [v3 screen results](phase4/screen/results) · [replay script](phase4/scripts/replay_win_theory.py)
