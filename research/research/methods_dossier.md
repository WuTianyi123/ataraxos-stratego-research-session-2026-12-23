# 不完全信息 Stratego 的无训练策略与 LLM 研究路线

**methods dossier · task-2 · 2026-12-23**

> 关联：task-1 负责 Ataraxos 官方文献与权重/算力可用性审计；本档案只做方法学与评测设计，不重复权重实测。文中所有 URL 均为 2026-12 可访问来源；带「本档案计算」的数值来自 `research/sources/methods/` 下的原文或本地复算脚本。

## 0. 结论摘要

1. **Ataraxos 不是双陆棋，是 Stratego 的 AI**（Sokota et al., *Nature* 658:55–59, 2026；arXiv:2511.07312）。用户真正的问题是：*前沿 LLM 只靠研究游戏、写纯程序（无训练权重），能否在完全不信息博弈中战胜 Ataraxos 这样的 RL 模型？*
2. **公开证据是负面的、但没有不可能定理。** 最好的传统程序（Probe 等 Computer Stratego World Championship 冠军）被 DeepNash 以 97–100% 的胜率击败（DeepNash Table 2），也被 Ataraxos 以 97–99/100 击败；没有已发表的「无训练纯程序」接近 DeepNash/Ataraxos 水平的案例。但「可能」在原则上未被否证；可操作的回答只能来自一个有预注册、有功效、能划出上界的实证研究。
3. **在本机（16 CPU 线程 + RTX 2060 6GB）1–2 天内能搭出的最强无训练族**：规则约束信念（moved/scout/揭晓/计数）+ 约束采样粒子 + 在线对手模型 + 攻击期望 + flag hunting + 浅层（2–4 ply）确定性/信息集搜索 + 手工模板随机化 setup。不要指望它接近 Ataraxos；它更现实的靶子是「打赢随机/贪心/旧式启发式 bot，并把与 Ataraxos 的差距量成带 CI 的上界」。
4. **公平评测的要点**：预注册；duplicate pair（同 pair 的 setups 换色各打一局）+ 不公开的独立 seeds；主指标 score=(W+0.5D)/N；pair 级 cluster bootstrap + 置换检验；对 W/L 附 Wilson CI；报告训练成本与时间控制；明确 open-book/closed-book（是否用公开 arrangements/论文数据）；防 test-set 复用和 hidden-state 侧信道。**100 局只能筛选（p=0.5 时 95% CI 约 ±10pp），400 局才约 ±5pp**；Ataraxos 对 Pim 的 20 局系列本身就 CI 很宽。
5. **最便宜、最有信息量的可证伪实验是「oracle 上界」**：给搜索 agent 偷看真实隐藏类型（完美信息），若这样都大比分赢不了 Ataraxos，那么任何基于它的信念近似都不可能是瓶颈；其次是同一 scaffold 的消融阶梯（belief → opponent model → flag hunting → search depth）与 LLM-authored vs human-authored vs 随机程序 的 A/B。
6. **论文设计**：把问题写成「in this operationalization and compute budget, does an LLM-authored training-free program beat Ataraxos?」——预注册 superiority test，主结果是估计 + CI + 上界；正/负面都如实报告。标题与摘要避免「证明不可能」式表述。

**口径约定。** 「LLM 只通过研究游戏、用纯程序」在本档案中定义为：LLM 可读规则、论文、公开代码与公开数据，写出**不含训练所得神经网络权重**的 agent；程序可以含状态机、规则推理、数学/启发式、对手模型、搜索、自学习规则（tabular/online）等。**在交手时让 LLM 逐步选招**（PokerSkill 路线）是另一条路线，本档案在第 2.6 节单独区分。是否允许用 Ataraxos 公开的 arrangements/论文数字属于「开卷程度」问题，见 §4.6。「战胜」定义为：在预注册的配对赛中，主指标 score 的 95% CI 下界 > 0.5（或预先声明的非劣性/优效性标准）。

---

## 1. Stratego：规则、变体、标准初始布局与信息结构

### 1.1 棋盘与棋子

- **棋盘**：10×10 方格，共 100 格；中间两块 2×2 的「湖」（lake）不可进入、不可越过、也不可穿过，所以可占用 92 格。湖在**第 5–6 行、第 3–4 列和第 7–8 列**（1-indexed；即「从每边数第 3–4 个位置，第 5–6 行」），见 US20040065999A1 的记载与常见实现。
- **部署区**：双方各占自己一侧的 4 行 × 10 列 = 40 格；初始**满格**（10 per row, 4 rows deep）。中间两行（第 5–6 行）开局为空。红方先手。
- **棋子**：每方 40 枚 = 33 枚可动 + 7 枚不可动（6 Bomb + 1 Flag）。等级用 1–10 表示，10 最高。标准配置：

| 兵种 | 数量 | 等级 | 移动 | 战斗规则 |
|---|---:|---:|---|---|
| Flag | 1 | — | 不可动 | 被任意攻击者捕获即输 |
| Spy | 1 | 1 | 1 格 | **仅当主动攻击 Marshal 时**击败 Marshal；其余按等级（即几乎总输）；被 Marshal 攻击也输 |
| Scout | 8 | 2 | 同一条直线任意多格 | 不能越子/越湖；可远距攻击直线上的敌方棋子；只占 1 个行动 |
| Miner | 5 | 3 | 1 格 | 攻击 Bomb 时拆弹并占据其格；其余按等级 |
| Sergeant | 4 | 4 | 1 格 | 按等级 |
| Lieutenant | 4 | 5 | 1 格 | 按等级 |
| Captain | 4 | 6 | 1 格 | 按等级 |
| Major | 3 | 7 | 1 格 | 按等级 |
| Colonel | 2 | 8 | 1 格 | 按等级 |
| General | 1 | 9 | 1 格 | 按等级 |
| Marshal | 1 | 10 | 1 格 | 按等级；被 Spy 偷袭会死 |
| Bomb | 6 | — | 不可动 | 非 Miner 的攻击者被消灭且 Bomb 留在原地；Bomb 不主动攻击 |

> 来源：DeepNash 附录 Table 1/Game Rules（arXiv:2206.15378）；Ataraxos 附录 A 与 Extended Data Fig. 3；ISF 规则 §5；Hasbro 官方规则。棋子数常被二手网页写错（如把 Scout/Minor 写错），实现时以原论文表为准。

### 1.2 标准规则（Hasbro 2002 / ISF 2006 共同部分）

1. **秘密布阵**：双方在各自 4×10 区域内秘密放置 40 枚棋子，类型朝自己、背面朝对手。**标准 Hasbro 与 ISF 规则都允许 40 枚在己方 4 行内任意布置，Flag/Bomb 没有法定位置限制**（UltraBoardGames 转述 Hasbro：「Place them anywhere in the last four rows」；ISF 5.1）。「Flag 放后排、Bomb 围住 Flag」是强惯例，不是规则。部分实现/benchmark 额外加限制：如 DSGBench 的 Stratego 手动要求「Flag 必须放在后两行」；若采用须明确写出来，且不可与 HASBRO/ISF 结果混比。
2. **先后手**：红方先走（ISF 5.1；DeepNash；UltraBoardGames）。双方轮流行动，每回合移动一枚己方棋子，或攻击相邻（或 Scout 可及）的敌方棋子。无「跳过」。
3. **移动**：除 Scout 外，所有可动棋子正交方向移动 1 格到空格或敌方格。Scout 可沿一个正交方向穿过任意多个空格的直线，停在一个空格或敌方格上（不可越子、越湖）。不可斜走；不可入湖；不可停在自己棋子上。
4. **攻击**：移动到敌方棋子的格子即发起攻击。**双方棋子都揭示**（实体 ISF 规则 §8.1 是攻击方先报等级、再守方揭示；数字实现多在战斗后同时展示两者的类型）。高等级胜、低等级被移除；等级相同则两者一起移除；攻击方胜则占据被吃棋子的格子，守方胜则留在原位。
5. **特殊战斗**：Miners 胜 Bombs（仅 Miner 攻击 Bomb 或 Bomb 被 Miner 攻击）；Spies 只在主动攻击 Marshal 时胜；其余棋子攻击 Bomb 都会被消灭；Flag 被任何棋子捕获即输；Bomb/Flag 不能移动。
6. **胜负**：捕获对方 Flag；或对方**没有任何合法走法**（ISF：a movable piece is a piece that still has at least one legal move）。双方都没有合法走法则和棋。除上述外，和棋可由双方同意、仲裁或时间规则产生。
7. **竞技规则（ISF）**：
   - **两格规则（Two-Squares Rule）**：同一枚棋子不能连续 3 次以上在同样的两格间来回（不论是否攻击）；Scout 的「经停格」也算（ISF §10）。这一规则使「步数限制」与棋子的历史有关。
   - **连续追击规则（Continuous-Chasing Rule）**：同一方不得无限连续追逼；若某次威胁会造成 Chase 中已出现过的局面，除非目标格是上回合前的格子，否则非法。定义：threat = 走到对方棋子相邻格；evade = 被威胁后移开；chase = 交替 threat/evade；chasing = chase 中做 threat 的一方（Ataraxos 附录 A；ISF §11）。
   - **线上 200-move 规则**（Strategus）：连续 200 手没有战斗即和棋。Ataraxos 对 Pim 的 20 局评测使用 15+3 时间控制（每人 15 分钟基础 + 每手 3 秒）与 Strategus 默认规则。
   - 时间耗尽、双方同意、仲裁判和等；ISF 的完整和棋条款见 §12.3。
8. **DeepNash 的非标准自动和棋**：训练/评测用「总步数 2000」或「连续 200 步无攻击」和棋；这是它自己的设定，不是通用竞技规则。Ataraxos 的正式在线评测用 200-move 规则、15+3 时控；其 training figure 中又提到 100-move rule，复现时务必对齐用的是哪套。
9. **可选 Hasbro Tournament Rules（非标准、默认关闭）**：Aggressor Advantage（同等级战斗攻击方胜）、Silent Defense（守方不揭示等级，只宣布结果；Scout 攻击例外）、Rescue（进入对方底线可救回一枚被吃棋子，最多 2 次）。这些会改变信息结构，不要默认开启。

### 1.3 变体（与本研究相关的）

- **Barrage Stratego**：每方 8 枚：1 Flag、1 Bomb、1 Spy、2 Scout、1 Miner、1 General、1 Marshal；同一 10×10 棋盘、40 格部署区（Ataraxos 附录；Pipeline PSRO 附录 B；ISF 的 Barrage 定义）。Ataraxos 也用同套方法在此拿到「首个超人类」成绩（四个 50 局系列全胜）；它是比经典 Stratego 小得多的试验床，但状态空间依然很大。Barrage 的 Ataraxos 训练设定：连续 100 手无战和棋、2000 手和棋。
- **Stratego Duel**：更小的 10 枚版本（40 格区间内任选 10 格布阵，见 strategogameonline）；适合作为 toy ablation，但不是主战场。
- **Stratego Waterloo**（2015 年，Jumbo）、**Ice vs Fire**、**Stratego Junior** 等换皮/规则变体；与标准版存在规则差异（例如 Waterloo 的胜利条件不同）。本档案只以 classic（40 枚）与 Barrage 为主。
- **DSGBench 的 “Strategy”** 是经典 Stratego 的文本化 benchmark 变体（有 Random Placement / Fixed Placement 两种场景；Flag 须放后两行；见 arXiv:2503.06047 附录 J）；不能把其胜率和经典规则的在线赛果直接比较。

### 1.4 信息结构（这是整个问题的核心）

**形式化。** Stratego 是两人零和、有限、完美回忆的不完全信息扩展式博弈：无外部运气（布局完成后转移完全确定），隐藏信息来自双方同时的私有布阵选择以及未揭晓的棋子类型。不用 POMDP 的单 agent 视角，因为对手会根据你的策略调整，信念是**策略依赖**的。

对玩家 i 在历史 h 的信息集 I_i(h) = {h' : O_i(h') = O_i(h)}，信念：

    b_i(t | h) ∝ P(h | t) · P(t),   t 为与 O_i(h) 相容的隐藏类型指派

其中 P(t) 是对手布阵的先验，P(h|t) 是给定类型指派后对手走出这条行动序列的概率（因此含对手的混合策略）。这意味着「只看合法性」的均匀后验是一个近似，不是「正确」后验；但它是 policy-independent 的安全默认值。

**玩家看到什么。** 自己的全部棋子类型；双方棋子的格子；每次战斗后双方被揭晓的类型（在实体规则中先攻方报等级；数字实现多为同时揭晓）；对手是否移动过该子、移动路径（长距离 = Scout）；被吃棋子的类型（由揭晓/被吃可知）；双方剩余各类型的数量（由初始计数减已知可推）；「某子从未移动」等信息。

**玩家看不到什么。** 对手仍未揭晓棋子的类型指派；对手的布阵先验/策略（只能通过行动估）。一个棋子「从未移动」不能证明是 Bomb/Flag（也可能只是被堵住/没有好走法）；「移动过」则一定不是 Bomb/Flag；长距离移动一定为 Scout（且是公共信息）。

**可直接硬约束（无需对手模型）：**
- 已揭晓：类型固定；已死亡的棋子类型公开；全局各类型剩余数量 = 初始 − 死亡 − 已揭晓存活；
- 对手移动过任何距离：该子 ∉ {Bomb, Flag}；
- 对手一次移动 ≥2 格：该子 = Scout；
- 若对手棋子攻击我方已知等级 r 且存活：它必须能击败 r（或 Spy 偷袭 Marshal 的特例）；若攻击后死亡或同归于尽：它的等级 ≤ r（或相等）等，可按战斗函数反推候选集合；
- 若对手 Miner 攻击到 Bomb 并存活：该子 = Miner；
- 未移动的子仍可能是任意类型；落入我方的「被威胁」状态等也是历史推断的一部分（Ataraxos 的 infostate 里还有 threaten/evade/actadj 等通道）。

**关键数量级（照原论文口径）：**
- DeepNash 报告棋盘游戏树约 10^535 个节点；每方初始有约 10^66 种「deployments」（若把位置与可区分棋子都算上）；Ataraxos 报告「超过 10^33 种 piece configurations」。这些是不同计数口径（10^33 是 40 个方格的类型指派数：40!/(2!3!4!4!4!5!8!6!)，把同名棋子视为不可区分——本档案复算级数一致）。不要把 10^33/10^66/10^535 混着引用。
- DeepNash 的 public-info tensor `Pub_i[r,c,t]` 是「所有与行动序列合法相容的类型指派的均匀分布」下的每格边缘：已揭晓 = 1；移动过的未知子先排除 Bomb/Flag 再按未揭晓计数归一；从未移动的子不排除 Bomb/Flag。它不含全局相关性，也不含「对手策略」信息；优点是 policy-independent、可 O(1) 更新。
- Ataraxos 的 belief network 是在自对弈数据上**学到**的策略依赖后验，可生成联合的隐藏配置样本（见 §2.5）。

**Bluff 与反事实。** ISF 第 16 条明确允许口头虚张；数字博弈只保留「走子」这一信息通道。因此隐藏信息既可能被披露，也可能被「表演」。一个优秀的对手模型需要解释观察到的行动概率（而非只做逻辑约束）；但任何「均衡」信念还需要考虑对手在反事实历史下的行为（这是 CFR 类方法的用武之地，也是无训练方法最难的部分）。

---

## 2. 公开文献：强程序、启发式、搜索与「无训练」的上界

### 2.1 有公开记录的最强启发式/程序化 Stratego bot

| 程序 | 来源/荣誉 | DeepNash 对局结果（W / D / L，DeepNash 视角） | Ataraxos 对局结果 | 可获得性 |
|---|---|---|---|---|
| **Probe** | Computer Stratego World Championship 2007/2008/2010 三冠；2007 17–0–3、2008 22–3–0、2010 24–3–3；之后 Heroic Battle Android app | 30 局：100.0 / 0 / 0 | — | 闭源；旧版 Windows shareware，无自动对弈接口；DeepNash 用 v2.0.37 Expert，三种风格各 10 局 |
| **Master of the Flag** | 2009 冠军 | 30 局：100.0 / 0 / 0（其只执蓝） | — | 闭源 |
| **Demon of Ignorance** | 开源 Java；DeepNash 用它做基准 | 800 局：97.1 / 1.8 / 1.1 | — | 开源：https://github.com/braathwaate/stratego |
| Asmodeus | Stratego Evaluator（2012 澳洲高校赛） | 800：99.7 / 0 / 0.3 | 100 局 99 胜 | 源码在 evaluator 仓库 |
| Celsius | 同上（2012 亚军） | 800：98.2 / 0 / 1.8 | 100 局 98 胜 | 同上 |
| Celsius 1.1 | 同上 | 800：97.9 / 0 / 2.1 | 100 局 97 胜 | 同上 |
| Peternlewis | 同上（2012 冠军；1997 年的程序，无搜索树；低子追逐，后段使 8 级攻未动子） | 800：99.9 / 0 / 0.1 | 100 局 98 胜 | 同上 |
| Vixen | 同上 | 800：100.0 / 0 / 0 | 100 局 99 胜 | 同上 |

数据源：DeepNash arXiv:2206.15378 §3.2 Table 2；Ataraxos arXiv:2511.07312 §Application to Other Games；冠军记录来自 Wikipedia Stratego（oldid 1188180656）；2012 赛事与 agent 描述来自 `braathwaate/strategoevaluator` 的 README。

**可直接拿来评测的公开资产：** `https://github.com/braathwaate/strategoevaluator`（经理程序 + `agents/` 下 asmodeus, celsius, celsius1.1, peternlewis, vixen, hunter, ramen 等源码，以及 basic_python/basic_cpp/basic_java 骨架；README 说仅 Linux，2012 年代码多为 Python 2；`ramen` 有无限追逐 bug）。`https://github.com/braathwaate/stratego`（Demon of Ignorance Java 实现）。这正好给了我们**不依赖 Ataraxos 权重**的本地对手池：2012 年的这组 bot 是 Ataraxos 论文里 97–99% 的参照物，也是新 agent 必须至少超过的门槛。

**重要更正：DIVAT。** 我检索了 web、Scholar、锦标赛名录与仓库，**没有任何可核实的 Stratego 程序叫 DIVAT**。同名 DIVAT 是 University of Alberta 的扑克赛后分析工具（Darse Ignorant Value Assessment Tool），用于低方差评估扑克策略（见 poker.cs.ualberta.ca 的论文）。请勿把 DIVAT 当作 Stratego agent 引用；若 lead 有具体出处，请回传核对。

**旧 bot 的定位。** DeepNash 称它们是「state-of-the-art Stratego bots」，并说 97%+ 的胜率说明已经「overwhelming」；Ataraxos 论文则说 99/98/97/99/98 的胜率说明 Stratego Evaluator 基准现在只「meaningful only as a sanity check」。这两条是本问题最有力的间接证据：**纯启发式程序在历史最好水平上也远未达到 RL 的强度**。

### 2.2 经典启发式、对手建模、α-β / expectimax / quiescence

- **Stankiewicz & Schadd（2009）**，*Opponent Modeling in Stratego*：用贝叶斯方法逐子维护「是各等级的概率表」，在每一步行动/战斗后更新并按「每子概率和 = 1」「每等级总数 = 剩余计数」两套约束交替归一化；报告被猜中未知棋子的比例显著提高。它是后面所有 Bayesian belief/opponent modeling 的直接祖先。[Semantic Scholar](https://www.semanticscholar.org/paper/Opponent-Modeling-in-Stratego-Stankiewicz/bdfa156910a9be849b711e2f610ab77aa8caa118)
- **de Boer, Rothkrantz & Wiggers（2008）**，*Invincible – A Stratego Bot*，IJIGS 5(1)：Master 论文与期刊版；每枚敌子有逐等级概率，更新后归一化；用加权材料评估；有专门的开局/搜索工程。作者 Vincent de Boer 后来是 DeepNash 合作者（也是世界冠军选手）。[DBLP](https://dblp.org/rec/journals/ijigs/BoerRW08.html) · [TU Delft 页面](http://www.kbs.twi.tudelft.nl/Publications/MSc/2008-deBoer-Msc.html)
- **Schadd & Winands（2009）**，*Quiescence Search for Stratego*（BNAIC 2009）：指出不完全信息下 quiescence search 的两个问题——搜索开销与信息增益有限——提出 Evaluation-Based Quiescence Search（EBQS），实验提升棋力。[Semantic Scholar](https://www.semanticscholar.org/paper/Quiescence-Search-for-Stratego-Schadd-Winands/bc1543fcc4af5639c6db0f026584c3036e18abf8)
- **Arts（2010）**，*Competitive Play in Stratego*（Maastricht MSc DKE 10-05）：系统评估 alpha-beta + 迭代加深 + 历史启发 + 置换表 + Star1/Star2/StarETC（不确定性的 *-minimax 家族）+ multi-cut；摘要说 Expectimax + 历史启发 + αβ + TT 可剪 74.06% 的节点；也坦承「复杂性下纯搜索+评价函数在可预见的未来不可解」。https://project.dke.maastrichtuniversity.nl/games/files/msc/Arts_thesis.pdf
- **相关 thesis 群**（方法均属同一族，未逐一核验质量）：OMStratego（BSc，贝叶斯 opponent modeling + 归一化）、Luc Bruynooghe 等的 MCTS/CNN 论文、若干 MCTS + opponent modeling 的 Louvain/Maastricht 硕士论文；这些可作为实现细节参考，但不要当强结果引用。
- **Schadd（2011）**，*Selective Search in Games of Different Complexity*（博士论文）：选择性搜索方法总览。[Google Scholar](https://scholar.google.nl/citations?view_op=view_citation&hl=en&user=va7YUIwAAAAJ&citation_for_view=va7YUIwAAAAJ:hqOjcs7Dif8C)
- **Stratego Evaluator（Moore, 2012）**：公开的 manager + 协议；Ataraxos 文献引作 [45]。https://github.com/braathwaate/strategoevaluator

**这族方法的共同结构**：逐子类型概率 + 归一化 → 基于概率的边缘评估（攻击期望）→ αβ/expectimax（对不同可能世界做 chance 节点；或 *-minimax）→ 置换表/移动排序 → 手工 eval（材料、机动性、flag 安全等）。**它们是本地 1–2 天最可复用、最可解释的路线。**

### 2.3 确定性/完美信息 Monte Carlo 与信息集搜索（PIMC / IS-MCTS）

- **PIMC（Perfect Information Monte Carlo）**：从当前信息集采样一个与观测一致的「世界」（隐藏类型指派），在该完美信息世界中做 MCTS/alpha-beta，得候选动作价值，再跨世界平均。实现最简单，也是最容易被高估的。
- **Strategy fusion / non-locality**：Long, Sturtevant, Buro & Furtak（2010，AAAI 24:134–140）系统分析 PIMC 为何「理论上错却常常有效」，指出 search 会在不同世界选择不同动作（把对手未知信息当成已知），并会给某些动作虚高的价值；在某些游戏结构中完全失效。https://doi.org/10.1609/aaai.v24i1.7562
- **IS-MCTS（Information Set MCTS）**：Cowling, Powley & Whitehouse（2012，IEEE TCIAIG 4:120–143）提出三种信息集 MCTS，节点代表信息集而不是单一状态，并在多个不确定游戏中验证；还比较不同处理隐藏信息/随机性的方法。https://doi.org/10.1109/tciaig.2012.2200894 ；Whitehouse et al.（2011）Dou Di Zhu 的 determinization + ISMCTS：https://doi.org/10.1109/cig.2011.6031993
- **对 Determinization 的改进**：re-determinization / EPIMC（postponing reasoning，2024）等；2026 CoG 仍有「Evaluation of PI-MCTS in Imperfect-Information Games」的横评（12 个桌游，PI-MCTS vs OL-MCTS vs IS-MCTS）：https://ieeexplore.ieee.org/document/11778877 。
- **对 Stratego 的含义**：朴素 PIMC 的「每个世界各选最优」会造成 strategy fusion，尤其在 33 个未知类型、flags/bombs 位置主导的区域。更稳妥：① 根节点只在同一个信息集下选一个动作（对世界平均的值只用于根决策）；② 用 IS-MCTS 的「共享统计」；③ 用「世界平均的固定策略」估计而不是把世界当完全已知。

### 2.4 CFR、均衡求解与现代不完全信息搜索

- **CFR**（Zinkevich et al. 2007，NeurIPS 20）与 **MCCFR**（Lanctot et al. 2009，NeurIPS 22）：在信息集上做反事实遗憾最小化；CFR 的**表格**实现要为每个信息集存 regret/policy，在 Stratego 的 10^33 级类型状态前不可行。https://proceedings.neurips.cc/paper/2007/hash/08d98638c6fcd194a4b1e6992063e944-Abstract.html ；https://papers.nips.cc/paper_files/paper/2009/hash/00411460f7c92d2124a67ea0f4cb5f85-Abstract.html
- **DeepStack**（Moravčík et al. 2017, Science 356:508–513）、**Libratus**（Brown & Sandholm 2017, Science 359:418–424）、**Pluribus**（Brown & Sandholm 2019, Science 365:885–890）：poker 上用 CFR 变体 + 抽象/子博弈重解；它们的隐藏信息空间只有 10^3–10^6 量级，和 Stratego 不在一个档次。
- **ReBeL**（Brown et al. 2020, NeurIPS；arXiv:2007.13544）：递归公共信念状态搜索 + 自对弈训练的 value/policy 网络（「公共状态 + 信念状态」的 search）。需要训练；其公共状态数量在 Stratego 下也是致命瓶颈。
- **Student of Games**（Schmid et al. 2023, Science Advances 9:eadg3256；arXiv:2112.03178）：通用搜索+学习框架，可在完全/不完全信息游戏上用。依然是「学习」。
- **Pipeline PSRO**（McAleer et al. 2020, NeurIPS；arXiv:2006.08555）：用 Barrage Stratego 做 large-game 近似 Nash 求解的 benchmark。
- **Ataraxos 自己（2026）对 CFR 路线的判断**：最成功的方法是基于公共信息的状态变换，但其代价随隐藏信息量增长；Stratego 的隐藏信息使这类变换不可行。论文说 Ataraxos 的搜索「ultimate bounded because it is mimicking a single update step」，建议未来用 knowledge-limited subgame solving。
- **结论**：CFR 对本问题的直接价值是概念性的（反事实价值/公共信念状态），不是 1–2 天内的可行主线。没有检索到「全量 Stratego 上 CFR 达到强水平」的已发表结果。若要用，可考虑**小变体/残局**（如 Barrage、或残局子博弈）作为可解释性实验。

### 2.5 学出来的最强基线：DeepNash 与 Ataraxos（用于校准差距）

**DeepNash（Perolat et al., Science 378:990–996, 2022; arXiv:2206.15378）**
- model-free 自对弈 RL（Regularized Nash Dynamics, R-NaD），**测试时不搜索**；setup 与走子联合学习。
- 计算（Ataraxos 的 retro 计算）：1024 个 TPU v3 节点、2–3 个月、约 55 亿局、5–10 万亿训练样本；论文报告在 Gravon 上 2022 年及历史 top-3、84% 胜率；对旧 bot 97–100%（见表）。
- 注意战果的批评（Ataraxos 论文）：Gravon 当时 2022 年榜只有 25 人；42/50 的一波在线对局并非最强对手；2023 世锦赛 demo 19 胜 9 负，对顶级选手（含 Pim）多负。DeepMind 对 Ataraxos 的正式对局邀请回应：DeepNash 代码已不可用（Ataraxos §Contextualization）。

**Ataraxos（Sokota et al., Nature 658:55–59, 2026; arXiv:2511.07312）**
- 设计：**setup net（12.6M）+ move net（14.7M）+ belief net（57.1M）**；两个相互依存的自对弈过程（setup / move）+ 在最终 move net 的自对弈数据上训练的 belief net；测试时 belief 采样 + rollouts + update-equivalence 搜索。
- 计算：16×H100 1 周（RL）+ 4×H100 4 天（belief）；约 1.63 亿局、2080 亿 environment steps、8.56M 次 move 梯度更新、99.5k 次 setup 更新；自称成本 <$8k、约 DeepNash 的 1/500 compute、1/30 自对弈局数、1/100 训练样本。
- 评测：vs Pim Niemeijer 20 局 **15 胜 4 和 1 负**（eff. win rate 85%）、若 i.i.d. 假设下一侧二项检验 p<2.6e-4；2025 世锦赛 demo 40 局 38 胜 2 负；对 5 个 Stratego Evaluator bot 各 100 局：99、98、97、99、98 胜；Barrage 4 个 50 局系列全胜（聚合 p<1.3e-5）；Hanabi SOTA、斗地主 SOTA。
- **搜索机制（重点，见 §2.7）**：不建显式 MCTS 树；belief 采样隐藏配置；对每个动作做 1000 条 depth-40 的 rollout；用 move net 的 value 均值 q̂；再做一次带 reverse-KL 的「一步策略更新」：π ∝ [e^q̂ ρ^α πθ^β]^(1/(α+β))，α=0.002（磁吸政策 ρ = 均匀合法动作），β=0.02（move 网络 πθ）。
- 消融：去掉向 move net 的 reverse KL 会让 search 崩到比 move net 更差（search overfit）；用 uniform-policy belief 取代 learned belief 也下降；40-ply/1000-rollout 在 1×H100 上约 **1.26 s/move**（快于人类 15+3）。
- 局限：search 增益有上限；无 DeepNash 对照（代码不可用）；Ataraxos 不 adapt；其 belief 依赖 self-play 分布。

| | DeepNash | Ataraxos |
|---|---|---|
| 年份/出处 | Science 2022; arXiv:2206.15378 | Nature 2026; arXiv:2511.07312 |
| 学习 | model-free self-play RL, no search | self-play RL + belief net + test-time search |
| 训练算力 | ~1024 TPU v3, 2–3 月; 5.5B games | 16 H100×1w + 4 H100×4d; 160M games |
| 旧 bot 结果 | 97–100% (表 §2.1) | 97–99/100 |
| 人类结果 | Gravon top-3, 84% | 15W-4D-1L vs Pim; 38-2 demo |
| 开放代码/权重 | 无（代码已不可用） | 代码+权重+arrangements 公开（MIT；GitHub AtaraxosAI） |

### 2.6 LLM 相关（与本研究直接相邻）

- **LLM 直接作为玩家较弱**：GameBench（Costarelli et al., NeurIPS 2024）中 GPT-4 等基线与人类差距大、甚至低于随机；DSGBench（Tang et al. 2025, arXiv:2503.06047）在 6 个游戏（含 Stratego）上评测六个 LLM，并指出在 Stratego 这类不完全信息游戏中，LLM 常在「获得新信息后不修正信念」。这些支持「让 LLM 在回合中直接下棋」不可行。
- **LLM 写程序/工具**：Code World Models（Lehrach et al., arXiv:2510.04542, ICLR 2026）让 LLM 把规则写成可执行 world model（状态转移/合法动作/终止），再让经典 MCTS 使用；并生成 heuristic value 与不完全信息下的 inference 函数；10 游戏（5 个不完全信息）中 9/10 优于或持平 Gemini 2.5 Pro 直接下棋。**这是「LLM 写规则+启发式+对手推断，再交给搜索」的最接近模板。**
- **Prompt-based LLM 玩家**：Strategic Reasoning with Language Models（arXiv:2305.19165）；Game Theory Meets LLMs 综述（arXiv:2502.09053）总结了 LLM 在战略推理中的系统性不足；PokerSkill（arXiv:2605.30094, 2026）用**人类专家规则库作为结构化动作接地**，让 GPT-5.5/Claude 在不训练、不调用 solver 的情况下打 HUNL 到约 −57 ± 21 mbb/hand，并超过 Slumbot——但它是「LLM 在环选动作」，不是「LLM 写一个纯程序」；可作为「LLM 知识 + 程序化界面」价值的正面对照。
- **LLM 做程序搜索/算法设计**：FunSearch（Romera-Paredes et al., Nature 2024, DOI 10.1038/s41586-023-06924-6）、AlphaEvolve（Google DeepMind, 2025）、Evolution of Heuristics（EoH, arXiv:2401.02051, 2024）、Voyager（arXiv:2305.16291, 2023）表明 LLM + 可自动评估的搜索环可以改进启发式/程序。**这对「LLM 手写 heuristic agent」是直接的方法学支撑**：给 LLM 一个可执行的 evaluator，让它提出并迭代代码，类似 FunSearch 之于数学构造。
- **评测/污染**：LLM benchmark 污染的系统综述（ACL 2026, https://aclanthology.org/2026.gem-main.50.pdf）给出检测与分类法；Stratego 的评测同样要防「测试集出现在预训练/上下文」。

### 2.7 Ataraxos 的 search/belief 详细要点（与本地设计对齐）

1. **belief**：给定当前信息状态 x，输出对手隐藏棋子的类型分布，并**采样**联合配置（不是逐格边缘独立采样）。采样数约为 1000 / 合法动作数（每个合法动作至少 1 条组合）。belief 在最终 move net 的自对弈数据上训练，是「策略依赖的后验」。
2. **rollout**：对每个候选首着，做约 1000 条 depth-40 的 rollout；首着后 39 步双方都按 move net 走（不是随机 rollout）。
3. **value**：用 move net 的 value 输出在到达的 depth-40 状态上取平均，得 q̂(a)。
4. **action**：一步「更新等价」策略改进，π ∝ [e^q̂ · ρ^α · πθ^β]^(1/(α+β))；ρ 是「均匀选择合法动作」的磁吸政策，πθ 是 move net；α=0.002，β=0.02。然后从 π 采样（混合策略，非 argmax）。
5. **为什么有搜索**：Ataraxos 说它是「做一次额外的 damped self-play RL update」；其理论来自 update-equivalence（Sokota et al. 2024, ICLR；arXiv:2304.13138）。
6. **没有显式树**：只有 rollout 平均 + 闭式更新；这使它比 AlphaZero 式 MCTS 更简单，但搜索增益上限受「一次更新」限制；论文建议 future work 做 knowledge-limited subgame solving。
7. **setup**：从 setup net 直接采样（无搜索）；还做左右镜像随机化保持对称；约 2/3 的 setup flag 被 Bomb 围住；偏好靠前的 Marshal 等 aggressive style，且人类观察其「高 Bombs 在后两排，角 flag 更多」。
8. **对我们设计的启示**：① 如果要在本地复刻 Ataraxos 的搜索，成本主要在 belief 采样与 1000×40 rollouts 的 network 前向（H100 1.26 s/move）；2060 6GB 即便权重能加载，也几乎不可能以 paper 的 1000 rollouts 等强。② 它证明**「belief + 浅层 rollout + 学习价值」可以非常强**，但没有给「纯手工 belief/value」任何可行性证据。③ 它的 search 依赖 move net 作为 rollout 政策与 value 函数；没有训练网络时，等价物只能是手工评估 + 手工 rollout 策略，而后者已经在旧 bot 上证明天花板有限（§2.1）。

---

## 3. 本机可落地的最强「无训练」策略族（16 CPU 线程 + RTX 2060 6GB，1–2 天）

### 3.1 「无训练」的层级与用途

- **T0 闭卷**：只读规则、公开论文文字、公开代码思想；不调用任何训练得到的权重、不读 Ataraxos 的 arrangements 文件；可手写、可离线调超参（见 T1 的说明）。
- **T1 黑盒调参**：用 dev 局（不是 test）调权重/深度/温度，不做梯度学习；可视为「LLM 研究循环」的常规部分。
- **T2 开卷数据**：使用 Ataraxos 公开的 arrangements 池/论文图表里的 setup 分布作为先验（不是权重）；可能导致显著不公平优势，需单独报告。
- **T3 用权重/训练**：加载 Ataraxos 权重、训练网络/自对弈——已经不是用户所说的「纯程序」。

> 建议论文主条件 = T0；T1 是方法的一部分（要报告调参预算与 dev/test 分离）；T2 作为「信息可用性」消融；T3 另题。任何「使用了公开 arrangements → 赢了」的结论必须同时报 T0 对照。

### 3.2 架构总览（LLM 可直接写的模块）

    O_t = （own types, board occupancy, battle log, move history, public counts）
     → ① 规则状态机（合法性：moves、两格规则、连续追、终局）
     → ② 确定性信念约束（moved/scout/揭晓/计数/战斗反推）
     → ③ 概率信念（约束采样粒子 + prior + 对手模型 likelihood）
     → ④ 候选走法特征：攻击 EV / flag hunting / 位置 / 信息价值
     → ⑤ 浅层搜索：2–4 ply expectimax（跨世界平均）或 IS-MCTS
     → ⑥ 随机化策略（softmax / 混合）→ 合法动作

**最重要的工程约束**：referee 只给 `O_t`，不给对方真实类型；用同一个 `step(action)` 接口。任何从日志/文件读隐藏状态的写读都是漏洞。

### 3.3 信念一：硬约束（必须先做，便宜、可解释）

维护每枚未揭晓敌子的**可能类型位集**（12 种，或 10 种可动 + BOMB + FLAG）：
- 已揭晓 → 固定；已死亡 → 从计数扣除；剩余总数 = 初始 − 已死亡 − 已揭晓存活；
- 该子移动过 → 去掉 BOMB / FLAG；若曾一次移动 ≥2 格 → 只能是 SCOUT；
- 该子主动攻击并存活 → 其类型须能胜守方（可用 combat 函数反推）；若被反杀/同归于尽 → 其类型不能胜守方（含相等）；
- Miner 与 Bomb 的战斗结果可锁死 Miner；
- 敌子从某格走过 scout 的直线（若暴露）→ 是 Scout；
- 我方的「被威胁/evade/被保护」是历史事实，也应保留（Ataraxos 的 infostate 有这些通道；可先简化）。

然后做**约束传播**（如：某子只剩一种类型 → 固定；某类型只剩一个可能子 → 固定）与**全局计数**约束；可以用简单的 DFS/匹配或局部搜索，不需要真正解 CSP。**错误率检查**：对随机自对弈位置，验证真实类型始终在允许集合内；否则规则/日志有 bug。

### 3.4 信念二：约束采样与粒子滤波

1. **初始先验 P(t)**：从 handcrafted setup 分布（§3.8）生成候选 setup；采样式「back row flag + bombs around」等。若用开卷，可考虑以 Ataraxos arrangements 池为经验先验（单列为 T2）。
2. **精确约束下采样一个世界**：把剩余未揭晓类型多重集随机派给允许的格子（顺序随机 + 拒绝/回溯）；若只在边缘层次上不够，用 MCMC（随机交换两枚未揭晓子的类型，保持各自约束与计数）生成。
3. **粒子滤波**：维护 K 个完整类型指派（K=50–500）。对手每走一步：对每个粒子用**对手模型**给该步似然 w_k ← w_k · P(a_opp | world_k, history)；不合法/不可能的粒子权 0；重采样（系统重采样）避免退化；战斗/揭晓 = 过滤。
4. **对手模型 likelihood（手工，简）**：
   - M0：对所有与约束一致的合法步近似均匀 → 等价 DeepNash 式「合法一致均匀」边缘，但保留联合相关性；
   - M1：1-ply 理性：P(a | w) ∝ exp(β · (我们的手工 eval 下对手的即时收益))——「能白吃你的强子，就大概率吃」；
   - M2：加特征（如：高级子比较不轻易攻击未知格；攻击已知弱子更可能；被威胁时更可能逃；长距离 Scout 揭示后行为）。用网格/在线 logistic 拟合权重。
   - 对手建模的**方式**也要诚实：在「无训练」限制下，M2 的参数只能来自 dev 局或在线（同一局内）更新；若用大量 Ataraxos 局拟合，属于 T1/T2 的灰区，要写明。
5. **诊断**：在留出局上算逐格类型 log-loss/Brier/top-1 准确率（按真值），以及「真世界是否被粒子覆盖」。若约束粒子相对 uniform 没有改进，就不要把精力放在 belief 上。**一个常见的坑：belief 越像真实世界不等于棋力越强；要通过消融确认。**

### 3.5 攻击期望与信息价值（可解释的核心）

对已知我方攻击子 a（等级/类型已知）与目标格 s 的敌方分布 p_t = b(t | h)（t ∈ 12 类型）：

    EV_attack(a,s) = Σ_t p_t · payoff(a,t) + λ_info · InfoGain(a,s) − c_move

其中 `payoff` 用「材料差 + 局部位置」：
- 胜：+V(t)（对方被吃，我占 s）；平：+V(t) − V(a)；负：−V(a)；
- 对 t=Flag：直接为「胜」，赋 V(Flag)≈极大；
- 对 t=Bomb：a 非 Miner → −V(a)；a 是 Miner → +V(Bomb)（Bomb 被拆）；
- 对 t=Spy（若我方 a=Marshal）：a 被 Spy 攻击会死；a 攻击 Spy 时按等级 a 胜（因为 Spy 仅对主动攻击 Marshal 有特惠）；`combat(a,t)` 照规则写。

`InfoGain` 的用途：**攻击必然揭示我方 a 的类型（对手获知）**；也揭示对方 t（我方获知）。可用「后验熵减少量」与「自己身份暴露的代价」来近似：
- 对方看到我方 a 等级后的损失 ≈ `λ_self · value_of_reveal(a)`（高价值子被冒风险暴露更贵）；
- 我方获得 t 的收益 ≈ `H(p) − E_t[H(p | t)]` 或近似 `1 − max_t p_t`；
- 对 Scout 的试探成本低，应有更高的 information premium；对我方高等级子主动攻击未知目标要有更高风险折扣。DeepNash 学到的「宁可不吃 6 也要藏 9」正是这种 trade-off；手工系数可当作可解释代理。
- 「等待/走动」也是候选：将 EV_attack 与最好无攻击步的 Q 比较（不要仅对攻击求 max）。

**建议的材料价值初值**（dev 调，不是真理）：Marshal 11、General 9、Colonel 7、Major 5.5、Captain 4.5、Lieutenant 3.5、Sergeant 2.5、Miner 3.5（Bomb 存在时更高）、Scout 1.5、Spy 2（对方 Marshal 未死时更高）、Bomb 3、Flag 大。也可以按「相对剩余最高等级」动态调整（如 10 与 9 差距在残局放大）。

### 3.6 Flag hunting

- 后验 `P_flag(s)` 由粒子/约束给出；先验来自 setup 模型。**本机对公开 arrangements 的复算**（`arrangements42400.pkl`，2000 个 setup）：Flag 在第 0 行（末排）98.1%；角格 46.0%；至少 2 个相邻 Bomb 70.2%（平均 1.88 个相邻 Bomb）；Marshal 在 row0/1/2/3 分别 7.4%/31.2%/29.3%/32.2% → 的确是 「aggressive」 风格，与论文一致。
- 这些统计在「闭卷 T0」下不应直接使用（论文只说「约 2/3 flag 被 bombed-in、角 flag 更常见、aggressive」；可把它们作为**定性** prior 参数的上界）。在 T2 开卷下可用，且要说明可能带来优势。
- 评分：对每个候选格 s，`P_flag(s) × 到达成本−威胁`；预算「该格若为 bomb，用 miner 才能拆；若为 flag，任意子可吃」；检查 miner 存活数和可达性；如果 flag 被 bomb 围住，需要 2 个矿工或先清 bomb。
- 关键推理：「从未动过的后排子 = 高 flag 候选；动过的子 = 不是 flag」「对手若被迫移动 flag 周围子 → 可能暴露 flag」「对手的防守行为常围绕 flag（概率 clue）」。
- 用一个简单「flag 概率热图」在 dev 局上看：是否能提前 10 步预测 flag 位置（log loss）。若没有，flag hunting 权重不要设大。

### 3.7 搜索与行动选择

1. **候选集**：枚举全部合法动作（一般不会超过 100–200，要看位置）；用特征分数取 top-k（如 20–40），防止搜索预算被显然坏步耗尽。
2. **一层 EV（先做）**：对每个候选算 §3.5 的 EV + §3.6 的 flag 项 + 位置/eval 项；用 softmax（温度按情形）采样而非 argmax，避免可被 exploitable 的确定性。
3. **浅层 expectimax（2–4 ply）**：对 K 个世界：每个世界当一组「chance outcome」，敌方节点按对手模型（或 min 近似）行动；**仅对根动作做跨世界平均**。注意：若继续在每个世界分支里 max/min，仍是完美信息假设，可能过度乐观（strategy fusion）。实现时写成「根动作 q̂(a) = Σ_w b(w) · V_w(a, 对手响应 w)」最稳。
4. **IS-MCTS**（时间允许）：节点 = 我方信息集（由 观测 history 标识）；每次模拟从该信息集采样一个世界（按 belief），只扩展当前信息集的动作；统计共享（Cowling 2012）。实现比 PIMC 复杂，但避免 strategy fusion。**1–2 天内可只做 PIMC，论文中明确这一局限**。
5. **leaf eval**：材料 + 机动性 + 关键子（miner）存活 + flag 离我们多远 + 已知敌方高等级的威胁 + 信息量 + 我方 flag 周围安全。避免大量手工系数→ 用 dev 局小网格/随机搜索调参（预算小；报告）。
6. **终局**：若双方仅剩少数子、或信息已完全揭晓，可切 perfect-info alpha-beta 精确解决；这比全程 PIMC 更可信。

### 3.8 布阵（setup）

- **不要固定一套 setup**：经多局可被针对；至少在每局按 seed 重新采样。
- **手工模板混合**：flag → 后排（可优先后角）；2–4 个 Bomb 围 flag；前排高等级/Scout 屏；至少保留 1–2 Miner（对炸弹）；SCout 分布前后；Spy 可选靠近可能 Marshal 路线。随机左右镜像、行列抖动。
- **开卷方案**：以 Ataraxos arrangements 池的 empirical 分布为模板（甚至直接采样 held-out 的 setup 给我们的 agent 用），但要与 T0 分开报告；不能把自己的 setup 固定成「同一套」测试对局。
- **避免「一局定输赢」**：setup 造成的方差很大，配对换色 + 多 seeds 是必须。

### 3.9 算力现实检查（不要用「可能」包装）

- 2060 6GB：Ataraxos 的 59M×2 + 50M×2 权重文件（~118MB/模型 ×2? 实际 `model42400.pthm` 59.1MB、`pthw` 59.1MB、`init_model` 50.6MB）fp32 权重约 <0.5GB；**理论上可加载**，但官方 repo 要求 Linux + CUDA 11.8，且 1000 rollout×40 ply 的调用量在 H100 上 1.26s/move。**未做本机实测**——以 task-1 的审计为准。
- 本地无训练搜索：16 线程、约 1 s/move 预算时，若 C++ 位板引擎能到 ~10^5–10^6 节点/s/线程，则每步可有 10^6–10^7 节点；若纯 Python，可能只有 10^2–10^4 节点/s。**实现前先做 1 分钟 microbenchmark，再定深度/rollout 数**；不要照搬「1000 rollouts, depth 40」。
- GPU 在没有预训练权重时的用途：可做批量模拟/向量化特征、训练小网络（这属于 T3）、或加载 Ataraxos 做对手；不要为「无训练」程序硬凑网络。
- **一个诚实的上限**：即使把「完美信息 oracle 搜索」做到 1 s/move 的强力 αβ，也未必能赢 Ataraxos；这正是实验 E4 要测的。

### 3.10 最强族的「最优希望」和判断

**推荐组合（T0）**：约束信念粒子（K=100） + 一阶攻击 EV + flag 热图 + 2–3 ply 跨世界平均搜索 + 手工 eval + 模板随机 setup。**不要**一开始就做 CFR/深度搜索/神经网络。
**预期（基于公开数据，不是定理）**：对随机与贪心胜率 >90–95%；对 2012 的 `basic_*` 或弱开源 bot 可能 50–80%；对 Stratego Evaluator 的 5 个 bot 可能落后（它们 2012 年就实现了几层搜索和 opponent modeling，且被 Ataraxos/DeepNash 以 97–100% 击败）；对 Ataraxos/DeepNash：大概率 0–个位数百分比。**没有训练新网络或大搜索突破，期望赢 Ataraxos 是不现实的。**

---

## 4. LLM-authored heuristic agent 的公平评测协议

### 4.1 要检验的命题（预注册）

- **主命题 H1（superiority）**：在预注册的配对赛、给定时间控制/硬件、T0 条件下，LLM-authored training-free agent 对固定 Ataraxos 的 score > 0.5。
- **次级 H2**：在相同 scaffold 下，LLM 设计的启发式在 held-out 局上优于 human baseline / 随机合法启发式（相同调参预算）。
- **H3（消融）**：belief → opponent model → flag hunting → depth 的提升方向正确且显著。
- **H4（上界）**：oracle（真隐藏状态）搜索对 Ataraxos 的 score 以及 compute scaling；若不显著 >.5，则「belief 不好」不能作为主要解释。
- **若算力不足**：将 H1 写成描述性（给 CI 与上界），预先声明「不是优效性检验」；不要事后改声称。

### 4.2 对手池与角色

| 对手 | 用途 | 注意 |
|---|---|---|
| random legal（随机布局/随机走法） | 最低门槛 | 必过；不算论文主结果 |
| greedy 1-ply / 随机化 EBQS 基线 | 内部阶梯 | 消融参照 |
| `basic_*` / 2012 Stratego Evaluator bots（如果 Linux 可运行） | 可公开复现的强旧式 bot | 至少打过 basic 与一个旧 bot 才配谈「旧式水平」 |
| Demon of Ignorance | 开源强 bot；DeepNash 800 局 | 需 Java；若跑不起来，记录原因 |
| Ataraxos（官方 repo/权重） | **仅此能回答用户问题**；否则不能声称「战胜 Ataraxos」 | 必须用同一规则、同一时控，注明改动/降档；若只跑不了，只能写「未测」 |
| 另一 LLM-authored agent / 同一 agent 的 ablation | 控制「LLM 的贡献」 | 同 scaffold、同预算 |

**关键警告**：不能拿「对随机胜率高」「对旧 bot 有胜负」来替代「对 Ataraxos」的结论；也不能拿论文里的 Ataraxos vs Pim 结果来和自己的 agent 比较（不同对手、不同时控、不同规则）。

### 4.3 配对、换色、种子与 setup

**Duplicate pair（建议的最小分析单位）**：

1. 独立生成两个 setup：s_A ~ P_A（agent 的 setup 分布），s_B ~ P_B（对手的 setup 分布）；同时抽 agent 搜索种子 r_A 与对手种子 r_B（如适用）。
2. 第一局：A 执红 s_A vs B 执蓝 s_B。
3. 第二局：B 执红 s_B vs A 执蓝 s_A（**同一对 setups，换色**）。
4. 两局构成一对；报告 pair 级结果，避免把 2n 局当独立样本（setup 共享会导致相关）。

这套做法与 Ataraxos 的 `evaluate()` 思路一致：它用 `A[0] vs B[1]`、`B[0] vs A[1]` 两半来「Play from same set of starting state to reduce variance」（`repos/ataraxos/pyengine/core/evaluation.py` L100–115）。区别是：Ataraxos 各自用自己的一套 arrangement 池，不是同两个 setups 互换；若我们能控制双方 setup，严格同 setups 换色更公平。

**随机种子**：
- 用 `SHA-256(protocol_salt | matchup_id | role | pair_id)` 派生各 RNG（setup、agent 搜索、若有的对手随机）；`protocol_salt` 用高熵随机数，在预注册时公开承诺（commit）；**最终 test 的 salt 事先封存，作者/LLM 在写代码时不可见**（由流程保证）。
- 保留下所有 seeds/日志；评审可复现。不得复用 dev seeds 做 test。
- 若比较两个 agent 变体（配对差异）：使用 common random numbers（同一 pair 的 setup/搜索种子流）；paired bootstrap / 置换检验。
- 「同色比较」「首手优势」：必须报告 red/blue 分拆的 W/D/L。

### 4.4 样本量、不确定性与显著性（含可套用的数字）

**指标**：`score = (W + 0.5·D)/N`；同时报告 W/D/L，draw 单独。主分析以 **pair 为 cluster** 的 bootstrap CI（10k 次重采样、BCa 或 percentile）为主；**Wilson CI** 只用于二分的「赢 vs 非赢」比例（或排除 draws 的 W/L 条件胜率），不要直接给带平局 score 硬套 Wilson。

**Wilson 95% CI at p=0.5（本档案计算）**：

| N 局 | 95% CI | 含义 |
|---:|---|---|
| 20 | [0.299, 0.701] | 与 Ataraxos–Pim 的 20 局差不多宽；无法判定 50% 附近 |
| 100 | [0.404, 0.596] | 只能筛选 |
| 200 | [0.431, 0.569] | 仍需明显效应 |
| 400 | [0.451, 0.549] | 约 ±5pp；合理的最低严肃样本量 |
| 800 | [0.465, 0.535] | 约 ±3.5pp |
| 1000 | [0.469, 0.531] | |

**若观测到 60% 胜率**：N=100 的 Wilson CI [0.502, 0.691]（下界刚过 .5，非常脆弱）；N=200 [0.531, 0.665]；N=400 [0.551, 0.647]。**若观测到 55%**：N=400 时 [0.501, 0.598] 才刚好排除 .5；N=200 [0.481, 0.617]。

**0 胜的上界（Clopper–Pearson 单侧 95%，本档案计算用 1−0.05^(1/n)）**：0/30 → 上界约 9.5%；0/50 → 5.8%；0/100 → 2.95%；0/200 → 1.49%。若想「证明远低于 50%」而非「证明为 0」，即使 0/30 也只能说「>90.5% 概率我们赢不了」这种该有的谨慎。

**功效**：以未配对两比例检验粗算，N=100 总样本 ≈ 每臂 50，无法检出 60% vs 50% 的差异（需数千局）。**配对设计**利用同 setup 的方差缩减，但必须用 pilot 数据（discordance）模拟功效：e.g. 若 p10=.15, p01=.05，delta=.10，近似 McNemar 需要 ~157 对；若 discordance 更大（0.3 vs 0.2），~392 对。**建议**：先 40–60 对 pilot → 参数估计 → 用模拟定 N（目标 80% power, one-sided α=.05）→ 预注册。

**统计检验**：
- 主要：paired cluster bootstrap 的 95% CI on Δscore（vs 0.5 或 vs baseline）；或 exact sign-flip permutation test（对 pair 的差分做符号翻转）对 Δscore。
- 报告效应量（score 差、W/D/L 比、胜率 CI）。不要只报 p 值。
- 多次比较：主命题只一个；H2/H3 是 secondary → Holm–Bonferroni 或 BH，或标明 exploratory。
- 「无显著差异」≠「无差异」；要报告 CI 与等价界。

### 4.5 评估泄漏（evaluation leakage）清单

| 泄漏类型 | 在本研究中的具体形态 | 缓解 |
|---|---|---|
| **Benchmark 污染/记忆化** | 预训练已含 Ataraxos 论文、DeepNash 对局、Ataraxos 论文 ExtData 的 20 局 setups、公开 arrangements；LLM 可能复述具体 setup 或对局 | 不用公开发表过的 20 局 setup 作 test；test seeds 新生成且封存；报告 model 版本/日期；用「把规则换名字/把 setup 打乱」canary 探测记忆；把「用公开数据」记为 T2 条件 |
| **Test-set 复用/调参** | 用 final test 的 100 个种子反复迭代；LLM 在对话里看到 test 结果后改写代码 | 预注册 N/seed/指标（commit hash）；dev/test 隔离；final 只跑一次；final seeds 仅由 evaluator 持有；禁止事后改阈值 |
| **Hidden-state 侧信道** | 日志/变量里有对手真实类型；API 返回全状态；RNG 可预测；代码读对方对象 | 独立 referee 进程，只 expose `O_t`；日志剥离 hidden 字段；不用同一 RNG 给双方；code review；做 cheat 测试（agent 不应能读隐藏信息） |
| **对手/setup 过拟合** | 固定对手、固定 setup、同一套 100 个局面反复用；「最好对 Ataraxos 的 3 个 setup」 | 每局按 setup 分布重抽；多对手池；换色配对；用 held-out setup；报告 setup 数 |
| **Researcher 自由度 / HARKing** | 看了结果再选主指标、sample size、停时点或子集 | 预注册；全部条件/结果都报告；pre-plan contrast；预注册含排除规则（超时/崩溃/非法步 = 负） |
| **来源泄漏/抄代码** | LLM 直接抄开源强 bot（或把既有 agent 改两行） | 要求 provenance/许可；代码相似度检查；区分「从规则+论文写」与「开源代码可用」两种条件；引用来源 |
| **Prompt/对话泄漏** | Authorship 循环里看到测试种子、对手隐藏状态、最终评测答案；LLM 的输出被 eval 回灌 | Authorship 时只给 dev 结果；final prompt 中不含 test 种子/对手内部；记录所有 prompt 与补全（可审计）；不把 eval 回灌给 LLM |
| **规则/时控不对称** | 使用不同规则版本（flag 位置限制、200-move、两格规则）、不同时间控制、不同 rollout 数 | 写清并冻结规则/时控；同一 harness 下双方同样；对 Ataraxos 记录搜索设定；必要时做时间/算力敏感性 |
| **适应不对称** | Ataraxos 不 adapt，而我们的 agent 可在局内建模/调整；或我们允许跨局调参而它不允许 | 明说；主条件只允许「局内自适应」；跨局学习单列；这种不对称对挑战者有利，要明确标注 |
| **使用公开数据（arrangements）** | 读 Ataraxos 的 1000 个 setup 作为先验或直接测试采样 | 作为 T2 单独报告；dev/test split 500/500 或新采样；报告对 T0 的增益；不得用同一列表既调又测 |
| **评估者不盲** | 评估者知道哪段日志是哪个候选，手工看「感觉」 | 自动指标；盲化标签；预先固定脚本；报告所有样本 |

### 4.6 Ataraxos 作为对手时的特殊事项

- **规则对齐**：Ataraxos 官方 repo 的 `pystratego` 含两格规则、连续追、200-move、15+3 时控的实现；先跑 differential tests（合法动作集合/终局）再谈对局。它们的训练统计中还会出现 100-move 规则（Fig. S5 的 100-move rule）；以实际 evaluator 配置为准并记录。
- **时控**：Ataraxos 对 Pim 是 15+3 Strategus 时控，search 是 40-ply/1000 rollouts 平均 1.26 s/move on single H100。本地 2060 若跑不动就降低到可承受的规模；**任何降档都要报（这是另一个更弱的 Ataraxos）**。
- **Ataraxos 不 adapt**：论文明确「informed that Ataraxos would not adapt to his play」。因此 Ataraxos 的『固定策略 + 局部混合』可能被一个可观测的 opponent model 针对；这属于「我们被允许的信息优势」，但不等于它弱。报告的结论应写条件。
- **公开 arrangements**：`repos/ataraxos/pretrained/final_run/arrangements42400.pkl` 为 tuple(两个各 1000 条 setup 串，交集 0)；`ema_arrangements42400.pkl` 两个 list 相同（同一 1000 条，交集 1000）。这些是 checkpoint 42400 的 arrangement 池（`env.conf.initial_arrangements` / EMA setup 采样）；仓库 MIT。**可作为公开研究数据**；但用于 test、prior 或自己 setup 时，必须在 T0/T2 间说清。
- **避免道德恐慌/道德许可**：这些数据没有隐私问题、MIT 许可；「公平」问题在于**把何种信息算作可用的研究知识**，以及**是否把测试集暴露给作者/LLM**。最稳妥：预注册 T0 主实验（不碰 arrangements），另加 T2 开卷消融，分别报告。
- **Ataraxos weights 的 open-book 使用**：如果加载/调用它的策略作为 prior 或对手模型，已不再是「无训练纯程序」；应单列为 T3/对照，不能与 T0 的结果混写。
- **DeepNash vs Ataraxos 没有可复现对战**（Ataraxos 论文说 DeepMind 回答 DeepNash 代码不再可用）。不要制造这种比较或把它当期望值。

### 4.7 评测协议（可直接照抄的 10 步）

1. 冻结：规则文本、引擎 commit、harness、Ataraxos 版本/权重/搜索配置、对手池、时间控制、硬件。
2. 预注册：H1/H2/H3/H4；主指标 score；N 对；seed 派生；排除规则（timeout、crash、非法步 = loss）；统计方法；敏感性分析；open-book 条件。
3. 生成 held-out seeds 与 setup 清单（封存）；给出 dev seeds 供开发。
4. 用 dev 数据做所有调参与模型/提示迭代；记录每次跑的成本。
5. 冻结 LLM 作者的最终代码/权重/提示（hash）；不再看 final 结果。
6. 自动跑 2n 局（duplicate pairs）：记录每局动作、时间、终局原因、WDL；不人工干预。
7. 用预注册脚本一次算主结果：score、pair 级 bootstrap CI、Wilson（W/L）、置换检验、对手/颜色/深度分组。
8. 做预注册的 secondary 消融与敏感性（含 T2 开卷、不同时控、不同 setup 分布）。
9. 不显著的也全部报告；不完整/失败局也报告，并给出预先定义的敏感性。
10. 公开代码、提示、种子、日志、评测脚本与原始结果。

---

## 5. 低成本可证伪实验 + 诚实回答用户问题的论文设计

### 5.1 实验菜单（按信息量/成本比排序）

| ID | 问题/假设 | 设计（最小） | 成本 | 证伪/停止条件 |
|---|---|---|---|---|
| **E0** 规则一致性与差分测试 | 引擎规则对不对？ | 随机自对弈 + 手写边界用例（spy 偷袭、miner 拆弹、等阶、scout 越湖、两格/追、终局）+ 若可行与 Ataraxos `pystratego` 合法动作/终局做 fuzz 对比 | 1–3 h | 任何不一致先修；不修不能评 |
| **E1** belief 校准 | 约束/粒子比 uniform 强吗？ | 从 dev 局取 200 个位置；比较 uniform、DeepNash 式边缘、约束粒子、+对手模型 的 log-loss/Brier/top-1；分阶段 | 1–2 h | 无显著改善 → 不把 belief 当卖点，先改 |
| **E2** 消融阶梯 | 每块贡献多少？ | 同一 scaffold: random → 1-ply → +belief → +flag hunt → +2–4 ply search；每对 100–200 局；配对换色；pair bootstrap | 2–6 h CPU | 若 depth 增加反而下降→stop/调参；若全阶梯都输给 random，实现 bug |
| **E3** 算力 scaling | 更多搜索能追多少？ | 固定 agent，改 per-move 预算（0.1s/1s/10s 或 100/1000/10000 rollouts），每点 50–100 对 vs 一个固定强对手 | 2–8 h | 曲线斜率落不到 0.5 → 报外推上界；不必再堆算力 |
| **E4** oracle 上界 | 若信念完美，只靠搜索+手工 eval 能赢吗？ | 作弊地把真实对手类型给搜索 agent（只在实验内，明确标注 oracle），同样 paired 对 Ataraxos（或最强可跑的 bot）；用最强本地搜索 | 4–12 h | **若 oracle 都 <20–30%**：对 Ataraxos，「信念是瓶颈」的解释被削弱，无训练路线更悲观；若 oracle 高 → 专注 belief，价值更高 |
| **E5** LLM authorship A/B | LLM 的贡献可测吗？ | 固定 scaffold，比较：LLM 从规则+论文写 heuristics vs human 写 vs 随机/弱参数搜索；相同调参预算；held-out test；比较最终 score | 2–6 h + LLM tokens | 若 LLM 不优于 human/random → 结论是「LLM 研究没有可测增益」；若优于 → 可写正面 |
| **E6** 开卷数据效应 | 公开 arrangements 有没有用？ | T0 vs T2（用 arrangement 先验/采样）。只做 dev；test 用独立 held-out 500 | 1–3 h | 若 T2 提升很大 → 「open-book」必须写入标题/条件；不能冒充 T0 |
| **E7** 对 Ataraxos 的探索性评测 | 有没有可利用的模式？ | 只做预注册的 descriptive，不调参；用 100–400 局；记录 setup 分布、首着、各种行为统计 | 取决于 Ataraxos 可运行性 | **若无 Ataraxos，只写「未测」；不能外推** |

**为什么 E4 值得最先做**：它把「无训练程序还有没有希望」分成两个可证伪分支：如果连**已知道对方全部类型**的搜索都赢不了，那「belief 不够好」不是好借口；反之如果 oracle 很强，则投入 belief 的路线更值得。E4 的结论依赖我们搜索/评估的上限（不是数学定理），写作时要说明「for our engine/search family」。

**1–2 天落地建议（最小）**：E0（必须）+ E1（快）+ E2（主消融）+ E5（小而可行）+ E4 的 oracle 版（如果 Ataraxos 可跑）；E3 至少 2 个点。若时间不够，**不写主论文**，只当 pilot。

### 5.2 论文设计（可执行的「诚实回答」）

**暂定题目**：*Can LLM-Authored, Training-Free Programs Compete with Superhuman RL in Stratego? A Pre-Registered Negative-Result Benchmark*（中文：LLM 手写的无训练程序能在 Stratego 里战胜超级人类 RL 吗？——预注册的负结果基准）

**摘要骨架**：问题（不完全信息 + LLM 写程序 + 无训练）；方法（规则一致的引擎、belief/EV/flag hunt/search 族、LLM-authored 比较）；预注册协议（paired、seeds、CI）；结果（对旧 bots 的差距、对 Ataraxos 的 score 与 CI 上界、oracle 上界）；含义（当前证据下，答案在给定预算/条件内是否定的；列出未能排除的情形）。

**四个 RQ**：
1. 在给定本地预算与 T0 下，LLM-authored training-free 程序能达到什么棋力？（ladder、对旧 bot）
2. belief/opponent model/flag hunt/search 的各自贡献？（消融）
3. 在预注册配对协议下，它对 Ataraxos 的 score 与 CI 是多少？是否能拒绝「≤0.5」？（主命题）
4. 给完美信息的 oracle 搜索能赢吗（上界）？搜索 scaling 能否弥补差距？

**贡献**：(a) 规则忠实、可复现的 Stratego 引擎 + duplicate-pair 评测 harness（含 Ataraxos 兼容性）；(b) 最强本地无训练策略族的实现与消融；(c) LLM-authored vs human vs random 的对照；(d) 带 CI 的负结果/上界；(e) 评估泄漏与 open-book 的规范讨论（arrangements 的使用边界）。

**会推翻结论的观察（真证伪）**：在预注册协议下 score 的 95% CI 下界 > 0.5；或 oracle 也接近/超过 50% 且 belief 消融能补上；或 scaling 斜率表明更多算力能到 50%。**必须提前写出**。

**诚实的措辞**：不说「证明了不可能」，只说「在 T0/T1、本地 16 线程/2060、1–2 天的条件下，没有可测证据；oracle 上界与 CE 说明 …」。若 Ataraxos 根本跑不起来，论文只能回答「未测」——改题为 *A Training-Free Stratego Baseline for LLM-Authored Heuristic Agents*，不要暗示已答用户的问题。

**预期结果（作者的诚实预测）**：对 random 高胜；对旧式 bot 可能输/互有胜负；对 Ataraxos 接近 0% 胜、low single-digit 或 0；E4 oracle 可能仍输得很惨。若如此，结论是「在当前范式/预算下，LLM-研究+纯程序不足以挑战 RL 前沿；未来的希望在于更好的程序化 belief/搜索或神经学习」——这直接、诚实地回答了用户。

**审稿人会问**：Ataraxos 是否降档？时间控制是否公平？LLM 预训练是否看过测试数据？setup 分布从哪里来？为何是 1000 个 setup 而不是 fresh sample？为什么用 paired? 是否多重比较？E4 的 oracle 是否真的「upper bound」？→ 都可以用 §4 的预注册回答。

---

## 6. 给 lead 的整合结论（三句话）

1. 如果用户问的是「**有没有可能**」：数学上没有被否证；但公开证据（97–100% 的旧 bot 被碾压、无成功先例）与 1–2 天/2060 的预算都指向「**不能**」。最诚实的产品是：一个预注册的 negative result + oracle 上界 + 可复现代码，而不是「我们打赢 Ataraxos」的标题。
2. 如果只能做一件工程：**belief 约束粒子 + 攻击 EV + flag hunting + 2–3 ply 跨世界搜索 + 模板随机 setup**；如果只能做一个实验：**oracle 上界**；如果只能做一个统计：**paired bootstrap CI**。
3. 如果要写论文：先把「用公开 arrangements/权重是否允许」写清（T0/T2/T3），把 test seeds 封存，把 E4/E2/E5 的预注册写好，然后只跑一次 final test。

---

## 附录 A：关键来源（URL + 年份）

- Perolat et al. (2022). *Mastering the game of Stratego with model-free multiagent reinforcement learning*. Science 378:990–996. https://doi.org/10.1126/science.add4679 · https://arxiv.org/abs/2206.15378
- Sokota et al. (2026). *Scalable decision-making for games of imperfect information*. Nature 658:55–59. https://doi.org/10.1038/s41586-026-11036-y · arXiv:2511.07312 (v1 2025 题为 *Superhuman AI for Stratego Using Self-Play Reinforcement Learning and Test-Time Search*) · https://github.com/AtaraxosAI/stratego
- ISF Game Rules. https://isfstratego.kleier.net/docs/rulreg/isfgamerules.pdf（官方比赛规则：两格、连续追、终局等）
- Hasbro Stratego Rules（2002/2006 版）. https://www.hasbro.com/common/documents/dad288501c4311ddbd0b0800200c9a66/57FBCBB75056900B10EE70323B9313CF.pdf
- UltraBoardGames 转述的 Hasbro 规则（含 Optional Tournament Rules）. https://www.ultraboardgames.com/stratego/game-rules.php
- 湖的位置（专利 US20040065999A1）：https://patents.google.com/patent/US20040065999A1/en
- Wikipedia: Stratego（锦标赛记录；oldid 1188180656）: https://en.wikipedia.org/w/index.php?title=Stratego&oldid=1188180656
- Stankiewicz & Schadd (2009). *Opponent Modeling in Stratego*. https://www.semanticscholar.org/paper/Opponent-Modeling-in-Stratego-Stankiewicz/bdfa156910a9be849b711e2f610ab77aa8caa118
- de Boer, Rothkrantz & Wiggers (2008). *Invincible — A Stratego Bot*. IJIGS 5(1). https://dblp.org/rec/journals/ijigs/BoerRW08.html
- Schadd & Winands (2009). *Quiescence Search for Stratego*. BNAIC 2009. https://www.semanticscholar.org/paper/Quiescence-Search-for-Stratego-Schadd-Winands/bc1543fcc4af5639c6db0f026584c3036e18abf8
- Arts (2010). *Competitive Play in Stratego*. Maastricht MSc thesis. https://project.dke.maastrichtuniversity.nl/games/files/msc/Arts_thesis.pdf
- Long, Sturtevant, Buro & Furtak (2010). *Understanding the Success of Perfect Information Monte Carlo Sampling in Game Tree Search*. AAAI. https://doi.org/10.1609/aaai.v24i1.7562
- Cowling, Powley & Whitehouse (2012). *Information Set Monte Carlo Tree Search*. IEEE TCIAIG 4:120–143. https://doi.org/10.1109/tciaig.2012.2200894
- Whitehouse et al. (2011). *Determinization and ISMCTS for the card game Dou Di Zhu*. https://doi.org/10.1109/cig.2011.6031993
- Zinkevich et al. (2007). *Regret Minimization in Games with Incomplete Information*. NeurIPS 20. https://proceedings.neurips.cc/paper/2007/hash/08d98638c6fcd194a4b1e6992063e944-Abstract.html
- Lanctot et al. (2009). *Monte Carlo Sampling for Regret Minimization in Extensive Games*. NeurIPS 22. https://papers.nips.cc/paper_files/paper/2009/hash/00411460f7c92d2124a67ea0f4cb5f85-Abstract.html
- Moravčík et al. (2017). *DeepStack*. Science 356:508–513. https://doi.org/10.1126/science.aam6960
- Brown & Sandholm (2017). *Libratus*. Science 359:418–424; (2019) *Pluribus*. Science 365:885–890.
- Brown et al. (2020). *ReBeL*. arXiv:2007.13544; Schmid et al. (2023). *Student of Games*. Science Advances 9:eadg3256; arXiv:2112.03178; McAleer et al. (2020). *Pipeline PSRO*. arXiv:2006.08555.
- Sokota et al. (2024). *The Update-Equivalence Framework for Decision-Time Planning*. ICLR 2024; arXiv:2304.13138.
- 2012 Stratego Evaluator（manager + agents）: https://github.com/braathwaate/strategoevaluator ; Demon of Ignorance: https://github.com/braathwaate/stratego
- GameBench (2024): https://neurips.cc/virtual/2024/106557 · DSGBench (2025): https://arxiv.org/abs/2503.06047 · Strategic Reasoning with LMs: https://arxiv.org/abs/2305.19165 · Game Theory Meets LLMs: https://arxiv.org/abs/2502.09053
- Code World Models for General Game Playing (2025/ICLR 2026): https://arxiv.org/abs/2510.04542 · PokerSkill (2026): https://arxiv.org/abs/2605.30094
- FunSearch (2024): https://www.nature.com/articles/s41586-023-06924-6 · AlphaEvolve (2025): https://deepmind.google/discover/blog/alphaevolve-a-gemini-powered-coding-agent-for-designing-advanced-algorithms/ · EoH (2024): https://arxiv.org/abs/2401.02051 · Voyager (2023): https://arxiv.org/abs/2305.16291
- Contamination survey (ACL 2026): https://aclanthology.org/2026.gem-main.50.pdf
- 统计：Wilson (1927) JASA 22:209–212；Brown, Cai & DasGupta (2001) Statistical Science 16:101–133；Efron (1979) 的 bootstrap。

## 附录 B：本档案的本地证据文件

- `research/sources/methods/deepnash_2206.15378v1.html` / `deepnash_2206.15378.pdf` / `deepnash_text.txt`（DeepNash 全文与抽取文本）
- `research/sources/methods/ataraxos_2511.07312v2.html` / `ataraxos_text.txt`（Ataraxos arXiv 全文与抽取文本）
- `research/sources/methods/isf_gamerules.pdf` / `isf_gamerules.txt`（ISF 官方规则）
- `research/sources/methods/ultraboardgames_stratego.html`（Hasbro 规则网页）
- `research/sources/methods/strategoevaluator.tar.gz`（含 2012 agents 源码）与 `braathwaate_stratego.tar.gz`（Demon of Ignorance）
- `repos/ataraxos/pretrained/final_run/arrangements42400.pkl` / `ema_arrangements42400.pkl`（本地数据；本档案统计由此复算）
- 环境：Windows；Python 3.14（numpy/pandas 等）；本档案未做本机算力 benchmark，数字需 task-1 实测校正。

## 附录 C：`arrangements42400.pkl` 的复算（本档案）

- `arrangements42400.pkl`：tuple(两 list，各 1000 条 40 字符 setup)；两个 list 交集 0；长度 40；字符映射（按 Ataraxos `PIECE_ENCODING`）：C=Spy, D=Scout, E=Miner, F=Sergeant, G=Lieutenant, H=Captain, I=Major, J=Colonel, K=General, L=Marshal, M=Flag, B=Bomb。
- 行方向：按 10 字符一行解析，第 0 行（文件首 10 字符）为**己方末排**（因为 Flag 98.1% 在这一行）。
- Flag：第 0 行 1962/2000（98.1%），第 1 行 32，第 2 行 4，第 3 行 2；角格 46.0%；≥2 相邻 Bomb 70.2%；平均相邻 Bomb 1.88。
- Bomb 行分布（2000 setups）：row0 5385，row1 3596，row2 1080，row3 1939（每 setup 6 个）。→ 与 Ataraxos 论文的「high Bombs in 3rd/4th rows、角 flag、aggressive」一致。
- Marshal 行分布：row0 148, row1 623, row2 585, row3 644 → 前 3 行偏多（aggressive）。
- `ema_arrangements42400.pkl`：两个 list 都是同一组 1000 条（因为 `rl.py` 里 dump 的是 `(ema_string_arr, ema_string_arr)`）；不要误以为两方不同。

