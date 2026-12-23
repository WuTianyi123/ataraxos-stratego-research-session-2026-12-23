# Subagent session — ataraxos-auditor (审计 Ataraxos 论文与模型)

Session `47bc7e0b-cd95-46f2-b9a8-cec6d146d2f1`, child of main session. 1994 events.

> 可读摘录：只抽取对话文本（用户/队友消息、assistant 的最终文本、compaction 摘要、deliverable 列表）；不含 thinking、工具参数、工具返回。
> 完整事件流（含全部 reasoning / 工具调用/结果）见同目录的 `*.jsonl`。

## Teammate message — turn 1 / seq 10

Agent lead sent a message: 

你在 E:\project\双陆棋研究 中做子研究。先 team_task_list 找到标题含 'Ataraxos 官方文献与可用模型/权重审计' 的任务，team_task_get 后 claim 它（用当前 revision），完成后 complete。

用户误以为 Ataraxos 是双陆棋(backgammon)，但实际是 Nature 2026 的 Stratego（西洋陆军棋）AI。请用 web_search/web_fetch/PowerShell(curl) 收集一手证据：论文 DOI 10.1038/s41586-026-11036-y（Nature 658, 55-59, 2026）的准确标题、作者、发表日、摘要、关键数字；Stratego 变体与规则；Ataraxos 方法（自博弈 RL、belief model、search 等）；与人类冠军及 DeepNash 的评测比分和评测协议；训练硬件/成本；官方 GitHub 组织 AtaraxosAI（stratego 仓库）与项目页 ataraxosai.github.io 里的权重、checkpoint、推理脚本、license。特别调查：官方是否公开模型权重；仓库是否自带可运行的强模型；本机 RTX 2060 6GB + 32GB RAM + i7-4800H 能否跑官方网络；若不能，有无较小模型/评测 API/对局记录。查看 GitHub API contents/tree 能省下载时间，但如需可浅克隆到 research/repos/ 下。

产出 research/ataraxos_dossier.md（中文，事实附 URL，标明访问日期 2026-12-23），包含可执行的本机复现建议。用证据说话，不要把猜测写成事实。不要修改 research/ 以外。完成时向 lead 汇报要点与文件路径。

Your final answer is delivered automatically if your parent is still online. Include the result and relevant evidence in that answer; the parent does not receive your full transcript, tool output, or reasoning. If your last action is a message to your parent, the completion notice omits your final answer; include the result and relevant evidence in that message.

## Teammate message — turn 1 / seq 300

Agent lead sent a message: 

网络提示：本机全局代理 127.0.0.1:7890 已失效，git 直连会报 Connection refused；用户要求用 GitHub 镜像。PowerShell Invoke-WebRequest 的 GitHub API 可用，codeload.github.com 直连可用，ghfast.top/gh-proxy.com 镜像也可用。若 git clone，用 `$env:HTTP_PROXY=''; $env:HTTPS_PROXY=''` 并 `git -c http.proxy= -c https.proxy= clone ...`；或下载 zip。Lead 正在下载官方 repo 到 downloads/ataraxos-master.zip。

## Teammate message — turn 1 / seq 562

Agent lead sent a message: 

Lead 进展：已从镜像下载官方 repo 到 repos/ataraxos，看到 pretrained/final_run/model42400.pthm/pthw、init_model42400 与 arrangements42400.pkl；GitHub issue #1 里作者说 belief weights 未公开（太大）。正在 WSL 编译官方引擎。请优先确认：1) 论文/官方评测里 'Ataraxos' 的 20 局 15-1-4、对 DeepNash 等数字与具体评测协议；2) 官方 weights 是蓝图策略还是含 search 的完整系统，论文如何定义 policy network vs search；3) 是否有公开 belief 模型或替代路径；4) arXiv 2511.07312 / Nature 论文方法关键点与引用。若已有草稿先发我要点，无需等完美。

## Assistant — turn 1 / seq 1433

任务完成（task-1 已标记 completed）。主交付文件：[ataraxos_dossier.md](<E:/project/双陆棋研究/research/ataraxos_dossier.md>)（中文，50.7 KB，全部事实附 URL，访问日期 2026-12-23）。

补充证据：`research/sources/`（Nature 正文/SI/peer review、arXiv、games.json、树快照、ED Fig.3 与 ED Table 1 渲染、`evidence_manifest.json` SHA-256）及 `research/repos/stratego-master/`（官方仓库解包）。

关键结论：
- **Ataraxos 是 Stratego AI，不是双陆棋**。Nature 658(8134):55–59 (2026)，DOI 10.1038/s41586-026-11036-y；2026-09-30 online，CC BY 4.0；Sokota, Vinitsky, Hu, Fan, Kolter, Farina。
- 对 Pim Niemeijer 20 局 **15 胜 1 负 4 和**，EWR 85%；3 周、Strategus、15+3、Ataraxos 固定策略不可 adapt。另有世锦赛 40 局 demo 38-2-0。
- 无 Ataraxos vs DeepNash 对局（DeepNash 代码已不可运行）；DeepNash 1024 TPU v3 2–3 月 ≈$3–4.5M，Ataraxos 16 H100×1 周 + 4 H100×4 天 <$8,000。
- 官方公开 **move 网络 14.78M + setup 网络 12.65M** 权重（`model42400.pthm` 为 EMA，评测用 EMA → 优先 pthm）；**belief 权重 57.1M 未公开**（issue #1 作者明说）；无在线 API，无文本棋谱，只有 20 局视频 + 6,141 张 AVIF 帧。
- 6GB 可行性：权重本身毫无压力；默认 search 的 CUDA buffer 静态估算约 3.33GB（含无条件创建的 auxiliary env 1.55GB），加上桌面占用与 1024 批量激活大概率 OOM；可降 `num_envs` 到 256、patch 掉 aux。另实测 RTX 2060 上 bf16 显著慢于 fp16（49.0 vs 6.8 ms），建议试 `torch.float16`。
- 无 learned belief 时的合法替代：`pyengine.belief.uniform.uniform_belief`（ED Table 1: Elo 2148 vs learned 2218 vs no-search 2095）。注意 `eval_search_vs_other.py` 导入了不存在的 `pyengine.belief.naive`，需修。

详见 dossier 第 8 节的可执行复现路线 A–E，以及第 9 节的事实核查备注。

## Teammate message — turn 2 / seq 1441

Agent lead sent a message: 

谢谢，dossier 很好。现在请接一个新 task：team_task_list 找 '统计模块与结果分析 CLI（Wilson/配对 bootstrap/置换检验）'，claim 后实现并完成。写 study/stats.py 等（只在写作用域内），并 uni test。当前有 build/heuristic 在跑，字段 schema 见 task 描述；结果 JSONL 我会放 experiments/results/。请给 lead 发 API 说明和示例输出。

## Message (ptc-mode) — turn 2 / seq 1442

<system-reminder>
This session has a fresh persistent PTC environment for `run_code`. Recreate variables and object handles before using them. Check files and completed external actions before repeating work.
</system-reminder>

## Assistant — turn 2 / seq 1990

task-5「统计模块与结果分析 CLI」已完成并标记 completed。

**交付文件**
- [study/stats.py](<E:/project/双陆棋研究/study/stats.py>)：Wilson CI、Clopper–Pearson 上界、pair-cluster bootstrap、sign-flip 配对置换检验、两 agent 配对比较、Holm 校正。
- [study/analyze.py](<E:/project/双陆棋研究/study/analyze.py>)：JSONL 读取/校验、分组分析、markdown 报告、完整 JSON 输出、CLI。
- [study/tests/test_stats.py](<E:/project/双陆棋研究/study/tests/test_stats.py>)：42 个 unittest，Py3.14 与 Py3.12 均通过。

**快速使用**

```bash
python -m study.analyze --out study/report_stats.md --json-out study/report_stats.json
python -m study.analyze experiments/results/*.jsonl --compare llm_generic llm_openbook --out report.md
```

支持 `--group-by {matchup,agent,opponent,run,none}`、`--bootstrap 10000`、`--permutations 20000`、`--seed 0`、`--include-errors`、`--no-timestamp`。默认排除 `error` 记录并在 meta/warnings 报数；默认报告含 Overall + 每个 matchup + 按 `challenger_color` 分层 + 终局原因/手数诊断；`--compare` 在共享 `pair_id` 的 pair-level score 上做 paired bootstrap 与 sign-flip 检验。

Python API：`analyze.analyze_files(...)` / `analyze.analyze_records(...)` → report dict，`analyze.render_markdown(report)` → 可直接粘贴的 markdown；核心数值函数均在 `study.stats`。

已在真实 `experiments/results/smoke_ataraxos_vs_random.jsonl` 上跑通 CLI，并向 lead 发送了完整 API 说明与示例输出。
