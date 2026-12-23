# LLM 手写的无训练程序，能否战胜 Ataraxos？

**对 Nature 2026 Stratego AI 的本机复现与探索性评测**  
日期：2026-12-23 · 工作区：E:/project/双陆棋研究

> **Phase 2 后续研究：** [report_phase2.md](report_phase2.md) — 逐局复盘、损失机制、H1–H7 补丁、2-ply PIMC 搜索、fresh final2 留出集；并修正了本报告 §5.2 的 termination 标签（详见其 §0）。
>
> **Phase 3 后续：** [report_phase3.md](report_phase3.md) — 检验“对手太强/会及时换招”的假说（直接对决 + 机制重放）。

> **Phase 4 理论：** [report_phase4.md](report_phase4.md) — 回到 17 场胜局和 81 次被偷旗的逐局结构：突破链、top2 先失、Miner 资本；并据理论实现 [heuristic_v3.py](study/agents/heuristic_v3.py)。

> **结论先行。** 先纠正一个关键事实：**Ataraxos 下的是 Stratego（西洋陆军棋 / 军棋），不是双陆棋（Backgammon）**。随后，我们在这台 RTX 2060 6GB 笔记本上搭好了官方 Stratego 模拟环境、加载了官方公开的 Ataraxos EMA 策略网络，并让本轮由 LLM 研究规则后写出的无训练启发式程序与它对弈。
>
> 结果：**在本轮条件（对手是 policy-only 的官方 EMA 网络，不是完整 Ataraxos；每条件 60 局）下，LLM 程序远未达到 50% 胜率。** 主条件 `llm_generic` 的 score = **5.0%**（3 胜 0 和 57 负），95% pair-cluster bootstrap CI **[0%, 13.3%]**。加入公开 setup 池的对手建模（`llm_openbook`）后升到 **13.3%**（7 胜 2 和 51 负，CI [4.2%, 24.2%]），仍远低于 50%；即使把真实隐藏棋子类型直接给同一个启发式（`llm_oracle`，作弊上界）也只有 **11.7%**（7 胜 0 和 53 负）。
>
> 同一启发式对随机合法走法的 score 是 **95.8%**（56 胜 3 和 1 负），说明它并不是随机程序。它是 **会下棋的启发式**，但离一个用 1.63 亿局自博弈训练的 RL 策略网络还差一个数量级。**“几百万行规则”本身不是通往胜利的捷径。** 完整限制与“在什么意义上仍然不能说不可能”见第 7、8 节。

---

## 0. 首先纠正：Ataraxos 不是双陆棋

| | 双陆棋 / Backgammon | Stratego / 西洋陆军棋（Ataraxos 的游戏） |
|---|---|---|
| 信息 | 完美信息；随机来自骰子 | **不完全信息**；隐藏的是对手棋子的类型 |
| 棋盘/棋子 | 24 点，15 枚棋子 | 10×10，40 枚棋子/方（1 Flag、6 Bomb、8 Scout 等） |
| 决定胜负 | 概率与期望 | 布阵、探测、信念、虚张声势、搜索 |
| 与 Ataraxos 论文 | **无关** | Nature 2026 论文的对象 |

- 论文：Sokota et al., *Scalable decision-making for games of imperfect information*, **Nature 658, 55–59 (2026)**, DOI [10.1038/s41586-026-11036-y](https://doi.org/10.1038/s41586-026-11036-y)，arXiv [2511.07312](https://arxiv.org/abs/2511.07312)。
- 官方代码：[github.com/AtaraxosAI/stratego](https://github.com/AtaraxosAI/stratego)，项目与 20 局人机棋谱归档：[ataraxosai.github.io](https://ataraxosai.github.io/)。
- 中文里“双陆棋”通常指 Backgammon；“Stratego”常译作“西洋陆军棋/军棋”。**后续全部实验按 Stratego 进行。** 如果你真的想研究 Backgammon，Ataraxos 的论文不适用，需要另立项目——从信息结构上说，它不是“不完全信息博弈”。

更完整的文献审计见 [research/ataraxos_dossier.md](research/ataraxos_dossier.md) 和 [research/methods_dossier.md](research/methods_dossier.md)（两篇均由独立子代理完成，带 80+ URL 与本地证据快照）。

---

## 1. Ataraxos 的一页事实卡

- **人机战绩**：2025-07-08 至 07-27，对四届世界冠军 Pim Niemeijer 的 20 局系列赛，Ataraxos **15 胜 1 负 4 和**，effective win rate = 85%；Pim 事先知道 Ataraxos 不 adapt、可以跨局找其固定策略的弱点。另有 2025 世锦赛现场 40 局 demo，**38 胜 2 负 0 和**（EWR 95%）。
- **训练**：约 **1.63 亿局**自博弈，208B environment steps、8.56M 次 move-net 梯度更新、50B 训练样本；16×H100 一周 + 4×H100 四天，成本 **< $8,000**（按 2025 年价格）；论文称约为 DeepNash 的 1/500 计算量。DeepNash（Science, 2022）用了 1024 个 TPU v3 节点、2–3 个月、约 5.5B 局。二者**没有正式 head-to-head**。
- **网络**：setup net 12.6M 参数、move net 14.7M、belief net 57.1M。测试时 search：belief 网络采样约 1000 个隐藏配置，每个候选动作做 1000 条 depth-40 rollout（之后走 move net），对 value 取均值 q̂，再做一步 update-equivalence 的 tabular policy update（α=0.002, β=0.02）。论文在单张 H100 上约 **1.26 s/move**。
- **论文 Extended Data Table 1 的消融（内部 Elo）**：learned-belief search **2218**；uniform-belief search **2148**；**no search 2095**；200-rollout 约 2169–2189。Elo 是论文内部参考系，不能当棋类人类 Elo。
- **公开了什么**：MIT 许可的官方 repo（commit `92db29e8…`）、move net 当前/EMA 权重 `model42400.pthw/.pthm`（各 59,145,319 B，14,776,323 参数）、setup net `init_model42400.*`、1000 个 setup 的 `arrangements/ema_arrangements42400.pkl`。论文说评测用 EMA → 我们使用 **`model42400.pthm` + `ema_arrangements42400.pkl`**。
- **没公开什么**：**belief 权重未公开**。GitHub issue #1 中作者回复：*“The belief weights we used exceed GitHub's file size limit. It's pretty quick/cheap to train decent belief models so don't have plans for a workaround at the moment.”*（[issue #1](https://github.com/AtaraxosAI/stratego/issues/1)）。没有 belief，搜索用的 `SearchBot` 若传 `belief_model=None` 会直接使用 ground-truth state（作者自己的 warning，等于作弊），不是合法评测。仓库的 `eval_search_*.py` 也非 turnkey（例如 import 不存在的 `pyengine.belief.naive`、`args.search_iterations` 未定义）。

**所以，本轮实测的对手是：官方 EMA move network，按策略分布采样（no search、无 belief、无 setup net 对局中搜索）。** 这是论文的“no-search 2095”档位，**不是** 2218 的完整 Ataraxos。这个差别很重要，后文会反复标注。

---

## 2. 本机模拟环境：搭了什么，验证到了什么

**硬件/系统**：Windows 10 + WSL2 Debian 12；AMD Ryzen 7 4800H（8C/16T）；32GB 内存（WSL 约 15GiB）；**NVIDIA RTX 2060 6GB**（sm_75，桌面占用约 1.2GiB）。官方 README 要求 Linux + CUDA 11.8，所以原生 Windows 不可行；WSL2 是正路。

**构建与依赖（无官方源码 patch）**

- 用 GitHub 镜像取官方 repo（直连/代理较慢），解压到 [repos/ataraxos](repos/ataraxos)，commit `92db29e8ffc323b1b8a2804b5c3f84695d036b05`（zip 内可见）。
- 复用本机已有的 micromamba torch 环境：Python 3.11.9、**PyTorch 2.4.1+cu124**、CUDA 12.4.99、GCC 12.2、pybind11 2.14.0、`_GLIBCXX_USE_CXX11_ABI=False`；补装 `tabulate/typeguard/pynvml/matplotlib/wandb`，把 numpy 固定为 1.26.4（wandb 0.16.1 不支持 numpy 2）。官方 `environment.yml` 是 torch 2.5.1 + CUDA 11.8；我们用的是可用的 2.4.1/cu124 组合，**没有改源码**。
- 编译：`cmake` configure 47 秒 + `ninja -j4` 513 秒（8 分 33 秒）→ 生成 10.4MB 的 `pystratego.cpython-311-x86_64-linux-gnu.so`（build 目录 267MB）。完整记录/日志：[env/engine_build.md](env/engine_build.md)、[env/logs](env/logs)、构建脚本 [scripts/build_ataraxos.sh](scripts/build_ataraxos.sh)。
- **验证**：官方 `tests.test_pretrained_loading.TestPretrainedRLModelOutput.test_pthw_outputs_match` 通过（对 microstratego 参考 logits/value，`atol/rtol=1e-4`）。这说明转换后的网络输出与训练栈一致。又加载 EMA `pthm`，单 env 完成 reset→forward→apply→终局的 smoke；360 局正式评测无异常、无非法动作、0 error。
- **性能**：batch=1 forward 预热后约 **8–12ms**（3 次 run：8.0/10.3/12.2ms；首次 0.7–0.9s 是 PTX JIT/cuBLAS 预热）。我们的 arena 单 env 运行 `torch.cuda.max_memory_allocated()` 约 **173MiB**；6 个并发评测进程总 GPU 占用约 3.8/6GiB。对局平均约 10–13 秒 wall（视对手和局长度；最长 857 plies）。总 360 局约 15 分钟（6 路 OMP_NUM_THREADS=1 并行）。
- **一个构建细节**：官方 CMakeLists 把 `CMAKE_CUDA_FLAGS` 重置，`-DCMAKE_CUDA_ARCHITECTURES=75` 没生效；`cuobjdump` 显示 .so 是 sm_52 cubin + sm_52 PTX，在 sm_75 上靠驱动 PTX JIT 运行。功能/性能已实测 OK；未重编原生 sm_75（可选，需再 ~9 分钟）。细节见 [env/engine_build.md](env/engine_build.md) 第 2.4 节。

**评测软件**：官方 eval 脚本不全、且默认 search 需要未公开 belief 与 >4GB 缓冲；我们写了 [study/arena.py](study/arena.py)（单 env、可审计、写 JSONL 记录、包含 EMA 策略采样与逐局种子）和 [study/run_eval.py](study/run_eval.py)（场景/条件 CLI）。所有数据、日志与 manifest 都在 [experiments](experiments) 下。

**一个关键的信息泄漏（给后来者的警告）**：官方 `current_board_strs`（`BoardString()`）的**大小写不是掩码**：隐藏棋子写成**大写真类型**（如 `L` 就是 Marshal），小写只是“已公开”。所以直接读 `board_strs` 会把隐藏信息读出来。类似地 `current_piece_type_onehot`、`current_unknown_piece_type_onehot`、`current_zero_board_strs` 也是真值。我们的 `generic/openbook` **不读这些字段**；只使用 infostate ch0–42 + ch120–130、unknown counts、piece_ids、legal mask、player。独立审计与运行时/FakeEnv 测试见 [study/AUDIT.md](study/AUDIT.md) 与 [study/tests/test_heuristic.py](study/tests/test_heuristic.py)。

---

## 3. LLM 写出的程序是什么

**作者说明**：本会话的 AI（DeepSeek Harness 里的 agent team）读了论文、规则和方法文献后写出程序；没有调用/蒸馏 Ataraxos 的 move 权重来决定动作，也没有做梯度训练。程序主体是 [study/agents/heuristic.py](study/agents/heuristic.py)：**约 1,126 行 / 55,632 字节**；外加 [baselines.py](study/agents/baselines.py)、[oracle.py](study/agents/oracle.py)、[arena.py](study/arena.py)、[stats.py](study/stats.py) 等评测基础设施。它不是用户说的“几百万行状态机”，而是**一个透明的 1-ply 启发式 + 信念模型 + 对手建模**；理由与局限见后。

### 3.1 三个模式

| 模式 | 数据/信息 | 定位 |
|---|---|---|
| `llm_generic` | 仅公开信息（own types、public marginal、hidden/moved/empty、unknown counts、piece ids、legal mask） | 主条件（T0 闭卷） |
| `llm_openbook` | 同 generic，另用**公开的 1000 个 EMA setup 池**做候选布阵过滤 | T2 对手建模 / 开卷消融 |
| `llm_oracle` | 同一个评分器，但通过 `snapshot_state().boards` 偷看真实隐藏类型 | 信息上界（作弊，仅诊断） |
| `random` / `greedy` | 均匀随机合法动作 / 公共信息 1-ply 贪心 | 地板与基线 |

另跑了一个正对照：`llm_generic vs random`。

### 3.2 启发式怎么打分

对每个合法动作（POV 坐标，官方 1800 动作编码的 `src/dst` 解码已与 `pystratego.util.actions_to_abs_coordinates` 做 1800 项全对照）：

- **攻击 EV**：对目标格的敌方类型后验分布 `p(t)` 求 `Σ p(t)·payoff(a,t)`。规则精确实现了：Spy 仅在**主动攻击** Marshal 时赢（Marshal 攻 Spy 时 Marshal 赢）、Miner 拆 Bomb、Bomb 反杀非 Miner、Flag 被任意攻击即输、同级同归于尽。材料值 `[2.0, 1.5, 3.5, 2.5, 3.5, 4.5, 5.5, 7.0, 9.0, 11.0, 100.0, 3.0]`（SPY..BOMB；Flag=100 使 flag capture 主导）。
- **信息价值**：对隐藏目标的后验熵给小额 premium（λ=0.25/bit）；扣“主动攻击会把自己的类型曝光给对手”的 reveal 成本（λ=0.04×value）。
- **位置/安全/护旗**：朝 flag 后验热图推进（λ=1.2/格）；相邻格有“可能杀死/打平自己”的敌子时给风险折扣（λ=0.5）；邻近己方 Flag 的防守项（λ=0.15）。
- **默认确定性 argmax**；无温度/无随机。也可用 `temperature`、`noise` 但不用于正式结果。

**信念（generic）**：硬约束（动过的隐藏子 ⇒ 非 Flag/Bomb） + 未知类型剩余计数的 IPF 边缘 + 手工“Flag/Bomb 更可能在敌后两排”的弱先验（T0，不读 arrangements）。**openbook**：对 1000 个公开 EMA 布阵做精确硬约束过滤——已揭晓类型、moved 约束、unknown counts 直方图、阵亡类型、`piece_id→initial cell`；剩余候选上取 type 边缘。开发期实测候选集 **1000 → 193 → 21 → 4 → 1**（约第 32 ply 时），即公开 setup 池下，只需一小段公开走子就能锁定大部分隐藏布阵。**oracle**：同一评分器把 hidden posterior 换成真值 one-hot（`llm_oracle` 仅作信息上界，绝不作为合法 agent）。

### 3.3 它的弱点（重要）

- **没有真的搜索**：只有 1-ply 攻击 EV 与一个“邻格可能被杀”的静态威胁项；没有 2–4 ply 跨世界搜索、PIMC、IS-MCTS、rollout，也没有对手走法似然/威胁历史更新。方法调研（[methods_dossier.md](research/methods_dossier.md)）明确建议 2–4 ply，本轮时间不够。
- 信念只做硬约束；没有 Scout 长程威胁、没有反事实的对手模型。
- 默认确定性 argmax，可能被针对（虽然本轮对手固定不 adapt，且每对只打两局）。
- 因为本轮重点是把**统一评测 + 对手建模消融**做出来，所以它更像一个可解释的 baseline，而不是“LLM 能写出的最强程序”。这也意味着本轮结果只能否定“**这个实现**能赢”，不能否定所有未来的 LLM-written 程序。

---

## 4. 评测协议（探索性、内部事前计划）

完整计划见 [study/PROTOCOL.md](study/PROTOCOL.md) 与 [experiments/final_design.json](experiments/final_design.json)。

- **场景**：官方 `ema_arrangements42400.pkl` 的 1000 个 setup 池，按秘密种子无放回抽 30 对（60 个 setup）。每对 (a=challenger setup, b=opponent setup) 打两局：A 局 challenger=P0 用 a、opponent=P1 用 b；B 局 challenger=P1 用 a、opponent=P0 用 b。也就是**同一对布阵换色**。
- **种子**：`experiments/scenarios/final.json` 的 seed = `17115025433075270886`（生成于候选代码冻结之后）；每局 RNG seed = `(seed_base + 7919·pair_id + 1009·color + 17) mod (2^32−1)` 再传给 torch/numpy/python。Ataraxos 的策略采样在同一 pair/color 的所有条件间使用同一 RNG 种子（一种 coupling；不是说跨条件每次抽样都必然逐一相同，因为局面不同）。
- **冻结**：见 [experiments/freeze_manifest.json](experiments/freeze_manifest.json)。候选 `heuristic.py` 的 SHA-256 为 `01e3a528ec577015…f79b9a44`，在生成最终 seed 之前冻结；之后仅做过一次 harness 的 64-bit→uint32 种子归一化修复（在任何 final 对局之前），更新了 `arena.py` 哈希。我们如实说明：这不是第三方预注册，也没做多重比较的确证性控制。
- **规则/引擎**：官方 classic 40-piece，`full_info=False`、`barrage=False`、`move_memory=86`、`max_num_moves=4000`、`max_num_moves_between_attacks=200`、two-square + continuous-chasing 默认开。无 15+3 时钟（仅记录 wall/think time）；每步耗时主要受 Python 启发式计算影响，不是正式赛制。
- **对手**：`AtaraxosPolicyAgent`，官方 EMA `model42400.pthm`，`eval()`，按 policy 的 Categorical 采样（官方 eval 的做法），float32，**no search**。每步只依赖公开 infostate。
- **setup 的公平性**：**双方**都直接使用官方 RL setup 池的布阵；因此这是“固定强 setup 分布下的走子策略对比”，不是“LLM 自己设计布阵”。这实际上**对 LLM 有利**（借用了 RL setup 的布阵），所以不要把结论说成“LLM 在完整游戏上战胜/接近 Ataraxos”。
- **统计**：`score=(W+0.5D)/N`；95% **pair-cluster percentile bootstrap**（10,000 次，重抽整个 pair 的两局）；Wilson CI 仅对“赢 vs 非赢”；0 胜时给 Clopper–Pearson 单侧 95% 上界；pair-level sign-flip 置换检验 H0: score=0.5；三次主要配对比较另给 paired bootstrap 与 sign-flip（未校正 p，探索性）。分析代码 [study/analyze.py](study/analyze.py) 与 [study/stats.py](study/stats.py)，全量输出 [experiments/analysis/final_report.md](experiments/analysis/final_report.md)。
- **样本量**：每个对比 30 对=60 局；360 场最终对局全部完成、无错误、无非法步（360 个唯一 game_id；180 个 pair cluster）。
- **对内部计划的偏差（记录在案）**：PROTOCOL 原计划 oracle 10–20 对、generic-vs-random 10–20 对；最终都扩到 30 对；另新增 greedy-vs-Ataraxos 30 对。实际 6 个条件为 generic / openbook / oracle / random / greedy（均对 Ataraxos）以及 generic-vs-random；`final_design.json` 的 conditions 只列了其中 5 个（未列 generic-vs-random）。这些都是探索性调整，不作为确证性检验；详见 [study/AUDIT.md](study/AUDIT.md) §3.3。

---

## 5. 结果

### 5.1 主表（全部 360 局）

| 条件（challenger vs opponent） | N | W–D–L | score | pair-bootstrap 95% CI | Wilson 95% CI (W vs 非W) | 单侧 p（H0: ≤0.5） |
|---|---:|---:|---:|---|---|---:|
| random vs Ataraxos | 60 | 0–0–60 | 0.000 | [0.000, 0.000] | [0.000, 0.060] | 1.000 |
| greedy vs Ataraxos | 60 | 1–0–59 | 0.017 | [0.000, 0.050] | [0.003, 0.089] | 1.000 |
| **llm_generic vs Ataraxos** | 60 | **3–0–57** | **0.050** | **[0.000, 0.133]** | **[0.017, 0.137]** | 1.000 |
| **llm_openbook vs Ataraxos** | 60 | **7–2–51** | **0.133** | **[0.042, 0.242]** | **[0.058, 0.222]** | 1.000 |
| **llm_oracle vs Ataraxos** | 60 | **7–0–53** | **0.117** | **[0.033, 0.217]** | **[0.058, 0.222]** | 1.000 |
| llm_generic vs random（正对照） | 60 | 56–3–1 | 0.958 | [0.908, 1.000] | [0.841, 0.974] | 0.00005 |

（Ataraxos = `ataraxos_ema_policy`：官方 EMA move net only；`llm_oracle` 是同一启发式偷看真实隐藏类型的作弊上界，不是合法 agent。单侧 p 是 pair-level sign-flip；对 5 个 losing 条件，p=1 表示“完全没有证据支持 >0.5”。0/60 random 的 95% Clopper–Pearson 上界为 4.9%。）

![Final score summary](figures/final_score_summary.png)

![Paired improvements](figures/paired_improvements.png)

### 5.2 读法

- **没有任何条件接近 50%。** 最好的合法条件（openbook）也只有 **13.3% score**，95% CI 上限 24.2%。按“战胜 = 显著 >50%”的预注册式标准，H1 被大幅拒绝——相反，数据在说“challenger 的 score 远低于 50%”。主条件 `llm_generic` 的 95% CI 上限仅 13.3%。
- **对照有效**：同一 `llm_generic` 对随机走法的 score 为 **95.8%**（95% CI [90.8%, 100%]，56 胜 3 和 1 负），说明评测 harness 能产生胜利，程序也绝非随机；它对 Ataraxos 的惨败不是“不会走子”。
- **基线顺序**：random 0% < greedy 1.7% < generic 5.0% < oracle 11.7% ≈ openbook 13.3%。greedy 是仅用公共边际的 1-ply 贪心；它在 60 局里只赢了 1 局。
- **按颜色**：openbook 与 oracle 都在 P0（红/先手，challenger_color=0）得分更高：openbook 5W-1D/30 vs 2W-1D/30，oracle 5W/30 vs 2W/30；generic 则相反（P1 2W，P0 1W）。总体 P0 score=23.1%、P1=19.4%（含对手随机/不同条件，仅描述）。先手/颜色效应存在，但 30 对样本下每层更宽。
- **终局方式（phase-2 重放修正）**：官方 `env.termination_reason` 在 `flag_captured==2`（蓝方/P1 偷旗）时把 flag_capture 记为 wipe_out（`1 & 2 == 0`）。按最后一步是否走到 FLAG 重标后，LLM 三条件为：generic **32 flag_capture / 28 wipe_out**；openbook **31 / 27 / 2 battle_timeout**；oracle **35 / 25**；总 98 flag_capture / 80 wipe_out / 2 battle_timeout。全部 17 场胜利都是 flag capture；80 场 wipe_out 全是败局。对手 81 次偷旗中 **70 次（86.4%）由 MINER 完成**。平均 350–374 plies（约 175–187 步/方）。不是“打光可走子”为主，而是被偷旗/被磨血；详见 `phase2/analysis/loss_diagnostics.md` §1.3。
- **胜局是布置聚集的**：`llm_generic` 只在 pair 7、14 获胜；openbook 在 5 个 pair（6,7,11,14,25）获胜；oracle 在 6 个 pair（7,14,19,20,24,25）获胜。pair 7、14 三个条件都赢，说明有少数有利 setup；不是“普遍能赢”。（每对只有两局，不能把这些当因果结论。）

### 5.3 配对比较（探索性，不是多重比较后的确证）

| 比较（A−B） | Δscore | paired bootstrap 95% CI | sign-flip p（双侧） |
|---|---:|---|---:|
| llm_openbook − llm_generic | **+0.083** | **[+0.025, +0.150]** | 0.031 |
| llm_oracle − llm_generic | +0.067 | [+0.017, +0.133] | 0.125 |
| llm_openbook − llm_oracle | +0.017 | [−0.067, +0.100] | 0.844 |
| llm_generic − greedy | +0.033 | [−0.033, +0.117] | 0.750 |
| llm_openbook − greedy | +0.117 | [+0.033, +0.225] | 0.031 |
| llm_generic − random | +0.050 | [0.000, +0.133] | 0.500 |

- **对手建模确实有一个正面信号**：openbook 把 score 从 5.0% 提到 13.3%，配对差 +8.3pp（bootstrap CI [2.5, 15.0]pp，未校正 p=.031）。但三种主要比较做 Holm 校正后，最小校正 p≈.094，不能称“确证”。更重要的是：13.3% 离 50% 仍差 36.7 个百分点。
- **信息上界**：把真实隐藏类型直接给同一启发式（oracle）是 11.7%，在 30 对上与 openbook 无差异（p=.844）。**至少在这个 1-ply 评分器里，隐藏信息不是主要瓶颈**——即使完美知道对手类型，它也不接近 50%。限制来自评估函数/搜索的浅薄。
- **openbook 的机制**：公开 setup 池 + 观察走子可以把 1000 个候选滤到 1（开发期实际诊断：[openbook_narrowing.json](experiments/analysis/openbook_narrowing.json)）。但这是**对公开评测分布的开卷利用**，不是一般“LLM 会读心”。如果对手用未公开的 setup 分布，这种优势可能消失。

---

## 6. 所以，“有没有可能”？

**对“本轮这个 LLM 手写程序，能否在隐藏信息下战胜 Ataraxos”：没有，也不接近。**

- 最有利的合法条件是 openbook 的 **13.3%**；主条件是 **5.0%**；主条件 95% CI 上界 **13.3%**，openbook 上界 **24.2%**。没有一种解释能把数据变成“在 50% 附近”。
- 这还是**偏袒挑战者的条件**：对手只有 policy net（2095 Elo 档），不是 2218 的完整系统；没有时控；setup 直接借用了官方 RL setup 池（T2，openbook 还读了它）；Ataraxos 不会跨局自适应。
- **即使把隐藏真值交给同一个启发式，它也只有 7/60 胜。** 这说明“只要把对手模型/信念做得更好就能赢”的直觉，在我们的评分器上不成立；先要有一个足够强的行动评估与搜索。
- **与公开文献一致**：Probe、Master of the Flag、Demon of Ignorance、2012 Stratego Evaluator 等最强的经典程序，被 DeepNash 以 97–100% 胜率横扫；Ataraxos 论文也报告对这些 bot 的 97–99/100 胜。它们通常有多年工程、多 ply 搜索和对手建模；DeepNash 和 Ataraxos 又是 5.5B / 163M 局自博弈的 RL。我们本轮 55KB 的 1-ply 启发式赢 3–13%，并不令人意外。

**但这不等于“逻辑上不可能”。** 没有一个定理说“LLM 写出的无训练程序不可能赢”。以下保留意见必须成立：

1. 我们没跑完整 Ataraxos。learned-belief + search 的 2218 档比我们的 2095 档更强，不是更弱。本轮是“对较弱对手也没赢”。
2. 我们没实现 2–4 ply 跨世界搜索 / PIMC / IS-MCTS，也没做 1000 世界采样；一个更强的 LLM-written search agent 不在本轮结论范围内。
3. 我们的 score 只针对“这个启发式 + 这个 setup 分布 + 这 30 对”；样本量只能排除“大幅接近 50%”，不能排除极少数 trick/其他分布。
4. 如果允许 LLM 在循环中**改代码、用对局反馈搜索程序**（program synthesis / funsearch 式），或者允许它写训练/自博弈代码，那已经不是“一次性手写一个静态程序”，也不在本轮结论内。
5. 如果允许训练或者用 Ataraxos 权重作为评估器，那是 T3，不是用户问的“纯程序”。

**关于“几百万行状态机”**：状态空间量级不是靠行数能覆盖的——初始布阵约 `10^33` 种类型配置（论文口径），完整博弈树更大、且带隐藏信息；用规则枚举所有状态的查表在物理上不可行。LLM 的强项是快速生成看似合理的条件分支；但没有好的搜索/评估/学习回路，增加规则数只会增加偏差与不可验证性。真正可能改变局面的是：**有信息集一致性的搜索、对手建模 likelihood、端局精确求解、以及足够大的算力预算**，而不是“行数”。

**如果要继续，最值得做的三件事**：

1. 把公开的 **uniform-belief Ataraxos search**（论文 2148 档）跑起来（修 `pyengine.belief.naive` import；把 SearchBot 的 aux env 去掉；把 `num_envs` 降到 256、depth 10、rollout 200–1000 在 2060 上量速度）。让对手更强，再测我们的 agent——预期只会更难。
2. 在 `llm_generic` 上实现 **2–4 ply 跨世界 PIMC 或 IS-MCTS**（每步 ~0.1–1s）；用 100–1000 个信念粒子；预期能把 5% 提到可测量的两位数，但离 50% 仍有许多步。
3. **对手建模的边界实验**：openbook（用公开 setup 池） vs closed-book，以及用新分布/新种子时的脆弱性；把“公开数据泄漏”与“真正的策略适应”分开报告。

---

## 7. 诚实的限制清单

- **对手降档**：policy-only EMA move net；无 belief + search；无 learned-belief 2218 系统。
- **setup 是 RL 给的**：双方都用官方 setup 池；不是 LLM 布阵。openbook 的“对手 setup 分布已知”是开卷（T2）；generic 的 5% 也不能解释为“LLM 设计了抗 Ataraxos 的布阵”。
- **候选搜索深度 0**：1-ply + 静态相邻威胁；没有 2–4 ply、没有真正的 belief-state search。它不是“LLM 能写的最强”。
- **样本量**：30 对/条件（60 局）；CI 很宽；主条件是探索性、无第三方预注册；不要做“等价于无差异”的强断言。
- **开发看到过 4 对 dev 数据**（seed 20261224；generic 0/8、openbook 1/8、oracle 0/8；generic vs random 8-0），没有据此调权重；最终 30 对是独立种子。但是我们看到了结果，不能声称完全盲。
- **无时控**：没有 15+3、没有计时器；只记录 wall/think；不同机器上不可比；六路并发下每局计时不能当作单机性能估计。
- **置信区间的方法差异**：Wilson 只适合 W/N；score 的 CI 用 pair bootstrap；oracle 比较的 bootstrap CI 与 sign-flip p 方向一致但显著性边缘（we report both）。
- **Ataraxos 采样是随机的**；每局的策略采样种子被复用（common random numbers）以保证配对；但这只控制随机性，不是“deterministic 可复现”的 claim。
- **未与 DeepNash 比较**（无可用代码/无 head-to-head）；未做真人对照；未做 LLM authorship A/B。
- **预训练污染**：本 LLM 可能读过 Ataraxos 论文/方法；它没有 Ataraxos 权重；但无法排除一般性知识污染。
- **独立审计**：见第 9 节；我们对自己的公平性判断不是独立第三方，审计也是另一个同模型子代理，不是人类审稿人。
- **公平性基础设施限制**：官方 raw env 仍在同一个 Python 对象里暴露 `snapshot_state().boards`、`current_board_strs`、`current_piece_type_onehot`、`env.conf.initial_arrangements` 等真值；我们没有进程级隔离，公平性依赖源码审计、访问 tracer 与 FakeEnv 测试。审计的 31 个状态 × 6 agent 追踪显示 generic/openbook 只读 5 个白名单字段、0 违规、0 非法动作；`oracle` 才读 `snapshot_state`。
- **结果报告偏差**：`study/analyze.py` 的自动主表包含 pooled Overall（混入 oracle 与不同对手）以及未标注 oracle 的组名；本报告的主表是手工重排的，**不要引用自动报告的 Overall 行**。oracle 条件在 JSON 中 agent 字段为 `llm_heuristic_oracle`（run_id 是 `final_llm_oracle…`）；只有它是上界，不能当合法结果。

---

## 8. 交付物与复现

**主要文件**

- [deliverables.zip](deliverables.zip) — 小文件打包（报告+代码+结果+图；不含官方 repo 全量与论文快照）
- [report.md](report.md)（本文）
- [research/ataraxos_dossier.md](research/ataraxos_dossier.md) — 论文、权重、issue、复现路线
- [research/methods_dossier.md](research/methods_dossier.md) — 规则、强基线、LLM 策略/评测协议综述
- [study/PROTOCOL.md](study/PROTOCOL.md) — 事前实验计划
- [study/agents/heuristic.py](study/agents/heuristic.py) — LLM-authored 启发式（generic/openbook/oracle）
- [study/arena.py](study/arena.py)、[study/run_eval.py](study/run_eval.py)、[study/stats.py](study/stats.py)、[study/analyze.py](study/analyze.py)
- [experiments/final_design.json](experiments/final_design.json)、[experiments/freeze_manifest.json](experiments/freeze_manifest.json)、[experiments/scenarios/final.json](experiments/scenarios/final.json)
- [experiments/analysis/final_report.md](experiments/analysis/final_report.md)（完整统计表）· [final_report.json](experiments/analysis/final_report.json) · [final_summary.csv](experiments/analysis/final_summary.csv)
- [experiments/results/final/SHA256SUMS.txt](experiments/results/final/SHA256SUMS.txt) — 12 个最终 JSONL 的 SHA-256
- [figures/final_score_summary.png](figures/final_score_summary.png)、[figures/paired_improvements.png](figures/paired_improvements.png)
- [env/engine_build.md](env/engine_build.md)、[env/logs](env/logs)、[env/run_smoke_test.sh](env/run_smoke_test.sh)
- [study/AUDIT.md](study/AUDIT.md) — 独立泄漏/可复现性审计

**关键哈希**（完整列表：`experiments/freeze_manifest.json`）

- candidate `study/agents/heuristic.py`: `01e3a528ec577015957be7d64c3cab3033cb5c0e96c2813a7b60a343f79b9a44`
- scenario `final.json`: `5eb1f88ead230b2c47d6ec117601692d784f60ba0c070b64b97fb5302db966c8`
- seed: `17115025433075270886`

**最短复现步骤（假设本机 WSL 环境/绝对路径未变）**

```bash
# in Windows
wsl -- bash /mnt/e/project/双陆棋研究/scripts/build_ataraxos.sh          # ~9 min; 已构建可跳过
wsl -- bash /mnt/e/project/双陆棋研究/scripts/run_final_main.sh           # 180 games, ~7 min
wsl -- bash /mnt/e/project/双陆棋研究/scripts/run_final_baselines.sh      # 180 games, ~6 min
wsl -- bash /mnt/e/project/双陆棋研究/scripts/analyze_final_all.sh        # stats
```

脚本内固定了工作区路径和本机 micromamba torch 路径；换机器需要改。重建环境、依赖、可能踩的坑见 [env/engine_build.md](env/engine_build.md)；本次还额外补装/inspect 细节见 [study/README.md](study/README.md)。

**验证是什么、不是什么**：官方 pretrained loading 单测通过；360 局无 error/非法步；统计与审计脚本可重跑。不是“复现 Nature 的 85% EWR”，也不是“完整 Ataraxos 的 benchmark”。

---

## 9. 独立审计（公平性/泄漏）与结果复核

- 另一个子代理（engine-builder）在最终结果生成后，独立重跑了 `study/analyze.py` 并对照结果；它检查了 `heuristic.py` 的 AST、源码与运行时属性访问，确认 `generic/openbook` 不读取 `board_strs` 大写、`current_piece_type_onehot`、`current_unknown_piece_type_onehot`、`snapshot_state`、`get_board_tensor` 等真值；`oracle` 仅存在于 oracle 条件。
- **访问追踪**：真实 env 上 31 个状态 × 6 agent 的属性访问 tracer：generic/openbook 只碰 5 个白名单字段（`current_infostate_tensor / current_legal_action_mask / current_piece_ids / current_unknown_piece_counts / current_player`），0 违规、0 非法动作；greedy 2 个；oracle 才多出 `current_step + snapshot_state`。清掉非白名单 infostate 通道后动作不变（721→721，521→521）；generic act 打开 0 个文件；破坏 arrangement loader 后仍工作。`parse_board_string_pov` 对 80 个大写格全返回 -1。`board_strs` 大写确为真类型（80/80 与 truth 一致），但 heuristic 从不调用它。
- **数据完整性复核**：360 = 6 条件 × 60，0 error；每条件 30 pair × 2 色完整；360/360 的 seed、setup、outcome、plies 全部一致；seed 重推 30 对与 final.json 一致；shard 不重叠；3 个 LLM 条件各最短 1 局从头重放 actions 全等（generic 60、openbook 73、oracle 75 plies）。`final_report` / `final_extra_comparisons` 用同参重跑，JSON 除 generated_at 外全等、MD 除时间行全等；W/D/L/score 独立复算一致。
- **审计发现的警告（都已写进本报告）**：① 自动报告 Overall pooled 混入 oracle/不同 opponent，不能引用；② `arena.py` 的 seed 归一化修复发生在 final.json 之后、任何 final 对局之前，manifest 是后重算的（candidate 文件都早于 final.json）；③ PROTOCOL 第 5 节的“待填”没有回填；④ 30 对 oracle 比原计划 10–20 对多，新增了 greedy 与 llm_generic_vs_random，final_design 的 conditions 列表未完全同步这些追加；⑤ 6 路并发的 wall/think timing 不能当性能基准。
- 详见 [study/AUDIT.md](study/AUDIT.md) 与 [study/audit_logs](study/audit_logs)。

---

## 10. 主要来源（可点击）

- Nature 论文：[doi:10.1038/s41586-026-11036-y](https://doi.org/10.1038/s41586-026-11036-y) · [arXiv:2511.07312](https://arxiv.org/abs/2511.07312) · [PMC13626944](https://pmc.ncbi.nlm.nih.gov/articles/PMC13626944/)
- 官方代码/权重：[AtaraxosAI/stratego](https://github.com/AtaraxosAI/stratego) · [pretrained/final_run](https://github.com/AtaraxosAI/stratego/tree/master/pretrained/final_run) · [issue #1: belief weights](https://github.com/AtaraxosAI/stratego/issues/1)
- 项目/人机赛：[ataraxosai.github.io](https://ataraxosai.github.io/) · [games.json](https://ataraxosai.github.io/assets/games.json)
- DeepNash：[Science 378:990–996](https://doi.org/10.1126/science.add4679) · [arXiv:2206.15378](https://arxiv.org/abs/2206.15378)
- 规则：[ISF Game Rules](https://isfstratego.kleier.net/docs/rulreg/isfgamerules.pdf)；完整引用清单见 [research/methods_dossier.md](research/methods_dossier.md) 附录 A
- 证据快照与 SHA-256：[research/sources/evidence_manifest.json](research/sources/evidence_manifest.json)

> **一句话回答**：Ataraxos 是 Stratego 的 RL 系统，不是双陆棋；我已在本地搭好它的公开 policy 网络与官方引擎，并实测了由本会话 LLM 研究后写出的无训练启发式。**它打不过 Ataraxos（最好的合法条件 score 13.3%，主条件 5.0%）；对手建模有可测的小幅帮助，但即使把隐藏真值直接给它也还只有 11.7%。** 这不构成“不可能定理”，但“多写几百万行规则”不是缩小这个差距的可行路线。
