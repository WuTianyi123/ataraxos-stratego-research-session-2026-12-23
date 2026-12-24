# Phase 6：把 Ataraxos value head 蒸馏回程序——离线成功、在线仅部分迁移，以及理论特征分析

**日期：** 2026-12-23（初版）/ 2026-12-24（Q 数据集决策指标更新）  

**Phase 7 后续（候选 Q 排序蒸馏）：** [`../phase7/REPORT.md`](../phase7/REPORT.md) — 在同一 166 维特征/线性容量下，把损失换成 pairwise ranking；CV 上候选 Q MSE 变差、pairwise_all 显著优于 Q-MSE，相对状态价值 theory 点估计更好但 20 局 CV 未显著；在线 holdout ranking 0.217 vs theory 0.308（p=0.217），未改善。

**工作区：** `/home/wtyopenclaw/project/西洋陆军棋研究/work/root`  
**前作：** Phase 5（`../phase5/REPORT.md`；value head 用于 afterstate 搜索的教师条件）  
**新实验环境：** 同一套官方 Ataraxos 引擎（RTX 3080，torch 2.5.1+cu124，CUDA 12.4.99，EMA `model42400.pthm`）。

> **一句话结论：** 公开的 Ataraxos value head 的**状态价值**可以被一个小程序高度蒸馏：在 dev 上，166 维理论线性模型对教师价值的 R²=0.876、对实际胜负 AUC=0.948（教师 0.959），24 维“微型理论”模型 AUC=0.936，一个 41 万参数的小 MLP 达到 R²=0.935/AUC=0.950。**但是**，把这些状态价值程序放回 Phase 5 的 afterstate 搜索后，它们只部分复现教师（value head）的在线收益：holdout30 上理论线性 0.308 vs v1 openbook 0.192（+0.117，95% CI [0.000, 0.233]，p=0.087；dev+holdout 合并 40 对 +0.094，p=0.116，不显著），MLP 在 dev 上只有 0.025；教师 value head 是 0.583。**Q 数据集（3,836 个教师决策）直接测决策指标：theory top1=0.298、mean regret=0.0105、在线 0.308；MLP top1=0.220、regret=0.0130、在线 0.025——尽管 MLP 的状态 R²/AUC 更高。离线状态价值拟合不是搜索叶子评估的正确目标；真正缺的是对候选 afterstate 的局部 Q 值/排序，而不是状态价值的绝对值。**

![offline models](figures/offline_models.png)

---

## 0. 这次做了什么

- 重放 Phase 1 的 180 局（generic/openbook/oracle 各 60 局），收集 **65,310 个状态**（双方视角）：
  - 每个状态有 1,486 个**公开信息特征**（material、类型计数、top-2、miner/bomb、旗防、旗攻、威胁、mobility/attack、history、spatial maps）。
  - 标签是当前行动方视角的 **official value head 期望分数**（不是隐藏真值），以及实际胜负（用于 AUC）。
- 另收 **80 局 dev10**（generic/openbook/value_generic/value_openbook 各 20 局，28,292 个状态）作为外部验证；holdout30 仍保留为最终测试。
- 训练两类可部署程序（部署时不调用 Ataraxos 价值网络）：
  1. 线性 Ridge 程序：全特征、theory-only（166 维）、core（53 维）、ultra（24 维）、material（86 维）；
  2. 小 MLP（1486 维 → 256 → 128 → 1，约 41 万参数）。
- 把程序接入 Phase 5 的 `ValueSearchAgent`（top-K=12、W=8、openbook 信念），在 dev10 和 holdout30 上做在线评测。
- 在教师 value-head agent 的 dev10 20 局上收集 **3,836 个决策**的 top-K 候选 Q 数据集：候选动作、教师 Q、6 个蒸馏模型在同一批候选/世界上的预测；用 top1 agreement、decision regret、within-decision Q R²、captured gain 等决策指标评估。
- 分析 value head 的**355 个官方 board-state 通道**（threatened/evaded/actively_adj/deathstatus/protected 等），讨论它们与理论特征的关系。

---

## 1. 数据与特征

### 1.1 数据

| 数据集 | 对局 | 状态数 | 用途 |
|---|---:|---:|---|
| Phase 1 final（generic/openbook/oracle） | 180 | 65,310 | 训练（80%）/ phase-1 内部验证（20%，按 game 划分） |
| dev10（generic/openbook/value_generic/value_openbook） | 80 | 28,292 | 外部验证；模型选择 |
| holdout30 | 30 pairs / 60 games | — | 最终在线测试 |

每个状态在**当前行动方**的视角下取特征；因为是对手/我方交替，训练集同时包含两类玩家视角。标签 `y_value` 是 value head 的 `0.5·P(draw)+P(win)`；`y_outcome` 是该当前玩家视角的实际胜负。

**信息边界：** 特征只使用 `PublicState`（己方棋子类型、公开可见的敌方棋子、hidden mask、unknown counts、moved flags、合法动作、公开 move counters）。不使用敌方 hidden types。训练标签来自公开 value head（model access），但部署的程序不加载该网络。

### 1.2 理论特征组

| 组 | 内容 | 设计依据 |
|---|---|---|
| `material` / `*_counts` | 双方各类型计数、可见/未知数量、material 差、棋子上数 | 物质与棋子经济 |
| `top2` | GENERAL/MARSHAL 已知/未知个数、top2 差、Major+ 数 | Phase 4 的 top-2 观察 |
| `miner_bomb` | MINER/BOMB/SPY/SCOUT 计数 | Phase 4 的“MINER 资本” |
| `flag_defense` | 己旗邻格炸弹/可动子/敌可见/敌 hidden、距旗 ≤2/≤3 守卫、敌可见 MINER 距离、旗列、旗威胁 | 旗防是 Phase 2–4 的核心失败机制 |
| `flag_offense` | 对手后-rank hidden/unmoved、己方进入对方半场、Major+/MINER 距对方后-rank 距离、后-rank within-3/4 | 取旗需要突破链/拆弹 |
| `threat` | 基于 uniform hidden-count 先验的相邻 killer 概率、己方 Major+/top-2 的威胁值、旗威胁 | 1-ply safety 的推广 |
| `mobility_attack` | 合法动作数、攻击数、可见/隐藏攻击、最佳 material attack payoff、可见胜攻击 | “会下棋”的 tactical opportunity |
| `history` | moved/unmoved、opp hidden moved/unmoved、own hidden value、ply、moves-since-attack | 信息与节奏 |
| `row_counts` / `spatial_*` | 每行占用、己方/敌方 value map、bomb/miner/high/flag maps、hidden/moved maps | 空间位置 |

特征总数为 1,486；其中 `spatial_*` 占 1,320，理论组（不含 spatial）为 166。

---

## 2. 离线蒸馏结果

**teacher** 是 value head 本身（当前行动方视角）；dev 上 teacher 对实际胜负 AUC=**0.9589**、Brier=**0.0837**。

| 程序 | 特征/参数 | dev AUC (vs outcome) | dev R² (vs teacher) | dev Brier |
|---|---:|---:|---:|---:|
| material linear | 86 | 0.9364 | 0.8411 | 0.1129 |
| ultra theory linear | 24 | 0.9365 | 0.8212 | 0.1149 |
| core theory linear | 53 | 0.9426 | 0.8592 | 0.1099 |
| **theory-only linear** | **166** | **0.9484** | **0.8758** | **0.1054** |
| all-feature linear | 1,486 | 0.9429 | 0.8024 | 0.1038 |
| all-feature MLP | ~0.41M params | **0.9499** | **0.9351** | **0.0935** |
| teacher (value head) | 14.7M params | **0.9589** | — | **0.0837** |

- **理论特征足够刻画状态价值的大部分。** 166 维 theory-only 线性程序对实际胜负 AUC 0.948，已经接近 teacher 0.959；只用 material/counts 是 0.936。theory-only 的 R² 0.876；MLP 0.935 是离线拟合最好的。
- **spatial 特征没有带来 dev 提升。** all-feature linear 的 dev AUC 0.943、R² 0.802，低于 theory-only（0.948/0.876）；说明 1,320 维空间 maps 在 phase-1 训练集上过拟合，不能泛化到 dev。MLP 用非线性吸收了它们，但（见下）在线反而最差。
- **“material alone”已经很强**：AUC 0.936；这提醒我们“material ≠ value”主要成立于少数关键决策/局部排序，不能把状态价值的问题全都归因于 material。

![group ablations](figures/group_ablations.png)

**组消融（单组 ridge，dev AUC）：**

| 组 | AUC |
|---|---:|
| material/counts | 0.936 |
| history | 0.831 |
| spatial | 0.909 |
| flag | 0.839 |
| mobility/attack | 0.775 |
| threat | 0.590 |
| theory-only（全部理论组） | **0.948** |
| all（含 spatial） | 0.942 |

- 单独 `threat` 很弱（0.590），但组合进 theory-only 后整体最好；说明威胁必须与 material/位置/旗防一起用，单独看“威胁图”信息量低。
- `material/counts` 是最强单组；`flag`、`history`、`mobility` 各自提供补益。
- 官方 infostate 还有 **355 个 board-state 通道**，其中：
  - 43–108：`we/they_threatened/evaded/actively_adj_*`（我方/对方被威胁、可回避、主动相邻）；
  - 109–130：死子类型；
  - 131–250：`deathstatus_*`（攻击可见/隐藏强子、平换、被防守等战斗历史）；
  - 251–354：`protected_* / was_protected_*`（保护与反保护关系）。
  这些正是 value head 所用、而手写理论特征只近似了一部分的“官方理论特征”。下一轮最直接的增强，是把这些通道的聚合（或局部）特征加进来。

---

## 3. 在线结果

### 3.1 dev10（10 对 = 20 局）

| 条件 | W–D–L | score | 说明 |
|---|---:|---:|---|
| `llm_generic` (v1) | 1–0–19 | 0.050 | 基准 |
| `llm_openbook` (v1) | 4–0–16 | 0.200 | 基准 |
| value head afterstate (teacher) | 13–0–7 | **0.650** | 用 Ataraxos value head；model-access 参照 |
| **distilled theory linear (166)** | **4–1–15** | **0.225** | 无 value 网络部署 |
| distilled MLP (1486) | 0–1–19 | **0.025** | 离线最好，在线最差 |
| policy mirror (Ataraxos policy 自对弈) | 4–12–4 | 0.500 | 参照 |

- 主比较 `distilled_theory − openbook`：**+0.025**，95% CI [−0.200, +0.250]，sign-flip p=1.0。**没有证据说它优于 v1 openbook**。
- `distilled_MLP − openbook`：**−0.175**，95% CI [−0.400, 0.000]，p=0.25。方向为负。
- 教师 value head 相对 openbook 仍是 **+0.450**（CI [0.25,0.65]，p=0.0156）。**在 dev 上，价值头的搜索收益没有被蒸馏状态价值程序复现；holdout 上只部分迁移（见 §3.2）。**
- 24 维 ultra / 53 维 core 的在线探索跑在明显负向后停止（ultra 0–6、core 0–1）；其离线数字仍在表中。

![online dev](figures/online_dev.png)

### 3.2 holdout30（30 对 = 60 局；最终测试）

| 条件 | W–D–L | score | pair-bootstrap 95% CI |
|---|---:|---:|---|
| `llm_generic` (v1) | 1–0–59 | 0.017 | [0.000, 0.050] |
| `llm_openbook` (v1) | 11–1–48 | 0.192 | [0.083, 0.317] |
| value head afterstate (teacher) | 33–4–23 | **0.583** | [0.467, 0.700] |
| **distilled theory linear (166)** | **16–5–39** | **0.308** | **[0.183, 0.442]** |
| policy mirror | 16–30–14 | 0.517 | [0.433, 0.600] |

- `distilled_theory − openbook` = **+0.117**，95% CI [0.000, 0.233]，p=0.0869；**方向为正，但达不到 5% 显著**。
- dev+holdout 合并（40 对）：distilled_theory 0.287 vs openbook 0.194，Δ **+0.094**，95% CI [−0.013, 0.200]，p=0.116；同样不显著。
- `value_head − openbook` = +0.392（CI [0.250, 0.525]，p=0.0001）；`policy_mirror − openbook` = +0.325（p=0.0003）。**教师和 policy mirror 都明显高于 distilled theory。**
- MLP 没有跑 holdout：dev 上 0.025，已明确是负面结果；core（53 维）和 ultra（24 维）的在线探索在 dev 早段明显负向后停止。
- dev10 与 holdout30 的差异（theory 0.225 → 0.308；openbook 0.200 → 0.192）再次提醒：10 对的 dev 不足以判断 ±0.1 量级的差别。

![online holdout](figures/online_holdout.png)

### 3.3 为什么离线成功、在线只部分迁移？

1. **目标错位：状态价值 ≠ 候选动作的 Q 值。**  
   搜索每一步要比较的是 top-K 个**候选 afterstate** 的 value；训练集只包含实际对局（选中的动作）沿线的状态。候选 afterstate 是**反事实**的，分布与训练集不同。一个模型可以对状态价值拟合得很好，却对“两个候选谁更好”排序错误。
2. **分布偏移：value-agent 的状态更难。**  
   按 dev 条件分层，teacher 对实际胜负的 AUC：generic 0.977，openbook 0.970，value_generic 0.972，**value_openbook 0.911**。在 value-agent 的状态上，teacher 自身也更不确定；theory 0.894，MLP 0.904。都在下降，而在线搜索恰好在这些状态上做局部比较。

   ![per-agent AUC](figures/per_agent_auc.png)
3. **局部比较对误差极其敏感。**  
   value head 的候选 afterstate 价值往往只差很小的量；即使状态 AUC 0.95，剩余排序错误也足以让搜索选到比 v1 更差的动作。MLP 的离线 R² 最高（0.935）但在线最差（0.025）就是最直接的证据：**离线回归指标好 ≠ 搜索/排序好**。
4. **缺失的官方战术通道与历史。**  
   value head 的输入有 355 个 board-state 通道（threatened/evaded/actively_adj/deathstatus/protected）和 move memory；我们的 166 维理论特征只近似了其中一部分。value-agent 状态上的 teacher AUC 只有 0.911，剩下的 1–2pp 很可能就在这些通道/历史里，而它们对局部排序更关键。

### 3.4 指标本身：R²/AUC 为什么不是正确的“蒸馏质量”

上面“离线好、在线差”的现象迫使我们重新审视衡量标准。`q_dataset_probe.py` 在教师
value-head agent 的 dev10 20 局上收集了 **3,836 个决策**的 top-K 候选 Q 数据集
（候选动作、教师 Q、6 个模型在同一批候选/世界上的预测；20 局的 outcome/plies 与
Phase 5 `dev10_value_openbook.jsonl` 完全一致）。直接指标是 **top1 agreement /
decision regret / captured gain**，而不是状态价值 R²/AUC。

| 模型 | 状态 R² / AUC | Q overall R² | Q within R² | top1 | mean regret | captured | 在线 |
|---|---:|---:|---:|---:|---:|---:|---:|
| theory 166 | .876/.948 | .825 | **−0.092** | **0.298** | **0.0105** | **36.1%** | **0.308**（holdout） |
| core 53 | .859/.943 | .829 | −0.163 | 0.277 | 0.0112 | 31.9% | 早停 |
| MLP 1486 | **.935/.950** | **.895** | **−1.238** | 0.220 | 0.0130 | 21.0% | 0.025（dev） |
| all-linear 1486 | .802/.943 | .757 | −0.468 | 0.184 | 0.0132 | 19.7% | 未跑 |
| ultra 24 | .821/.936 | .679 | −0.432 | 0.204 | 0.0130 | 20.7% | 早停 |
| material 86 | .841/.936 | .753 | −0.549 | 0.147 | 0.0188 | −14.3% | 未跑 |

- **MLP 的状态 R²/AUC 和 Q overall R² 都更高，但 Q within R² 是 −1.238、top1 只有
  0.220、regret 0.0130、在线 0.025；theory 的状态 R²/AUC 和 Q overall R² 更低，但
  Q within R² 是 −0.092、top1 0.298、regret 0.0105、在线 0.308。** 决策指标与在线
  排序一致，状态 R²/AUC 与在线排序不一致。
- **Q 方差分解：within-decision 只占总方差的 0.45%**（within 0.000613 / total 0.1362）；
  99.55% 是局面间方差。绝对 R² 被局面间方差主导，候选差分只占很小一部分。所有模型的
  Q within R² 都是负的——它们能拟合“局面有多好”，却几乎不能预测“同一局面下哪个
  候选更好”。
- 教师 top1–top2 margin 中位数 **0.00105**（85.6% < 0.01，96.8% < 0.05）；模型
  within-Q RMSE 是 **0.0264（theory）/0.0378（MLP）**，中位 margin 比误差小约
  **25–36 倍**；约 94%/95.5% 的决策 margin 小于 within-Q RMSE。教师 88.3% 的动作
  不同于 v1 top1，它在做高精度微小差分 reranking。
- 连 pairwise/Kendall 也不能单独用：MLP 的 pooled pairwise 0.604 高于 theory 0.495，
  但 top1/regret/在线更差；material 的 no-tie pairwise 0.737、Kendall 0.423 最高，
  但 top1 0.147、regret 0.0188、captured 为负。全局排序指标会被“容易的、差距大的
  候选对”主导；决策要看 top1/regret/selected value。线性模型还有大量精确并列
  （theory 候选对并列率 27.9%、MLP 为 0），pooled pairwise 与 Kendall 会因此分叉。

![decision metric reversal](figures/decision_metric_reversal.png)

完整的决策理论、指标定义、variance decomposition、Q 数据集结果和训练目标（候选 Q 排序
/ regret loss、on-policy DAgger、官方 tactical 通道）见：
**[`DECISION_METRICS.md`](DECISION_METRICS.md)**

![decision margins](figures/decision_margins.png)

---

## 4. 理论分析：value head 到底需要什么？

**回答“理论分析能否帮助价值头构建”：**

- **状态价值层面，能。** value head 的状态价值主要由 material、top-2、己方高子/隐藏价值、mobility、flag guard、对手后-rank hidden/unmoved 等理论量解释。一个 166 维线性程序达到 AUC 0.948（teacher 0.959）、R² 0.876；24 维 ultra 模型仍有 AUC 0.936。  
  因此，“由理论特征构造一个可解释的价值函数”是可行的；value head 不是不可理解的黑盒。
- **搜索层面，不够。** 价值头在搜索中的收益来自对**候选 afterstate 的局部 Q 值/排序**，而不是对“局面好不好”的绝对判断。仅把状态价值蒸馏下来，并把 v1 的 top-K 交给它，不能复现教师的收益。  
  这也解释了 Phase 2 的 oracle 1-ply 现象：给真值、把 state 评估做对，仍不等于把动作选对。

**更有希望的理论构造方向：**

1. **Q 值/排序蒸馏**：在每个根状态，对 top-K 候选动作做世界采样，用 value head 给所有候选的 afterstate 打分；训练一个模型在这些候选之间**排序**（pairwise/listwise loss），而不是只拟合单点状态价值。
2. **On-policy DAgger**：用 value-head agent 生成新的训练对局（而不是只从 v1 的 180 局抽状态），减少训练/在线分布差。
3. **把官方通道变成特征**：加入 43–108 的 threatened/evaded/actively_adj、131–250 的 deathstatus、251–354 的 protected 的聚合/局部特征；这些是作者已经理论化并输入 value head 的量，最可能补上残差。
4. **加入 move memory / 战斗历史**：infostate 的 86 个 move-memory 通道（value head 实际使用最后 32 个）没有进入当前特征；至少可提取最近攻击、被吃子、揭示、scout 长移等历史量。
5. **训练-评估目标对齐**：以后选模型时直接看 **候选排序准确率 / 局部 Kendall τ**，不再只看全状态 AUC/R²。

---

## 5. 限制

- **这是 value head 的蒸馏，不是“纯 LLM 手写规则”**：线性/MLP 的权重是从教师标签学来的；部署时不用 Ataraxos 价值网络，但仍是一个含学习参数的模型。 
- **教师是公开的 policy-only move network 的 value head**，不是完整 Ataraxos（没有 57.1M learned belief / 论文级 search）；对手是 policy-only。 
- **openbook 信念**仍是 T2（双方 setup 来自公开 EMA 池）；在线 agent 用该信念采样世界。蒸馏价值程序自身只用公开特征。
- **训练分布**：phase-1 的 180 局来自 v1 代理（generic/openbook/oracle），是 off-policy；在线评价中的候选 afterstate 不在训练集里。 
- **样本量**：dev10 只有 20 局/条件；holdout30 是最终测试。holdout 上 theory 0.308 vs openbook 0.192 的 p=0.087，dev+holdout 合并 p=0.116；**不能称为显著提升**。
- **MLP 结论不意味着“神经网络不行”**：它只说明“用状态价值回归训练的小 MLP”不适合这个搜索；更大模型/不同目标/官方通道可能不同。 
- **教师自身也不是完美值函数**：它在 value-agent 状态上的 AUC 只有 0.911；蒸馏上限受此影响。 
- **mlp/linear 的 R² 是相对于 value head 标签**，不是相对于真实胜负；AUC/Brier 才是对实际 outcome 的度量。 
- **Q 数据集是 dev10 教师 occupancy**（20 局）；theory 在线是 holdout30、MLP 在线是 dev10。模型排序一致，但不是同批状态；Q 数据集衡量一步 teacher-Q regret，不是最终 P&L。margin 是教师在 top-K 候选上的预测价值差，不是真实游戏的理论 edge。 
- **尚未训练新的排序模型**：Q 数据集目前用于诊断现有蒸馏模型；下一步需把候选特征一并保存，用 pairwise/listwise/regret 损失训练新程序，再在 holdout 上做在线验证。 

---

## 6. 复现

```bash
cd /home/wtyopenclaw/project/西洋陆军棋研究/work/root
source ../tools/miniconda3/etc/profile.d/conda.sh && conda activate ataraxos24
export PYTHONPATH=$PWD:$PWD/repos/ataraxos OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=0

# 1) 收集 65k 个 phase-1 状态（value head 标签）+ dev 验证集
python scripts_new/collect_value_dataset.py --mode train --out experiments/new/distill_train.npz
python scripts_new/collect_value_dataset.py --mode dev   --out experiments/new/distill_dev.npz

# 2) 训练线性/MLP 蒸馏模型（含组消融）
python scripts_new/distill_value_model.py --train experiments/new/distill_train.npz \
  --dev experiments/new/distill_dev.npz --out-dir experiments/new/distill

# 3) 理论子集模型（theory-only / core / ultra / material）
python scripts_new/distill_theory_models.py

# 4) 在线评测：distilled_* 使用 --distilled-model；部署不加载 value head
python scripts_new/run_agents.py --agent distilled_openbook --opponent ataraxos \
  --scenario experiments/new/holdout30.json --out experiments/new/holdout_distilled_theory.jsonl \
  --distilled-model experiments/new/distill/distilled_theory_only_linear.npz

# 5) Q 数据集与决策指标（教师 top-K 候选 Q + 6 个蒸馏模型预测；3,836 决策）
python scripts_new/q_dataset_probe.py --max-pairs 10 \
  --out experiments/new/q_dataset_dev.jsonl \
  --games-out experiments/new/q_dataset_games.json
python phase6/analyze_q_metrics.py
python phase6/plot_decision_metrics.py
```

**文件：**

- 代码：`code/value_features.py`、`code/distilled_value.py`、`code/collect_value_dataset.py`、`code/distill_value_model.py`、`code/distill_theory_models.py`、`code/run_agents.py`、`code/analyze_phase6.py`、`code/plot_phase6.py`、`code/diagnostic_value.py`、`code/q_dataset_probe.py`、`code/analyze_q_metrics.py`、`code/plot_decision_metrics.py`、`code/plot_decision_reversal.py`；辅助早期 margin probe：`code/teacher_margin_probe.py`（还有 `code/value_search.py` 依赖）。
- 模型：`models/distilled_mlp.pt`、`models/distilled_theory_only_linear.npz`、`models/distilled_core_theory_linear.npz`、`models/distilled_ultra_theory_linear.npz`、`models/distilled_material_counts_linear.npz`、`models/distilled_linear.npz`。
- 离线指标：`models/offline_metrics.json`、`models/theory_models_metrics.json`；分析汇总：`analysis/summary.json`、`analysis/q_metrics.json`（Q 数据集决策指标）、`analysis/margin_summary.json`。
- Q 数据集：`results/q_dataset_dev.jsonl`、`results/q_dataset_games.json`；辅助早期 margin probe：`analysis/margin_probe_summary.json`、`analysis/teacher_margins_probe.jsonl`。
- 决策指标专论：[`DECISION_METRICS.md`](DECISION_METRICS.md)；飞书简版：[`SUMMARY_FOR_FEISHU.md`](SUMMARY_FOR_FEISHU.md)；图：`figures/decision_margins.png`、`figures/decision_metric_reversal.png`。
- 在线结果：`results/dev10_distilled_theory.jsonl`、`results/dev10_distilled_mlp.jsonl`、`results/holdout_distilled_theory.jsonl`。
- 特征工程与数据收集脚本不依赖外部数据；训练数据 65,310×1,486 约 379MB，dev 28,292×1,486 约 165MB，未随包附上，但可由 `collect_value_dataset.py` 重生成。
