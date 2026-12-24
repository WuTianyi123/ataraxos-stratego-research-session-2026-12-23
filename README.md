# Ataraxos / Stratego 研究 — 完整会话归档

> **2026-12-24 后续更正（Phase 10–13）：** Phase 8 的 `target=BOMB` 统计、Phase 11/12 的 material 数值结论已被后续分析撤回（wipeout 终局旗清理污染）。以 [`research/CORRECTIONS.md`](research/CORRECTIONS.md) 和 [`research/PHASE10_13_SYNTHESIS.md`](research/PHASE10_13_SYNTHESIS.md) 为准。新增工作不训练神经网络。

**打包日期：** 2026-12-23（Asia/Shanghai）；**Phase 5–13 更新：** 2026-12-24  
**主会话：** `session-b2aeab7a-67f0-454c-badb-8143a3562ee3`  
**本次会话：** 6 个 turn，主会话 5,148 个事件 + 8 个 subagent 会话（共 17,770 个事件，快照时刻）

这是把这一整次 DeepSeek Harness 研究 session 的**研究成果**和**完整会话内容**打成一个包的可审计归档：

- `research/` — 研究成果（709 个文件：Phase 1–4 的 413 个文件 + Phase 5–13 的报告/代码/数据/模型/分析）
- `session/` — 主会话与 8 个 subagent 的 **完整原始事件流 JSONL**（包含 internal reasoning、所有工具调用/结果），以及可读版 dialogue 摘录
- `MANIFEST.json`、`SHA256SUMS.txt` — 当前仓库 732 个研究/会话文件的清单与校验；Phase 5–9 另有各自目录内的 `MANIFEST.json`/`CHECKSUMS.txt`。原始 2026-12-23 冻结归档仍保存在 `ataraxos_research_session_2026-12-23.zip`。

> 本归档是逐字可复现的会话记录：包含模型内部 reasoning 与工具输出，因此可能有长文本、重复与失败尝试。  
> 已对本机 `.dsh/.credentials.yaml` 里的本地凭证值和常见 token 形态做扫描与脱敏（见 `session/redaction_report.json`）；不包含本机 GitHub token。

---

## 2026-12-24 更新：Phase 5–9

在 2026-12-23 的 Phase 1–4 归档之上，追加了 2026-12-23/24 的 Phase 5–9 研究交付物：

| 阶段 | 做法 | 结果 |
|---|---|---|
| Phase 5 | 公开 Ataraxos value head 做 1 步 afterstate 评估 | teacher **0.583**，同信念 openbook 0.192；模型使用/标签属 model access |
| Phase 6 | 把 value head 状态价值蒸馏为程序 | 166 维 theory R² .876 / AUC .948；MLP R² .935 / AUC .950；在线 theory **0.308**、teacher 0.583；状态指标不等于决策质量 |
| Phase 7 | 候选 Q 排序蒸馏（pairwise ranking） | CV pairwise_all top1 **.3243** / regret **.00883**；在线 **0.217** vs theory .308（p=.217） |
| Phase 8 | 逐局失败复盘 + 官方 398 通道全局和 | 输局 45 vs 39；64% wipe-out；top2 丢失 37/45 vs 38/39；official channel sum CV 未改善。**旧 target=BOMB 17/25/15/25 统计因标签 bug 已撤回；修正后见 Phase 10** |
| Phase 9 | 学生自己 occupancy 的 on-policy Q/DAgger | 在线 **0.325（18–3–39）**；vs theory .308 +.017（p=.924），vs Phase 7 学生 .217 +.108（p=.099）；仍低于 policy mirror .517、teacher .583 |

综合整理见 [`research/PHASE5_9_SYNTHESIS.md`](research/PHASE5_9_SYNTHESIS.md)。Phase 5–9 的详细报告在
[`research/phase5/REPORT.md`](research/phase5/REPORT.md)、[`research/phase6/REPORT.md`](research/phase6/REPORT.md)、
[`research/phase7/REPORT.md`](research/phase7/REPORT.md)、[`research/phase8/REPORT.md`](research/phase8/REPORT.md)、
[`research/phase9/REPORT.md`](research/phase9/REPORT.md)。原始 session 事件流只覆盖 Phase 1–4；Phase 5–9 以
报告、代码、数据、模型和分析文件的形式保存（未追加原始事件流）。

## 2026-12-24 后续：Phase 10–13 与重大纠错

| 阶段 | 做法 | 结果 |
|---|---|---|
| Phase 10 | 修正 `target_type=-1` 标签 bug；重新做败局/双视角归因 | `BOMB` 统计作废；修正后最差 25 步真 BOMB 0–1 个；单步 teacher value 归因噪声大（1-ply/2-ply top25 仅重合 4/25） |
| Phase 11 | 纯规则、无网络：top2、safety、2-ply 规则搜索等 | 均未超过基线；v1 `safety1_def05` 仍是最强纯规则（dev .250 / holdout .225） |
| Phase 12 | 规则 / Phase 9 / value-head 跨水平对照 | 先得出“值加权防守”结论；其 material 数据后来发现被 wipeout 终局旗清理污染 |
| Phase 13 | 重大纠错 + clean 对照 + 新规则实验 | 撤回“每次被吃价值”结论；clean 后每次被吃价值约 −3.4（三者相同）；真正差异是我方攻击损失与领先局收尾/旗胜；rescue/safety/领先冲旗均未改善 |

- [research/PHASE10_13_SYNTHESIS.md](research/PHASE10_13_SYNTHESIS.md) — Phase 10–13 综合
- [research/CORRECTIONS.md](research/CORRECTIONS.md) — 所有撤回/纠错
- [research/phase10/REPORT.md](research/phase10/REPORT.md) — 标签纠错、Phase 9 败局、对手双视角
- [research/phase11/REPORT.md](research/phase11/REPORT.md) / [DEEP_ANALYSIS.md](research/phase11/DEEP_ANALYSIS.md) — 可解释规则与 2-ply 规则搜索
- [research/phase12/REPORT.md](research/phase12/REPORT.md) — 跨水平对照（注意顶部纠错）
- [research/phase13/REPORT.md](research/phase13/REPORT.md) — 终局旗清理纠错、领先转化

**当前状态：** 最强纯规则仍为 .225（holdout30）；Phase 9 的 .325 与 value-head .583 是 model-access 参照；新工作没有训练神经网络。

---

## 研究速览

研究对象是 **Ataraxos**：它其实是 **Stratego（西洋陆军棋）**，不是 Backgammon（双陆棋）。本工作区把“由前沿 LLM 研究棋盘后写出的无训练启发式程序，能否在不完全信息下战胜 RL 模型”作为一个实验问题，做了四个阶段：

| 阶段 | 内容 | 结果 |
|---|---|---|
| Phase 1 | 官方 repo / 权重审计、引擎编译、环境、公平性审计；LLM-authored heuristic v1 对 Ataraxos-42400 EMA policy（policy-only） | 360 局；主条件 generic **3–0–57 (.050)**，openbook **7–2–51 (.133)**，oracle(cheat) 7–0–53；远未战胜 |
| Phase 2 | 180 场 LLM 对局逐 ply 重放（32,631 决策）；损失机制、H1–H7；v2 特征、单因子消融、2-ply PIMC 搜索；fresh 20-pair holdout | 修正 termination 标签；定位“高子盲攻 hidden / MINER 旗防 / 领先不保 / 1-ply 天花板”；新补丁没有超过 baseline；证明 openbook 信息是主要杠杆 |
| Phase 3 | 检验“对手太强/会及时换策略”假说；直接对决（候选 vs v1）；final2 机制重放 | Ataraxos 是固定 EMA 策略、不跨局适应；safety1 对 v1 打平 .500，search_openbook .575（不显著）；safety1 防守有效但被进攻代价抵消 |
| Phase 4 | 回到 17 胜局 / 81 次被偷旗的逐局结构，提炼突破链、top2 分水岭、MINER 资本；实现理论指导的 HeuristicV3Agent 并 screen | 发现并纠正链统计 bug；v3 的 tie/ace/miner 等理论项在 10-pair screen 上未带来可靠提升（miner 硬罚反而更差），记录为负面结果与下一步 |

**核心结论（Phase 1–4，纯 LLM 启发式）：** 我们实现了一个合法、可审计、无训练、可解释的启发式 agent，并跑完官方 Ataraxos policy-only 环境的探索性评测；最好合法条件约 **13–29% score**（依赖场景集；合并约 19.5%），**离 50% 很远**。这轮研究最重要的产出是逐局失败机制、被证伪的假设，以及下一版该做的理论项；不是“已经战胜 Ataraxos”。

**Phase 5–9 更新（model-access 蒸馏/排序/on-policy）：** 用公开 value head 作为 teacher/标签后，教师在线 0.583、蒸馏 theory 0.308、on-policy 微调 0.325（30 对/60 局，vs theory +0.017 不显著）；policy mirror 0.517 和 teacher 0.583 仍明显更高。**最好的无 value-head 部署程序是 on-policy 微调 ranker 0.325（蒸馏纯程序点估计），仍不是对完整 Ataraxos 的胜利；Phase 5 fresh holdout 上纯 LLM openbook 为 0.192（Phase 1 原 holdout 为 0.133，两者场景/seed 不同）。**

**重要限定：** 本地对手是公开的 **Ataraxos-42400 EMA move network（policy-only，无 search、无 57.1M belief 网络）**；不是 2218 Elo 的完整 Ataraxos。setup 来自官方公开 EMA setup 池（T2）；openbook 使用公开 arrangement 池，属开卷信息，不是一般防泄漏的 closed-book 条件。Phase 5–9 的 teacher/标签来自公开 value head（model access），部署模型不加载 value head；on-policy 训练只用 dev10 的 20 局；Phase 5–9 的主 holdout 都是 30 对/60 局，多个差异不显著。

---

## 阅读顺序

1. [research/report.md](research/report.md) — Phase 1 主报告（研究问题、评测、结果、限制）
2. [research/report_phase2.md](research/report_phase2.md) — 逐局损失诊断、补丁/浅搜索实验、fresh final2
3. [research/report_phase3.md](research/report_phase3.md) — “对手是否会适应”的后续分析
4. [research/report_phase4.md](research/report_phase4.md) — 突破链理论、top2 分水岭、MINER 资本、v3
5. [research/phase4/THEORY_OF_VICTORY.md](research/phase4/THEORY_OF_VICTORY.md) — 理论全文（附 [ERRATA_chain.md](research/phase4/ERRATA_chain.md)）
6. [research/study/AUDIT.md](research/study/AUDIT.md) — 信息泄漏 / 公平性 / 复现性审计
7. [research/PHASE5_9_SYNTHESIS.md](research/PHASE5_9_SYNTHESIS.md) — Phase 5–9 综合整理（value-head 蒸馏 → 排序 → on-policy DAgger）
8. [research/phase5/REPORT.md](research/phase5/REPORT.md) — value head afterstate 评估；0.192→0.583
9. [research/phase6/REPORT.md](research/phase6/REPORT.md) — value head 状态价值蒸馏；离线 R²/AUC 与在线/决策指标
10. [research/phase7/REPORT.md](research/phase7/REPORT.md) — 候选 Q 排序蒸馏；CV 改善、在线未迁移
11. [research/phase8/REPORT.md](research/phase8/REPORT.md) — 逐局失败复盘；[LOSS_ANALYSIS.md](research/phase8/LOSS_ANALYSIS.md)；官方通道实验
12. [research/phase9/REPORT.md](research/phase9/REPORT.md) — on-policy Q/DAgger；在线 0.325
13. [research/phase10/REPORT.md](research/phase10/REPORT.md) — 标签纠错与 Phase 9 败局结构
14. [research/phase11/REPORT.md](research/phase11/REPORT.md) — 纯规则/2-ply 规则实验
15. [research/phase12/REPORT.md](research/phase12/REPORT.md) — 跨水平对照（已被 Phase 13 部分纠错）
16. [research/phase13/REPORT.md](research/phase13/REPORT.md) — 重大纠错与领先转化
17. [research/CORRECTIONS.md](research/CORRECTIONS.md) / [research/PHASE10_13_SYNTHESIS.md](research/PHASE10_13_SYNTHESIS.md) — 纠错汇总与综合
18. [session/README.md](session/README.md) — 完整会话事件的读法、文件说明、subagent 索引

## 目录

```text
ataraxos-research-session-2026-12-23/
├── README.md
├── MANIFEST.json
├── SHA256SUMS.txt
├── research/                     # 709 files: Phase 1–4 + Phase 5–13
│   ├── report.md ... report_phase4.md
│   ├── PHASE5_9_SYNTHESIS.md     # Phase 5–9 综合整理
│   ├── PHASE10_13_SYNTHESIS.md   # Phase 10–13 综合
│   ├── CORRECTIONS.md            # 纠错与撤回
│   ├── study/                    # agents (v1, v2, v3, search_v2), tests, audit
│   ├── experiments/              # scenarios, results, analysis
│   ├── phase2/ phase3/ phase4/   # analyses, patches, screens, theory
│   ├── phase5/ ... phase13/      # reports, code, data, models, figures, analyses
│   ├── figures/ env/ scripts/ research/
│   └── phase2/analysis/decision_events.jsonl  # full 32,631-decision evidence (27MB)
└── session/
    ├── README.md
    ├── main_events.v4.jsonl         # 18MB full raw event stream (5148 events)
    ├── main_events.v4.dialogue.md    # readable dialogue (110KB)
    ├── sessions_index.json            # main + 8 subagent IDs / labels
    ├── session_summary.json           # event counts, time range
    ├── redaction_report.json
    └── subagents/                    # 8 subagent sessions: *.jsonl + *.dialogue.md
```

## 验证

- 当前仓库文件哈希见 `SHA256SUMS.txt`（每行 `SHA-256  path`）；结构/大小见 `MANIFEST.json`（不含 `.git`、归档 zip 和 `.gitattributes`；Phase 5–9 另有目录内清单）。
- 主会话 JSONL 共 **5,148** 个事件（turn 1–6，2026-12-23 15:04→19:41 +08）；8 个 subagent 共 12,622 事件。
- 所有 sessions 的 JSONL 解析通过；本地凭证值已用精确匹配替换（main 里 2 处），并扫描 `ghp_/github_pat_/sk-/xox*/PRIVATE KEY` 等 token 形态（0 命中，见 redaction report）。
- Phase 1–4 研究文件来自工作区最终交付版（`deliverables.zip`），并以原会话的 180 局/360 局/phase 2–4 数据为准。
- Phase 5–9 每个目录包含自己的 `MANIFEST.json`/`CHECKSUMS.txt`；Phase 10–13 与新增实验数据由根 `MANIFEST.json`/`SHA256SUMS.txt` 覆盖；根清单已按 2026-12-24 当前树重新生成。原始 2026-12-23 冻结归档在 `ataraxos_research_session_2026-12-23.zip`（其内部保留旧版清单/校验）。

## 复现入口

```bash
# WSL 环境（见 research/study/README.md）
cd /mnt/e/project/双陆棋研究
python -m unittest discover -s study/tests        # 153+ tests
python phase2/scripts/replay_analysis.py --workers 4 --out-dir phase2/analysis
# final2: research/phase2/final2/run_final2.sh
# v3 screen: research/phase4/run_v3_screen.sh
```

Phase 5–9 的代码/数据/结果分别在各 `research/phaseX/` 目录（`REPORT.md` 的“文件/复现”章节列出入口）；它们没有追加原始 session 事件流。更多内容与限制请直接读 Phase 1–4 与 Phase 5–9 报告；原始对话在 `session/` 中逐字可查。
