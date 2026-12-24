# 决策指标：为什么 R²/AUC 不是“蒸馏得好不好”的正确衡量

**日期：** 2026-12-24  

**Phase 7 后续：** [`../phase7/REPORT.md`](../phase7/REPORT.md) — 在候选 Q 上训练 pairwise/listwise/top1 排序模型；与 `mse_q` 对比，验证了损失（而非仅目标）是关键。
**问题：** 蒸馏 value head 时，我们用 R²/AUC/Brier 衡量“像不像教师”；但最终用的是
`argmax` 选一个动作。预测准不等于决策对，就像预测准不等于赚钱。这个衡量标准本身需要
从决策理论重新定义。

**一句话回答：** 你的直觉是对的。**R²/AUC/Brier 是“预测误差”指标，不是“决策收益”指标。**
搜索真正消费的是候选动作之间的**价值差（margin）**和**选择遗憾（regret）**。在教师
value-head agent 的实际 dev10 对局上，top-K 候选的 top1–top2 margin 中位数只有
**0.00105**；而蒸馏模型的 **within-decision Q RMSE 是 0.026（theory）/0.038（MLP）**，
是 margin 的 25–36 倍。绝对状态价值或绝对 Q 拟合得再好，也不足以排序这些几乎并列的
候选。

---

## 1. 决策的数学形式

对一个根状态 \(s\)，v1 启发式给出 top-K 候选集合 \(C(s)\)。每个候选动作 \(a\) 之后
（对手回合）有若干采样世界 \(w\)，教师 value head 给出

\[
Q(a\mid s) = \frac{1}{W}\sum_w \left[1 - V_{\text{teacher}}(s_{a,w})\right].
\]

教师选择 \(a^\* = \arg\max_{a\in C(s)} Q(a\mid s)\)；蒸馏程序选择
\(\hat a = \arg\max_{a\in C(s)} \hat Q(a\mid s)\)。

- **搜索真正消费的是排序/差分 \(Q(a_1)-Q(a_2)\)**，不是绝对水平 \(Q(a)\)。
  任何单调变换 \(f\) 都不改变 \(\arg\max\)；温度/校准/绝对水平对决策无关。
- **决策遗憾**：

\[
R(s) = Q(a^\*\mid s) - Q(\hat a\mid s) \ge 0.
\]

- **候选 margin**：

\[
\Delta(s) = Q(a_1\mid s) - Q(a_2\mid s).
\]

  若 \(\Delta(s)\) 远大于模型的差分误差，预测误差不会改变决策；若 \(\Delta(s)\) 很小，
  很小的误差就会翻转选择。R²/AUC 对所有状态一视同仁，完全忽略 \(\Delta(s)\) 和
  动作集合的大小。

- **正确的评价分布**不是 v1 的边际状态分布，而是**策略自身的 occupancy
  \(d_\pi(s)\) 与候选集合分布**。训练集来自 v1 对局（选中的动作沿线），而搜索比较的
  是反事实候选 afterstate；这是分布偏移。value-agent 状态更难（见 §3）也说明了这一点。

**一个简单的误差界。** 若对每个状态有 \(|\hat V(s)-V(s)|\le \varepsilon\)，则候选
\(Q\) 的误差至多 \(\varepsilon\)，两个候选的差分误差至多 \(2\varepsilon\)。搜索只有在
\(\hat Q(a_1)-\hat Q(a_2)\) 的**符号**与教师一致时才做对；当 margin
\(\Delta\ll \varepsilon\) 时，这个符号基本由误差决定。R²/AUC 控制的是平均绝对误差，
并不控制这个“小差分符号”。这里状态值 RMSE 约 0.10–0.16（\(\varepsilon\sim0.1\)），而实测
within-Q RMSE 为 0.026–0.038；候选 top1–top2 margin 中位数只有 0.00105——误差界比真实
margin 松了约两个数量级。

这一视角与 decision-focused learning / smart predict-then-optimize 的问题设置一致
（Elmachtoub & Grigas, *Smart Predict-then-Optimize*, 2022；Donti et al.,
*Task-based end-to-end model learning in stochastic optimization*, 2017），也与
RL 中“value error 与 policy performance 不等价”的性能差异引理相呼应；区别在于这里
的一步搜索把问题具体化为“候选集合上的排序/遗憾”。

## 2. “预测准 ≠ 赚钱”的对应

| 交易 | 这里的搜索 |
|---|---|
| 预测价格/因子 | 预测状态价值 \(V(s)\) |
| 预测误差/因子 R² | 状态价值 R²/AUC/Brier |
| 预期 edge（很小的价格差） | 候选 margin \(\Delta(s)\) |
| 下单/仓位选择 | \(\arg\max_a \hat Q(a)\) |
| 实际 P&L | 在线 score（最终胜负） |
| 滑点/交易成本 | 对手下一步应手、隐藏信息、采样噪声 |
| 回测分布 vs 实盘分布 | v1 状态分布 vs 策略 occupancy / 候选 afterstate 分布 |

交易里 R² 高的因子策略也可能亏钱：当预测误差大于微小 edge、或实盘分布变了、
或买卖决策把误差放大。这里完全同理：**MLP 离线状态 R²=0.935、Q overall R²=0.895，
但在线 score 只有 0.025；理论线性状态 R²=0.876、Q overall R²=0.825，在线 0.308；
教师 value head 在线 0.583。** 离线预测精度与在线 P&L 的相关性可以很弱，甚至反向。

## 3. Q 数据集：直接测决策指标

### 3.1 数据与验证

`scripts_new/q_dataset_probe.py` 让教师 value-head agent（openbook, top-K=12, W=8）
在 dev10 的 10 对 = 20 局上按自己的策略下棋；它每次决策仍是教师 value head 的选择，
但同时在**同一批 top-K 候选 afterstate、同一批世界**上计算 6 个蒸馏模型的预测。
得到 **3,836 个决策**，平均 11.5 个候选。20 局的 outcome 与 plies 与 Phase 5
`dev10_value_openbook.jsonl` **完全一致（0 mismatch）**——所以这是教师真实 occupancy，
不是另一个玩具分布。

| Q 数据集统计 | 结果 |
|---|---:|
| 教师 value top1–top2 margin 中位数 | **0.00105** |
| 均值 | 0.00790 |
| margin < 0.01 / < 0.05 / < 0.14 | **85.6% / 96.8% / 99.1%** |
| v1 base score 的 top1–top2 margin 中位数 | 0.39（不同单位，仅作对照） |
| 教师选择与 v1 base top1 不同的比例 | **88.3%** |
| 决策级 Q 方差分解 | 总方差 0.1362；within **0.000613**；within 占比 **0.45%** |
| within-decision Q 标准差 | 0.02475 |
| 决策间（between） | 99.55% |

**关键：候选之间的 Q 差异只占总 Q 方差的 0.45%。** 99.55% 的 Q 方差是“不同局面之间”
的差异。任何绝对 R² 都会被这 99.55% 主导；而决策只需要那 0.45% 里的 top 差分。

![decision margins](figures/decision_margins.png)

### 3.2 现有蒸馏模型的决策指标（3,836 个决策）

| 模型 | 状态 R² / AUC | Q overall R² | **Q within R²** | **top1 agreement** | mean regret | captured value gain | 在线 score |
|---|---:|---:|---:|---:|---:|---:|---:|
| **theory 166** | .876 / .948 | .825 | **−0.092** | **0.298** | **0.0105** | **36.1%** | **0.308**（holdout） |
| core 53 | .859 / .943 | .829 | −0.163 | 0.277 | 0.0112 | 31.9% | 早停（dev 负向） |
| MLP 1486 | **.935 / .950** | **.895** | **−1.238** | 0.220 | 0.0130 | 21.0% | 0.025（dev） |
| all linear | .802 / .943 | .757 | −0.468 | 0.184 | 0.0132 | 19.7% | 未跑 |
| ultra 24 | .821 / .936 | .679 | −0.432 | 0.204 | 0.0130 | 20.7% | 早停（dev 负向） |
| material 86 | .841 / .936 | .753 | −0.549 | 0.147 | 0.0188 | −14.3% | 未跑 |

（`captured value gain` = \([\mathbb{E}Q(\hat a)-\mathbb{E}Q(a_{v1})]/[\mathbb{E}Q(a^*)-\mathbb{E}Q(a_{v1})]\)，
即相对 v1 top1 捕获了教师多少“选择增益”；教师平均增益为 0.0164。）

**这张表直接验证了你的判断：**

- **MLP 在状态 R²/AUC 和 Q overall R² 上都是最好的**（.935/.950、.895），
  但它的 **Q within R² 是 −1.238**：在候选之间，它的预测比“直接用该决策的均值”还差；
  它的 top1 agreement 只有 0.220，mean regret 0.0130，在线 0.025。
- **theory 166 的状态 R²/AUC 和 Q overall R² 都低于 MLP**，但 Q within R² = −0.092
  （虽仍略负）、top1 0.298、mean regret 0.0105、captured 36.1%，在线 0.308。
- **决策指标（top1 / regret / captured）的排序与在线 score 一致；状态 R²/AUC 的排序不一致。**
  这是“预测准 ≠ 赚钱”在这个游戏里的直接证据。
- **所有模型的 Q within R² 都是负的**：它们能拟合“局面有多好”的绝对水平，却几乎
  没有预测“同一局面下哪个候选更好”的差分。theory 的 −0.092 已是最好的，但离 0 还有距离。

![decision metric reversal](figures/decision_metric_reversal.png)

（散点仅 6 个模型，作示意；不是统计拟合。x 轴是离线 R²，y 轴是 Q 数据集 top1。）

**口径说明：** Q 数据集是 dev10 教师 occupancy（20 局）；theory 的在线 score 0.308 是
holdout30，MLP 的 0.025 是 dev10。它们不是同一批状态，但**模型排序（theory > MLP）
一致**。Q 数据集衡量的是一步 decision regret / 捕获的教师 Q 增益，不是最终 P&L；
它比状态 R²/AUC 更接近决策，但仍不能替代在线配对比较。另外，margin 是教师在 top-K
候选上的**预测**价值差，不是真实游戏的理论 edge；within-Q RMSE 也不是严格的 Q 差分
误差（候选间误差可能相关）。但 Q 数据集已直接给出 top1/regret/captured，且在线排序一致。

### 3.3 但 pairwise/Kendall 也不能单独当指标

| 模型 | pooled pairwise acc | pairwise no-ties | Kendall τ | top1 | mean regret |
|---|---:|---:|---:|---:|---:|
| theory | 0.495 | **0.690** | 0.370 | **0.298** | **0.0105** |
| MLP | **0.604** | 0.604 | 0.204 | 0.220 | 0.0130 |
| material | 0.219 | **0.737** | **0.423** | 0.147 | 0.0188 |

- MLP 的 pooled pairwise（0.604）高于 theory（0.495），但 top1/regret/在线都更差；
  它把很多“容易的、差距大的”候选对排对了，却选不对 top1。
- material 的 no-tie pairwise（0.737）和 Kendall（0.423）甚至最高，但 top1 只有 0.147、
  regret 0.0188、captured 为负：它只学到粗排序，无法在 top 处做决定。
- **线性模型预测存在大量精确并列**：theory 的候选对并列率 27.9%、top1 并列率 29.7%；
  MLP 为 0。pooled pairwise 把并列 counted 为错，Kendall 忽略并列，所以两者数值会分叉。
  这也是为什么 top1/regret（配合 base tie-break）比 pairwise 更接近实际决策。
- 另外，教师 top1 在模型排序中的平均名次：theory 3.21、MLP 4.64、core 3.13；
  core 的平均名次略好，但 top1（0.277）、regret（0.0112）、captured（31.9%）都低于
  theory。名次也是辅助指标，不能替代 top1/regret。
- 因此：**全局 pairwise/Kendall 是诊断，不是最终指标；最终用 top1 agreement、decision
  regret、selected-action value（以及 margin 分桶 regret）**。如果只用 pairwise，
  material/MLP 会被误判为“不错”。

### 3.4 为什么小 margin 下误差会主导决策

- 教师 margin 中位数 **0.00105**；模型 within-Q RMSE **0.0264（theory）/0.0378（MLP）**。
  中位 margin 只有误差的 **1/25～1/36**；约 **94% / 95.5%** 的决策 margin 小于
  theory/MLP 的 within-Q RMSE；99.1% 小于 0.14（state-value RMSE 约 0.10–0.16，overall / value-openbook）。
- 教师 value head 在 88.3% 的决策上选了不同于 v1 top1 的动作。它在做一个
  **高精度、微小差分的 reranking**；而蒸馏模型在候选之间的误差比这个差分大一到两个数量级。
- 状态价值的 R² 和 Q overall R² 主要反映“局面级”的 Q 均值差异（占总方差 99.55%），
  不反映候选差分（0.45%）。所以“绝对 R² 很高”与“决策很差”可以同时成立。

## 4. 真正该用什么指标

### 4.1 离线决策指标

对同一组根状态、同一批 top-K 候选、同一套教师 Q：

| 指标 | 定义/含义 | 推荐度 |
|---|---|---|
| **Top-1 agreement** | \(\hat a == a^\*\) 的比例 | 必报 |
| **Decision regret** | \(R(s)=Q(a^\*)-Q(\hat a)\)：mean/median/尾部；>0.01、>0.05 比例 | 必报 |
| **Capture gain** | \([\mathbb{E}Q(\hat a)-\mathbb{E}Q(a_{v1})]/[\mathbb{E}Q(a^\*)-\mathbb{E}Q(a_{v1})]\) | 必报 |
| **Margin-bucketed top1/regret** | 按教师 margin 分桶（<0.01, .01-.05, >.05） | 必报 |
| **Selected-action value** | \(\mathbb{E}Q(\hat a)\)，并与 v1 top1、教师 best 对比 | 必报 |
| **Within-decision Q R²/RMSE** | 预测候选差分的能力；负值 = 还不如用决策均值 | 强烈建议 |
| **Mean rank of teacher top1** | 教师 best 在模型排序中的平均名次 | 辅助 |
| **Top2-pair accuracy** | 模型是否把教师 top1 排在 top2 之上 | 辅助（注意它不等于 top1） |
| **Occupancy-weighted regret** | 按策略实际访问状态分布加权 | 最终离线目标 |
| **Online score** | 真 P&L | 最终裁决 |

**不要再用**：只用 state-value R²/AUC/Brier；只用 Q overall R²；只用 pooled pairwise/Kendall。
这些是预测/全局排序诊断，不是决策收益。

### 4.2 训练目标

- 训练数据必须是**候选 afterstate 的 Q 标签**：在教师轨迹的根状态上取 top-K 候选，
  用教师 value head 做 world-average；而不是只取实际对局沿线的状态价值。
- 损失用 pairwise/listwise ranking 或 SPO/regret surrogate：
  - pairwise hinge：对 \(Q_i>Q_j\) 的候选对，惩罚 \(\max(0, m-\hat Q_i+\hat Q_j)\)；
  - 重点权重放在 top 候选对（top1 vs top2、top1 vs 其他）和**小 margin** 决策；
  - 不要只优化整体 Q MSE，因为它被 99.55% 的 between-decision 方差主导。
- 在**策略自己的 occupancy** 上继续训练（DAgger/on-policy Q 数据），因为教师占用
  与蒸馏策略占用不同。
- 如要做小模型追上教师：加入官方 `threatened/evaded/actively_adj/deathstatus/protected`
  通道、history；或直接学习 Q（动作条件），而不是只学生成状态价值。

## 5. 下一步

1. **给 Q 数据集加特征**：当前 Q 数据集已存候选动作、教师 Q、6 个模型预测，但还没有
   每个候选的 1,486 维特征。下一步在 `q_dataset_probe.py` 中把 `X` 按候选存成
   npz（决策索引 + candidate Q + X），即可做排序训练。
2. **训练排序模型**：用 top-K 候选的教师 Q 做 pairwise/listwise/regret 损失；在
   held-out 游戏上看 top1/regret/captured，而不是 R²/AUC。
3. **在线验证**：在 holdout30 上做配对比较；最终看 score。
4. **on-policy/occupancy**：用蒸馏策略自己的轨迹收集 Q 数据；检查 Q 指标是否预测在线。
5. **官方通道/历史**：补上 value head 使用但手写特征缺失的战术特征。

**结论：** 你的判断是对的。上一轮的 R²/AUC/Brier 衡量的是“预测值像不像教师”，不是
“蒸馏后能不能下对棋”。在这个游戏里，候选价值差中位数仅 0.00105，而模型 within-Q
误差 0.026–0.038；绝对预测精度和搜索 P&L 之间存在本质的、可以量化的错位。
Q 数据集直接证明：**theory 的 top1 0.298 / regret 0.0105 / 在线 0.308；MLP 的
top1 0.220 / regret 0.0130 / 在线 0.025**，而 MLP 的状态 R² 和 Q overall R² 反而更高。
下一轮应改为**候选排序/决策遗憾**的衡量与训练目标。
