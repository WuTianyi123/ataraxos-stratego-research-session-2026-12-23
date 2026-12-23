> **GitHub repo:** https://github.com/WuTianyi123/ataraxos-stratego-research-session-2026-12-23 (private)
>
> **Download the single ZIP:** [v1.0 release asset](https://github.com/WuTianyi123/ataraxos-stratego-research-session-2026-12-23/releases/download/v1.0/ataraxos_research_session_2026-12-23.zip), or [download from the repo](ataraxos_research_session_2026-12-23.zip).
>
> SHA-256: `c32d7cf26073eee62c3a54aa815a5ab19b392eeea12c51f10d708837b221662f` · 18,079,295 bytes

# Ataraxos / Stratego 研究 — 完整会话归档

**打包日期：** 2026-12-23（Asia/Shanghai）  
**主会话：** `session-b2aeab7a-67f0-454c-badb-8143a3562ee3`  
**本次会话：** 6 个 turn，主会话 5,148 个事件 + 8 个 subagent 会话（共 17,770 个事件，快照时刻）

这是把这一整次 DeepSeek Harness 研究 session 的**研究成果**和**完整会话内容**打成一个包的可审计归档：

- `research/` — 最终研究成果：报告、代码、实验数据、图、审计、理论稿（412 个文件；另附加 1 个完整决策事件文件）
- `session/` — 主会话与 8 个 subagent 的 **完整原始事件流 JSONL**（包含 internal reasoning、所有工具调用/结果），以及可读版 dialogue 摘录
- `MANIFEST.json`、`SHA256SUMS.txt` — 全包文件清单与校验

> 本归档是逐字可复现的会话记录：包含模型内部 reasoning 与工具输出，因此可能有长文本、重复与失败尝试。  
> 已对本机 `.dsh/.credentials.yaml` 里的本地凭证值和常见 token 形态做扫描与脱敏（见 `session/redaction_report.json`）；不包含本机 GitHub token。

---

## 研究速览

研究对象是 **Ataraxos**：它其实是 **Stratego（西洋陆军棋）**，不是 Backgammon（双陆棋）。本工作区把“由前沿 LLM 研究棋盘后写出的无训练启发式程序，能否在不完全信息下战胜 RL 模型”作为一个实验问题，做了四个阶段：

| 阶段 | 内容 | 结果 |
|---|---|---|
| Phase 1 | 官方 repo / 权重审计、引擎编译、环境、公平性审计；LLM-authored heuristic v1 对 Ataraxos-42400 EMA policy（policy-only） | 360 局；主条件 generic **3–0–57 (.050)**，openbook **7–2–51 (.133)**，oracle(cheat) 7–0–53；远未战胜 |
| Phase 2 | 180 场 LLM 对局逐 ply 重放（32,631 决策）；损失机制、H1–H7；v2 特征、单因子消融、2-ply PIMC 搜索；fresh 20-pair holdout | 修正 termination 标签；定位“高子盲攻 hidden / MINER 旗防 / 领先不保 / 1-ply 天花板”；新补丁没有超过 baseline；证明 openbook 信息是主要杠杆 |
| Phase 3 | 检验“对手太强/会及时换策略”假说；直接对决（候选 vs v1）；final2 机制重放 | Ataraxos 是固定 EMA 策略、不跨局适应；safety1 对 v1 打平 .500，search_openbook .575（不显著）；safety1 防守有效但被进攻代价抵消 |
| Phase 4 | 回到 17 胜局 / 81 次被偷旗的逐局结构，提炼突破链、top2 分水岭、MINER 资本；实现理论指导的 HeuristicV3Agent 并 screen | 发现并纠正链统计 bug；v3 的 tie/ace/miner 等理论项在 10-pair screen 上未带来可靠提升（miner 硬罚反而更差），记录为负面结果与下一步 |

**核心结论：** 我们实现了一个合法、可审计、无训练、可解释的启发式 agent，并跑完官方 Ataraxos policy-only 环境的探索性评测；最好合法条件约 **13–29% score**（依赖场景集；合并约 19.5%），**离 50% 很远**。这轮研究最重要的产出是逐局失败机制、被证伪的假设，以及下一版该做的理论项；不是“已经战胜 Ataraxos”。

**重要限定：** 本地对手是公开的 **Ataraxos-42400 EMA move network（policy-only，无 search、无 57.1M belief 网络）**；不是 2218 Elo 的完整 Ataraxos。setup 来自官方公开 EMA setup 池（T2）；openbook 使用公开 arrangement 池，属开卷信息，不是一般防泄漏的 closed-book 条件。

---

## 阅读顺序

1. [research/report.md](research/report.md) — Phase 1 主报告（研究问题、评测、结果、限制）
2. [research/report_phase2.md](research/report_phase2.md) — 逐局损失诊断、补丁/浅搜索实验、fresh final2
3. [research/report_phase3.md](research/report_phase3.md) — “对手是否会适应”的后续分析
4. [research/report_phase4.md](research/report_phase4.md) — 突破链理论、top2 分水岭、MINER 资本、v3
5. [research/phase4/THEORY_OF_VICTORY.md](research/phase4/THEORY_OF_VICTORY.md) — 理论全文（附 [ERRATA_chain.md](research/phase4/ERRATA_chain.md)）
6. [research/study/AUDIT.md](research/study/AUDIT.md) — 信息泄漏 / 公平性 / 复现性审计
7. [session/README.md](session/README.md) — 完整会话事件的读法、文件说明、subagent 索引

## 目录

```text
ataraxos-research-session-2026-12-23/
├── README.md
├── MANIFEST.json
├── SHA256SUMS.txt
├── research/                     # 412+1 files: reports, code, data, figures, audits
│   ├── report.md ... report_phase4.md
│   ├── study/                    # agents (v1, v2, v3, search_v2), tests, audit
│   ├── experiments/              # scenarios, results, analysis
│   ├── phase2/ phase3/ phase4/   # analyses, patches, screens, theory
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

- 全包文件哈希见 `SHA256SUMS.txt`（每行 `SHA-256  path`）；结构/大小见 `MANIFEST.json`。
- 主会话 JSONL 共 **5,148** 个事件（turn 1–6，2026-12-23 15:04→19:41 +08）；8 个 subagent 共 12,622 事件。
- 所有 sessions 的 JSONL 解析通过；本地凭证值已用精确匹配替换（main 里 2 处），并扫描 `ghp_/github_pat_/sk-/xox*/PRIVATE KEY` 等 token 形态（0 命中，见 redaction report）。
- 研究文件来自工作区最终交付版（`deliverables.zip`），并以原会话的 180 局/360 局/phase 2–4 数据为准。

## 复现入口

```bash
# WSL 环境（见 research/study/README.md）
cd /mnt/e/project/双陆棋研究
python -m unittest discover -s study/tests        # 153+ tests
python phase2/scripts/replay_analysis.py --workers 4 --out-dir phase2/analysis
# final2: research/phase2/final2/run_final2.sh
# v3 screen: research/phase4/run_v3_screen.sh
```

更多内容与限制请直接读四份报告；原始对话在 `session/` 中逐字可查。
