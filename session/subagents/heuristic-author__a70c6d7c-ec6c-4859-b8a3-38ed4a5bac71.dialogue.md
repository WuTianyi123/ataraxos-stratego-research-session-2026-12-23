# Subagent session — heuristic-author (实现 LLM 启发式 Stratego agent)

Session `a70c6d7c-ec6c-4859-b8a3-38ed4a5bac71`, child of main session. 1028 events.

> 可读摘录：只抽取对话文本（用户/队友消息、assistant 的最终文本、compaction 摘要、deliverable 列表）；不含 thinking、工具参数、工具返回。
> 完整事件流（含全部 reasoning / 工具调用/结果）见同目录的 `*.jsonl`。

## Teammate message — turn 1 / seq 10

Agent lead sent a message: 

你在 E:\project\双陆棋研究 中做子任务。先 team_task_list，找到 '实现 LLM 研究型 Stratego 启发式 agent v1（公开信息、信念、攻击 EV）'，claim 后完成 complete。

【背景】用户想探索：前沿 LLM 只靠研究 Stratego 规则/数学/对手建模写出的无训练程序，能否在隐藏信息上战胜 Nature 2026 的 Ataraxos（RL）。我们要做本地评测。官方 repo 在 `repos/ataraxos`，WSL 编译即将由另一 agent 完成。你要写的是**不依赖 RL 权重、只用手写规则/概率**的 agent。

【接口】写 `study/agents/heuristic.py`，尽量提供清晰类：`HeuristicAgent(mode="generic"|"openbook"|"oracle", seed=0)`，方法 `reset(env)`（新一波开始时）、`act(env)->torch.IntTensor[num_envs]`（arena 每步调用一次，env 是官方 `pyengine.core.env.Stratego`，batch 可能 >1）。也提供纯函数供测试。若你需要其他生命周期 hook，可在 docstring 说明并告知 Lead。

【可用合法观测】当前玩家视角下：`env.current_infostate_tensor` [B,C,10,10]（Ch0-11 我方棋子类型 onehot；Ch12-23 敌方 hidden 棋子类型概率；Ch36 我方hidden，37 敌方hidden，38 empty，39 我方moved，40 敌方moved；Ch41-42步数比例；详见 src/env/stratego.h 文件头）；`env.current_board_strs` [str len200]（绝对方向 board 公开信息，大写=隐藏，小写=已公开，a空、_湖、点/艾特 moved）；`env.current_piece_ids`；`env.current_legal_action_mask` [B,1800]；`env.current_unknown_piece_counts`（hidden 敌方剩余计数）、`current_unknown_piece_has_moved`、`current_unknown_piece_position_onehot`；`env.current_player`。动作 -> 坐标用 `pystratego.util.actions_to_abs_coordinates(actions, player)`（在 CPU list of (src,dst)）；逆变换 `abs_coordinates_to_actions`。**禁止读取 hidden 真值**：不得在 generic/openbook 读取 `snapshot_state().boards`、`zero_boards` 的 hidden types、`env.env.board_state_tensor` 的隐藏真值、或其他未被上述公开字段覆盖的字段。oracle 模式可读真值但仅作上界，默认 generic。

【v1 必须】
- 规范化视角（player0/1 棋盘翻转，但动作编码注意不要错）：从公开信息得到我方棋子类型（Ch0-11 argmax）、敌方可见/未知、moved、剩余计数；从 env 合法 mask 枚举合法动作并理解 src/dst。
- 攻击期望：对已知敌人按规则求 win/draw/loss；对未知目标用后验分布（至少：moved ⇒ 非 flag/bomb；计数；可选 openbook 先验）计算 EV，带材料价值与信息收益。
- 基本战术：避免无谓送高子/被炸弹，Miner 找 bomb，Spy 对 Marshal 期望，保护 flag，朝敌方 flag 概率区推进；选择合理动作。
- openbook：对 `repos/ataraxos/pretrained/final_run/ema_arrangements42400.pkl`（tuple: pl0 list, pl1 list，各1000个40字符 setup；字符 C..M/B 按 init_helpers.CHAR_TO_VAL）做粒子过滤/后验。注意 eval 如何采样 arrangement；先按“opponent side list 已知”的假设设计，留好接口。这部分可以用 `reset` 初始化候选集，每当敌方移动/揭晓时更新。若当前信息不足以实现完美过滤，就先做静态 setup 边际先验（每个初始格子的 type 分布），并在报告里说明局限。
- 轻量选项：material/advancement/safety 的权重可配置；`mode=generic` 不可用 arrangement 列表。
- 写 `study/tests/test_heuristic.py`：纯逻辑单测（规则、动作解码、攻击 EV、概率归一、不读隐藏字段）即便 pystratego 未编译也能跑的部分用 fake states。
- 调研 notes 可以看 `research/methods_dossier.md`（若已存在）。

【交付】代码可直接 import 运行；docstring 说明假设、权重含义、已知局限；给 Lead 发消息：文件路径、如何调用、性能/依赖、你实际测试了什么。不要修改 study/之外（除必要的读）。

Your final answer is delivered automatically if your parent is still online. Include the result and relevant evidence in that answer; the parent does not receive your full transcript, tool output, or reasoning. If your last action is a message to your parent, the completion notice omits your final answer; include the result and relevant evidence in that message.

## Teammate message — turn 1 / seq 306

Agent lead sent a message: 

进展如何？arena 由 Lead 写。请尽快给第一版可 import 的 HeuristicAgent（可先 generic）并发我接口签名/文件路径；测试时可用 ~/micromamba/envs/torch/bin/python，pystratego 等 engine-builder 编译好后再联调。注意官方 Spy 规则：只有 Spy 主动攻击 Marshal 才赢；Marshal 攻击 Spy 时 Marshal 赢（见 action_kernels.cu:333-337）；对 bomb 仅 Miner 赢；同级同归于尽。Flag 不可动、被任意可动棋子攻击即输。

## Teammate message — turn 1 / seq 391

Agent lead sent a message: 

时间提醒：build 已到 8/24（预计 5–10 分钟内完成）。请优先交付可运行的最小版本（generic + openbook 若有），文件 study/agents/heuristic.py + 测试；接口有 reset/on_episode_start 都可在算完发我。若做不完花哨搜索，先把攻击 EV/flag hunt/tactical safety 做好；不要等 perfection。

## Teammate message — turn 1 / seq 962

Agent lead sent a message: 

已实测你的 v1：generic vs random 8-0；dev 4 pairs vs Ataraxos：generic 0/8、openbook 1/8、oracle 0/8（都无报错，openbook n_kept→1）。请在 5 分钟内收尾：加 `name`/`uses_hidden_info`（name 可用 llm_heuristic_<mode>；oracle 另名），确认 test_heuristic.py 在 WSL torch env 通过，然后 complete task-4。不要再调权重/改行为，我们要冻结代码做最终评测。

## Assistant — turn 1 / seq 1024

已完成 task-4 并向 Lead 发送交付摘要，代码已冻结。

## 交付文件

| 文件 | SHA-256 |
|---|---|
| `study/agents/heuristic.py` | `01e3a528...f79b9a44` |
| `study/tests/test_heuristic.py` | `856a9126...16b89a228` |
| `study/agents/__init__.py` | `c762af6e...3b5de3ea` |

## 接口

```python
from study.agents.heuristic import HeuristicAgent
agent = HeuristicAgent(mode="generic" | "openbook" | "oracle", seed=0)
agent.reset(env)              # 或 on_episode_start(env)，两者皆存在
actions = agent.act(env)       # torch.int32 [B]；无 torch 时退化为 numpy
```

- `agent.name` 默认 `llm_heuristic_<mode>`，`uses_hidden_info`（仅 oracle=True）、`uses_arrangements`（仅 openbook=True）。
- 可选：`weights=`、`values=`、`arrangement_path(s)=`、`arrangement_side=`、`temperature=`；`agent.last_diagnostics` 记录每个 env 的 belief 来源 / n_kept / chosen。
- 已与 Lead 的 `study/arena.py`（`play_game`、`run_eval.build_agent`）接口对齐。

## 设计（v1）

- **公开观测**：infostate ch0–42 + ch120–130（阵亡敌子类型，初始 POV 格）、`unknown_piece_counts`、`piece_ids`、legal mask、`current_player`。POV 用 0–99（player1 为 99−cell），动作 decode/encode 复刻官方 C++ 公式。
- **攻击 EV**：Spy 仅进攻 Marshal 赢；Marshal 攻 Spy 赢；Miner 破 Bomb；Flag 被任意攻击赢；同级同归；材料值 `[2,1.5,3.5,2.5,3.5,4.5,5.5,7,9,11,100,3]`，Flag=100 驱动 flag hunting。
- **generic 信念**：moved⇒非 Flag/Bomb + hidden 计数 IPF + 手工后排先验（flag/bomb 后排行权重）。
- **openbook**：对 `ema_arrangements42400.pkl` 池做精确硬约束过滤（visible 类型、moved 约束、hidden 计数直方图、阵亡类型、piece_id→arrangement index = 99−pid）；无题时回退 static marginal IPF，再回退 generic。n_kept 在实局中 1000→1。
- **评分**：material EV + terminal + info(熵) − reveal + advance(flag posterior 梯度) + safety(相邻可杀威胁图) + defense(护旗邻近)。
- **oracle**：`snapshot_state(step).boards` 读真值，与 Lead 的 `oracle_opponent_probs` 映射逐项一致，仅作上界。

## 验证证据

- WSL torch env：`Ran 40 tests in 4.482s — OK`（不再 skip；含 1800 动作与 `pystratego.util.actions_to_abs_coordinates` 的双向逐项对照）。
- 真实 env 300 步 openbook rollout：每步 own/vis/hidden/moved/counts 与 truth 全一致；generic 后验对真类型 support 始终 >0；openbook 每步保留真实 arrangement，n_kept→1；无非法步（~9 ms/step, B=1）。
- 真实 batch=2 openbook：40 步无非法步（`BATCH2_OK`），含张量形状/dtype 断言。
- 已确认并报告泄漏：`current_board_strs` 大写字母仍是真实类型（C++ `BoardString()`），`current_piece_type_onehot` / `current_unknown_piece_type_onehot` 也是真值；generic/openbook 完全不读，board-string 解析器对 uppercase 返回未知类型（有单测）。

## 已知局限（docstring 内）

无搜索（仅 1-ply EV + 相邻威胁）、belief 仅硬约束（无对手走法似然/战斗反推/长距 scout 追踪）、scout 长程威胁未入 threat map、openbook 假设对手 setup 出自该池且均匀。依据 Lead 要求，未再调权重或改动行为。
