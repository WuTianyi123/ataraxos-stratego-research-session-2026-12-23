# Subagent session — strategy-researcher (Stratego 策略与评测方法调研)

Session `cc9dbfd5-20b8-4f3d-96d7-5ea64ad97446`, child of main session. 2396 events.

> 可读摘录：只抽取对话文本（用户/队友消息、assistant 的最终文本、compaction 摘要、deliverable 列表）；不含 thinking、工具参数、工具返回。
> 完整事件流（含全部 reasoning / 工具调用/结果）见同目录的 `*.jsonl`。

## Teammate message — turn 1 / seq 10

Agent lead sent a message: 

你在 E:\project\双陆棋研究 中做子研究。先 team_task_list 找到标题含 '不完全信息 Stratego 的可解释策略与 LLM 研究路线设计' 的任务，team_task_get 后 claim 它（用当前 revision），完成后 complete。

背景：用户误把 Ataraxos 当成双陆棋；它是 Nature 2026 的 Stratego AI。用户真正想知道：前沿 LLM 只通过研究游戏、用纯程序（规则、数学、对手建模、状态机，大小不限）在完全不信息博弈中，有没有可能战胜像 Ataraxos 这样的 RL 模型。

请做一份紧凑但有据的调研：1) Stratego 的完整规则/变体及标准初始布局与信息结构；2) 强程序/启发式/搜索方法的公开文献（如 Probe、DIVAT、DeepNash、alpha-beta、belief-state search、opponent modeling、粒子滤波/确定性、CFR 相关）；3) 在极有限本地算力（CPU 16 线程 + RTX 2060 6GB）下能搭建的最强无训练策略族；4) 对 LLM-authored heuristic agent 的公平评测协议（对局数/颜色平衡/随机种子/配对/Wilson 或 bootstrap CI/显著性、是否存在评估泄漏等）；5) 可能的低成本可证伪实验、以及能诚实回答用户问题的论文设计。可用 web_search、web_fetch；引用 URL 和年份。产出 research/methods_dossier.md（中文）。不要修改 research/ 以外。完成后向 lead 汇报。

Your final answer is delivered automatically if your parent is still online. Include the result and relevant evidence in that answer; the parent does not receive your full transcript, tool output, or reasoning. If your last action is a message to your parent, the completion notice omits your final answer; include the result and relevant evidence in that message.

## Teammate message — turn 1 / seq 324

Agent lead sent a message: 

网络提示：本机全局代理可能失效，web_search/web_fetch 可用；若用 curl/git 访问 GitHub，请加 --noproxy '*'，codeload.github.com 直连和 ghfast.top、gh-proxy.com 镜像可用。

## Teammate message — turn 1 / seq 848

Agent lead sent a message: 

Lead 进展：官方 repo 已在 repos/ataraxos。请优先给出：1) 是否有公开可用的强启发式 Stratego agent（Probe/DIVAT 等）及论文；2) 针对本机 1-2 天内能实现的 LLM 手写 agent，具体可操作的设计（含不完全信息信念、攻击期望、flag hunting、评测协议）；3) Ataraxos 论文强调的 search/belief 机制要点；4) 公开 arrangements 分布是否可作为 opponent model 的伦理/公平性讨论。可先发要点草稿。

## Assistant — turn 1 / seq 1497

task-2 已完成并标记 `completed`（rev 3）。

## 交付物

- [methods_dossier.md](<E:/project/双陆棋研究/research/methods_dossier.md>) — 41,207 字 / 509 行，含 80+ 条 URL+年份引用
- [SOURCES.md](<E:/project/双陆棋研究/research/sources/methods/SOURCES.md>) — 本地原文/证据索引
- [arrangement_stats.py](<E:/project/双陆棋研究/research/sources/methods/arrangement_stats.py>) — arrangements 复算脚本
- 原文快照（DeepNash / Ataraxos arXiv、ISF 规则、Hasbro、DSGBench、Stratego Evaluator 源码等）在 `research/sources/methods/`；未改 `research/` 以外文件

## 核心结论（供 lead 整合）

1. **Ataraxos 是 Stratego AI，不是双陆棋**（Sokota et al., *Nature* 658:55–59, 2026；[arXiv:2511.07312](https://arxiv.org/abs/2511.07312)）。公开证据对「无训练纯程序打赢 Ataraxos」是负面的，但**不是不可能定理**：传统最强 bot（Probe、Master of the Flag 等）被 DeepNash 击败 97–100%，被 Ataraxos 击败 97–99/100；没有已发表的训练-free 程序接近其水平。
2. **DIVAT 不可采信**：多轮检索无 Stratego 关联；同名 DIVAT 是 U. Alberta 扑克分析工具（Darse Ignorant Value Assessment Tool）。档案已明确更正。
3. **公开可复现对手**：`braathwaate/strategoevaluator` 仓库内含 2012 年那批 bot 的源码（asmodeus、celsius、celsius1.1、peternlewis、vixen、hunter、ramen + basic_* 骨架）；`braathwaate/stratego` 是 Demon of Ignorance。README 说仅 Linux。
4. **最强本机 no-training 族**：约束信念（moved/scout/揭晓/计数）→ 约束采样粒子 → 在线对手模型 → 攻击 EV（含信息价值）→ flag hunting → 2–4 ply 跨世界平均搜索 → 模板随机 setup。**oracle 上界（偷看真实隐藏类型）是首选廉价实验**；其次 E2 消融阶梯、E5 LLM-authored vs human A/B。
5. **公平评测**：预注册；duplicate pair 同 setups 换色（Ataraxos `evaluate()` 本身也采用两半配对）；封存 test seeds；pair 级 cluster bootstrap + 置换检验 + Wilson（W/L）。N=100 在 p=.5 时 95% CI 约 ±10pp；N=400 ±5pp；0/30 的 95% 上界约 9.5%。11 类 evaluation leakage 清单、10 步协议、E0–E7 实验、论文设计均已在档案 §4–§5。
6. **arrangements 复算**：Flag 末排 98.1%、角格 46.0%、≥2 相邻 Bomb 70.2%；Bomb 后两排 74.8%；Marshal 前三排 92.6%。`arrangements42400.pkl` 两 list 各 1000 条、交集 0；`ema_...` 两 list 为同一 1000 条。**应作为 T2（open-book）条件单独报告，并 500/500 或 fresh-seed 防止 test-set 复用**；T0 主实验不用。
7. **Ataraxos search 要点**：belief 网络采样隐藏配置（约 1000/合法动作数），1000 条 depth-40 rollout（move net 走后续），value 均值 q̂，再按 update-equivalence 一步更新 π ∝ [e^q̂ ρ^α πθ^β]^(1/(α+β))（α=.002, β=.02）；1×H100 约 1.26 s/move，无显式树；去 reverse-KL 会使 search 崩到比 move net 更差。16 H100×1 周 + 4 H100×4 天，160M games。

**给用户的诚实回答**：在上述证据与 1–2 天/2060 预算下，无训练纯程序战胜 Ataraxos 几乎没有现实可能（但非不可能定理）；最诚实的产品是「预注册 negative result + oracle 上界 + 可复现代码」，而不是「打赢 Ataraxos」的标题。

## Teammate message — turn 2 / seq 1505

Agent lead sent a message: 

谢谢，dossier 很好。现在请接一个新 task：team_task_list 找 '基线 agent（random/greedy）与 oracle 上界 agent 的实现'，claim 后实现并完成。先看官方 env 的真值读取路径（只给 oracle 用；generic 严禁）。写 study/agents/baselines.py 与 oracle.py（写作用域内），测试尽量 fake/import 安全。给 lead 发接口、调用方式、关于 oracle 真值解码的结论。

## Message (ptc-mode) — turn 2 / seq 1506

<system-reminder>
This session has a fresh persistent PTC environment for `run_code`. Recreate variables and object handles before using them. Check files and completed external actions before repeating work.
</system-reminder>

## Teammate message — turn 2 / seq 2079

Agent lead sent a message: 

安全提醒（heuristic-author 从 C++ 源码核实）：`current_board_strs` 的大写字母仍是真实棋子类型（BoardString 只按 visible 小写，没掩码 type），所以 oracle 可用 board_strs 直接读真值；但 generic/baseline 不得用 board_strs 推断隐藏类型（只能信 lowercase 的可见字母，或用 infostate ch36-40 visible/moved 标志）。同样 `current_piece_type_onehot`、`current_unknown_piece_type_onehot`、`current_zero_board_strs` 都是真值。合法通用字段：infostate ch0-42 + unknown_piece_counts/has_moved/position_onehot + piece_ids + legal mask。

## Assistant — turn 2 / seq 2392

task-6 已完成（team task `completed`, rev 3）。写入三份文件（均在写作用域内）：

- [baselines.py](<E:/project/双陆棋研究/study/agents/baselines.py>) — `RandomAgent`、`GreedyAgent` 及攻击 EV / 动作解码纯函数
- [oracle.py](<E:/project/双陆棋研究/study/agents/oracle.py>) — 真值解码 + `OracleAgent`（`uses_hidden_info=True`，文档明确“仅研究用”）
- [test_baselines.py](<E:/project/双陆棋研究/study/tests/test_baselines.py>) — 24 个 fake-env / import-safe 单测，Windows CPU 与 WSL torch 均通过

**统一接口**：`agent.name`；`agent.act(env) -> torch.int32 [B] on env.device`；`reset(env)` 可选。调用：

```python
from study.agents.baselines import RandomAgent, GreedyAgent
from study.agents.oracle import OracleAgent
a = GreedyAgent().act(env)   # [B] int32, cuda on real env
```

**关键结论**
- `RandomAgent` 用 `env.sample_random_legal_action()`；`reset(env)` 会从 `torch.initial_seed()` 重新 seed C++ sampler（arena 的 `set_seed_everywhere` 不覆盖它），实测同 seed 动作序列完全可复现。
- `GreedyAgent` 只读 `current_legal_action_mask`、`current_player`、`current_infostate_tensor` 的 **channels 0–23**：固定材料表 + 1-ply 公开概率攻击 EV。无参数、无训练、无随机。AST 测试保证它不访问任何真值字段。
- `OracleAgent` 与 Greedy 共享同一评分 scaffold，仅把对手类型概率换成 truth one-hot。这是 **information-only（greedy 强度）oracle**；强上界可另用 `HeuristicAgent(mode="oracle")`，S4 选哪个需 lead 定。
- **真值路径**：`env.env.get_board_tensor(env.current_step)` → uint8 `[B,1920]`（与 `snapshot_state(step).boards` 同 bytes、absolute POV）。16 bytes/cell：byte0 type 低 4 位 / color bits4–5 / visible bit6 / has_moved bit7，byte1 piece_id。`current_board_strs`、`current_piece_type_onehot`、`current_unknown_piece_type_onehot`、`current_zero_boards/strs/arrangements` 均为真值泄漏（已确认）。
- **实测**：truth 解码与 `current_piece_type_onehot.argmax(-1)` 100 格 0 mismatch；read bytes 与 `get_board_tensor` 逐字节相等；60 手 Greedy、100 手 Oracle 全部合法；随机同 seed 动作序列一致。
- **环境坑**：WSL 直接 `import study.arena` 会因旧 wandb 在 NumPy 2.x 下 `np.float_` removed 而失败；临时加 numpy 别名或像 smoke test 一样装 wandb stub 可过。已告知 lead。
