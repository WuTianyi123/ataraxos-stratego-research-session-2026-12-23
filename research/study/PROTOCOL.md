# 事前实验计划 v1（2026-12-23）

> 状态：这是**内部事前分析计划**，写于本轮对局结果产生之前；没有第三方预注册或封存。最终报告会把本轮称为“探索性 pilot / 可复现基准”，而不是确证性试验。代码与计划在生成最终测试场景种子前冻结并记录 SHA-256。

## 0. 纠正与问题重述

- Ataraxos 不是双陆棋（backgammon），是 **Stratego（西洋陆军棋 / 军棋）** 的 AI（Sokota et al., Nature 658:55–59, 2026）。双陆棋是完美信息随机游戏，不符合“不完全信息”的描述。本研究的对象因此是 Stratego。
- 研究问题：**在本地算力和有限研究时间内，一个由前沿 LLM 研究规则后写出的、不加载任何 RL 权重的程序，能否在隐藏信息下战胜 Ataraxos？**
- 可操作化（本机可实际测量的最强条件）：对手使用官方公开的 `pretrained/final_run/model42400.pthm`（EMA move network），**仅 policy（no search）**，对应论文 Extended Data Table 1 的 no-search 2095 Elo 档位，而不是 learned-belief + search 的 2218 Elo 完整系统。完整 Ataraxos 的 57.1M belief 权重未公开、search 需要在 H100 上约 1.26 s/move（本机 2060 无法满配）。因此结论限定为“对官方 EMA policy 网络”；不冒充战胜完整系统。若时间允许，additional uniform-belief search 仅作探索。

## 1. 条件（Conditions）

| 代号 | 说明 | 信息权限 |
|---|---|---|
| `random` | 从合法动作 uniform 随机 | 仅合法 mask |
| `greedy` | 只用公开观测的 1-ply 贪心材料/攻击 EV 基线 | 公开观测 |
| `llm_generic` | 本轮 LLM 写的训练-free 启发式 agent：规则约束信念 + 攻击 EV + flag hunting + 战术安全 + (若实现) 浅层搜索；**不看** arrangements 文件 | 公开观测 |
| `llm_openbook` | 同一 agent，用官方公开的 1000 个 EMA setup 池作为先验 / 粒子支持集（T2，开卷） | 公开观测 + setup 池 |
| `oracle` | 同一评分/搜索 scaffold 偷看真实敌方类型；仅作上界，不公平 | 全状态 |

- 所有 agent 都只能返回 `env.current_legal_action_mask` 内的动作。判罚：非法动作或异常 = 该局 challenger 负。实际运行对非法动作直接报错终止，不静默计入。
- 候选 agent **不加载任何神经网络权重、不做梯度训练**；只用手写规则、概率、启发式和可选的公开 setup 池。
- setup 由 evaluator 控制：双方都从官方 `ema_arrangements42400.pkl` 的 1000 个 setup 中按协议抽取。因此本实验是“**固定 setup 分布下的走子 policy 对比**”，不是 LLM 自己设计布阵的结论。该 setup 池来自 RL setup net，属于 T2 公开数据。对 `llm_generic` 来说，自己的 setup 可见（自己的棋子类型通过 infostate 可见），但不读取 setup 池文件。

## 2. 对局协议

1. 引擎：官方 `AtaraxosAI/stratego` 的 C++/CUDA 环境（classic 40-piece，`full_info=False`，`barrage=False`，`move_memory=86`，`max_num_moves=4000`，`max_num_moves_between_attacks=200`，two-square 与 continuous-chasing 规则默认开启）。
2. 对手：`AtaraxosPolicyAgent`，EMA `model42400.pthm`，`eval()`，按 policy 的 Categorical 分布采样（官方 eval 行为），float32，no search。
3. 场景：最终场景种子在候选代码冻结后以 `secrets.randbits(64)` 生成并写入 manifest。`make_pairs(n_pairs, seed)` 从 1000 个 EMA setup 中无放回抽 2n 个，连续两两成对。
4. 每个 pair (a=challenger 的 setup, b=opponent 的 setup) 打两局：
   - A 局：challenger 执 P0，用 a；opponent 执 P1，用 b；
   - B 局：challenger 执 P1，用 a；opponent 执 P0，用 b。
   两局 re-use 同一对 setup 但交换颜色。
5. 对局 RNG：每局用 hash/固定公式从 (seed, pair_id, color) 派生种子，设置 torch/numpy/python RNG；不向候选 agent 暴露场景种子或对手 setup。
6. 对局长度上限：`max_num_moves=4000`，自然终局或规则和棋（无合法走法、连续 200 手无战斗、达到 4000 手等）按引擎 reward。无 15+3 时钟；记录每一步的 wall-clock / think time。
7. 主指标：`score = (W + 0.5 D) / N`（challenger 视角）；同时报 W/D/L、按颜色拆分、终局原因和平均手数。
8. 统计：pair 为 cluster 的 percentile bootstrap 95% CI（10,000 次）；W vs 非 W 的 Wilson CI；0 胜时报告单侧 95% Clopper–Pearson 上界（1−0.05^(1/n)）。不把 2n 局当独立样本做朴素二项检验。
9. 不根据中期显著性提前停止；按预定的场景数跑完；最终若时间不足，如实报完成的对局数与未完成场景。

## 3. 计划的对局族（最终报告全部呈现，包括失败）

- S0 引擎 smoke：1–2 局随机/模型混合，确认能跑、动作合法、reward 正确。
- S1 校准：`random` vs Ataraxos，约 20 对；确认对手不是摆设，并测每局耗时。
- S2 主实验：`llm_generic` vs Ataraxos，约 30–50 对；主结果。
- S3 消融/开卷：`llm_openbook` vs Ataraxos，相同场景集；探索 setup 池先验的价值。
- S4 上界：`oracle` vs Ataraxos，较小样本（10–20 对）；若 oracle 也不胜，说明“隐藏信息模型不行”不是主要瓶颈。
- S5 能力对照：`llm_generic` vs `random`（10–20 对）以确认启发式不是随机水平。

## 4. 关键局限（写在前面）

- 非完整 Ataraxos；只见 policy-only 网络。
- 样本量较小（探索性），置信区间会宽；不能排除小效应。
- 未实现（或仅实现部分）2–4 ply 搜索 / 完整粒子滤波；若无，则结论限定在“本实现 + 本预算”。
- 使用官方 setup 池、且 setup 分布由 RL setup net 固定；不是 LLM 设计布阵的评测。
- 本会话的 LLM 作者已读过公开论文/方法调研；不是独立盲审；无人类作者对照。
- 结果只针对本地复现协议（无时控、policy-only、固定分布），不可外推到 15+3 的 20 局人类赛或完整 Ataraxos。

## 5. 冻结记录

- 待填：候选代码与协议的 SHA-256、场景种子来源与 manifest 路径、实际完成的 pair 数。