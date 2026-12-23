# Subagent session — strong-bot-scout (强传统 bot 战术经验提取)

Session `a20c1e6e-602f-4040-b491-ac86746f99c9`, child of main session. 1312 events.

> 可读摘录：只抽取对话文本（用户/队友消息、assistant 的最终文本、compaction 摘要、deliverable 列表）；不含 thinking、工具参数、工具返回。
> 完整事件流（含全部 reasoning / 工具调用/结果）见同目录的 `*.jsonl`。

## Teammate message — turn 1 / seq 10

Agent lead sent a message: 

你是 phase-2 的强传统 bot 源码研究员。工作区 E:\project\双陆棋研究。先 team_task_list 找 'phase 2：强传统 Stratego bot 评价函数与战术经验提取'，claim 后完成。

可用材料：research/sources/methods/strategoevaluator.tar.gz（2012 年 Stratego Evaluator 的 agents: asmodeus/celsius1.1/peternlewis 等，曾被 Ataraxos 97–99/100 击败）、research/sources/methods/braathwaate_stratego.tar.gz（Demon of Ignorance）、research/methods_dossier.md。先解包到 phase2/analysis/ 或 /tmp。

目标：从这些强传统程序的源码/文档提取我们 phase-1 1-ply 启发式缺少的可操作要素：评估函数具体项（材料、威胁、支配、流动性、flag 防御、攻击未知子风险、scout/miner 价值）、搜索深度/宽度（alpha-beta, quiescence, chance）、“信息状态”的处理、opening/flag hunting、时间控制。尽量引用具体文件+行/函数名，别空泛。产出 phase2/analysis/strong_bot_lessons.md：
- 每个 bot 的概述和强度；
- 关键差异清单（我们 vs 它们）；
- 5–10 条评分/搜索补丁建议，按预期收益×实现成本排序，说明怎么在 study/agents/heuristic_v2.py 或浅搜索里实现；
- 不要直接搬运 GPL/闭源代码；只做思想/特征清单。
写作用域 phase2/analysis/。不要改 study 源码。完成后向 lead 发要点。

Your final answer is delivered automatically if your parent is still online. Include the result and relevant evidence in that answer; the parent does not receive your full transcript, tool output, or reasoning. If your last action is a message to your parent, the completion notice omits your final answer; include the result and relevant evidence in that message.

## Assistant — turn 1 / seq 1308

task-9 已完成并标记 `completed`。产出均在 `phase2/analysis/`，未改 `study/` 源码：

- [strong_bot_lessons.md](<E:/project/双陆棋研究/phase2/analysis/strong_bot_lessons.md>) — 72.6 KB / 516 行。含每个 bot 的代码级概述与强度、v1-vs-强传统差异表、10 条补丁（R1–R10，按 ROI 排序）、逐条实现落点/验收、关键行号索引。
- [v1_scenario_checks.py](<E:/project/双陆棋研究/phase2/analysis/v1_scenario_checks.py>) — 直接调用冻结 v1 scorer 的复算脚本（`python phase2/analysis/v1_scenario_checks.py`）。
- `phase2/analysis/sources/` — 两个 tar.gz 的只读解包副本（约 6 MB），供行号复核。

**最重要发现**

1. **2012 的强 bot 大多是精雕 1-ply 评估器，不是搜索器。** 唯一真搜索是 Demon of Ignorance：iterative deepening + αβ + TT + killer/history + QSMAX=4 + forward pruning，约 1s/6 ply。Peternlewis 自述无 lookahead；Hunter/Ramen 的递归是死代码。
2. **v1 的最大靶子（可直接复算）：**
   - `safety=0.5` 低估回吃：Captain 吃已知 Lt、被 Major 邻接反吃时，v1 给 **1.25 且 top action**，真实 2-ply 材料为 **−1.0**；`safety=1.0` 时恰为 −1.0（S1）。
   - 未知攻击风险中性：开局 generic 先验下隐藏 Marshal 打未知得 **5.966 且 top**；p_loss 0.220 + p_tie 0.022，但 EV 5.246 由 p(flag)=0.052×100 撑起；reveal 仅扣 **0.44**（0.04×11）（S2/S3）。
   - v1 除 flag Manhattan 势外没有追击/目标梯度；defense 权重仅 0.15；无 mobility、无行为历史、无重复控制。
3. **loss_metrics 中间聚合支持这个排序**：hidden 攻击 1155/1618，loss 45.5%（visible 30.9%）；359 次 Major+ 己方损失中 `own_attack_hidden`=163 为最大单项；10489 决策中 7.04% walked_into_danger，`best_was_attack_rate` 仅 10.4%。
4. **ROI 前三**：R1 回吃感知 safety → R2 unknown 探测纪律/stealth 定价 → R3 lake-aware 追击势；R8 搜索上限最高但成本高，R9 行为历史受 phase-1 oracle≈openbook 结果压低优先级。
5. 关键 caveat：DeepNash 的 2012 基准用了允许 repetitive moves 的规则变体，2012 manager 无 two-square enforce，我们 env 却默认 two-square+chase 开 → 不能直接照搬 chase 规则；2012 归档最终排名不完整；本任务没有实测 Bot 或 v2。

已把详细要点与早期结论分别发给 lead 和 `heuristic-v2-author`。
