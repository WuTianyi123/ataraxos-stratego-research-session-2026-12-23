# Phase 5：把“怎么输”推进到“缺的是什么评估”


> **Phase 6 后续（value head 蒸馏）**：见 [`../phase6/REPORT.md`](../phase6/REPORT.md)。离线可高度蒸馏（166 维理论线性对教师价值的 R²=0.876/AUC=0.948）；在线仅部分迁移（holdout theory 0.308 vs openbook 0.192，p=0.087；MLP dev 0.025；教师 0.583）。

**日期：** 2026-12-23（Asia/Shanghai）  
**工作区：** `/home/wtyopenclaw/project/西洋陆军棋研究/work/root`  
**继续自：** `ataraxos-stratego-research-session-2026-12-23`（Phase 1–4 完整归档）  
**新实验环境：** RTX 3080 10GB，torch 2.5.1+cu124，CUDA 12.4.99，Python 3.11.9；官方 `AtaraxosAI/stratego` 原样编译，加载公开 EMA 权重 `model42400.pthm`（policy-only 对手）。

> **一句话结论：** 之前的 1-ply 启发式在“拿到几乎完整隐藏信息”（openbook，约等于 oracle）时仍只有 19.2%；把同一个信念与候选集交给公开的 Ataraxos **value head** 做一步 afterstate 评估后，holdout 从 **19.2% 提高到 58.3%**（+39.2pp，pair-cluster 95% CI [+25.0, +52.5]pp，p=0.0001）。这说明瓶颈主要不是“规则不够多”，而是**无法评估一步之后（对手回合结束时的）非即时价值**。但这个提升使用了**公开的已训练价值网络**，属于 model-access 条件，不是“纯 LLM 手写程序”的胜利。

![score 2x2](figures/score_2x2.png)

---

## 0. 这次先做了什么

1. **重建环境**：在新机器上从官方源码编译了 `pystratego`（sm_86，未改官方源码），验证 forward、合法动作、EMA 权重加载与完整对局。
2. **读 session**：阅读归档中的主会话、8 个 subagent 对话和完整 JSONL，并把经验教训整理为 [`session_lessons.md`](session_lessons.md)。本轮刻意避免重复已经证伪的 H1/H3/H7 硬补丁，改用新的诊断与评估方向。
3. **复盘**：用官方 value head 重放 60 局 holdout 的 10,384 个我方决策，量化“价值何时崩塌”，并与 top-2、material 对照。
4. **尝试改进**：
   - A. 纯启发式（无网络）：defense/safety/advance/miner/flag-miner 等 6 个变体，dev 20 局筛选、holdout 60 局确认。
   - B. Value-guided 1-ply search（model-access）：同信念、同候选集，用公开 value head 选动作；dev 10 对 → holdout 30 对。
5. **统计与审计**：同 pair 换色、seed 固定、pair-cluster bootstrap、pair-level sign-flip、Holm 校正；新代码与 holdout 场景在建 holdout 前冻结哈希（见 `scenarios/freeze_phase5.sha256`）。

---

## 1. 从 session 继承的约束与教训

这些直接决定了本轮的实验设计：

| 教训 | 来源（归档） | 本轮如何执行 |
|---|---|---|
| 本地对手只是 **Ataraxos-42400 EMA policy-only**，不是完整 Ataraxos | `report.md` §1/§7 | 全文不称“战胜 Ataraxos”，只称 policy-only 对手 |
| 1-ply 是天花板：给真值（oracle）仍 7-0-53，openbook 的 oracle-regret 仅 0.023 | `report_phase2.md`、`loss_diagnostics.md` | 本轮不再只给 v1 加权重，而是换评估器 |
| “多打 hidden”不是简单负信号：胜局突破链 62 次攻击中 61 次打 hidden | `ERRATA_chain.md` | 不重复 `risk=1` 式的“少打 hidden” |
| 小样本 screen 会骗人：safety1 在 10 对 2W→final2 0/40 | `report_phase2.md` | 先 dev 筛选，再 fresh 30 对 holdout；报告全部分母与 CI |
| 旧归档有已知笔误：THEORY §5 残留 33/33 visible；`structures.json` 旧字段；material 起点被写成 53.0（实际 142.0） | `session_lessons.md` §4.3 | 本报告不用这些旧数；需要时以修正口径重算 |
| `termination` 有 bool/uint8 bug，P1 偷旗曾被记成 wipe_out | `report_phase2.md` §0 | 用新的 `_termination_name`；并注意 **wipe_out 也可能是胜局**（见 §5.4） |
| openbook 是 **T2 开卷**，不是 closed-book；oracle 必须单列 | `AUDIT.md` | 条件表明确标出 setup pool / value / policy / truth 的使用情况 |
| 环境与 API 的细节陷阱：首次 forward 慢、dtype 苛刻、wandb/numpy 版本、不能拿 GPU 并发时计当做公平比较 | `engine_build.md`、`session_lessons.md` §5.1 | 新环境固定 torch 2.5.1+cu124；所有条件用同一 GPU；不比较绝对耗时 |

---

## 2. 新 holdout 的基线（先确认没有“复现即漂移”）

新场景：**30 对 = 60 局**，pair seed `2026122401`；每对两局换色，双方 setup 仍来自公开的 EMA setup 池（T2）。dev 为 10 对，seed `2026122301`。

| 条件 | 局数 | W–D–L | score | pair-bootstrap 95% CI |
|---|---:|---:|---:|---|
| `llm_generic`（closed-book v1） | 60 | 1–0–59 | **0.017** | [0.000, 0.050] |
| `llm_openbook`（公开 setup 池） | 60 | 11–1–48 | **0.192** | [0.083, 0.317] |
| `value_generic`（public value，closed-book） | 40 | 2–0–38 | **0.050** | [0.000, 0.150] |
| `value_openbook`（public value + setup 池） | 60 | 33–4–23 | **0.583** | [0.467, 0.700] |
| policy mirror（挑战者直接使用 Ataraxos policy） | 60 | 16–30–14 | **0.517** | [0.433, 0.600] |

**条件矩阵（公平性边界）：**

| 条件 | 信念 | 评估/策略 | 用公开 setup 池（T2） | 用已训练网络 | 用真实 hidden types |
|---|---|---|---|---|---|
| `llm_generic` | closed-book 结构先验 + 硬约束 | v1 1-ply | 否 | 否 | 否 |
| `llm_openbook` | 公开 EMA setup 池过滤 | v1 1-ply | 是 | 否 | 否 |
| `value_generic` | 同上 generic | Ataraxos value head，1 步 afterstate | 否 | **是** | 否 |
| `value_openbook` | 公开 setup 池过滤 | Ataraxos value head，1 步 afterstate | 是 | **是** | 否 |
| policy mirror | Ataraxos 自己的 infostate | Ataraxos move policy | 否 | **是** | 否 |
| 历史 `llm_oracle` | 真值 | v1 1-ply | — | 否 | **是（作弊，仅参考）** |

- 基线与 Phase 1 的 generic≈5%、openbook≈13–19% 一致；新的 30 对没有出现“换了 seed 就全胜”的假象。
- 重要对照：**openbook − generic = +0.175**（30 对，95% CI [+0.058, +0.300]，p=0.0156；但 8 项 Holm 后 p=0.078）。旧的“信息是主要杠杆”结论在新 seed 上仍成立，但只能解释到约 19%。
- **openbook 的信念质量**：重放 60 局 openbook 时，10,384 个我方决策中有 **91.3%** 的 setup 过滤只剩 **1 个候选**，95.2% 的决策 ≤10 个候选；59/60 局曾达到唯一候选，首次达到唯一候选的中位 ply 是 **27**。因此在这些对局中，openbook 不只是“有一点先验”，而是大部分时间等价于已知对手布阵。**信息不是后面 19%→58% 的瓶颈**。

---

## 3. 新的复盘：用 value head 看“何时真的输了”

### 3.1 方法

对 60 局 `llm_openbook` holdout 逐 ply 重放（无 agent 决策参与），在每个我方决策点：

- 用官方 value head 读取**我方 infostate**，得到我方期望分数  
  `our_value = 0.5·P(draw) + P(win)`（value head 输出三类 log-prob：lose/tie/win，当前行动方视角）。
- 用 value head 读取**我方走完后的对手 infostate**，得到对手的期望分数；  
  `our_value_after = 1 − opponent_expected`。这一步使用真实 hidden types 仅作为**事后诊断**（oracle-value diagnostic），不进入任何 agent。
- 同时记录 true material、双方 top-2 数、我方动作与目标类型。

数据：10,384 个我方决策，60 局（11 胜、1 和、48 负）。代码见 `code/value_trajectory.py` 与原 `scripts_new`；分析见 `analysis/trajectory_summary.json`。

### 3.2 结果

| 指标 | 结果 |
|---|---|
| 我方 `our_value` 均值：胜局 / 和局 / 负局 | **0.71 / 0.87 / 0.15** |
| 起始 `our_value` | 约 0.52（三组接近） |
| material 与 value 相关系数 | **0.87**（但并非等价） |
| material>0 且 value<0.25 的决策 | **456 / 10,384** |
| material>+5 且 value<0.25 的决策 | **217 / 10,384** |
| 首次 top-2 损失**之前**一个我方决策的 value：`loss` 组 | n=46，均值 **0.21**；40/46<0.5，32/46<0.25 |
| 首次 top-2 损失之前的 value：`win` 组 | n=4，均值 **0.89**；0/4<0.5 |
| value head 对胜负的判别力（AUC，win vs loss） | ply 10：0.49；ply 30：0.80；ply 50：0.85；ply 100：0.92；整局均值：0.95；最后决策：0.98 |

![value diagnosis](figures/diagnosis_value.png)

**解释：**

1. **material 领先不等于胜势**：有 456 个决策 material 为正但 value<0.25；217 个 material 领先 >5 仍被认为接近必败。这量化了 Phase 4 的“领先不保”，也说明仅靠 material/1-ply 评分走不远。
2. **top-2 第一次丢失是标记，不是原因**：在 46 局后来输掉、且曾丢失 top-2 的对局里，丢失 top-2 之前的 value 均值只有 0.21；40/46 已经低于 0.5，32/46 低于 0.25。相比之下，4 局最终赢下且丢了 top-2 的对局，丢失前 value 均值 0.89。另有 1 局和棋，丢失前 value 0.82，未计入 `loss` 组。换言之，**当 top-2 丢的时候，强评估器通常已经认为这局快输了**；把“先丢 top-2”当成因果转折点会高估它。
3. **最大的单步价值损失不只是“盲攻 hidden”**：在 holdout 轨迹中，value 在对手回合后的均值变化约 0，说明 value 在总体上是基本校准的；但尾部很大。大的 value 下降经常来自 **General/Colonel 的非攻击性重定位**（例如 moving a top-2 into spy/marshal reach），以及对手随后的一步攻击。这与 Phase 2 的 oracle-regret 结论一致：**安全/威胁模型不足，且只覆盖相邻格，不覆盖“下一回合会被打”的情形**。
4. **value head 不是“开局算命”，而是中盘强评估器**：AUC 从 ply 10 的 0.49 升到 ply 50 的 0.85、ply 100 的 0.92。开局约 10 手内胜负几乎未区分；真正的分化在中盘。这也提醒不要用少量早期 material/颜色差异去解释结果。

> **注意：** top-2 结论是观察性的（value head 也可能有系统偏差），不是因果实验。它支持把“谁先丢 top-2”从“原因”降级为“相关标记”，并把研究重点移到“为什么 value 提前崩了”。

---

## 4. 改进尝试 A：纯启发式（不用网络）

所有变体都保留 `feature_preset="v1"`，只改 v1 权重或 v3 的显式理论项；先 dev 10 对（20 局）筛选。

| 变体 | dev W–D–L | dev score | holdout W–D–L | holdout score |
|---|---:|---:|---:|---:|
| v1 openbook（基线） | 4–0–16 | .200 | 11–1–48 | .192 |
| v1 + defense=0.5 | 4–0–16 | .200 | — | — |
| v1 + defense=1.0 | 3–0–17 | .150 | — | — |
| v1 + safety=1.0, defense=0.5 | 5–0–15 | .250 | **13–1–46** | **.225** |
| v1 + advance=2.0 | 3–0–17 | .150 | — | — |
| v3 `flag_miner_threat=0.5` | 4–0–16 | .200 | — | — |
| v3 `miner_discipline=0.3, bomb_hunt=0.5` | 5–0–15 | .250 | **10–1–49** | **.175** |

holdout 确认（同一 30 对）：

- `miner03 − openbook`：**−0.017**，95% CI [−0.125, +0.100]，p=0.891。**负面/无效果**。
- `safety1_def05 − openbook`：**+0.033**，95% CI [−0.092, +0.158]，p=0.699。**方向性弱信号，不显著**。
- 两个 dev 上的“5 胜”都很可能是 20 局噪声；session 里 safety1 的 2W→0/40 已经演示过这种陷阱。

**结论：没有可称“提升”的纯启发式补丁。** 不在这一轮继续堆 P0 术语（combo/soft miner/条件旗防），因为新的价值诊断显示：即使这些术语把 1-ply 评分调得更“像人”，它们仍未改变“只看一步”的评估方式。它们仍是下一轮可做的纯路线，但不应绕过评估瓶颈。

---

## 5. 改进尝试 B：Value-guided 1-ply search（model-access）

### 5.1 算法

`study/agents/value_search.py`，继承 Phase 2 的 `SearchAgent` 世界采样/环境克隆机制：

1. 用冻结的 v1 启发式对当前公开状态评分，取 **top-K=12** 个合法动作。
2. 从**同一个公开信念**采样 **W=8** 个 hidden worlds：generic 为 count-constrained IPF 采样；openbook 为 setup 池中满足公开约束的候选（91.3% 时只剩 1 个）。
3. 克隆当前 env state，用采样世界覆盖对手 hidden pieces，对 K×W 个世界一次性应用 K 个候选动作。
4. 若动作已终局，直接用终局胜负；否则此时轮到对手，用 **Ataraxos value head** 读取对手的 infostate，得到 `opponent_expected`，换算为 `our_score = 1 − opponent_expected`。
5. 对每个候选在 W 个世界上取平均，选最大者。

**边界：**

- 不是纯 LLM 规则：它使用了公开的 Ataraxos **value network**（model access）；也没有任何梯度更新/训练。
- 不是 oracle：没有读真实隐藏类型；对手 hidden types 来自与 v1 相同的公开信念。openbook 的 setup 池是公开的 T2 数据。
- 不是完整 Ataraxos：没有 57.1M learned belief，没有论文的 40-ply/1000-rollout search；只是 1 步 afterstate + value head。  
- **不是严格的零和补数**：在不对称信息下，对手 infostate 中的私有信息（其自身棋子类型、其对“我方 setup”的信念）与我方不同；`1 − opponent_value` 只是我方价值的一个强代理，不是精确值。主结果因此是经验性的；这也是后续可改进点（见 §8）。
- 所有参数（K=12、W=8、seed=0）在 holdout 前冻结。

### 5.2 结果

**Dev（10 对 = 20 局）：**

| 条件 | W–D–L | score | paired Δ vs openbook | 95% CI | p |
|---|---:|---:|---:|---|---:|
| v1 openbook | 4–0–16 | .200 | — | — | — |
| value_openbook | 13–0–7 | **.650** | **+0.450** | [+0.250, +0.650] | .0156 |
| value_generic | 0–0–20 | .000 | — | — | — |
| policy mirror | 4–12–4 | .500 | — | — | — |

**Holdout（30 对 = 60 局；主结果）：**

| 比较 | Δ (A−B) | pair-bootstrap 95% CI | sign-flip p | Holm (8 项) |
|---|---:|---|---:|---:|
| **value_openbook − openbook** | **+0.392** | [+0.250, +0.525] | **0.0001** | **0.0006** |
| value_openbook − generic | +0.567 | [+0.458, +0.675] | 5.0e-5 | 0.00035 |
| openbook − generic | +0.175 | [+0.058, +0.300] | 0.0156 | 0.078 |
| value_openbook − value_generic | +0.562 | [+0.412, +0.725] | 1.5e-5 | 0.00012 |
| value_generic − generic | +0.025 | [−0.075, +0.150] | 1.000 | 1.000 |
| value_openbook − policy mirror | +0.067 | [−0.050, +0.183] | 0.347 | 1.000 |
| pure_miner03 − openbook | −0.017 | [−0.125, +0.100] | 0.891 | 1.000 |
| pure_safety1_def05 − openbook | +0.033 | [−0.092, +0.158] | 0.699 | 1.000 |

- 主比较是 **value_openbook vs openbook**：同 setup 池、同公开语义、同 pair，只多出 value head 的 afterstate 评估。+39.2pp 的 effect 在 30 对上仍然明显。
- **样本对齐**：`value_generic` 只跑了 holdout 的 pairs 0–19，因此涉及它的比较（`value_generic−generic`、`value_openbook−value_generic`）使用 20 对共享 pair；主比较 `value_openbook−openbook`、以及与 policy mirror/generic/pure 的比较使用全部 30 对。
- **探索性合并**：dev（10 对）+ holdout（30 对），40 对共享 pair 上 `value_openbook` .600 vs `openbook` .194，Δ `+0.406`，95% CI [+0.287, +0.525]，p=5e-5。dev 未被用于调 K/W（dev 前已固定 K=12/W=8），但两套场景共享公开 setup 池，故只作补充。
- 与 **policy mirror** 的 0.517 相比：value_openbook 0.583 数值更高，但差值 +0.067 的 CI 包含 0，p=0.347。**不能用本轮数据声称“稳定战胜 policy-only Ataraxos”**；能确定的是它已从原来“远低于策略网络”变成“与 policy-only 网络同一量级，并显著超过启发式基线”。
- `value_generic` 的结果显示：**value head 单独救不了差信念**。同样 20 对上 value_generic 2 胜/40 局，generic 基线 1 胜/40 局；paired Δ 不显著；在 dev 上甚至 0/20。value 只有在 openbook 这种近似确定信念下才产生大收益。

### 5.3 2×2：信念 × 评估器

用 holdout **pairs 0–19**（40 局/格，`value_generic` 本来只跑了这 20 对）做受控的 2×2：

| | generic belief | openbook belief |
|---|---:|---:|
| **1-ply heuristic** | 0.025 (1–0–39) | 0.188 (7–1–32) |
| **value-guided afterstate** | 0.050 (2–0–38) | **0.613 (23–3–14)** |

- 加 value 在 generic 上只 +0.025；在 openbook 上 **+0.425**。交互极大。
- 换句话说：**openbook 提供了“世界”，value 提供了“在世界里怎么估值”**；两者缺一不可。这与 Phase 2 的“oracle 也只有 11.7%”一致：只给信息、不给非即时评估，仍赢不了。

### 5.4 终局类型与行为（不能只看 score）

holdout 的终局构成：

| 条件 | 胜：flag / wipe_out | 负：flag / wipe_out | 和（battle timeout） |
|---|---:|---:|---:|
| v1 openbook | 4 / 7 | 14 / 34 | 1 |
| value_openbook | **14 / 19** | 9 / 14 | 4 |
| policy mirror | 7 / 9 | 7 / 7 | 30 |

- value_openbook 既有 flag capture 胜（14），也有 wipe_out 胜（19）；与 openbook 的 4/7 相比，**两种终局都增加**，不是单一终局口径的 artifact。
- **注意：wipe_out 不总是败局。** 旧归档的“80 场 wipe_out 全是败局”只是那 180 局的样本事实，不是规则。本轮 value 条件下有大量 wipe_out 胜（对手没有可动子/被清完）。旧报告里引用这一句时要加上“在 phase-1 180 局中”。
- policy mirror 的 30 场和棋/2 场 gamelen timeout 说明：两个同样的 policy-only 网络对下时，很多局会拖到 200 手无战斗或最大步数；score 把和棋记 0.5。这也是 value 搜索与 mirror 的差异不能只按“胜率”解读的原因。

### 5.5 两个个案（细节，而不是均值）

**`dev10 p0006_A`（同一 setup、同一颜色）：1-ply 输，value search 赢。**

- `llm_openbook`：230 ply，wipeout，终局 material −24.5；到 ply 210 时我方 top-2 已为 0:0，`our_value` 0.02。
- `value_openbook`：115 ply，**flag capture**；ply 114 时 Marshal（type 9）攻击一个 **hidden FLAG（type 10）**，`our_value` 0.91；此时我方 top-2 仍 2:1，material +13。
- 这说明 value search 并没有“作弊看到旗”，它是在公开 setup 池信念下把局面保持在 value≈0.9，直到对手的 hidden 目标被识别/赌中为 FLAG；而 1-ply 在同一对局里先把 top-2 打光，之后无法翻盘。

**`dev10 p0002_B`：value search 也会输，而且“material +35、对手 top-2 已清零”仍可能输。**

- `value_openbook`：221 ply，flag capture 败；终局 material `+35.0`、对手 top-2 为 `0`，但我方 top-2 在最后一步仍为 2。`our_value` 在最后 10 个我方决策中从 0.94 掉到 0.03。
- 这不是矛盾：flag capture 是终局货币，material 不是；即使强 value 评估器，也可能在“看起来已经赢了”的局面被一只 Miner/一次 hidden 攻击终结。它支持 `value_openbook` 与 policy mirror 的差距不能只归因于“更会算 material”。

这些个案来自 `analysis/trajectory_summary.json` 与 `results/dev10_value_openbook.jsonl`；复现时可从 trajectory 的 `our_value`/`material_diff`/`attacker_type`/`target_type` 直接核对。

---

## 6. 理论综合：缺的不是规则，是“非即时价值”

1. **信息不是最终瓶颈。** openbook 在 91.3% 的决策上已把 setup 过滤到唯一候选，中位 ply 27；但 1-ply 仍只有 19.2%。  
   这排除了“只靠更好的信念/公开 setup + 1-ply 评分就能赢”的简单版本。

2. **1-ply heuristic 的问题不是“没有评估”，而是“评的是即时 move EV”。**  
   它把胜利写成 `P(flag)×100` 加即时 material，忽略了：
   - top-2/高子在两步后能否活到吃旗；
   - 对手下一步的攻击/封堵；
   - 领先时选择“保结构”而非“换子”的 option value；
   - 对手隐藏 Spy/Marshal 对高子的未来威胁。

   value head 直接预测“当前状态在双方继续博弈下的胜负分布”，因此把这类 option value 带进来。它并不完美，但比手工线性项更接近真正目标。

3. **value 需要 “世界” 才能用。**  
   value head 的输入是某个 player 的 infostate；对手的 infostate 包含其自身 hidden types。我们用公开信念采样世界，再用 value 评估每个世界后平均。信念错了，平均就是“在错误世界里算出的好棋”。这解释了 2×2 的强交互：**generic + value ≈ 0，openbook + value ≈ 0.6**。  
   这也是为什么“只把真值塞给 v1”没用：v1 的评分结构仍是 1-ply；真值并不改变它短视的目标。

4. **与 Ataraxos 论文的关系（必要限定）。**  
   论文的完整系统是：move net + 57.1M belief net + 40-ply/1000 rollout search；无 search 的 policy-only Elo≈2095，learned-belief search≈2218。本地没有 belief 权重，也不能负担论文级 search；我们做的是一个**极简替代**：用公开 setup 池当 belief、用公开 value head 当 afterstate 评估，只做 1 步。它在我们的本地对局中显著超过 1-ply 启发式，数值上与 policy-only 对手接近，但这**不是**完整 Ataraxos，也**不能外推**到人机/2218 Elo 条件。

5. **对原始问题的回答。** 本轮没有找到能稳定超过纯启发式基线的无网络程序；在最有利的公开 setup 池（T2）条件下，纯 LLM 手写程序的 holdout 仍是 **19.2%**。接入公开 value head 能到 **58.3%**，但这已经不再是“无训练、纯规则”。所以，“无训练的 LLM 手写程序能否战胜 RL”在本轮条件下的答案仍然是 **不能**；本轮的新贡献是把失败原因从“信息不足/规则不够”改写为“缺少对非即时价值的估计”。

---

## 7. 限制与公平性

- **对手边界**：仅 Ataraxos-42400 EMA policy-only（无 search、无 learned belief），不是完整 2218 Elo 系统。  
- **model access**：value_openbook 使用公开的 Ataraxos value head；它不是“纯 LLM 手写、无训练”的 agent。结论要按条件表读，不能写成“LLM 程序战胜 RL”。  
- **T2 openbook**：双方 setup 来自公开 EMA 池；openbook 使用同一池的过滤，不是闭卷。没有做 500/500 的严格 train/test split；本轮用的是 fresh scenario seed，但 setup 池仍是公开的。  
- **样本量**：主 holdout 30 对/60 局；`value_generic` 只 20 对/40 局；dev 10 对。30 对的 CI 对 0.4 量级 effect 足够，但对“与 policy mirror 的 +0.067”不够。  
- **探索性多重比较**：本报告的主比较 `value_openbook−openbook` 是在 holdout 前确定的；其余 7 项为探索性，Holm 后仍只有主比较和与 generic/value_generic 的比较显著。pure 变体不显著。  
- **value head 的校准**：它在平均意义上表现良好（value 的交替变化均值近 0），但它是在 Ataraxos 自博弈分布上训练的；对非 Ataraxos 对手或不同规则变体可能失准。轨迹中的 top-2“先于损失已低 value”是相关观察，不是因果。  
- **value 评估中的 hidden types**：agent 用公开信念采样；轨迹分析里的 `our_value_after` 使用真实 hidden types，仅用于事后诊断，未进入 agent。  
- **价值互补性**：对手视角的 value 与我方视角的 value 不满足严格 `v_opp = 1 − v_ours`（信息不对称）；本轮把它作为评估代理，而不是精确的 minimax 值。  
- **未完成**：没有实现 combo/momentum、软 MINER、条件旗防、4-ply search；没有学习 belief；没有 500/500 split；没有完整 Ataraxos 评估。

---

## 8. 下一步（按 ROI）

1. **纯路线，先修“缺的评估”而不引入 value 网络**：  
   - 用当前公开 data 训练/拟合一个小的封闭式评价函数（例如把 value head 当离线 teacher 做特征回归/蒸馏，但部署时不用网络）——这是下一轮最直接的“纯 LLM 体系”候选，但要明确标注是否用了 value 监督。  
   - 或做真正的 2–4 ply PIMC/expectimax，用对手攻击模型和旗防项，而不是只替换 material。
   - 最小可行试验：先做 **top-2 两步威胁**（value 轨迹中最大的单步 drop 常来自 General/Colonel 的非攻击性重定位）；这比继续全局调 safety/defense 更有针对性。
2. **纯路线，修信念**：generic 的硬约束信念太弱；可加入对手 move likelihood、moved/长时间不动、战斗历史等，把 openbook 的收益部分迁移到 closed-book。  
3. **model-access 路线**：当前只是 1 步 afterstate；可加对手 policy reply 的 rollout、top-K 扩大、W 增加、terminal 提前截断；在相同 30 对 holdout 上继续验证。  
4. **评测**：至少 60–100 对/条件；同时报 “vs Ataraxos（policy-only）”“与 v1 直接对决”“机制指标”；固定 `top_k`/权重与 holdout 的冻结流程。  
5. **如果要谈“战胜完整 Ataraxos/人类”**：需要 learned belief、论文级 search、时控与更大预算；本轮不能外推。

---

## 9. 复现与文件

### 9.1 环境

```bash
cd /home/wtyopenclaw/project/西洋陆军棋研究/work/root
source ../tools/miniconda3/etc/profile.d/conda.sh
conda activate ataraxos24
export PYTHONPATH=$PWD:$PWD/repos/ataraxos
export OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=0
```

- Python 3.11.9；torch 2.5.1+cu124；CUDA 12.4.99；官方 `pystratego` 在 `work/ataraxos/build/`，`work/root/repos/ataraxos` 为符号链接。
- 官方源码没有修改；权重为公开 `pretrained/final_run/model42400.pthm` 与 `ema_arrangements42400.pkl`。

### 9.2 复现命令

```bash
# 基线
python scripts_new/run_agents.py --agent openbook --opponent ataraxos \
  --scenario experiments/new/holdout30.json \
  --out experiments/new/holdout_openbook.jsonl --run-id holdout_openbook

# value-guided（K=12, W=8；代码在 holdout 前冻结）
python scripts_new/run_agents.py --agent value_openbook --opponent ataraxos \
  --scenario experiments/new/holdout30.json \
  --out experiments/new/holdout_value_openbook.jsonl --run-id holdout_value_openbook

# 统计 / 图 / 轨迹诊断
python phase5/analyze_results.py --out phase5/analysis/summary.json
python phase5/analyze_trajectories.py
python phase5/plot_phase5.py
python scripts_new/value_trajectory.py \
  --results experiments/new/holdout_openbook.jsonl \
  --out experiments/new/traj_holdout_v1openbook.jsonl
```

### 9.3 文件

- [`ANALYSIS`](analysis/summary.json)：所有条件、CI、配对检验（JSON）。  
- [`TRAJECTORY`](analysis/trajectory_summary.json)：value 轨迹与 top-2 诊断（JSON）。  
- [`BELIEF`](analysis/belief_collapse.json)：openbook 候选数/唯一候选比例。  
- [`RESULTS`](results/)：dev/holdout 原始 JSONL（含每个动作序列）与三个 value-trajectory JSONL。  
- [`FIGURES`](figures/)：`score_2x2.png`、`diagnosis_value.png`。  
- [`CODE`](code/)：`value_search.py`、`run_agents.py`、`value_trajectory.py`、`belief_collapse.py`、分析/绘图脚本。  
- [`SCENARIOS`](scenarios/)：`dev10.json`、`holdout30.json`、`freeze_phase5.sha256`。  
- [`session_lessons.md`](session_lessons.md)：从完整 session 提取的经验教训。  
- 原归档（Phase 1–4）：`/home/wtyopenclaw/project/西洋陆军棋研究/ataraxos-stratego-research-session-2026-12-23/`。

### 9.4 已规避的归档错误

- `THEORY_OF_VICTORY.md` §5 的 “33/33 visible / 2.94” 与 §2/ERRATA 冲突：本报告不使用旧数。  
- `structures.json` 的 `streak_kills`/`streak_hidden_targets` 仍可能包含切片 bug 的 inflated 值：本报告不引用。  
- material 起点不是 53.0，而是 142.0（不计 FLAG 的价值表求和）：本报告从游戏起始 0 差开始，不重复旧口径。  
- “wipe_out 全是败局”仅对 phase-1 的 180 局成立：本轮出现 wipe_out 胜局，报告已区分。
