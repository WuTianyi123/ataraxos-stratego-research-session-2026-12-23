# 独立审计报告 — 信息泄漏 / 公平性 / 结果可复现性

- **审计人**：engine-builder（独立于 heuristic 作者与统计作者；本会话只负责引擎编译，未参与 candidate/统计实现）
- **审计时间**：2026-12-23 16:25（+08:00）；**数据截止**：final 360 局全部落盘（最后一条 16:23:26）、final_report 16:23:40、extra comparisons 16:24:17
- **审计对象**：`study/agents/{heuristic,baselines,oracle}.py`、`study/{arena,run_eval,stats,analyze}.py`、`experiments/scenarios/final.json`、`experiments/results/final/*.jsonl`（360 局 / 12 个 shard 文件）、`experiments/freeze_manifest.json`、`experiments/final_design.json`、`experiments/analysis/final*.{md,json}`
- **审计产物**：`study/audit_repro.py`、`study/audit_leak.py`、`study/audit_replay.py`、`study/audit_analysis_repro.sh`、`study/audit_analysis_final_repro.sh`、`study/audit_*.sh`、`study/audit_logs/*`（JSON + 日志）

## 0. 结论（先看这里）

**结论：PASS（通过），附 5 条公平性/展示 warning，需在最终撰文里明示。**

| 审计问题 | 结论 | 关键证据 |
|---|---|---|
| generic / openbook / greedy / random 是否读取隐藏真值 | **否** | 静态：`_slice_public_planes` 只读 5 个公开字段（heuristic.py:645-660）；动态：31 个真实状态 × 6 个 agent 的 env 属性访问追踪，generic/openbook 只碰 5 个白名单字段，0 违规 |
| `board_strs` 大写 / `piece_type_onehot` / snapshot 等 truth 泄漏 | **存在泄漏面，但 agent 未读** | 实测 `current_board_strs` 的 80 个大写字母 = 80/80 真类型；agent 从未调用 `current_board_strs`、`piece_type_onehot`、`current_unknown_piece_type_onehot`、`snapshot_state`（除 oracle）、`env.conf.initial_arrangements`；`parse_board_string_pov` 对 80 个大写格子全部返回 `-1` |
| oracle 是否只用于 oracle 条件 | **是** | `run_eval.build_agent`：只有 `llm_oracle`→`HeuristicAgent(mode="oracle")`、`oracle_greedy`→`OracleAgent`；动态 trace 中只有 oracle 模式访问 `snapshot_state`/`current_step`；final 中 agent 名 = `llm_heuristic_oracle`，`final_design.json` 标注 *upper-bound ablation ... not a legitimate agent* |
| final 场景 / 记录 / 统计是否可复现 | **是** | seed 重新推导出 30 pairs 与 final.json 完全一致；360 条记录全部通过 seed/setup/outcome/plies 等一致性检查（0 error）；3 局最短对局从头重放 actions 完全一致；`analyze` 重跑 JSON 除 `generated_at` 外逐字节一致 |

**最关键的 5 条 warning（完整 8 条见 §3.4）**

1. **无技术隔离的信任边界**：`arena.play_game` 把原始 `Stratego` env 传给 agent，该 env 还暴露 `snapshot_state().boards`、`current_board_strs`（大写真类型）、`current_piece_type_onehot`、`env.conf.initial_arrangements` 等；公平性依赖**源代码审计 + 测试**，不是强制隔离。候选代码也有本地文件读权限。
2. **自动生成的最终报告没有 oracle 上界标注**：`final_report.md` 把 `llm_heuristic_oracle` 与合法条件并列在「主结果」表中，且 `Overall (all valid games, pooled)` 混入了 oracle 与不同 opponent。必须单列并标明 **非合法、作弊上界、不得用于合法结论**；Overall 行不可作主估计。
3. **冻结顺序的 mtime 瑕疵**：`study/arena.py` 的 mtime（16:08:40.828）晚于 `final.json` 的 created_at（16:08:28）；改动是 1 行 seed 归一化（`% (2**32-1)`），`final_design.json` notes 已披露（"harness-only seed-normalization fix ... before any final game; freeze manifest recomputed then"）。manifest 的 hash 与当前文件全部一致；candidate 代码（heuristic/baselines/oracle 等）都在 final.json 之前。但 manifest 里的句子 "code frozen before final scenario seed generation" 按 mtime 字面不成立，报告应照实写。
4. **计划 vs 实际有偏差**：`PROTOCOL.md` §5「冻结记录」仍是「待填」；`final_design.json` 只列 5 个条件，后来又加了 `llm_generic_vs_random`（final 6 条件 × 60 = 360 局）；oracle 从 PROTOCOL 的 10–20 对变成 30 对；greedy、random 30 对、S5 30 对均属对 §3 的扩样/增补。最终报告需说明这是按 final_design 的调整，并补齐 §5 或指向 freeze_manifest。
5. **计时数据不可比**：6 个 shard 并发跑在同一块 RTX 2060 上（`run_final_main.sh` 起 6 个进程；baselines 同样 6 个），`duration_sec`/`think_sec` 受 GPU 争用影响，**不能**当作 agent 效率/成本的公平比较，只可描述；同样「common random numbers」表述偏强（同 seed 不等于抽样序列跨条件配对）。

---

## 1. 审计范围与输入

- **final 场景**：`experiments/scenarios/final.json`，seed=`17115025433075270886`（64-bit），30 pairs。
- **final 结果**：`experiments/results/final/llm_*_s{0,1}.jsonl` + `final_*_s{0,1}.jsonl`，共 **12 文件 / 6 条件 / 360 局**（每条件 60 局 = 30 pair × 2 色）。
  - 条件：`llm_generic_vs_ataraxos`、`llm_openbook_vs_ataraxos`、`llm_oracle_vs_ataraxos`、`random_vs_ataraxos`、`greedy_vs_ataraxos`、`llm_generic_vs_random`。
- **冻结清单**：`experiments/freeze_manifest.json`（14 个代码/协议文件 + 2 个权重，SHA-256；created 16:08:41）。
- **设计/分析**：`experiments/final_design.json`、`experiments/analysis/{final_report,final_main_report,final_extra_comparisons}.{md,json}`。
- **只读审计脚本**（除自身 log 外不写任何数据）：`study/audit_repro.py`、`study/audit_leak.py`、`study/audit_replay.py`。

复现命令（WSL）：

```bash
wsl -- bash study/audit_repro.sh --require-complete --json-out study/audit_logs/repro_audit.json
wsl -- bash study/audit_leak.sh
wsl -- bash study/audit_replay.sh --shortest-per-agent
wsl -- bash study/audit_analysis_final_repro.sh
wsl -- bash study/audit_analysis_repro.sh     # dev2 report 的复跑对照
```

---

## 2. 信息泄漏审计（a）

### 2.1 公开观测白名单及其合法性来源

heuristic 的 generic/openbook 只允许以下字段（`study/agents/heuristic.py` docstring, 29-50 行 + `_slice_public_planes`）：

| 字段 / 切片 | 为什么是公开信息 |
|---|---|
| `current_infostate_tensor[:, 0:12]` | 己方棋子类型 one-hot（自己当然知道自己的棋子） |
| `current_infostate_tensor[:, 12:24]` | 官方「敌方类型边际」：visible → one-hot 真类型；hidden → **只用** `num_hidden` 计数 + `has_moved` 推的先验。见 `infostate_kernels.cu::BoardStateKernel__ProbTypes` 272-380（308 行起：visible 才写 `piece.type`；hidden 只写 num_hidden/num_hidden_unmoved 比值）→ **不含隐藏真值** |
| `current_infostate_tensor[:, 36:43]` | our/their hidden、empty、our/their moved、两个时间比；来自可见 bool/计数器（同文件 382-412 行） |
| `current_infostate_tensor[:, 120:131]` | `their_dead_*`：已被吃掉的敌方棋子类型（按 zero-board 的 POV 格）。Stratego 中被吃棋子公开；这是官方 infostate 通道（同文件 446-480 行）。**假设**：官方 infostate 即合法公开观测 |
| `current_unknown_piece_counts` | 尚未揭示的敌方各类型数量（从 `num_hidden[2-player]` 计数来；由已揭示/已死棋子可推） |
| `current_piece_ids` | 每格棋子的「身份」= 初始 POV 格编号（不是类型）；官方 infostate/policy 输入之一 |
| `current_legal_action_mask`、`current_player` | 合法动作 + 轮到谁（`current_step` 仅 oracle 用） |
| （random 基线）`sample_random_legal_action` | 从合法 mask 均匀采样 |
| （oracle only，额外）`current_step`、`snapshot_state`、`env` backend | 见 §3.1，仅 oracle 条件 |

**完整字段访问证据**：`study/audit_leak.py` 用 `AccessTracer` 包住真实 env，在 **31 个真实对局状态**（final pair 0 的 arrangement；step 0→31，双方 POV、有 reveal/dead）上逐个调用 6 个 agent，统计顶层属性访问：

| mode | 实际访问的 env 字段（次数为 31 状态累计） |
|---|---|
| `heuristic_generic` | current_infostate_tensor, current_legal_action_mask, current_piece_ids, current_player, current_unknown_piece_counts |
| `heuristic_openbook` | 同上（完全一致，**多出的只是读 arrangement 文件**） |
| `greedy` | current_infostate_tensor, current_legal_action_mask |
| `random` | sample_random_legal_action |
| `heuristic_oracle` | generic 的 5 个 + current_step + snapshot_state |
| `oracle_greedy` | current_infostate_tensor, current_legal_action_mask, current_player, current_step, env |

→ **generic / openbook / greedy 的访问集合与白名单完全相等，violations = {}；0 个非法动作**。
结果：`study/audit_logs/leak_audit.json`；日志 `study/audit_logs/leak_audit.log`。

### 2.2 静态证据（heuristic.py）

- `_slice_public_planes`（heuristic.py:645-660）只做 5 次 env 读取：`current_infostate_tensor`(647)、`current_legal_action_mask`(656)、`current_piece_ids`(657)、`current_unknown_piece_counts`(658)、`current_player`(659)；切片只取 `range(0,43)` + `range(120,131)`（652-655）。
- 全文件 grep `env\.` 的非注释实例只有上述 5 个；文件里唯二的 `snapshot_state`/`current_step` 用法在 `_read_oracle_truth`（1186-1206），调用点被 `if self.mode == "oracle":`（1254-1255）包住。`self.uses_hidden_info = (mode == "oracle")`（1130）。
- `openbook` 才走 `_init_openbook`（1151-1153）→ `load_arrangement_strings(DEFAULT_EMA_ARRANGEMENTS)`（810-813）读 1000 条 EMA setup 池；`generic` 不加载（下文动态证明）。
- `parse_board_string_pov`（603-640）**故意**对 uppercase 只标记 occupied、不读字母；`visible_type` 只在 `ch.islower()` 时赋值。`parse_board_string_pov` 在 agent loop 中**不被调用**（只作为 helper 导出 + 测试）。
- 无任何 `current_piece_type_onehot` / `current_unknown_piece_type_onehot` / `current_zero_boards` / `current_zero_arrangements` / `current_board_strs` / `board_history` / `env.conf` 的调用（全仓库 grep 只在 docstring、oracle.py、inspect_env.py、tests 出现）。
- `baselines.py`：GreedyAgent 只读 `current_legal_action_mask` + `current_infostate_tensor`（289-297）；RandomAgent 只调 `env.sample_random_legal_action`（263-267）。两者 `uses_hidden_info=False`（240/280）。
- `arena.py` 的 `play_game` 中，`agent.act(env)`（219）收到的是**原始 env**；`arena` 没有做白名单 proxy（见 §3.4.1）。

### 2.3 动态泄漏演示：`board_strs` 大写真的是真类型

`StrategoBoard::BoardString()`（`repos/ataraxos/src/env/stratego_board.cu:62-82`）对每格用 `PIECE_ENCODING[p.color][p.type]`（`stratego_board.h:37-42`），**仅 visible 时 `tolower`**（74-75）→ 隐藏棋子的 **大写字母就是真类型**。`study/audit_leak.py` 实测（初始状态）：

- `current_board_strs` 中 uppercase 格 = 80（双方 40 个全是 hidden），把字母按 red `C..M/B` / blue `O..Y/N` 映射回类型，与 oracle truth board 对比：**type 80/80、color 80/80 匹配**（`uppercase_matches_truth: true`）。
- 同一 board 送进 `parse_board_string_pov(board, player)`：对 80 个 uppercase hidden 格，`visible_type` **全为 -1**（`parse_board_string_pov_ignores_uppercase: true`）。即 helper 是 leak-safe 的；且 agent loop 根本不调用它。

### 2.4 其它 truth 泄漏面（可达，但未被非 oracle 代码读取）

`study/audit_leak.py` 在 real env 上实测可访问（`truth_surfaces_accessible_from_raw_env` in leak_audit.json）：

| 字段 | 形状/内容 | 泄漏什么 |
|---|---|---|
| `current_board_strs` | list[str]; 200 字符 | uppercase 字母 = 隐藏真类型（上节 80/80） |
| `current_piece_type_onehot` | `[1,10,10,14]` | 全棋盘真类型 one-hot |
| `current_unknown_piece_type_onehot` | `[1,40,14]` | 隐藏敌方真类型 |
| `current_zero_boards` / `current_zero_board_strs` / `current_zero_arrangements` | 1920 bytes / strs / tuple | 初始 80 子真类型（含对方 setup） |
| `snapshot_state(step).boards` | `[1,1920]` bytes（低 4 bit = type） | 全部真类型；oracle 用这条 |
| `env.conf.initial_arrangements` | `(list, list)` 各 1 条 | 双方 setup（实测 matches_p0_setup=true / p1=true）→ 直接读可作弊 openbook |
| `env.env.get_board_tensor(step)` / `board_history` / `snapshot_env_history` | — | 同类真值 |

**注意**：这些都在 agent 拿到的**同一个 raw env** 上可直接 `getattr` 到（§3.4.1 的信任边界 warning）。

### 2.5 其它动态证据

- `sys.addaudithook` 记录：`generic.act` 期间 **打开 0 个文件**（`files_opened_by_generic_act: []`）→ 不读 arrangement 池。
- 把 `study.agents.heuristic.load_arrangement_strings` monkeypatch 成抛异常后，`HeuristicAgent(mode="generic")` 构造 + act 仍成功 → generic 不通过该 loader 读池。
- **把 infostate 的 0..42、120..130 之外的通道全部清零**（`SanitizedEnv`）后：generic/openbook 的动作与真实 env 完全一致（generic 721→721、openbook 521→521，`equal: true`）→ 决策只依赖白名单通道。
- openbook 在 10 个状态上的 belief source 全为 `"openbook"`，`n_kept=1`（在 final pair 0 的 EMA setup 上，约束已经把候选收敛到唯一一条——符合「池内 setup + 公开约束」的设定）；无 static fallback。
- `audit_leak.py` 退出码 0。

---

## 3. oracle / 公平性审计（b, c）

### 3.1 oracle 的隔离

- `oracle.py:111-144`：`read_truth_board_bytes` 走 `env.env.get_board_tensor(step)`（fallback `env.current_state.boards`）→ `snapshot_state(step).boards`；`OracleAgent.act`（185-208）使用 `oracle_opponent_probs` 的真值 one-hot。
- `HeuristicAgent` 的 oracle 分支：`if self.mode == "oracle": truths = self._read_oracle_truth(...)`（1254-1255），且 `_belief_for_state` 只在 `mode=="oracle" and truth is not None` 时用真值（1220-1221）；否则 generic/openbook。
- `run_eval.build_agent`（35-58）：`key in ("llm_generic","llm_openbook","llm_oracle")` → `HeuristicAgent(mode=key.split("_",1)[1])`；`oracle_greedy` → `OracleAgent`；其他 key 无 oracle。`run_eval` 里没有其它 oracle 入口。
- final 结果中：`llm_oracle*` 文件的 `agent` 字段一律 = `llm_heuristic_oracle`（60/60）；没有任何非 oracle 条件出现该 agent 或 `oracle` 名字。`final_design.json` role 明确写 "*upper-bound ablation; same heuristic + true hidden types (not a legitimate agent)*"。
- **但**自动生成的 `final_report.md`/`final_main_report.md` **没有**上界/作弊标注（表里只有 `llm_heuristic_oracle vs ataraxos_ema_policy` 一行；`Overall pooled` 也把它算进去）。→ 见 §3.4.2：最终撰文必须单列 oracle、写「非合法上界」。
- 数值上 oracle 7W-53L（0.117）并没有超过 openbook 7W-2D-51L（0.133）；两者差 p=0.84 → 不是严重问题，但不能因为这个就把它当普通条件。

### 3.2 公平性：相同条件、配对、种子

- **同一场景/同一对手/同一 env 配置**：6 条件全部用 `experiments/scenarios/final.json`；对手都是 `AtaraxosPolicyAgent`（EMA `model42400.pthm`，`eval_mode`，Categorical sampling，float32，no search；arena.py:85-118）；env = `load_env(EMA_POLICY_PATH, num_envs=1, max_num_moves=4000, quiet=2)`（370-374）→ full_info=0, move_memory=86, max moves 4000, between-attacks 200。全部条件走同一个 `play_game`。
- **duplicate-pair + 换色**：每 pair 两局：color 0：challenger 用 `arr_challenger` 执 P0；color 1：challenger 用 `arr_challenger` 执 P1，opponent 用 `arr_opponent`（arena.py:331-342）；360 条记录的 `p0_setup/p1_setup/setup_*` 全部与 final.json 对上（audit_repro 验证 0 error）。
- **每局种子**：`seed = (scenario_seed + 7919*pair_id + 1009*color + 17) % (2**32-1)`（arena.py:344）。360/360 条记录的 `seed` 与公式一致（audit_repro 验证）。同 pair 两个色 seed 不同 → 独立 RNG。
- **候选不直接拿到 seed / pair_id / 对手 setup**：`run_eval.cmd_run` 先读 scenario→再 `build_agent(args.agent)`（93；无 scenario 参数）与 `build_agent("ataraxos")`（97）；`play_game` 的 agent 接口只有 `act(env)`。**但**：进程内 `torch.initial_seed()` 可读派生 seed（无法反推 64-bit scenario_seed，因只保留 mod 2^32-1 的同余类，且需要 pair_id）；且 raw env 的 truth surfaces + 本地 fs 可读（trust boundary，见 §4.1）。
- **非法动作处理**：`play_game` 先检查 `0<=ai<1800` 与 mask（228-234），非法/异常 → 返回 outcome=-1 的 error 记录并 `run_duplicate_pairs` 抛 RuntimeError 终止（361）；**不静默计入**。final 360 条 error=0、termination 无 error。
- **sharding**：`run_final_main.sh` 起 6 个进程（3 agent × 2 shard，0-14 / 15-29）；baselines 同样 2 shard。audit_repro：每条件 pair_ids 恰为 0..29 且每个 pair 两色，共 60；两 shard 不重叠；meta `pairs_requested` 与文件 pair_ids 一致。0 重复 game_id。
- **resume 逻辑**：`run_duplicate_pairs` 按 `error is None` 计数、`complete={count>=2}` 跳过；部分完成时按 `game_id` 跳过已有；`--no-resume` 才清空。final 全部文件从 0 建立、无中途重跑痕迹（文件 line 数全程单调；无重复/缺 pair）。⚠ 代码无 run_id/seed 复核，若旧文件混入会被当作既有结果 —— 本次 final 文件是新建文件且 audit_repro 的 seed/setup 全部通过，未发生。
- **共同随机数声明**：同 seed 只保证每个 (pair,color) 的随机流起点相同；不同 agent 的 state 轨迹不同 → opponent 的采样序列不可能对齐。真正有效的配对是「同一 scenario pair」，统计上用 pair-cluster 配对（`build_comparisons` 按 pair_id 对齐，30/30 setup match）→ 这一点是成立的；建议 final_design 的 `common_random_numbers` 表述改为「same per-(pair,color) seed; paired by shared setup pair」。

### 3.3 计划 vs 实际（逐项）

| PROTOCOL §3 | final 实际 | 说明 |
|---|---|---|
| S0 smoke | `results/dev/smoke_ataraxos_vs_random.jsonl` 1 pair | 有 |
| S1 random vs Ataraxos ~20 对 | final `random_vs_ataraxos` **30 对** | 扩样，可接受 |
| S2 llm_generic ~30–50 对 | **30 对** | OK |
| S3 llm_openbook 相同场景 | **30 对** | OK |
| S4 oracle 10–20 对 | **30 对** | 超原计划，需说明 |
| S5 llm_generic vs random 10–20 对 | final `llm_generic_vs_random` **30 对**（`run_final_baselines.sh` 追加） | 原 PROTOCOL 有 S5；final_design.json 未列它 |
| — | final 新增 `greedy_vs_ataraxos` 30 对 | 不在 PROTOCOL，但 final_design 有 |
| PROTOCOL §5 冻结记录 | **仍为「待填」** | 需改填 freeze_manifest/final_design 或删 |
| `final_design.json` conditions | 列 5 条件（不含 `llm_generic_vs_random`），实际 6 条件 | 需说明追加 |

### 3.4 公平性 warning 清单（写最终报告时必须注意）

1. **信任边界不是强制隔离**（最重要）：`arena.play_game` 传 raw `Stratego` env 给 agent（arena.py:219），而它暴露 `snapshot_state().boards`、`current_board_strs`（大写真类型）、`current_piece_type_onehot`、`env.conf.initial_arrangements` 等（§2.4）；agent 代码还能读本地文件。**本次通过是因为源代码审计 + 动态 trace 证明未用**，不是架构层面禁止。建议在报告里写「information access enforced by code audit, not sandbox」；未来可包一层 whitelist proxy。
2. **oracle 的标注 / 汇总**：autogenerated `final_report.md` 未标 upper-bound；`Overall (pooled)` 混入 oracle 和不同 opponent（`Overall` score 0.212 无意义）。最终撰文须把 oracle 单列、注明 "cheating / not a legitimate agent"，并把 Overall 行弱化或删除；主结论只对「llm_generic/openbook/greedy/random vs Ataraxos」成立。**注**：oracle 只有 7W-53L（0.117），与 openbook 7W-2D-51L（0.133）无显著差（p=0.84），不要写成 "oracle 上界显示了什么大突破"。
3. **冻结顺序**：`arena.py` mtime 16:08:40.828 > final.json created_at 16:08:28；diff 只有 `seed = ... % (2**32 - 1)` 这一行（+注释；`-D` 旧代码会用 64-bit seed 调 `np.random.seed` → ValueError；fix 后 `final_design.json` notes 自称已披露）。`freeze_manifest.json` created 16:08:41 的 hash 与当前全部文件一致（14/14 文件 + 2/2 权重 `sha256_ok`）；candidate 文件（heuristic 16:06:31、baselines 15:57:44、oracle 15:53:19…）均早于 final.json。→ 写报告要按实情：**manifest 是 fix 之后重算的**，不能引用作「final.json 前已完全冻结」的唯一证据。
4. **PROTOCOL 一致性**：§5 未填；S4/S5 样本数、新增 greedy、新增 llm_generic_vs_random 都与 PROTOCOL 原文不一致 → 在最终报告中声明为「对 internal plan 的 recorded deviations」，别把 PROTOCOL 说成完全 pre-registered。
5. **计时不可比**：6 路并发 + 单 GPU；duration/think 只作描述，不能用来比较各 agent 计算代价；且 6 个 shard 的 wall 时间不是串行协议时间。
6. **T2 openbook 的解读**：openbook 用官方 EMA 的 1000 条 setup 池做 hard-constraint particle filter；这是 **T2 开卷**（协议允许，且评测 setup 同样来自该池），不能当「closed-book 能力」。它确实在部分状态把候选收敛到 1 条（n_kept=1），但这是给定池 + 公开约束的必然结果，不是额外的信息泄漏。只有 `llm_generic` 是 closed-book。另：openbook vs generic 的 p=0.0312 未经多重比较校正（3 个 compare），报告里应说 exploratory。
7. **setup 由 evaluator 抽官方 EMA 池**（双方都是）→ 结论限定「固定 setup 分布下的走子 policy 对比」，不是 LLM 设计布阵；这条 PROTOCOL 已写，最终报告要保留。
8. **非盲/非预注册**：PROTOCOL 开头已声明 exploratory pilot；最终报告保留该限定与「只对 policy-only EMA（no search）而非完整 Ataraxos」。

---

## 4. 可复现性审计（b, d）

### 4.1 冻结清单 / hash

`study/audit_repro.py::audit_freeze`（`study/audit_logs/repro_audit.json` → `freeze`）：

- 14 个 manifest 文件：**`sha256_ok=true`, `size_ok=true` 全部**（含 weights 2 个：`model42400.pthm` 59,145,319 B；`ema_arrangements42400.pkl` 43,020 B）。
- `final_design.scenario_sha256 == sha256(final.json) = 5eb1f88e…` ✅。
- mtime：仅 `study/arena.py` 晚于 final.json（见 §0 warning 3），其余 13 个 plus weights 都在 final.json 之前。
- `freeze_manifest.json` 本身的 sha256 = `3f0cc8c5…`；由 `scripts/freeze_manifest.py` 生成，记录 sha256+size，但**不记录 mtime**（所以 manifest 本身不能证明冻结时序，只能靠文件系统 mtime + final_design notes）。

### 4.2 final 场景重推

`audit_scenario`：

- seed = 17115025433075270886（64 bit，> 2^32）；`seed % (2^32-1) = 2847870426`（用于派生每局 seed）。
- 用 `random.Random(seed).sample(range(1000), 60)` + `ema_arrangements42400.pkl`（pool 1000，两 lists 完全相同 `pool_two_sides_equal=true`）重推 30 pairs：**`rederived_matches_file = true`**（逐 pair 逐字符串完全相等）；pair_id 恰 0..29。
- 60 个 arrangement：60 个不同；每个 40 字符、合法字符、经典 12 类计数 `[1,8,5,4,4,4,3,2,1,1,1,6]`（`all_valid_classic=true`）；无 pair 内相同。
- 场景生成：`scripts/run_final_scenarios.sh` → `python -m study.run_eval make-scenarios --pairs 30 --out ...final.json`（没传 `--seed` → `run_eval.cmd_make_scenarios` 的 `secrets.randbits(64)`）；log: `env/logs/final_scenario_generation.log`（"wrote ... with 30 pairs; seed=17115025433075270886"）。→ seed 的「不可预测性」只能按代码路径信任，不能独立验证（没有第三方时间戳/commit）。
- created_at 16:08:28；`provenance`: `final_design.json` scenario_sha256 与实际一致。

### 4.3 final 记录完整性 / 一致性（360 条，0 error）

`audit_results`（`repro_audit.json → results`，`--require-complete` 退出码 0，**errors=0, warnings=0**）：

- 6 条件 × 60 = **360 条**（12 文件，各 30）；每条件 **pairs=30, both-color complete=30, pair_ids 0..29**，color 0/1 各 30；**error=0**；无重复 game_id；全部 termination ∈ {wipe_out, flag_capture, battle_timeout}。
- 对 **360/360** 条逐条验证通过：
  - `seed == (scenario_seed + 7919*pair_id + 1009*color + 17) % (2**32-1)`；
  - `game_id == p{pid:04d}_{A|B}`，color 0↔A / 1↔B；
  - `p0_setup/p1_setup` 与 final.json 的 a/b 按 color 对应；`setup_challenger=a, setup_opponent=b`；
  - `outcome == round(reward_pl0 * (+1 if color==0 else -1))`，reward ∈ {-1,0,1}；`plies == len(actions)`；
  - `agent` 字段与文件/条件一致（llm_oracle 文件 → `llm_heuristic_oracle`；generic→llm_generic 等），`opponent` 一致（ataraxos → ataraxos_ema_policy；`llm_generic_vs_random` → random）；`run_id` 以 final_ 开头。
  - 对每个 `*.meta.json`：scenario_seed=final seed；scenario_file; pairs_requested 与文件 pair_ids 一致；agent/opponent/run_id 与文件名一致；started_at 均在 freeze 之后。
- 直接复算的 W/D/L/score 与 `final_report.json` 的 groups 完全一致：

| 条件 | N | W | D | L | score | Wilson 95% CI (W vs non-W) | pair-bootstrap 95% CI |
|---|---:|---:|---:|---:|---:|---|---|
| greedy vs Ataraxos | 60 | 1 | 0 | 59 | 0.017 | [0.003, 0.089] | [0.000, 0.050] |
| llm_generic vs Ataraxos | 60 | 3 | 0 | 57 | 0.050 | [0.017, 0.137] | [0.000, 0.133] |
| **llm_openbook vs Ataraxos** | 60 | 7 | 2 | 51 | **0.133** | [0.058, 0.222] | [0.042, 0.242] |
| llm_heuristic_oracle vs Ataraxos | 60 | 7 | 0 | 53 | 0.117 | [0.058, 0.222] | [0.033, 0.217] |
| random vs Ataraxos | 60 | 0 | 0 | 60 | 0.000 | [0.000, 0.060] | [0.000, 0.000] |
| llm_generic vs random | 60 | 56 | 3 | 1 | 0.958 | [0.841, 0.974] | [0.908, 1.000] |

（前 3 个配对的 paired 比较与报告一致：generic−openbook Δ −0.083, 95% CI [−0.150, −0.025], p₂=0.031；generic−oracle Δ −0.067 [−0.133, −0.017], p₂=0.125；openbook−oracle Δ +0.017 [−0.067, 0.100], p₂=0.844；setup match 30/30。）

### 4.4 分析脚本可复现（与 analyze 一致）

- `study/audit_analysis_final_repro.sh` 用**与 `scripts/analyze_final_all.sh` / `analyze_final_extra.sh` 完全相同的参数**重跑 → `study/audit_logs/final_report_rerun.json` / `final_extra_comparisons_rerun.json`：
  - JSON（去掉 `meta.generated_at` 后）**完全相等**：`True`（两份都 = True）；
  - Markdown 去掉「生成时间」行后 **完全相等**：`True`（两份都 = True）。
  - 唯一的差异是 `generated_at`（16:23:40→16:24:38；16:24:17→16:24:41）。
- 同样复跑 dev2 的 analyze（`audit_analysis_repro.sh`）：原始 `experiments/analysis/dev/dev2_report.{md,json}` 与重跑 **byte-identical**（无 timestamp 参数）。
- 确定性：`study/stats.py` 所有随机过程用 `np.random.default_rng(seed)`（305/417/503 行等），`analyze` 默认 `seed=0, n_boot=10000, n_perm=20000`（analyze.py:554, 984-988）；相同输入+seed → 相同结果。
- W/D/L/score 复算与我们独立统计一致（上表）；report 的 meta records_analyzed=360、clusters=180、errors=0 相符。
- 说明：`final_report.md` 的 `总体 Overall` 行 = 全混合（含 oracle、含 vs random 条件），不要作推断用；报告自己已写「仅作描述」。
- `final_main_report`（只 3 个 LLM 条件、180 局）也已验证重跑一致（`audit_logs/final_main_report_rerun.*`）；`final_report` 是全 6 条件版本。

### 4.5 端到端重放（actions 级一致）

`study/audit_replay.py --shortest-per-agent`：从 jsonl record 重建 `build_agent(...)` + `make_eval_env(1)`，用记录中的 `p0_setup/p1_setup/seed/color` 重新 `play_game`，逐项对比：

| 记录 | agent | plies | 重放结果 |
|---|---|---:|---|
| `llm_generic_vs_ataraxos_s0:p0007_B` | llm_generic | 60 | **actions 全等**（first_diff=None），outcome/reward/plies/termination/seed 全等 |
| `llm_openbook_vs_ataraxos_s0:p0006_A` | llm_openbook | 73 | 同上全等 |
| `llm_oracle_vs_ataraxos_s0:p0014_A` | llm_heuristic_oracle | 75 | 同上全等 |

→ 同 seed + 同 setup + 同 agent 代码 ⇒ **逐 action 完全复现**（不是只有统计结果可复现）。`study/audit_logs/replay_audit.json`，退出码 0。

### 4.6 复现边界 / 限制

- 重放验证只覆盖 3 个 LLM 条件的「最短局」各 1 局（60/73/75 plies）；其余 357 局未逐局重放（成本）。所有 360 条记录的一致性检查是全覆盖的。
- 计时字段本身**不可复现也不应比较**（并发 GPU 资源 + 硬件差异）；不要作为可复现量。
- `torch`/cuDNN 等浮点非确定性：本次 3 局重放 actions 全等 → 在本机 + 本环境（torch 2.4.1+cu124，sm_52 PTX JIT，B=1）重放是确定的；换 GPU/驱动/torch 版本需再验证。
- 依赖环境（来自 `env/engine_build.md`）：torch 2.4.1+cu124、numpy 1.26.4、wandb 0.16.1、Python 3.11.9、RTX 2060 6GB；PYTHONPATH=repo root+repos/ataraxos。

---

## 5. 给最终报告的最小修改清单

1. **oracle**：把 `llm_heuristic_oracle` 单列到「上界（作弊，非合法 agent）」小节；写明它读 `snapshot_state().boards` 的真实敌方类型；不要把它放进合法主结果比较/汇总；删/弱化 `Overall pooled` 行（已包含 oracle 与混合 opponent）。
2. **信任边界**：在方法/限制里加一句：「信息权限由源代码审计与动态访问追踪保证（`study/audit_leak.py`），arena 传入的是 raw env，未作 capability 隔离」；列出未使用的 truth surfaces（`board_strs` 大写等）。
3. **冻结顺序**：照实写 `arena.py` 在 final.json 后改过 1 行 seed 归一化（`% 2**32-1`），manifest 为 fix 后重算；candidate 代码早于 final.json；无 final 结果驱动的候选改动。把 `final_design.json` notes 的表述保留。
4. **计划偏差**：补 `PROTOCOL.md` §5，或声明「最终样本与条件以 final_design + final_report 为准（S4/S5 扩样、新增 greedy、新增 llm_generic_vs_random）」。
5. **T2 / 计时 / 非预注册**：openbook 明确 T2（用 EMA setup 池，非 closed-book）；不要拿 duration/think 做效率对比；保持 exploratory、pilot、policy-only EMA (no search) 的限定；多重比较未校正（3 个 compare）请说明。
6. 引用数字时用 `final_report.json` 的 group-level 值，不要用 Overall；如要引用 oracle 对比，注明非合法。

---

## 6. 审计文件索引

| 文件 | 内容 |
|---|---|
| `study/AUDIT.md` | 本报告 |
| `study/audit_leak.py` | 动态 env 属性访问 tracer + board_strs 泄漏演示 + sanitized infostate 等价 + audit hook（无文件读取） |
| `study/audit_leak.sh` | WSL runner |
| `study/audit_logs/leak_audit.json` / `.log` | 31 states × 6 agents 的访问计数、violations={}、泄漏演示结果、openbook n_kept |
| `study/audit_repro.py` | 冻结 hash/mtime、场景重推、360 条记录一致性、条件汇总 |
| `study/audit_repro.sh` | WSL runner |
| `study/audit_logs/repro_audit.json` / `repro_audit_stdout.txt` | 最新完整审计（--require-complete，errors=0, warnings=0） |
| `study/audit_replay.py` / `.sh` | 最短局的 seed→actions 重放 |
| `study/audit_logs/replay_audit.json` / `.log` | 3 局重放全等的结果 |
| `study/audit_analysis_repro.sh` | dev2 analyze 重跑对照 |
| `study/audit_logs/analysis_repro.log`, `dev2_report_rerun.{md,json}` | dev2 JSON/MD byte-identical |
| `study/audit_analysis_final_repro.sh` | final_report / final_extra_comparisons 重跑对照 |
| `study/audit_logs/analysis_final_repro.log`, `final_report_rerun.{md,json}`, `final_extra_comparisons_rerun.{md,json}` | JSON 除 generated_at 外全等；MD 除时间行外全等 |
| `study/audit_logs/repro_audit_partial.json` | 中途记录（可忽略） |
| `env/engine_build.md`, `env/logs/system_info.log` | 引擎编译/环境出处（torch、GPU、CUDA） |

审计未修改任何冻结文件（`study/audit_*` 不在 freeze_manifest 的 FILE_GLOBS 中）；`audit_repro` 在最终结果出现后再次确认 14+2 hash 全部一致。
