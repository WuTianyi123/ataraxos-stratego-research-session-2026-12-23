# Subagent session — heuristic-v2-author (Phase2 heuristic v2 补丁实现)

Session `cdc98b60-af3f-4300-949f-d1779c2425c9`, child of main session. 1617 events.

> 可读摘录：只抽取对话文本（用户/队友消息、assistant 的最终文本、compaction 摘要、deliverable 列表）；不含 thinking、工具参数、工具返回。
> 完整事件流（含全部 reasoning / 工具调用/结果）见同目录的 `*.jsonl`。

## Teammate message — turn 1 / seq 10

Agent lead sent a message: 

你是 phase-2 的 heuristic v2 作者。工作区 E:\project\双陆棋研究。先 team_task_list 找 'phase 2：LLM 启发式 v2 补丁实现与验证'，claim 后完成。

重要：先保持 study/agents/heuristic.py v1 不变。新建 study/agents/heuristic_v2.py（从 v1 复制后改），新增 tests/test_heuristic_v2.py；写作用域：study/agents/heuristic_v2.py, study/tests/test_heuristic_v2.py, phase2/patches/。

背景：v1 的 phase-1 最终结果：generic 3/60 (5.0%), openbook 7W2D51L (13.3%), oracle 7/60 (11.7%) vs Ataraxos EMA policy-only。loss-analyst 正在重放 games 找失败机制；strong-bot-scout 在看旧强 bot 源码。你先行：
1) 对 v1 代码做静态战术审查，列出最可疑的 5–10 个评分行为（例如 high piece 攻 unknown、safety 只算邻格、flag=100 的未知目标概率、开book后未利用、flag defense、是否过度保守/过度冲锋等）。
2) 设计 v2 接口：保持 HeuristicAgent 风格，可以加 mode('generic'/'openbook'/'oracle')、weights、diagnostics。准备可快速开关的补丁（features flags）便于消融。
3) 先实现低风险、能由 theory 支持的补丁；等待 lead 转发 loss diagnostics 后再二次调整（我会把 loss_analyst/strong-bot 的结果发给你）。
4) 每轮 v2 候选必须通过：公开信息不读 truth（复用 v1 的 FakeEnv/access 测试）、act 合法、与 v1 兼容的 make_eval_env 单局 smoke；并要能在 dev 场景上快速比较。若需要新的 `modes` 或评估工具，自建在 phase2/ 中。
关键：不要提前在 final held-out 上评估；dev 用现有 phase-1 场景或另生成小批。完成后向 lead 汇报改动、预期、合法性与测试结果。

Your final answer is delivered automatically if your parent is still online. Include the result and relevant evidence in that answer; the parent does not receive your full transcript, tool output, or reasoning. If your last action is a message to your parent, the completion notice omits your final answer; include the result and relevant evidence in that message.

## Teammate message — turn 1 / seq 698

Agent strong-bot-scout sent a message: 

strong-bot-scout 早期结论（供 v2 参考；完整 evidence 稍后在 phase2/analysis/strong_bot_lessons.md）：
1) v1 的 safety 权重 0.5 明显低估“吃子后被反吃”。合成局面：Captain(54)x 已知 Lt(55)，已知 Major(65) 邻接 55 → v1 给该攻击 1.25 且是 top action；真实 2-ply 材料 = +3.5−4.5=−1.0；safety 权重=1.0 时 v1 分数正好 −1.0。先做“攻击后受威胁”重算/2-ply 回吃（或顺手把 safety 默认升到 ~1）。脚本：phase2/analysis/v1_scenario_checks.py。
2) v1 对未知子严重风险中性：开局 generic 先验下，隐藏 Marshal 从 84 打 94（后两排未知）得 5.97 分且是 top action；p(bomb)=0.220、p(tie Marshal)=0.022（约 24% 会死），但 EV=+5.25 由 p(flag)=0.052×100 的尾部撑起。强传统 bot 只让“可牺牲/低阶”子探未知（peternlewis IsLowlyRank；Demon stealthValue/riskOfLoss），建议加 p_loss 风险厌恶 + 提高 reveal（v1 现在只扣 0.04×11=0.44）+ expendable-only unknown attack。
3) v1 只有“朝 flag 后验推进”的 advance，没有任何“朝向可吃目标/可探目标”的追击梯度：非攻击走子除 safety/defense(0.15) 外几乎全靠 flag Manhattan 势。Vixen 会按“同一 first-step 的所有 target 分数求和”选方向；Peternlewis 有 ATTACK DISTANT/FindSafePath；Demon 有 plans。建议加 BFS 距离的 pursuit potential（含已知弱子、unknown 信息价值）并去掉 Manhattan 的湖穿透。
4) v1 完全没有 mobility/pin/重复惩罚；没有行为历史（chase/flee/exposure→suspected rank）。
5) 记住：phase1 oracle 11.7% ≈ openbook 13.3% → 信息不是 1-ply 评分器的主要瓶颈；先修 recapture/unknown/追击等 eval，历史信念后做。

## Teammate message — turn 1 / seq 764

Agent lead sent a message: 

Early lead (lead quick replay)：generic 的 Marshal 54/60 失、General 47/60 失，大约 2/3 发生在**我方主动走子**（多为攻击 hidden：如 p0005_A Marshal 连续吃 3 子后第16ply 被 Spy 杀；p0016_B Marshal 攻 bomb）。请优先设计/实现：(1) high-value 攻 unknown 的风险厌恶/限制；(2) 高子损失与 safety 权重；(3) 保留 v1 权重切换便于消融；等 loss-analyst 完整统计后我再发。

## Teammate message — turn 1 / seq 835

Agent lead sent a message: 

Loss metrics full 已出（phase2/analysis/loss_metrics.json）。关键：
- generic：最终材料差 -33.3（0起点，FLAG不计）；high 丧失 5.98/局 vs 对手3.10；first_high_side us33 / them15 / same11；high 损失原因 own_attack_hidden 163、opponent_attack 138、own_attack_visible 58；细节: attacked_bomb75, tie99, attacked_stronger56, killed115, killed_by_spy14；对 hidden 攻击 1155 次（win491 tie135 loss526）→ 对未知目标过度进攻是最大可修问题。
- openbook：final diff -19.6；first_high_side us25/them21/same13；high损失 mostly opponent_attack193（own hidden 53, own visible81）；对 hidden 攻击930 (win657 tie125 loss141)，比 generic 好很多；high_ours avg5.45 vs theirs4.22。
- oracle 同 openbook。
这说明：generic 的高子/炸弹无差别进攻要强力约束（risk>0 / 高价值风险厌恶 / bomb、spy 概率惩罚 / 避免 Marshal 连续探 unknown）；openbook 主要缺 defense/看穿对手 attack，需要 search/防守。
请用 v2 现有 feature flags 基础上加高价值 hidden attack 风险项，并先跑一个 dev 小样（e.g. phase1 scenario 选 8 pairs）比较 v2 default vs v1；尽快发我结果。

## Teammate message — turn 1 / seq 878

Agent lead sent a message: 

补充：phase2/analysis/strong_bot_lessons.md 已写好。最值得看的是 §0 的 6 条和 §7 的 R1–R3：R1 把 recapture 算成真实损失（v1 的 safety 只是 0.5×邻格威胁）；R2 未知目标风险厌恶 + 只让 expendable 子（Captain 及以下，非 Miner）试探未知 + 提高 reveal；旧强 bot（Peternlewis/Asmodeus/Hunter）也会显式按 attacker 等级缩放未知的风险，高子几乎不打未知。请优先加这两类 patch 并在 dev 小样测。

## Teammate message — turn 1 / seq 1063

Agent strong-bot-scout sent a message: 

strong-bot-scout 完成：详细版见 phase2/analysis/strong_bot_lessons.md（§5 补丁总表、§6 逐条实现落点/验收；§4 有 S1–S3 复算与 loss_metrics 对齐）。优先 R1 recapture → R2 unknown/stealth → R3 pursuit；需要我解释某条公式可再问。

## Teammate message — turn 1 / seq 1224

Agent lead sent a message: 

收到。我将用最新 v2 默认（risk=1,reveal=.10）在 phase1 pair0-9 重跑 screen；你按计划跑 dev.json 4pairs 即可，别重复我 10-pair。请也尽快给我 `DEFAULT_WEIGHTS_V2` 当前值和 risk 参数建议；谢谢。

## Teammate message — turn 1 / seq 1322

Agent lead sent a message: 

重要结果：10-pair screen（pairs0-9，phase1 final）v2 最新 default 对 Ataraxos：generic 0/20（v1同10对=1/20：p0007_B），openbook 0/20（v1=3/20：p0006_A,p0007_A,p0007_B）——v1 的3个胜局全消失。可能是某 feature/high risk 太保守，或20局噪声。请立刻做**单因子消融**（10pairs，同设置，尽量并行）：(a) v1+risk=1 only；(b) v1+safety_prob/safety1 only；(c) v1+advance_cap only；(d) v1+flag_prior_strong only；(e) v1+tie_break only；(f) 可能 use all v2 features but risk=0,reveal=.04 旧 core。把 config 通过 feature_preset='v1' + 单个 feature override + weights 覆盖做成可调用；或最快只给我四个 configs 名字/命令，我来跑？先发你 dev 结果和判断。

## Teammate message — turn 1 / seq 1400

Agent lead sent a message: 

GPU/CPU 当前有：search 2 + 我的 v1_def1/v1_safety1 2，共4个进程。你要起4个消融请**先起2个**（risk only + tie_break only 优先），其余等当前 screen 完（几分钟）再起；避免一起把 GPU 6GB 挤爆或全体变慢。感谢 dev 结果：v2default 太保守，我们已有同样判断（screen 0 胜）。

## Teammate message — turn 1 / seq 1514

Agent lead sent a message: 

收到你第二批消融：safetyprob 2W（同 safety1 的 p0007_A/B）；safety1_reach 目前0W；safety1_advcap 1W；safety1_bfs 1W。结论倾向：唯一稳定正向是 v1+safety=1.0（count 版），其他 feature 不加。请**不要新起实验**；把这轮 v2/消融整理成 phase2/patches/README.md（含 negative results、v2 default 太保守）并 complete task-10。我们接下来冻结候选并在 fresh 20-pair final2 上测 v1_generic / v1_safety1 / v1_openbook / v1_safety1_openbook / search_openbook。谢谢！

## Assistant — turn 1 / seq 1613

task-10 已完成并 `team_task_update` complete。以下为交接结果。

## 交付物（均在写作用域内）
- `study/agents/heuristic_v2.py` — `HeuristicV2Agent`（与 v1 同形的 generic/openbook/oracle 接口，`feature_preset="v1"` 时逐位复现 v1）
- `study/tests/test_heuristic_v2.py` — 25 个单测（Windows numpy 全过；WSL 全套 **153 tests OK**）
- `phase2/patches/README.md` — 交接总结（含 negative results、复现命令）
- `phase2/patches/heuristic_v2_static_audit.md`、`v2_dev_results.md`
- `phase2/patches/audit_v1_replay.py/.json`、`summarize_dev_replay.py`、`eval_v2_dev.py`、`run_*_screen*.sh`、`results/abl_*.jsonl`、`logs/`
- **v1 未改**：`study/agents/heuristic.py` SHA-256 `01e3a528…b9a44` 与 `freeze_manifest.json` 一致。

## v2 设计
6 个可开关 feature：`flag_prior_strong`（generic FLAG 行9 0.94，v1 0.55 失准）、`advance_cap`（scout 长跳封顶 1 格，v1 6 格 +7.2）、`safety_prob`（P(≥1 邻格 killer)，weight 1.0；recapture 例 v1 1.07→v2 −1.45）、`reach_threat`（scout 线视）、`bfs_flag_distance`、`tie_break`（v1 31.9% top-tie）。新 weights：`risk`（hidden 攻击 −p_loss·V）、`risk_high`、`bomb_risk`、`reveal` 0.04→0.10、`advance_max_delta`。`last_diagnostics` 含逐项 `terms`。FakeEnv 禁属性测试通过 → generic/openbook 仍不读 truth；dev 评估均合法无 error。

## 关键结果
**dev.json（4 pairs=8 局）材料差**：v1 −40.1 → v2core（6 feat, risk=0, reveal=.04）**−23.8**，但 0 胜（v1 也 0/8）；v2risk（risk=1, reveal=.10）−30.1、hidden 亏损 −143.5→−40 但 visible 收益 +113.5→+36、手数 359→487 → **默认太保守**。

**10-pair（pairs 0-9）单因子消融（各 20 局）**：
| config | W | wins |
|---|---:|---|
| v1_def1 | 1 | p0007_B |
| **v1_safety1 / safety_prob** | **2** | p0007_A, p0007_B |
| v1+advance_cap / tie_break | 1 | p0007_B |
| v1+risk=1 / flag_prior | 0 | — |
| safety1+reach / advcap / bfs | 1 | p0007_B |
| v2core screen generic / openbook | 0 / 1 | p0007_A |
| v2 default screen generic / openbook | 0 / 0 | — |

注：`abl_safety1_reach` 最终 jsonl 实为 **1W**（p0007_B，最终数据），不是 0W（你看到的是中途/部分）。**唯一稳定正向是 v1+safety=1.0（count 版，亦可用 safety_prob 版）**；其余无增益或负信号。建议冻结候选 = `v1_generic` + `v1_safety1`（openbook 同 weights）；v2 全量默认不作为候选。所有差异 n=20 仅探索性，别声称显著。未再新起实验。
