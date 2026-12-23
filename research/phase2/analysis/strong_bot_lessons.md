# 强传统 Stratego bot 的评价、搜索与战术经验

> **task-9 · phase 2 · 作者 strong-bot-scout · 2026-12-23**
> 写作用域：`phase2/analysis/`。未修改 `study/` 源码；未搬运源码到运行时。Demon of Ignorance 为 GPLv3（`AI.java:1-16`），Stratego Evaluator 为 BSD 系（`COPYRIGHT`）；本文件只记录**特征、公式和设计思想**，不复制实现。

**读的材料**：`research/sources/methods/strategoevaluator.tar.gz`（SHA-256 `CD1F9E…F0830`，解包于 `phase2/analysis/sources/strategoevaluator-master/`）与 `research/sources/methods/braathwaate_stratego.tar.gz`（SHA-256 `B35E26…DF8B36`，解包于 `phase2/analysis/sources/stratego-master/`）；`research/methods_dossier.md`；phase-1 的 `report.md` 与最终结果。本文件所有 `文件:行` 均指向解包副本。
**引用约定**：§2.1–2.6 的 `README:` 指 `strategoevaluator-master/README.md`；§2.7 的 `README:` 指 `stratego-master/README.md`；`AI.java`/`TestingBoard.java` 属 `stratego-master`；其余裸文件名（`celsius.py`、`vixen.py` 等）见 §8.1 的绝对路径链接。
**复算脚本**：`phase2/analysis/v1_scenario_checks.py`（直接调用冻结的 `study/agents/heuristic.py` 的 `score_legal_actions`，结果见 §4）。**未做**：没有运行 2012 的九个 bot（Python 2 / Linux / 规则差异），因此强弱只引用已发表 benchmark，不声称自测 Elo。

---

## 0. 一页结论（给 lead 的 TL;DR）

1. **2012 年的强传统 bot 大多是「精雕细琢的 1-ply 评估器」，不是搜索器。** Peternlewis 在源代码注释里写明“does very little in the way of lookahead”（`peternlewis.cpp:57-59`）；Celsius 是逐子热图贪心；Vixen/Asmodeus 是目标路径的 1-ply；Hunter 与 Ramen 的递归代码是**死代码**（`hunter.py:50,210-211`；`ramen/ai.c:19,385`）。唯一真搜索是 **Demon of Ignorance**：iterative deepening negamax + αβ + TT + killer/history + quiescence + forward pruning + singular/extension search，1 秒约 6 ply。→ 强传统首先是**评估项与走棋纪律**，并非深度本身。
2. **它们比 v1 强、而 v1 明确缺失的六类东西**（按可操作性）：① 攻击后的回吃/后续交换（Demon 用 qs；v1 的 `safety` 只按 0.5×邻格威胁）；② 「只让可牺牲/低阶子探未知」的 stealth-expendable 纪律（v1 会让 Marshal 在开局对未知格给出 +5.97 的 top move，见 §4）；③ 朝可吃目标的追击/路径势（v1 的非攻击走子只有朝 flag 后验的梯度）；④ flag-bomb 结构与多步护旗/攻旗（v1 的 defense 权重仅 0.15）；⑤ 多步危险场与“会不会真的打来”的意图折扣（v1 只看相邻格 `could kill`）；⑥ 动态材料值（v1 只有 SPY/MINER 两个开关）。另有行为历史→suspected rank、mobility、重复控制。
3. **v1 的信念其实不落后，别把主预算放在“把概率算准”。** 2012 的信念通常是 bitmask 或「剩余计数均匀分配」；Demon 甚至没有概率，只用单一 suspected rank。我们有 exact counts + IPF 边缘 + openbook 粒子过滤 + 熵信息项。phase-1 也证明：**oracle 11.7% 与 generic 5.0% 差别很小，openbook 13.3%**——信息更准不是 1-ply 评分器的主要瓶颈。→ 先修评估/搜索，后做行为信心。
4. **我们的负局主要是 wipe_out，不是被偷旗。** `llm_generic` 57 个负局里 45 wipe_out / 12 flag_capture（60 局里 47 wipe_out / 13 flag_capture，含胜局）；平均 350–374 plies；单步 think 约 **19.4 ms**（s0：191.6 s / 9888 plies）。所以**材料交换（回吃、未知探测、价值层级）**的边际收益高于孤立护旗；但 12 局 flag 败仍值得一个中等成本的防守补丁。
5. **ROI 最高的前三件事**：(a) 把 recapture 算成真实损失（§6 R1，成本 S，几十行）；(b) 未知目标加风险厌恶＋只让 expendable 子试探＋提高 reveal 价格（R2，成本 S）；(c) 加 lake-aware 的追击/目标势（R3，成本 M）。完整 10 条按 ROI 排序见 §5。
6. **不要期待复制它们就能到 50%。** 这些 bot 自己也被 Ataraxos 以 97–99/100、被 DeepNash 以 97–100% 击败。把它们当“可借的评估/搜索模具”而不是“现代的强基线”；phase-2 更现实的目标是从 5% 走到可测量的两位数，而不是打赢 Ataraxos。
7. **loss-analyst 的中间聚合与上述机制一致**（`phase2/analysis/loss_metrics.json`, 17:22 版）：1155/1618 次我方攻击打 hidden（loss 526/1155 = 45.5%），359 次 Major+ 己方损失中 163 次来自 `own_attack_hidden`（最大单项）；10489 决策中 7.04% 走完落在即死邻格，`best_was_attack_rate` 仅 10.4%。详见 §4.5。

---

## 1. 强度与数字的可比性（先看 caveat）

### 1.1 已发表 benchmark

| Bot | 2012 赛事 | DeepNash 800 局（胜/和/负，%） | Ataraxos 100 局（胜） | 依据 |
|---|---|---|---|---|
| **Peternlewis** | **冠军**（1997 MacTech 冠军代码重交） | 99.9 / 0 / 0.1 | 98 | README:44-55；DeepNash Table 2；Ataraxos §Application to Other Games |
| **Vixen** | 2012 参赛 | **100.0 / 0 / 0** | 99 | DeepNash Table 2；Ataraxos |
| **Asmodeus** | 2012 参赛 | 99.7 / 0 / 0.3 | 99 | DeepNash Table 2；Ataraxos |
| **Celsius** | **亚军** | 98.2 / 0 / 1.8 | 98 | README:56-63；DeepNash Table 2；Ataraxos |
| **Celsius 1.1** | 2012 参赛 | 97.9 / 0 / 2.1 | 97 | DeepNash Table 2；Ataraxos |
| **Demon of Ignorance** | 开源 Java；未参加 2012 | **97.1 / 1.8 / 1.1**（非失利率 2.9%，是传统 bot 中最高） | — | stratego-master/README:37-98；DeepNash Table 2 |
| Hunter | 2012 参赛；round6 累计 18.0（第 3） | — | — | UCC 归档 round6.html（早段）；未进 DeepNash 表 |
| Ramen | 2012 参赛；round6 15.6；最终页 17.0 | — | — | 同上；README:65-68 说它 endless chase，benchmark 不可比 |
| Probe | 3× Computer Stratego World Championship 冠军（2007/08/10）；闭源 | 30 局 100.0 / 0 / 0 | — | DeepNash §3.2 |
| Master of the Flag | 2009 CSWC 冠军；闭源 | 30 局 100.0 / 0 / 0 | — | DeepNash §3.2 |
| basic_python / basic_cpp | 官方随机骨架 | 未列 | 未列 | `basic_python/basic_python.py:135-171`（random move） |

数字来源：表 1 的两篇论文正文（`research/sources/methods/deepnash_text.txt` §3.2 Table 2、`ataraxos_text.txt` “we also evaluated Ataraxos against… Asmodeus, Celsius, Celsius1.1, Vixen, and Peternlewis… 99, 98, 97, 99, and 98 of 100 games”）与 `research/methods_dossier.md:103-114`。

### 1.2 这些数字的四个 caveat

1. **规则变体不同。** DeepNash §3.2 明说这些 2012 程序“sometimes pick moves that violate the two- and more-square rule”，于是他们用“允许 repetitive moves 的变体”评测，并丢弃“因 endless repetition 导致的 draw”。Ataraxos 正文没有说明是否同样关闭 two-square。**我们的 env 默认 two-square + continuous-chasing 都开**（`report.md:105`）。因此 2012 的“chase / two-square 计划”**不能直接搬**；用它们的“思想”前要先映射到我们 env 的合法动作 mask。
2. **2012 赛制的 manager 默认 2 秒/步、5000 回合**（`manager/main.cpp:77`: `maxTurns = 5000`, `timeoutTime = 2.0`）；它没有 two-square enforce（我在 `manager/game.cpp` 没有找到该规则），只有合法性/回合上限。**我们 env 的 max moves=4000，battle timeout=200**（`study/arena.py:38-40`）。
3. **2012 归档不完整。** GitLab 归档的 `web/results/round6.html` 还有 8 个 bot（celsius 19.1、peternlewis 19.1、hunter 18.0、asmodeus 16.4、vixen 16.4、ramen 15.6、basic_python 8.9、basic_cpp 9.6）；round7 起页面只剩 2–3 个 bot；最终 `total.txt` 只有 peternlewis 23.6、celsius 21.3、ramen 17.0。**不要把这个最终页当完整排名**；Hunter/Asmodeus/Vixen 的强弱只能以 DeepNash/Ataraxos 的表为准。来源：`https://gitlab.ucc.asn.au/UCC/progcomp2012/-/blob/master/web/results/round6.html`、`…/total.txt`（另见 UCC wiki: 2012 winner Peter N Lewis, runner up sulix）。
4. **DeepNash/Ataraxos 的“击败 2012 bot”是 policy-only 或完整系统都能达到的；** 它说明传统 bot 的年代上限，不说明我们现在抄两三条评估就能接近 RL。DeepNash 表中 Demon 的“非失利率”比 2012 的五个 bot 都高；它是最值得读的单个对象。

### 1.3 我们（phase-1，anchors；不是本次重新评测）

| 条件 | N | W–D–L | score | 备注 |
|---|---|---|---|---|
| llm_generic vs Ataraxos | 60 | 3–0–57 | **5.0%** | 主条件；57 负 = 45 wipe_out + 12 flag_capture |
| llm_openbook vs Ataraxos | 60 | 7–2–51 | 13.3% | +8.3pp（未校正 p=.031） |
| llm_oracle vs Ataraxos | 60 | 7–0–53 | 11.7% | 作弊上界；与 generic 差异不显著 |
| greedy vs Ataraxos | 60 | 1–0–59 | 1.7% | 1-ply EV 无信念 |
| random vs Ataraxos | 60 | 0–0–60 | 0% | |
| llm_generic vs random | 60 | 56–3–1 | 95.8% | 正对照 |

来源：`report.md:118-125,135-140`；`experiments/results/final/`。平均 plies 350–374；`llm_generic` s0 的 `think_sec` 合计 191.6 s / 9888 plies = **19.4 ms/move**（用 `experiments/results/final/llm_generic_vs_ataraxos_s0.jsonl` 复算）。→ 若把 think 提到 0.2–0.4 s/move，还有约 10–20× 的计算预算。

---

## 2. 逐个 bot：代码级概述（做了什么、强在哪、能偷什么）

### 2.1 Peternlewis（Peter N Lewis，C++；2012 冠军；1997 MacTech 冠军）

**形态**：不是“算分取最大”，而是一串**优先级规则**（first rule that works），完全无搜索树。作者注释 `peternlewis.cpp:39-71` 写明 1997 年参赛、没有 lookahead、“plans out a path, but doesn't remember it and doesn't take it into account any movement by the opposition”；`README:44-55` 说它用低阶子追猎、后期使 Eights 攻未动子，弱点是“leaves its other pieces subject to easy attack”。

- **规则阶梯**（`FigureOutOurMove` 1101–1502）：USE SPY → DEFEND AGAINST SPY → ATTACK WEAKER → EXPLORE ATTACK → RETREAT → SCOUT → ATTACK DISTANT → EXPLORE DISTANT → ATTACK KNOWN WITH SAME DISTANT → FIND FLAG（**NYI**，1447–1448）→ MOVE FORWARD → MOVE → RESIGN。
- **信念是最早的“幂集 bitmask + 约束闭包”**：每个敌子有 `possibilities` 位图；`Learn`（509–568）在“该等级已经全数出现”时从其他未知子删掉该位并递归触发 singleton（537–563）；看到移动就 `& ~kStationaryBits`（Bomb/Flag；`peternlewis.cpp:167`，cpp:517–531）；非战斗长距离走子直接判 Scout（595–599）；战斗暴露后 Learn。
- **危险 = possibility 的集合而非期望**：`UpdateDangerPossibilities`（747–782）把相邻敌子的 possible rank 位图 OR 起来；`PossibilitiesCouldKill / WillKillPossibilities` 等（790–878）用位运算判“可能杀 / 必然杀 / 可安全杀”；`FindSafeSquare`（880–907）与 `FindSafePath`（945–1037）沿路径检查（含 Scout 多格）；寻找安全目的地/路径，而不是只看目标格。
- **只让 lowly 子探未知**：`IsLowlyRank`（685–688）定义 `Captain..Scout 且 != Miner`；`EXPLORE ATTACK`（1227–1256）与 `EXPLORE DISTANT`（1376–1407）只允许这些低阶子去撞未知；高阶子被排除。这与 v1 的“任何子按 EV 都可以打未知”正好相反。
- **反 Spy 特判**：`defend_spy_table` 32 字节（727–728）；索引由「相邻未知数 >1（+8）」「可否由 lowly 贴身攻击（+4）」「邻格有未知（+2）」「是移动过的子（+1）」「无安全格（+16）」拼成（1129–1157）；在 Marshal 被未知邻接、敌方 Spy 尚在时选择 Attack / 用 lowly 代打 / 跑 / 忍。
- **防重复**：保存最近 `kRepeatedBoards=1000` 个棋盘 CRC（`peternlewis.cpp:171`）；`OKMove` 对非吃子走子拒绝任何“上次吃子以来出现过的棋盘”（cpp:1069–1093）；吃子即清空（1518–1519）。强于只记上一步。
- **时间**：作者说完整一局用时 <0.5 秒；若思考超 10 秒就 resign（63–64）。没有时间预算机制。

**可偷**：lowly-only 未知试探；bitmask 危险（可能集）与安全路径；`defend_spy_table` 这类 2–4 bit 的特判；1000 个棋盘 hash 的重复拒绝；「到达安全目标」而非「只看 dst」。**不要偷**：无 A/B 的纯规则顺序、FIND FLAG 未实现。

### 2.2 Celsius / Celsius 1.1（David Gow，Python；2012 亚军）

**形态**：每个己方子生成一张 `[10][10]` 热图。`scaretable`（18–32）按“敌-我 rank”给正负 scare；`overrides`（39–53）是强制/禁止捕获表。`generateHeatmap`（144–195）：己方 Flag 格 = **−5**（158）；敌子格 = `scariness(enemy)`（160）；把最近 30 个历史位置的 trail 加上 `0.2*((50-i)/50)`（165–169）；然后 **8 轮**邻格扩散 `new = 0.2*(left+right+up+down)`（172–195）——这是**多步危险/吸引场**。`MakeMove`（279–350）遍历所有己方子与四方向，最小化 `heat[dst]−heat[src]`（311）；override==1 直接禁（999）、override==−1 直接强制（320–325）；每 `total_turns % 250 < 15 且 >250` 加随机 0–5 的扰动防呆（316–317）。

**信息状态**：只有 `'?'`（未知）→ 移动后 `'!'`（408–409，排除 Bomb/Flag）；敌方长走子 `multiplier>1` → `'9'` Scout（425–426）；战斗暴露后更新 `hiddenEnemies` 计数（447–464）。**未知子在 scaretable 里是 0**；不做概率、不用 hidden counts 做决策。

**强度**：DeepNash 98.2%（celsius）/97.9%（celsius1.1）；Ataraxos 98/97。`README:56-63` 描述“先用低阶子积极攻击 unknown/unmoved，常常很快损失但同样常换来大材料（尤其 8）”。

**Celsius 1.1 的差异**：对 celsius 做 diff，只有删掉未用变量（`numEnemies/numStillEnemies`）与 `scare 998→999` 等清理；**决策逻辑几乎相同**（diff 输出见本文件 §8 备注）。两者的强弱差应视为对局噪声。

**可偷**：8 轮热扩散的**多步危险场**；trail 位置记忆；override 强制捕获（可作为硬约束，如“已知可杀就杀”）。**不偷**：fixed setup；没有概率；“unknown=中性”的过激（它的风格是高风险摸奖）。

### 2.3 Vixen（Sam Moore，Python；DeepNash 唯一 100% 没输过的 2012 bot；Ataraxos 99）

**形态**：对每个己方子 × 每个敌目标做 `PathFinder`（BFS 式），把 `CalculateScore(attacker, target, path)` 加到 `scores[path[0]]`（74–80）——**按“第一步方向”聚合所有目标的分数**，取该子最好的方向（87–88），再取全局最佳子（96–104）。这是和“先选目标再走”不同的一种 1-ply 规划：**同一 first-step 的多个可吃目标共同为这个方向投票**，避免选了一个次优目标而看不到同方向的更优目标。

- `CalculateScore`（115–139）：对 `rankProbability(defender, rank)` 求 `combatScore` 的期望（122–127），乘 `tailFactor(pathLen)=1/pathLen`（107–112，134），若这一步是回到上一步位置则 `/100`（135–138 防振荡）。
- `combatScore`（141–155）：Flag=1.0；Bomb=`bombScore`（Miner 1.0，其他按 suicide）；Spy 与 Marshal 的 pathLen==2 特判；否则按 valuedRank 比较 → killScore / suicideScore / 两者相加。`killScores/suicideScores` 按 rank 略有不同（31–32）。
- `rankProbability`（172–192）：未知子 = `hiddenEnemies[rank] / total`；**未移动的未知子分母包含 F、B；移动过的排除**（185–188）。这是「动过 ⇒ 非 Bomb/Flag」的 counts-only 概率。

**可偷**：第一步方向的多目标聚合；`1/pathLen`；backtrack 惩罚；按 moved 状态的 counts 分母。这些都能直接套到 v1 的 `score_legal_actions` 之外的“选方向”层。**不偷**：仍是无安全搜索的 1-ply；把每对 unit×enemy 做完整 pathfinding 在 Python 里很慢。

### 2.4 Asmodeus（Sam Moore，Python；DeepNash 99.7，Ataraxos 99）

`CalculateScore`（68–78）非常短：defender `'?'` → 直接返回**按 attacker rank 预设的 `riskScores[attacker.rank]`**；`B` → `bombScores`；`F` → 1.0；能杀 → `killScores[defender]`；否则 `suicideScores[attacker]`。`MakeMove`（33–66）把 score 除以 `len(path)+1` 再排序。
`riskScores`：Marshal 0.01、General 0.01、Major 0.25、Scout 0.4、Sergeant 0.15、Spy 0.01、Miner 0.01（27）。**没有 counts、没有概率**；只是“各个 rank 对未知的胃口不同”。
**可偷**：把未知探测的奖励按 attacker rank 分档（而不是一个全局 EV）这个极简做法。**不偷**：太粗；高值子 0.01 基本等于永不打未知，可能错过 `p(flag)` 的大机会。

### 2.5 Hunter（Sam Moore，Python；2012 参赛；round6 第 3，未被 DeepNash/Ataraxos 表收录）

与 Vixen 几乎相同的 `rankProbability`（230–251）；`DesiredMove`（116–186）先对未知子的每个 rank 加权 `DesiredAction` 得到 ATTACK/RETREAT 期望，再乘 **`scaleFactor`**：

- 未移动的未知子 & 不是 Miner：`scaleFactor *= (1 − valuedRank(ally)/valuedRank('1'))**2`（129–130）→ 越高阶越不敢碰未动未知；
- 已移动的未知子 & 是 Miner（`'8'`）：`scaleFactor *= 0.05`（131–132）→ Miner 不去追已移动的未知（大概是避免送掉拆弹力量）；
- `DesiredAction`（189–205）用 `default.scores`（`9 10 9 8 7 6 5 4 9 2 5 9`，按 B,1,…,9,s,F 的序）与 `scoreTable[enemy]*(0.1+1/scoreTable[ally])` 的公式。

**注意**：`self.maxdepth=1` 始终不变（50，210–211）；`BestMove` 的递归分支（64–113）**永远不会被调用**——所以 Hunter 也是 1-ply，不要把它当 2-ply。
**可偷**：未知子按「是否移动过」×「attacker 价值」的 `scaleFactor` 乘法；把“低阶子探未知、高阶子避未知”变成显式的乘法因子。

### 2.6 Ramen（John Hodge，C；2012 参赛；final page 17.0；README 说它 endless chase、无法用于测试）

- 分值常量（`ai.c:34-38`）：`OC_LOSE -100, OC_DRAW 0, OC_UNK 40, OC_WIN 100, OC_FLAG 150`。
- 未知子：`GetRawScore`（771–837）按 `n_unk = MAX_RANK_COUNTS[i] − (nRanks[i] + nKilledRanks[i])` 求 **剩余各 rank 的均匀期望**；`max = Target->bHasMoved ? RANK_SPY : RANK_FLAG`（802）→ 动过的未知不可能是 Bomb/Flag。最后 `return sum − abs(sum)/10`（835）——**对角色的风险/方差厌恶**。
- 特殊乘子（749–765）：Marshal 在敌方 Marshal 与 Spy 都死时 `×2`；General 永远 `×2`；Scout 按剩余数量缩放；距离折扣 `/(dist<2 ? 1 : 2)`（677）；重复走固定模式 `REPEAT_MOVE_MODIFY`（21–24，669–672）；`DEFENSIVE_THRESHOLD` 类偏移（26–29）。
- **搜索是假的**：`MAX_SEARCH_DEPTH 5`（19）只是常量；`GetBestMove` 的 `Level` 参数从未递归，调用点只有 level 0（385）。→ 1-ply。
- `README:65-68`：relentlessly chases、never gives up、endless loop；DeepNash 表没有它。

**可偷**：`sum − abs(sum)/10` 的 risk-aversion 思路；对 Flag=150、OC_UNK=40 的显式价值；General/Marshal 的乘子；重复惩罚。**不偷**：均匀 rank 期望（比 v1 IPF 弱）；无搜索。

### 2.7 Demon of Ignorance（braathwaate，Java；GPLv3；DeepNash 97.1/1.8/1.1，非失利率传统最高）

**一句话**：`search` 是标准的“教科书加强版” alpha-beta；`evaluation` 才是真正的护城河——把 **stealth、疑似等级、bluff、flag-bomb 结构、计划**全部折成 int 值，再用 negamax 最小化。`README:37-98` 自己总结得最清楚：minimax+αβ、ID、TT、killer/history、quiescence、extended search；中档 1 秒约 6 ply；「每次 unknown 都被赋予一个 suspected rank，故每个结局有单一值，普通 minimax 可用」；「suspected rank analysis 是最有潜力的改进方向」；「modest amateur level of play」。

#### 搜索（`AI.java`）

- `MAX_PLY=30`（51），`QSMAX=4`（78），TT `2×2^18`（77），history table `2<<14`（76），`deepSearch`/`completedDepth`（82–83）。
- `getBestMove`（889–1066）：iterative deepening；上一手的 TT best move 可复用（935–950，`nstart=max(1,entry.depth−2)`）；**singular extension**（1023–1056）：对新 best move 再搜 2 ply，若不够好就丢弃；`completedDepth` 处理超时（1469–1495 的 `endOfSearch`）。
- `negamax`（1548–1673）：TT probe（`exactDepth`/LOWER/UPPER，1611–1635）；`n<1` 调 `qs(QSMAX,…)`（1638–1642）；`negamax2`（1744–2100）用 killer（1817–1852）、TT move、静态排序（NULL/ACTIVE/INACTIVE/IMMOBILE/FAR，60–73）、null move（1994–2008）与 forward pruning。
- `qs`（1163–1467）：只扩展吃子/逃生；`QSMAX=4`；注释讨论 EBQS 不准确（1075–1089）。`getMovablePieces`（587–710）只在“active area”生成子（`grid.getMovablePieces(…, ns, unpruned, pruned)` 707）；`deepSearch` 会限制 `ns` 让广度变窄以换深度（631–633）；`genDeepSearch`（2299–2492）在“被追/反追”时切换 deepSearch，在敌子威胁 flag 时 `deepSearch=0` 回到 broad search（2381–2384）。
- `run` 时间：`stopTime = startTime + aiLevel*aiLevel*10`（252–253）；`Settings.aiLevel` 默认 1（`Settings.java:22`）→ 10 ms，中档 10 → 1 s，最大 21 → 4.41 s；`negamax` 每次查 `System.currentTimeMillis()>stopTime` 即抛中断（1550–1562）。中档 README 说 ~6 ply。**对比 v1 的 19 ms/move，1 s 档有约 50× 预算。**

#### 评估（`TestingBoard.java`；`AI.java` 只做 search）

- **价值层级是“指数”而不是线性**（126–157）：`VALUE_ONE=6400`，2 级 3200，3 级 1600，4 级 800，5 级 400，6 级 200，7 级 120，9 级 80，Spy 60；Miner/Bomb/Flag 动态。v1 是 `[2,1.5,3.5,2.5,3.5,4.5,5.5,7,9,11,100,3]` 的近线性值。源码 35–124 的注释直接引 **de Boer 2007** 与 **Arts 2010**：Marshal 遇 Spy 存活 ×0.8/0.9；Miner<3 时 `×(4−#left)`；Bomb = 对手最强子的一半；未知子比已知子值钱；已知 Bomb 除旗围外几乎不值钱。
- **stealth 是价值的一部分**：`pieceValue = values + stealthValue`（8904–8917）；`stealthValue`（7026–7125）与 `genValueStealth`（852–…）按剩余高阶数量、已知/未知/移动状态算每个己方子「藏在暗处的价值」；已知子 stealth=0；`isStealthy`（8972–8986）决定某子会不会去打某已知 rank。→ “保持低阶未知”不只是性格，而是直接进了每步打分。
- **未知攻击的“EV”**：`unknownValue`（6287–6361）用等级/stealth/`riskOfWin`；`riskOfLoss`（8686–…）把「猜错 rank」的风险按 `pieceValue` 与 rank 差折价（并考虑 `dangerousUnknownRank`）；`valueBluff`/`valueBluffWins`（6703–7006）把「未知子威慑 / 假动作」写成反事实价值；`apparentRisk`（7318–7438）估“对手真的会来打吗”（可能 Bomb 的未动未知只有 10%，已知无敌 100% 等）；`distanceFactor`（7506–…）按距离/行动历史折威胁。
- **疑似等级来自行为**：`genUnknownRank`（8192–8203）、`genFleeRankandWeak`（8208–8355）、`markExposedPiece`（9032–9087）；README:117-135 明说这是最有力方向；`genValueStealth` 还根据 “unknown/known/moved” 来调整隐身值。**这不是概率分布，而是一个“最可能/最坏假设”的单一 value**；搜索时仍按这个确定值算，所以本质是 minimax with deterministic typing，靠 risk/bluff 项兜底。
- **flag/bomb 结构**：`aiBombValue`（7216–7235）把被 bomb 环围的 flag 估得比 Miner 还高（`4/3×`、VALUE_MOVED）；`setFlagValue`（7262–7315）只在 flag 已知/只剩一个结构时给高值，否则 `max(aiBombValue, minPieceValue*2, maxExpendableValue*2)+…`；`isFlagBombAtRiskFromAttacker`（8944–8950）；`protectFlagBomb`（2948–2961）；`aiFlagSafety`（2986–…）会递归给 flag 周围的 bombs 赋值；`makeAggressive`（8927–8942）在 foray/near flag 时放行；`genForay`（3824–3853）。
- **计划**：`setPlan`（3511–3553）、优先级常量（159–218）、`getPlan`/`genForay` 等；README:137-165 列了 6 类 plan（等有利交换、攻 flag 结构、护旗、测 rank、控 lane、directed foray）与“静态位置分析（oracle）”来做目的地；`genDeepSearch` 是其中一种“什么时候搜深”的后端。

**可偷**：qs/ID/前向剪枝的架构；stealth + `unknownValue` + `riskOfLoss`；suspected rank；flag-bomb 结构；apparentRisk/distanceFactor；`isExpendable` 概念；1s→6 ply 的时间预算。**不要偷**：确定性单一 suspected rank 的盲点（README 自己承认被会 bluff 的人类利用）；GPL 代码本身。

### 2.8 其余参考

- **Probe / Master of the Flag**：闭源；DeepNash 30 局各 100% 胜；没有可读源码。README 提到 Probe 2 的“lotto”式 Marshal/General 撞未知下排会被炸弹反制（`stratego-master/README.md:117-135` 附近），说明“**猛攻未知**”是强 bot 的一个危险习惯，不是可照抄的秘诀。
- **basic_python / basic_cpp / basic_java**：随机走子骨架，无评估；只配做降级基线。

---

## 3. 关键差异清单：v1 vs 强传统 bot

| 维度 | v1（冻结，`study/agents/heuristic.py`） | 强传统 bot（证据） | 对应补丁 |
|---|---|---|---|
| **深度/结构** | 只有 1-ply：`score_legal_actions` 对每个合法动作打分后 argmax；无克隆、无假设回复。`act()` 每条约 19.4 ms。 | Demon：ID+αβ+TT+killer+history，QSMAX=4，前向剪枝，~6 ply/1s；其余 2012 bot 的“递归”要么没有，要么是死代码。 | §6 R8 |
| **攻击后回吃** | `safety = 0.5·V(a)·(threat[src]−threat[dst])`（1040–1045）；threat 是邻格 `P(can kill/tie)`。0.5 系数让“赚 3.5、下一秒被 4.5 反吃”的交换仍为正分（§4 S1）。 | Demon 用 qs（`AI.java:1069-1160,1163-1467`）；Ash/`KILL_MATRIX` 只覆盖“当前邻接”，不覆盖“打完之后的对手最佳 reply”。 | **R1** |
| **未知子攻击纪律** | 对隐藏目标取 `Σ p(t)·payoff(a,t)`；**任何**兵种都可以因为 EV>0 打未知；reveal 只扣 `0.04·V(a)`（0.44 分 at Marshal）；`info=0.25·H`。 | Peternlewis：`EXPLORE ATTACK` 只走 lowly（`IsLowlyRank`=Captain..Scout 且非 Miner；685–688,1227–1256）；Demon：stealth/`unknownValue`/`riskOfLoss`（7026–7125,6287–6361,8686）；Vixen：`suicideScores`、bombScore；Hunter：`scaleFactor`（129–132）；Asmodeus：attacker-rank `riskScores`。 | **R2** |
| **追击/目标势** | 非攻击走子只有 `advance=1.2·(pot[dst]−pot[src])`，`pot=18−Manhattan` 到 flag 后验；**没有**朝“可吃的弱子/可探的未知/必须守的旗”的接近梯度。 | Vixen 按 `path[0]` 聚合 target 分数（74–80）+`1/pathLen`；Asmodeus `score/(len+1)`；Peternlewis `ATTACK DISTANT`/`EXPLORE DISTANT` + `FindSafePath`（1335–1407）；Demon：plans（README:137-165）。 | **R3** |
| **威胁的距离/意图** | `threat[x,a]=Σ_{e∈N(x)} P(e can kill/tie a)`（1040–1045）；只邻接、无距离、无“会不会真打”、合并多个 potential killer。 | Celsius 8 轮热扩散（172–195）；Peternlewis `FindSafePath` 逐格安全（945–1037）；Demon `apparentRisk`（7318–7438）与 `distanceFactor`（7506–…）。 | **R6** |
| **护旗** | `defense=0.15·V(a)·(adj(own flag,dst)−adj(own flag,src))`（1053–1059）；无到旗距离、无 bomb 环、无守卫区。 | Demon：`aiFlagSafety`/`protectFlagBomb`/`aiBombValue`/`setFlagValue`（2986,2948,7216,7262）；`defendFlag`；`isFlagBombAtRiskFromAttacker`（8944）；Peternlewis 的 `defend_spy_table`。 | **R5** |
| **攻旗/flag 结构** | `pflag=belief[:,FLAG]`；`FLAG=100` 进 `EV`；`advance` 把全部子往 pflag 拉；无 bomb 结构、无 miner 特化、Manhattan 不绕湖。 | Demon `possibleFlag`/`aiFlagSafety` 识别 bomb 环；`aiBombValue`=4/3 miner；`setFlagValue` 动态（不是永远 100）；README 说 flag value 设太高会泄露/送子（7244–7260）。Peternlewis 的 FIND FLAG 未做。 | **R5** |
| **材料值** | 近线性 `DEFAULT_MATERIAL`；只把 SPY（无 Marshal 时）与 MINER（无 Bomb 时）降值（330–344）；无 Marshal×0.9、无 Miner 稀缺乘子、无 bomb 相对值。 | Demon `TestingBoard.java:126-157` 指数层级；35–124 引用 de Boer/Arts 的动态公式；`stealthValue` 作为价值的一部分。 | **R4** |
| **信息状态** | **强**：exact hidden counts → IPF 边缘（697–788）；openbook 候选过滤（883–945）；熵项。**弱**：无行为历史（只有 `moved_opp` bit）；无 scout 长走推断；无“露给 scout→弱”这类证据。 | Peternlewis bitmask + count 闭包 + long-move→Scout；Vixen `rankProbability`（moved 分母）；Demon `suspected rank`（8192/8208/9032）但只是单一假设；没有真正的概率联合。 | **R9**（低优先：oracle 实验说明信息不是瓶颈） |
| **机动性/终局** | 无 `mobility`、无 `pin`、无“最后可动子”/可动子数；只有 material 和 flag 势。 | Demon：`getMovablePieces`、`getOpenSquares`、`isPieceLocked`、`getBombFlagMoves`、Endgame/Foray；`README:104-116`：pointless moves 会把有效深度吃掉。 | **R7** |
| **重复/振荡** | 确定性 argmax；无任何历史；可能 2-cycle。 | Peternlewis 1000 棋盘 CRC；Vixen backtrack/100；Celsius trail+jitter；Ramen `REPEAT_MOVE_MODIFY`；Demon two-square 规则 + `POINTLESS_CHASE`。**但 phase1 generic 无 battle_timeout**，所以这是“便宜的风险保险”，不是主收益。 | **R10** |
| **开局/阶段/特判** | 静态权重；无阶段；无 Spy-vs-Marshal / Miner-bomb 特判。 | Peternlewis 整串 priority（USE SPY → DEFEND AGAINST SPY → …）；Celsius override；Demon plans（先 lowly 试探/后期 miners 攻 flag 结构）。 | **R10** |
| **时间** | 没有预算/move；19.4 ms。 | manager 2 s/move、5000 turns；Demon aiLevel²×10 ms（`AI.java:252-253`）；Peternlewis <0.5 s/局。 | R8 的预算上限 |
| **规则** | env：two-square+continuous chasing 开、max 4000、battle timeout 200（`study/arena.py:38-40`）。 | 2012 manager 无 two-square enforce；DeepNash 的 2012 评测故意允许 repetitive moves 并丢弃 repetition draw。**不要直接移植 chase 规则**。 | ⚠️ 必须核对 |

---

## 4. 可复算的 v1 机制观测（v1_scenario_checks.py 输出）

下面不是对局统计，而是用**冻结 v1 的 `score_legal_actions`** 在三个合成局面/先验上的直接读数；目的是把“为什么这是补丁”落到数字上。脚本 `phase2/analysis/v1_scenario_checks.py`。

### S1. 赢一手、被反吃：0.5 的 safety 只抵一半

局面：己方 Captain 在 54（5,4），已知敌 Lieutenant 在 55（5,5），已知敌 Major 在 65（6,5，紧邻 55）。Captain 吃 Lt 得 +3.5，但 Major 下一步可吃回 Captain（−4.5），真实 2-ply 材料 = **−1.0**。

- v1 给 `(54,55)` 的分数 = **1.250**，且是三个合法动作里的 top（其余 0.000、−2.250）；默认 `safety=0.5`。
- 把同一条动作的 `safety` 调成 0 → 3.500；调成 1.0 → **−1.000**（正好等于真实 2-ply 材料）。
- `safety` 的 threat 定义是 `KILL_MATRIX`（含 tie）的邻格期望；它把“我赢下这一手后，邻格 Major 可以吃回”只按 0.5×V 计入，所以 3.5−2.25=1.25 > 0。**这是最便宜、最可证伪的补丁靶子。**

### S2. 开局 generic 先验下，隐藏 Marshal 打未知是 top move

把 40 个未知子放在 POV 第 6–9 行（它们的半场），己方 Marshal 在 84（8,4），用 v1 自己的 `estimate_generic_belief`（counts + Flag/Bomb 后两排先验，无 openbook）算 94（9,4）格的分布：

| 量 | 值 |
|---|---|
| p(flag) | 0.0518 |
| p(bomb) | 0.2204 |
| p_win / p_tie / p_loss（vs Marshal） | 0.758 / 0.022 / 0.220 |
| `attack_ev(MARSHAL, p)` | **+5.246** |
| `score_legal_actions` 给 `(84,94)` 的总分 | **5.966**（全合法动作 top） |
| 次优 | `(84,85)` 3.68；`(84,83)` 3.44；`(84,74)` 2.79 |
| 该行动的 reveal 扣分 | **−0.440**（=0.04×11；见 S3） |

**读法**：约 **24.3%** 的概率 Marshal 会当场死（bomb 22.0% + Marshal 同级 tie 2.2%），但风险中性的 EV 被 p(flag)=5.2%×100 的尾部抬到 +5.25，于是 v1 认为它值 +5.97。对强传统 bot：`isExpendable` 的 Marshal 不是可牺牲子；Demon 的 `riskOfLoss`/`stealthValue`、Peternlewis 的 lowly-only 都会拒绝这种 “lotto”。**v1 没有把 `p_loss`（或 tie）的风险单独定价**，这是机制差异，不是调参问题。

（诚实标注：这是合成先验，不是从某个真实 phase-1 局面抽的；它证明的是评分函数的性质。真实对局里 p(flag)/p(bomb) 随回合变化，但风险中性的原则性缺口不变。）

### S3. reveal 的价格只有 0.44 分

同一局面 `(84,94)`：v1 总分 5.966；把 `reveal` 权重设 0 得 6.406 → **`reveal` 只扣 0.440**（0.04×11）；`info=0.25·H` 对 ~3.3 bit 的熵约 0.8。对比 Demon 把 stealth 直接加进 `pieceValue`（`stealthValue` 7026–7125，可达数百/数千点）。**“别把高阶子亮出来”在 v1 里只是一张 0.44 分的邮票。**

### S4. 其它权重尺度的直接读数

- `defense = 0.15`：Marshal 在己方 flag 旁 vs 不在，最多只差 `0.15×11=1.65`；`advance=1.2/格`，即 Marshal 往前多走 2 格就等价。
- `FLAG=100` 与 `bomb=3` 下，未知子的 `EV` 由尾部 flag 主导：S2 即为例。
- `FLAG_POTENTIAL = max(0, 18 − Manhattan)`（465），**不绕湖**；`advance` 的 1.2 梯度会把子朝“几何近但隔湖”的格拉。
- `defense` 只看 `state.own == FLAG` 的那一格相邻；对 Bomb 环、到旗路径、scout 长距离毫无感知。


### 4.5 与 loss-analyst 的初步 metrics 对齐（`loss_metrics.json` 的中间版本）

读到 `phase2/analysis/loss_metrics.json`（loss-analyst，2026-12-23 17:22 生成的中间版本；`loss_diagnostics.md` 尚未落盘）。这些是**逐局 replay 的初步聚合**，最终以 loss-analyst 的成稿为准；但方向和 §4 的机制观测一致：

- **我方攻击总数 1618 = 隐藏目标 1155 + 可见 463。** 打隐藏：win 491 / tie 135 / **loss 526（45.5%）**；打可见：win 223 / tie 97 / loss 143（30.9%）。→ 未知攻击不仅多（2.5×），损失率也高；R2 是最大直接靶子。
- **359 次 Major+ 己方损失的原因**：`own_attack_hidden` **163（45.4%）**、`opponent_attack` 138（38.4%）、`own_attack_visible` 58（16.2%）。**自撞未知是单项最大死因**；`high_details_ours` 里 attacked_bomb 75、tie 99、attacked_stronger 56。→ 与 S2 的「Marshal 撞未知」完全同构。
- **决策层**：10489 个我方决策里 738 个（7.04%）走完后落在“敌可杀/可平”的邻格（high 133，1.27%）；`missed_win_attack` 256 次、涉及 53/60 局（2.44%，即存在“立即必赢的攻击”却没有选）；`chosen_mat_delta_mean` 0.030 vs `best_mat_delta_mean` 0.313；`best_was_attack_rate` 只有 **10.4%**。→ 约 90% 的决策不是“尽快吃子”，而是位置/威胁选择，支持 R3 追击势与 R6 危险场；同时也说明 v1 在“该赢的赢不干净”。
- **先后手**：`first_high_side` = us 33 / them 15 / same 11 / none 1；`first_high_ply_mean` 45.2。→ 我们通常先掉 Major+。

这些数字还没有经过 paired 检验（它们是描述性统计），但**机制上互相一致**：未知攻击过量、回吃/暴露、位置势不足。建议 v2 完成后用同一套 metrics 对比 generic v2 的 `attack_ours.hidden.loss`、`high_causes_ours`、`walked_into_danger`、`missed_win_attack`。

---

---

## 5. 补丁总表（按 ROI 排序 = 预期收益 ÷ 实现成本）

排序是**先做小而准的**，不是影响力排行榜：R8 的搜索上限最高，但 R1/R2 几十行就能验证、且直接命中 §4 的两个已复算漏洞；R9 的行为信念受 phase-1 oracle 结果压低优先级。所有“收益”为主观分级，**未经 v2 实测**，必须按 §7 的 A/B 验证。

| 序 | 补丁 | 预期收益 | 成本 | 一句话 |
|---|---|---|---|---|
| 1 | **R1 回吃感知的 attack safety** | 高 | 低（30–80 行） | 把 0.5 的“可能被吃”换成 1.0 的真实回吃净损失，修 S1 |
| 2 | **R2 未知探测纪律 + stealth 定价** | 高 | 低（30–80 行） | 只有 expendable 子探未知；风险厌恶；reveal 从 0.04 提上去 |
| 3 | **R3 目标/追击势** | 高 | 中（80–150 行） | 除 flag 势外，给“朝可吃目标”的 BFS 梯度（Vixen 首步聚合） |
| 4 | **R4 动态材料值** | 中 | 低（20–40 行） | Marshal 遇 Spy ×0.9、Miner 稀缺、bomb 相对值、指数层级 |
| 5 | **R5 flag 防守/结构** | 中 | 中（80–150 行） | BFS 到旗危险、bomb 环、miner 经济、flag prior 的局部结构 |
| 6 | **R6 多步危险场 + will-attack 折扣** | 中 | 中（40–80 行） | 8 轮扩散 / threat₂；别把“能杀”当“一定会杀”；BFS 绕湖 |
| 7 | **R7 机动性 / 终局** | 中 | 低（20–40 行） | mobility 项；可动子少时提风险厌恶；堵死/被钉 |
| 8 | **R8 Top-K 的 2-ply / quiescence** | 高 | 高（需 clone，200–500 行） | Demon qs/ID 的轻量版；要用 belief 世界，根动作一致 |
| 9 | **R9 行为历史 → suspected rank** | 中 | 中高（80–150 行） | chase/flee/exposure + 长走→Scout；soft prior，别硬覆盖 |
| 10 | **R10 重复惩罚 + 小战术/阶段** | 中低 | 低（30–60 行） | 历史 hash、防 backtrack；Spy↔Marshal、Miner↔Bomb 特判 |

> 如果只有一小时：R1 + R2。如果只有一天：R1–R5 + R10。R8 若 `phase2/search` 的 clone 已通，就像恶魔一样“先剪枝再搜深”，不要直接上全宽 αβ。

---

## 6. 逐条补丁：证据 → 怎么做 → 落点 → 验收

### R1 — 回吃感知的攻击安全（1.5-ply，最低成本）｜收益 高｜成本 低

**证据（v1）**：`safety` 1040–1045 的默认 0.5；`KILL_MATRIX` 271–277；S1 的 1.25 → −1.00 复算。**证据（强 bot）**：Demon 的 `qs`（`AI.java:1163–1467`）和 `negamax` leaf（1638–1642）会真正走完“吃→回吃”的交换；`README:37-47` 把 QS 当作主卖点。文献：Schadd & Winands 2009（`research/methods_dossier.md:126`）。

**做什么**

1. 先做**只针对 attack** 的修正，不碰非攻击走子的 safety 语义：
   - 对 `COMBAT_OUTCOME[at,dt] == WIN` 的动作，令 `post_threat = threat[dst, at]`（当前实现已经只看 dst 的邻格，但其中把 tie 也按全损 `KILL_MATRIX` 算；最好重算）。
   - 用「邻格 e 能赢 at」的**净损失**：`cost_e = p_beats(e)·V(at) + p_tie(e)·max(0, V(at)−V(e))`（tie 只在同级，一般 0）；`recapture_cost = max_e cost_e`（或 sum 后再 clamp）。
   - `scores[attack] -= recapture_weight * recapture_cost`，从 `DEFAULT_WEIGHTS` 增加 `recapture: 1.0`；attack 分支里不要再用 0.5 的 `safety` 对 dst 重复扣（保留 src 逃逸项，系数可 0.5–1.0）。
2. 如果做 R8：直接让搜索做 2-ply 的 capture-only reply，这比手工 `threat` 更准；R1 是它的零依赖 fallback。
3. 顺手修 tie：`KILL_MATRIX` 把 tie 算 1、`threat` 按 full V(a) 扣，会把「Captain 打 Captain 同归于尽」当全损；用 `_outcome_payoff` 的 `V(d)−V(a)` 即可（v1 的 `_outcome_payoff` 已正确，280–287）。

**落点**：`study/agents/heuristic_v2.py` 的 `score_legal_actions` 内，`valid = ...` 后新增 `is_attack = vis>=0 | hid`；在 `scores = w["material"]*ev_material` 后追加 `recapture` 向量。若想保留可弃用：`DEFAULT_WEIGHTS` 加 `"recapture"` 和 `"safety"`，允许 ablation。

**验收**：`v1_scenario_checks.s1_recapture()` 的 attack 必须 ≤ 0（默认 recapture=1.0）；新增 `test_heuristic_v2.py` 的 3 子局面：Captain/Lt/Major 已知；以及「Captain 吃 Lt 无回吃」必须仍是正分（避免误杀）。再跑 8–10 对 dev：看 WDL 与 mean plies 双向不退化。

### R2 — 未知探测纪律：expendable-only + 风险厌恶 + stealth 定价｜收益 高｜成本 低

**证据（v1）**：`score_legal_actions` 1020–1038 的纯风险中性 EV、`reveal=0.04`、`info=0.25·H`；S2（p_loss 22% 仍 top，5.966）、S3（reveal 0.44）。**证据（强 bot）**：Peternlewis 的 `IsLowlyRank`（685–688）与 `EXPLORE ATTACK`（1227–1256）只让 lowly 试未知；Demon 的 `isExpendable`（3901–3925）、`stealthValue`（7026–7125）、`unknownValue`（6287–6361）、`riskOfLoss`（8686–…）、`valueBluff`（6703–7006）；Vixen 的 `suicideScores`/`bombScore`（29–33,157–167）；Hunter 的 `scaleFactor`（129–132）；Asmodeus 的 `riskScores`（27–31）。

**做什么**

1. **把死人概率显式计价**：对 `hid` 目标，`p_death = p_loss + p_tie`（tie 也丢自己的 at；v1 目前的 payoff 已按 tie 的净材料算，但风险项没有）。`scores -= risk_weight * V(at) * p_death`，从 `risk_weight=0.3` 开始扫 `{0.2,0.3,0.5}`。也可用 downside shortfall：`max(0, V(at) − ev_material)`。
2. **expendable-only 门控**：`expendable = at in {SPY, SCOUT, MINER, SERGEANT, LIEUTENANT}`（`V<=3.5`，近似 Demon `isExpendable` 的 rank ≤ 6；Peternlewis 的 lowly 还要含 Captain 但排除 Miner，可作 A/B）。非 expendable 打 hidden 时：除非 `p(flag)>=0.15` 或目标在“bomb/unknown 聚集区”（R5 的 structure 分），否则加固定重罚（或 `−0.5·V(at)`）。不要硬 `−1e9`，留半可攻（flag 尾巴、残局）。
3. **提高 reveal 的真实价格**：0.04 → 0.2–0.5（可对高价值 at 乘 `stealth premium`）。S3：0.04 只扣 0.44；0.5 会让 S2 的 5.966 变 0.91（大致：6.406−0.5×11）。注意别把「用已知弱子做安全吃子」误杀：可只对 hidden target 的 reveal 加重、或让 reveal 与 `p_death` 一起进入一个 `stealth_risk` 项。
4. **info 项做 gate**：熵 bonus 变成 `info_weight * H * expendable_indicator`（或对高价值子 cap 到 0.1×），否则“探未知的信息奖励”会盖过风险。可把 `info` 改成「揭示 enemy 低 rank 的额外价值」（Demon 的核心目标：先知道对方 One/Two/Three，己方 low 子才 local invincible），但这是二阶项，先不加也行。
5. **可选**：给 `own_hidden` 的 `V` 一个 `stealth_bonus`（Demon 的 `stealthValue` 是加在 pieceValue 上）；做起来复杂。先用 reveal 价格即可覆盖一半。

**落点**：`heuristic_v2.py` 的 `score_legal_actions` 的 attack 分支（在 `ev_material` 之后、`info` 之前），并新增 `DEFAULT_WEIGHTS["risk"]`, `"reveal"` 新值，`expendable` 集合常量。`effective_values` 不用改。

**验收**：S2 的 `(84,94)` 不再 top（应被 84→85 或非攻击动作超过）；`p_loss` 单测；generic vs random 不退化；8–10 对 dev；ablation：只加 risk vs 只加 reveal vs 两者，分别报。

**风险**：高价值子可能变得过度保守（该杀不杀）；把 `risk_weight` 的 0.2 作为保守初值，必要时按局面（pflag 高时降 risk）。

### R3 — 目标/追击势：lake-aware BFS + Vixen 式「首步聚合」｜收益 高｜成本 中

**证据（v1）**：`advance` 1047–1051 是唯一非攻击位置信号（`FLAG_POTENTIAL=18−Manhattan` 465）；无目标接近项。**证据（强 bot）**：Vixen `MakeMove` 74–80（同一 `path[0]` 的所有 target 分数相加→选方向）、`tailFactor=1/pathLen`（107–112）、`CalculateScore`（115–139）；Asmodeus `score/(len(path)+1)`（53）；Peternlewis `ATTACK DISTANT` 1335–1374、`EXPLORE DISTANT` 1376–1407；Demon `plans`（README:137-165）与 `genDeepSearch`。

**做什么**

1. 先做**一份 100×100 的 BFS 距离矩阵** `D`（墙=湖，起点=所有格；允许穿过空格；把目标/占位当可进入）。用 BFS，不用 Manhattan（v1 的 `FLAG_POTENTIAL` 会把湖对岸当近邻）。`D` 只需算一次（100 次 BFS，或 Floyd/最短路库），可缓存。
2. 对每个动作 `(src→dst)`，用**该子自身类型** `a=at` 算 `U(a,t)`：
   - visible t：`max(0, _outcome_payoff(a,t,vals))` 或 `max(0, attack_ev(a, onehot(t)))`；
   - hidden t：`max(0, attack_ev(a, belief[t]) + info_weight_eff * H(belief[t]))`（这里的 info 可以重复用，但权重减半；**并且 R2 的 expendable gate 要一致**：非 expendable 的 U 取 0，或只保留 flag 候选）；
   - 特别：若 `t` 可能是 flag，按 p(flag) 计入（`attack_ev` 已包含 100 的尾部），这正是 Vixen/peternlewis 的 DISTANT 逻辑。
3. 每个 target 的距离折扣 `γ^D[x,t]`，取 `pot_a(x)=max_t U(a,t)·γ^{D[x,t]}`；然后对每个候选 `scores += w_pursuit*(pot_a(dst)−pot_a(src))`。`γ` 取 0.65–0.8（或像 Vixen 一样用 `1/(D+1)`）。全 1800 actions × 40 targets × 100 格，用 numpy 预计算 `pot` 向量（每类型 1 个 [100] 表）就够快；不是 1800×40×100 每步重算。
4. **为什么这是“首步聚合”**：`max_t U·γ^{D[dst,t]}` 的差等价于「走这一步后，同一 first-step 方向上所有可达目标的分数之和/最大」；Vixen 直接对 `path[0]` 聚合，作为 A/B。若担心 max 被单个尾部 target 主导，可先试 `sum_{t: first_step=d} U_t·γ^D`（Vixen 原式）。
5. 把 `FLAG_POTENTIAL` 的 Manhattan 换成 BFS：`pot_flag(x)=Σ_c pflag(c)·γ^{D[x,c]}`；可并入 R3 的 `U`（flag 值不重复计），或保留单独项但用 BFS。

**落点**：`heuristic_v2.py` 新函数 `bfs_distances()`、`target_potential()`；在 `score_legal_actions` 的 `advance` 前后加 `w_pursuit`。可在 `act()` 里按“上一步是否吃子/大子移动”缓存 `D`、`pot`；`state` 变了要重算。

**验收**：(a) 无 flag 的合成局面：Captain 离已知 Sergeant 2 步 → 朝它走应得正分；(b) 湖隔开的假近邻不吸引；(c) 不再出现「因为 pflag 均匀而全体原地不动」；(d) dev 的 mean plies 不应爆炸（防止追逐循环：与 R10 的 visited 惩罚一起上）。

**风险**：追逐势会造成新的 2-cycle（追一步、退一步）。Vixen 的 backtrack 惩罚/R10 的 visited 惩罚要同时加。

### R4 — 动态材料值：de Boer / Arts / Demon 的四个开关｜收益 中｜成本 低

**证据（v1）**：`DEFAULT_MATERIAL` 212–215；`effective_values` 330–344 只有 SPY / MINER 两个开关。**证据（强 bot）**：`TestingBoard.java:35-69` 明引 de Boer 2007 与 Arts 2010 的公式；126–157 是指数层级（6400→3200→…→60）；`stealthValue` 加进 `pieceValue`（8904–8917）；`aiBombValue`/`setFlagValue`（7216–7235,7262–7315）。

**做什么**（都在 `effective_values(state, base)` 里、保持返回 length 12）

1. **Marshal ×0.9**：若对方 Spy 仍可能在场（`unknown_counts[SPY]>0` 或 `opp_vis==SPY`），`v[MARSHAL] *= 0.9`（de Boer 的 0.8–0.9；0.9 是 Demon 注释线 79）。
2. **Miner 稀缺**：`m = own 的 MINER 数`；若 `unknown_counts[BOMB]>0 or visible bombs`，且 `m<3`，`v[MINER] *= (4−m)`（de Boer：<3 时乘 4−#left），m=1 时 ×3、m=2 时 ×2；无 bomb 时保持现在降到 2.0。**不要**把 miner 当探子（R2）。
3. **Bomb 的上下文价值**：`v[BOMB]` 在「该 bomb 邻接 candidate flag / 已知 flag」时至少 `4/3 * v[MINER]`（Demon `aiBombValue`：max(pieceValue 8)×4/3 + defenderCount×VALUE_MOVED；`proxy` 可用邻接候选 flag 概率），否则 3.0；这影响 `miner 打 bomb` 的 EV（现在 +3 可能不足以补偿 Risk）。
4. **可选指数化**：v1 的 Marshal/Scout 比 7.3，Demon 的 6400/80=80。若把 `DEFAULT_MATERIAL` 改成更陡（例如 `[1.5,2.0,3.0,4.0,5.0,6.5,9,12,16,22,100,4]`），**必须单独 A/B**，不可和 R1/R2 一起调；陡值会改变每一条交换。`value` 还影响 `effective_values` 的 SPY/MINER 覆盖逻辑，改前看 337–343。
5. **Flag 值**：先不动 100（它也是 flag 后验的“概率尾部”放大器）；若同时做 R2/R3，可试把 flag 的**材料 EV 部分**降到 30–50 并另给 `p(flag)` 的 terminal bonus；不要在没有 ablation 时同时改两项。

**落点**：`effective_values`；可加一个 `state.own` 计数辅助（`np.bincount(state.own[state.own>=0])`）。

**验收**：单测每个开关（Spy 活→Marshal 0.9；miners=1/2/3 的乘子）；dev pair 不退化；观察 `effective_values` 对 top action 的改变比例（日志）。收益中，若 dev 没动就别再花时间调权重。

### R5 — 旗的「距离–结构」防守：BFS 危险 + bomb 环 + miner 经济｜收益 中｜成本 中

**证据（v1）**：`defense=0.15`（1053–1059）只对 `ADJACENCY_BOOL[flag]` 差；无到旗距离、无 bomb；`advance=1.2` 会把所有子往敌旗拉。phase-1：**57 负局里 12 个 flag_capture**（21%），45 wipe_out；60 局里 flag_capture 13 次（1 胜）。**证据（强 bot）**：Demon `aiFlagSafety`（2986 起）、`protectFlagBomb`（2948–2961）、`aiBombValue`（7216–7235）、`setFlagValue`（7262–7315）、`isFlagBombAtRiskFromAttacker`（8944–8950）、`possibleFlag`；`README:7244-7315` 的 flag 值讨论。

**做什么**

1. **BFS 到旗危险场**：`D[e→ownflag]` 用 BFS（湖-aware）；`danger_flag = Σ_{e} w_e · γ^{D[e,flag]}`，`w_e` 用可见敌子的 `V(e)`（含 `stealthValue` 的近似可用 `V+...`），未知子按均值 3–4；只算可动子（排除 flag/bomb）。当 `danger_flag` 高于阈值（如最近敌子 ≤3 格）时，对候选 `dst` 加 `w_fd*(dist(dst,flag) 改善/阻挡路径)`；简单实现：`score += w_fd * (danger_flag_before − danger_flag_after_approx(dst))`，`danger_flag_after` 可用 “把 dst 当 blocker” 重新 BFS；或低配版：`if min_dist==1/2/3：reward dst 在 flag 2 格内`。
2. **defense 权重 0.15→0.25–0.5，并扩成 2 格邻域**：`near_flag(x)=1/(1+dist(x,flag))`（BFS）；`scores += w_def * V(at) * (near(dst)−near(src))`，只在 `danger_flag` 高时生效（避免全体缩成一团）。
3. **bomb 环/结构**：对 `own flag` 的相邻己方 bomb 计数 `ring`；保持 `ring` 完整时给少量 bonus（bomb 不可动，故这部分只影响是否用其他子堵）；学 Demon 的 `possibleFlag` 给**对手 flag 的 prior**：对 hidden 未动格，若其相邻（或自身）有已知/疑似 bomb（`unknown_counts[BOMB]` 与邻格未知未动数），把 `generic_structural_prior` 的 FLAG 权重乘 `1+α·neighbors`（α≈0.2–0.4）。这不是照抄，而是把 Demon 的 `possibleFlag` 结构先验加到 v1 的 `generic_structural_prior`（746–757）里。
4. **miner 经济**：R4 的 Miner 乘子 + 只在 `adjacent known bomb` 或 `target pflag 高` 时让 Miner 冒险；R3 的 U 对 `MINER→BOMB` 给 `aiBombValue`（4/3×）；不要把 Miner 当普通探子。
5. **Flag 值**: 保持 `FLAG=100`，除非有 R2 的 risk 项；`setFlagValue` 的教训是“flag 价值设太高会让 AI 把普通子当炮灰” — 我们现在 100×p(flag) 的尾部正是 R2 的根源。

**落点**：`heuristic_v2.py` 新 `flag_danger(state, D)`；`generic_structural_prior` 增加结构项；`score_legal_actions` 的 defense/advance 段。若复用 `FLAG_POTENTIAL` 全局数组，改成按 state 计算 BFS 势。

**验收**：单测（敌子距 own flag 1→0 的防守必选；bomb 环不因防御而乱动）；dev pair；`flag_capture` 的负局占比是否降；别让 `mean plies` 飙（coverage 过度）。

### R6 — 多步危险场 + will-attack 折扣（Celsius 热扩散 / Demon apparentRisk 的轻量版）｜收益 中｜成本 中

**证据（v1）**：`threat = ADJACENCY @ (mass @ KILL_MATRIX.T)`（1040–1045）只邻接；把“邻格所有可能杀我的子”按 `P(can kill)` 全加起来，视为一定攻击。**证据（强 bot）**：Celsius 8 轮扩散（172–195）；Peternlewis `FindSafePath` 逐格（945–1037）；Demon `apparentRisk`（7318–7438：possible bomb & unmoved 只有 10%，已知无敌 100%， fleeing 90%）与 `distanceFactor`（7506 起）；`distanceFactor` 用 origin/current 的 min 防“逃跑暴露”。

**做什么**

1. 用 numpy 的邻接矩阵迭代：`t1 = ADJ @ (mass @ KILL.T)`（现有）；`t2 = ADJ @ t1`；`t3 = ADJ @ t2`；`danger_field[a,x] = t1 + 0.5*t2 + 0.25*t3`（封顶 1.0/或归一）。或者用 Celsius 式 8 轮 `f←0.8·(ADJ@f)`，以 t1 为初始。**只对少数候选**（top-K by base score）做，避免 100×12×100 大矩阵每步贵。
2. **will-attack factor**：`threat_weighted = t1 * w`，其中 `w` 可按 `(visible killer → 1.0; hidden moved → 0.5; hidden unmoved → 0.2; 若 potential bomb/flag 未动 → 0.1)`；给 `safety=0.5` 换成 `safety=0.7–1.0` 时也同步用这个折扣。或直接 `apparentRisk` 的粗版：对隐藏未动子乘 0.2。
3. **距离折扣**：`t2/t3` 的系数不要太大；demon 的 `distanceFactor` 还考虑“远离的敌人可能另有目标”。先做 `0.5` 与 `0.25`，然后用 dev 看是否过度保守（mean plies / 不攻击 unknown 的比例）。
4. **BFS 换 Manhattan**：`FLAG_POTENTIAL` 改用 D；`FindSafePath` 风格“路径安全”暂不做——t2/t3 已能覆盖 80%。
5. **安全/贪心的平衡**：`safety` 目前是对 `src−dst` 的差；如果保留 `t1` 并加 `t2/t3`，阈值可能需降 weight（以免所有子都不敢动）。建议以 `safety` 总预算不变、重新分配 `t1:t2:t3`。

**落点**：`score_legal_actions` 1040–1045 附近；新增 `danger_field` 缓存（按 `at` 类型）。

**验收**：合成：我们的 Marshal 距敌 Major 2 格、可走安全格或靠近 → 选安全；1 格 adjacent → 照旧；不要出现“全子原地不动”。paired dev；日志看 top action 变动。

### R7 — 机动性、被钉死与终局（wipe_out 占 45/57 负局）｜收益 中｜成本 低

**证据（v1）**：`score_legal_actions` 里没有 mobility；`README:104-116` 的 Demon 说 pointless moves 吃深度；`getMovablePieces`（587–710）、`isPieceLocked`（Board/TestingBoard 3347 附近）、`getOpenSquares`（Board.java:1327）等；phase-1 45/57 负局 wipe_out。

**做什么**

1. `mob(x) = |{y ∈ N(x): y 不是己方、不是湖}|`（比“可走空格”宽松，因为可攻击敌子）；`scores += w_mob*(mob(dst)−mob(src))`，`w_mob ≈ 0.05–0.15`（乘 `V(at)/4`）。也可从 `current_legal_action_mask` 数 `by_src` 的实际 legal 数（src），但 dst 的未来值只能近似。附 `mob` 时注意 `scout` 长距离移动的可达数——先按邻接算，别让 scout 变成“高机动”而乱跑。
2. **别把最后可动子送掉**：`n_mobile = |{at : exists legal action from at}|`。`n_mobile ≤ 3` 时把 R2 的 `risk_weight` 上调（比如 ×1.5）或给会失去该子/使 `mob(dst)==0` 的动作重罚；`n_mobile==0` 的终局按 env 处理。
3. **“无意义走子”惩罚**：若一个动作 base score<0、没吃子、没信息、没在 flag 路径上，宁可减少它的分数（避免漫游）。可与 R3 pursuit 的 0 势区分。
4. **被钉死**：能保持“有一个可动子”的布局 bonus；`isPieceLocked` 类的检查需模拟，先不在 v2 做；mobility proxy 足够作为 first pass。

**落点**：`score_legal_actions` 里 `valid` 之后，用 `ADJACENCY` 的布尔矩阵 `M = (~own) & (~lake)` 求 `mob`：`mob = (ADJ_BOOL & (own<0)[None,:] & (~lake)[None,:]).sum(1)`；`act()` 里算 `n_mobile`。

**验收**：合成 mob 单测；dev 上检查 WDL 与 mean plies；`wipe_out` 的占比应下降（目标）。

### R8 — Top-K 的 2-ply / quiescence 搜索（最高上限，但最后做）｜收益 高｜成本 高

**证据**：Demon 全篇（`MAX_PLY 30`，QSMAX=4，`getBestMove` 889–1066、`qs` 1163–1467、`negamax` 1548–1673、negamax2 1744–2100、`getMovablePieces` 587–710、`genDeepSearch` 2299–2492）；`README:37-47`（~6 ply/1s）；Schadd & Winands 2009 quiescence（dossier:126）；Arts 2010 αβ/ID/TT（dossier:127）；`methods_dossier.md:134-140` 的 PIMC strategy fusion 警告。

**前提**：`phase2/search/probe_clone.py`、`probe_pimc.py` 已在探测 `snapshot_state` / `assign_opponent_hidden_pieces` / `tile` 的可行性。**若 clone 不可用，R8 不做**；改用 R1 的手工 1.5-ply。

**推荐的最小架构（不要直接全宽 αβ）**

1. **根候选**：`top-K`（K=16–32）来自 v2 的 `score_legal_actions` 分数；保留至少 1 个“非攻击/防守”候选防止被自己的 eval 锁死。
2. **N 个世界**：从 `estimate_generic_belief`（或 openbook filter）按 counts 采样 N=8–32 个世界（`probe_clone.py` 有 `sample_worlds` 草图）；**根动作跨世界必须同一个**（avoid strategy fusion；见 dossier:134-140）。
3. **每个世界/候选**：apply 候选 → 对手最佳回应。对手的 value 用同一 `heuristic_v2` 从它视角（POV 反转）算 `−score`；或只用 **capture-only reply** 的简化 qs。**不要在 hidden type 上做 min（对抗性）**：对 hidden 攻击用 belief 的平均（chance/expectimax），对真实合法动作做 max（αβ）。
4. **quiescence**：leaf 若“最后一步是吃子/或当前存在正 EV 的吃子”则只扩展 captures up to 4 ply（QSMAX）；不能用完整 legal expansion（会爆）。Demon 的 qs 在 `AI.java:1163-1467`；EBQS 它试过并嫌不准（1075–1089）。
5. **时间**：`time.perf_counter`，单步硬上限 0.2–0.4 s（v1 19.4ms → 10–20× 预算）。超时立即 fallback 到 1-ply v2；记录 `search_ms`, `nodes`, `completed_depth`。2012 的默认 2 s/move 不是我们的约束，但我们的 env 没有钟；phase-2 的评测要记录 think_sec。
6. **可选**：`singular extension` 只在根 top-1 上做深 2 ply（Demon `getBestMove` 1023–1056 的翻版）——实现简单、收益可能大。

**落点**：新建 `phase2/search/` 或 `heuristic_v2` 可选 `search=True` 分支；`score_legal_actions` 继续作为 leaf eval。必须做“同信息集/无未来隐藏真值”的审计（不要读 `snapshot_state().boards`，只能读 belief 采样 + 自己填的世界）。

**验收**：预算内完成率；每步 think；无非法；dev pair；对同样的 top-K 做 1-ply vs 2-ply 的 paired diff。先 K=8/N=8 的 p0 原型；不要一上来 K=40/N=64。

### R9 — 行为历史 → suspected rank（Demon 的最具野心的一块；但先做便宜的）｜收益 中｜成本 中高

**证据**：Peternlewis `HandleTheirMove` 595–599（长走→Scout）；Demon `genUnknownRank` 8192–8203、`genFleeRankandWeak` 8208–8355、`markExposedPiece` 9032–9087、`markExposedPieces` 9089 起、`README:117-135`（“most potent area”）；Vixen/Hunter `rankProbability`（moved 分母）与 `lastMoved`。v1 只有 `moved_opp` bit（473–486 的 PublicState），没有历史。

**做什么（按确定性从高到低）**

1. **硬推断（安全）**：敌方长走（Manhattan 或移动前后差 ≥2）→ 它一定是 Scout（`moved_opp` 已经排除了 Bomb/Flag，但仍视为任意 movable）。`HeuristicAgent.act` 里保存上一帧的 `piece_ids → cell`；比较得到 moved 距离。把该 `piece_id` 的 allowed 集收窄到 SCOUT；若与 `unknown_counts` 冲突，先 log 别硬改。
2. **软证据（`suspected rank`）**：对每个隐藏敌子按 `piece_id` 维护 `(prev_cell, prev_prev_cell)`；
   - 若它向你某个子靠近（BFS 距离变小）→ chase：更可能高 rank / Spy；
   - 若它从你某个更强的邻子离开 → flee：更可能低 rank；
   - 若它停在己方 Scout 的直线射程内不动（Demon `markExposedPiece`）→ 可能 WEAK；
   - 加 log-prior：`prior[cell,t] *= exp(β·evidence[t])`，β 小（如 0.2–0.3），按步衰减（0.95）。然后走 IPF。**软到不能把 `unknown_counts` 弄坏**；只在没有硬冲突时用。
3. **Peternlewis 式 count 闭包**：对 `allowed` 与 `unknown_counts` 做传播：`count[t]==0` 时所有格禁 t；`allowed[:,t].sum()==count[t]` 时这些格强制 t；再迭代。v1 的 IPF 解边缘但没有这个逻辑闭包；加 5–20 行可减少“明明逻辑确定、后验却不确定”的情况。
4. **不要先做**：如果没有日志/回放验证，chase/flee 的 β 很容易学错。先记录（`self.last_diagnostics`）证据与真实类型（只在离线 loss 分析里看，不在 agent 输入）。

**落点**：`HeuristicAgent` 新增 `self._opp_prev_positions`、`self._evidence_prior`；`estimate_generic_belief` 接收可选 `weights`；`act()` 调 `on_step`/prev。**不改 `PublicState` 定义**（避免破坏 v1 tests）。

**验收**：长走→Scout 的 unit test；行为证据只在 dev 上做；用 loss replay 的真值离线评估“预测 top-1 rank 的准确率”（demon 式的 suspected rank 准确率）；只有 > baseline 才用于打分。

### R10 — 重复惩罚 + 小战术特判 + 开局/终局阶段｜收益 中低｜成本 低

**证据**：Peternlewis 1000 格 CRC（1069–1093；cpp:171）、Celsius trail+jitter（165–169,316–317）、Vixen backtrack /100（135–138）、Ramen repeat（21–24,669–672）、Demon two-square + `isPointlessChase`（`Board.java:3938`，`AI.java:2149`）；phase1 generic 没有 battle_timeout，但 openbook 有 2 个 battle_timeout → 廉价的保险。

**做什么**

1. **历史 board/hash**：`HeuristicAgent` 保存最近（比如 64）个“己方走完/对方走完”的公开状态签名（用 `state.own`、`opp_vis`、`opp_hidden`、`moved` 的 bytes 做 sha1）；`score` 里若候选导致签名回到历史中（且上次吃子以来）→ 加 −5～−20 或直接越过；或只罚“立即回头”`−∞`（Vixen /100）。**保留 1 个“非重复”候选 fallback**（避免全被罚时 argmax 选非法/垃圾）。
2. **阶段开关**：`ply = env.current_step` 或 `total pieces`；`hidden>25` 时：只让 expendable 子探未知（R2 更严），`advance` 降权；`total_movable<=12` 时：`flag` attack/miner 优先、`risk_weight` 升；`own_marshal` 被敌 Spy 威胁（`unknown_counts[SPY]>0`）时，avoid Marshal↔unknown adjacency；若邻接可见 enemy Marshal 且自己的 Spy 邻接 → 强制 capture 加暴击分。
3. **Spy 特判（Peternlewis 的 2–4 bit 表）**：若 `our SPY` 邻接可见 `enemy MARSHAL` → `+50`；若 `our MARSHAL` 邻接 hidden 且 `unknown_counts[SPY]>0` → 逃跑/用 lowly 代打（惩罚 Marshal 留下或打未知）；若 `enemy SPY` 已可见且邻接 Marshal → 逃；`our MINER` 邻接已知 BOMB 且 `pflag` 高 → 加分；`our SCOUT` 在长直线上有未知→小加分（探路），别用 Marshal。
4. **随机性**：默认仍 argmax；若全部分数相同（如都是 0）按 `seed` 的 tie-break；不要像 celsius 那样每 250 步加 0–5 噪声（会让评测不可复现）。

**落点**：`HeuristicAgent.act` 的历史状态 + `score_legal_actions` 的 `weights` 加 `mobility`/`repeat`/`tactic`；阶段权重在 `act()` 里覆盖 `weights`。

**验收**：2-cycle 合成测试（两个 top 来回 → 第二次必须换）；`battle_timeout` 次数下降；dev paired 不退化；不要过度影响 `llm_generic vs random`。

---

## 7. 实施顺序、实验护栏与预期

### 7.1 顺序（建议）

1. **阶段 A（半天，只改 eval + 单测）**：R1 → R2 → R4。做完立刻跑 `v1_scenario_checks.py` 的 S1/S2 与一个 3 子 unit test；在 8–10 对 dev seed 上做 paired 对照（先保证 WDL 不退化）。这一步预计收益最大/成本最低。
2. **阶段 B（一天）**：R3 pursuit → R5 flag → R6 danger → R7 mobility → R10 anti-loop/tactic。每加一个 term 做一次 ablation，别把所有 λ 一起调。
3. **阶段 C（如果 clone 通）**：R8 top-K 2-ply/qs；R9 最后。R8 能带来的上限最大，但它要新基建，先保证 A/B 可复现。

### 7.2 实验护栏

- **不调最终 30 对**：phase-1 final seeds 已用于主结果；v2 的调参用 `experiments/results/dev`/新 seed，最后才在 final-like 30 对验证。
- **保留 v1 文件**（`study/agents/heuristic.py` 冻结 hash；只新建 `heuristic_v2.py`）。v2 的所有新权重进 `DEFAULT_WEIGHTS` dict，便于 ablation；`last_diagnostics` 记录各 term 的数值（用于 loss 分析）。
- **每次只用 paired**：同一 pair 两局换色；report 用 `study/analyze.py` 的 pair bootstrap，不是把两局当独立样本。N=8–10 对先看方向；不要对 2–3 对的差异下结论。
- **不要 overfit 强 bot 的常数**：本文件里的数值（0.5/0.9/4/3 等）是“起点”，不是我们评测出来的最优；`DEFAULT_MATERIAL` 的主要值不动，除非有 dev 证据。
- **公平性**：R8 的世界采样必须只来自 `estimate_generic_belief` / `openbook` filter；不能读 `snapshot_state().boards` 或 `current_board_strs` 的大写字母；不改变 `state_from_public_planes` 的输入。
- **Tactics 的 hard-code 别太多**：Spy/Marshal 特判不破坏 argmax 合法性；每条特判要有 unit test 与 fallback。

### 7.3 预期（以防过度期待）

- 2012 的五个 bot 对 Ataraxos 97–99/100，对 DeepNash 97–100% 负；把这些方法全部学完，也不会自动到 50%。
- 我们的具体猜测（未实测）：R1–R7 + R10 若都生效，generic 可能从 5% 升到“可测量的两位数低端”（10–25%）；R8 才有机会再往上跳，但仍然远低于 50%。`oracle 11.7%` 说明：**信息不是杠杆，搜索/评估才是**。
- 如果只做 R1/R2 而 scores 不动，先检查 `v1_scenario_checks.py` 是否变成了 top；如果 S2 仍是 top，说明阈值/权重没到位。

---

## 8. 附录：证据索引、复算与文件

### 8.1 关键 source 文件（解包副本；绝对路径）

- [peternlewis.cpp](<E:/project/双陆棋研究/phase2/analysis/sources/strategoevaluator-master/agents/peternlewis/peternlewis.cpp>) · [peternlewis.h](<E:/project/双陆棋研究/phase2/analysis/sources/strategoevaluator-master/agents/peternlewis/peternlewis.h>)
- [celsius1.1/celsius.py](<E:/project/双陆棋研究/phase2/analysis/sources/strategoevaluator-master/agents/celsius1.1/celsius.py>) · [celsius/celsius.py](<E:/project/双陆棋研究/phase2/analysis/sources/strategoevaluator-master/agents/celsius/celsius.py>)
- [vixen.py](<E:/project/双陆棋研究/phase2/analysis/sources/strategoevaluator-master/agents/vixen/vixen.py>) · [asmodeus.py](<E:/project/双陆棋研究/phase2/analysis/sources/strategoevaluator-master/agents/asmodeus/asmodeus.py>) · [hunter.py](<E:/project/双陆棋研究/phase2/analysis/sources/strategoevaluator-master/agents/hunter/hunter.py>) · [ramen/ai.c](<E:/project/双陆棋研究/phase2/analysis/sources/strategoevaluator-master/agents/ramen/ai.c>) · [basic_python.py](<E:/project/双陆棋研究/phase2/analysis/sources/strategoevaluator-master/agents/basic_python/basic_python.py>)
- [AI.java](<E:/project/双陆棋研究/phase2/analysis/sources/stratego-master/src/com/cjmalloy/stratego/player/AI.java>) · [TestingBoard.java](<E:/project/双陆棋研究/phase2/analysis/sources/stratego-master/src/com/cjmalloy/stratego/player/TestingBoard.java>)
- [stratego-master/README.md](<E:/project/双陆棋研究/phase2/analysis/sources/stratego-master/README.md>) · [ai.cfg](<E:/project/双陆棋研究/phase2/analysis/sources/stratego-master/src/com/cjmalloy/stratego/resource/ai.cfg>) · [strategoevaluator README](<E:/project/双陆棋研究/phase2/analysis/sources/strategoevaluator-master/README.md>) · [manager_manual.txt](<E:/project/双陆棋研究/phase2/analysis/sources/strategoevaluator-master/doc/manager_manual.txt>)
- [v1_scenario_checks.py](<E:/project/双陆棋研究/phase2/analysis/v1_scenario_checks.py>) · [strong_bot_lessons.md](<E:/project/双陆棋研究/phase2/analysis/strong_bot_lessons.md>)
- 相关： [report.md](<E:/project/双陆棋研究/report.md>) · [methods_dossier.md](<E:/project/双陆棋研究/research/methods_dossier.md>) · [heuristic.py](<E:/project/双陆棋研究/study/agents/heuristic.py>)
- 解包命令：`tar -xzf research/sources/methods/strategoevaluator.tar.gz -C phase2/analysis/sources`；`tar -xzf research/sources/methods/braathwaate_stratego.tar.gz -C phase2/analysis/sources`。

### 8.2 关键行号索引（快速跳转）

| 主题 | 位置 |
|---|---|
| Peternlewis 无搜索 / 1997 冠军 | `peternlewis.cpp:39-71`；README:44-55 |
| Peternlewis 规则阶梯 | `peternlewis.cpp:1101-1502`；lowly 定义 685–688；EXPLORE ATTACK 1227–1256 |
| Peternlewis bitmask Learn | 509–568；长走→Scout 595–599；danger 747–782；safe path 945–1037；1000 CRC 1069–1093；cpp:171 |
| Peternlewis defend_spy_table | `peternlewis.cpp:727-728` 表；1124–1184 使用 |
| Celsius 热图 | `celsius1.1/celsius.py:18-53,144-195,279-350` |
| Celsius 信息更新 | 408–409,425–426,447–464 |
| Vixen 首步聚合/期望 | `vixen.py:60-104,115-139,172-192` |
| Asmodeus riskScores | `asmodeus.py:27-31,33-78` |
| Hunter scaleFactor / 死递归 | `hunter.py:64-113,129-132,189-205,210-211,230-251` |
| Ramen 分值/风险/重复 | `ramen/ai.c:17-39,629-728,733-837,839-860` |
| Demon 搜索 | `AI.java:51,78,76-83,889-1066,1163-1467,1548-1673,1744-2100,2299-2492` |
| Demon 时间 | `AI.java:252-253`；`Settings.java:22`；abort 1550–1562 |
| Demon 价值/stealth | `TestingBoard.java:35-69,126-157,7026-7125,852-...,8904-8917` |
| Demon unknown/risk/bluff | `TestingBoard.java:6287-6361,8686-...,6703-7006,7318-7438,7506-...` |
| Demon flag 结构 | `TestingBoard.java:2948-2961,2986-...,7216-7235,7262-7315,8944-8950` |
| Demon 行为 suspected rank | `TestingBoard.java:8192-8203,8208-8355,9032-9087` |
| Demon plans | `TestingBoard.java:159-218,3511-3553,3824-3853`；README:137-165 |
| phase-1 分数/终止 | `report.md:118-125,135-140`；`experiments/results/final/` |
| phase-1 时间/规则 | `study/arena.py:38-40`；`report.md:105` |

### 8.3 Celsius vs Celsius1.1 的 diff（复算备注）

`git diff --no-index` 结果：只删了 `numEnemies/numStillEnemies` 未用变量（245–247 附近），`scare 998→999`（318），以及删掉“Bomb 死时对 `?` 减 scare”的一个废弃分支（487–492）。**没有改变动作选择逻辑**。因此把两者 98.2→97.9 的差看作对局噪声/样本波动。

### 8.4 直接引文 / 关键事实

- Peternlewis 自述：「It does very little in the way of lookahead… doesn't take it into account any movement by the opposition」`peternlewis.cpp:57-59`；「in the games I tried, it spend less than half a second total」63–64。
- Demon 自述：「The AI algorithm is the generic minimax with alpha-beta pruning… usually completing about 6 ply」`README:37-47`；「every unknown piece is assigned a suspected rank… generic minimax is able to determine the optimal result」`README:85-89`；「modest amateur level of play」92。
- DeepNash 的规则 caveat 原文（`deepnash_text.txt` §3.2）：「These agents sometimes pick moves that violate the two- and more-square rule… evaluated using a game variant that allows such repetitive moves, but we discarded matches that resulted in a draw due to such endless repetition.」
- Ataraxos 的 2012 五个 bot 结果（`ataraxos_text.txt`）：「Ataraxos won 99, 98, 97, 99, and 98 of 100 games against these opponents, respectively.」

### 8.5 本文件没有做的（诚实边界）

- 没有运行 2012 的 bot；没有复现它们 2012 的名次或 DeepNash 的 800 局（那需 Java/Python2/Linux 环境与原始 manager）。
- 没有实测 v2 的任何补丁：§5 的收益/成本是**基于源码缺口的估计**，需要用 §7 的 paired 实验验证。
- 没有把 v1 与 2012 bot 放同一规则环境对局：规则不同（two-square/continuous chase、reveal 等），所以不能把“它们在 DeepNash 下 97–100% 负”直接换算成“它们在 our env 一定比 v1 强”。
- 没有穷尽 Demon 的 83 KB `AI.java` / 356 KB `TestingBoard.java`；只抽取了与评估/搜索/信息状态直接相关的函数与注释。

