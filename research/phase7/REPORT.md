# Phase 7：候选 Q 排序蒸馏——从状态价值目标到决策损失

**日期：** 2026-12-24  


**Phase 9 后续（on-policy Q/DAgger）：** [`../phase9/REPORT.md`](../phase9/REPORT.md) — Phase 7 ranking 学生自己 occupancy 的 teacher Q 微调；在线 **0.325**（18–3–39），高于 Phase 7 学生 0.217 与 theory 0.308（+0.017 不显著）。

**Phase 8 后续（每局失败复盘 + 官方战术通道）：** [`../phase8/REPORT.md`](../phase8/REPORT.md) — 逐局复盘显示输局以中长局 wipe-out、top2 丢失、高子攻击 hidden BOMB 为主；官方 398 个 channel sum 未改善 CV（official pairwise margin 0.3047/0.01005，约等于 theory；低于 Phase 7 pairwise 0.3243/0.00883），在线未完成。

**前作：** Phase 6（`../phase6/REPORT.md`、`../phase6/DECISION_METRICS.md`）  
**一句话结论：** 在 166 维理论特征、同一线性模型容量、同一 dev10 教师候选 Q 数据上，
只把目标从“状态价值”换成“候选 Q 的 MSE”反而显著变差（top1 0.296→0.214）；把损失
换成**全候选对 pairwise ranking** 后，top1 0.296→**0.324**、mean regret 0.01054→**0.00883**、
captured gain 0.361→**0.465**，且 within-decision Q R² 从 −0.109 变为 **+0.053**。
**决策损失本身是对的，且相对候选 Q MSE 的提升高度显著（p<0.0001）；但相对状态价值
theory 的 20 局 CV 提升不显著（top1 p=0.149、regret p=0.190），在线 holdout30 也没有
改善：0.217 vs theory 0.308（pair Δ −0.092，p=0.217）、vs openbook 0.192（Δ +0.025，
p=0.792）。目前最好的纯程序仍是状态价值 theory（在线 0.308）。**

![CV models](figures/ranking_cv_models.png)

---

## 1. 为什么做这个实验

Phase 6 发现：

- value head 的状态价值 R²/AUC 很高，但搜索 P&L（在线 score）只部分迁移；
- 在 3,836 个教师决策的 Q 数据集上，状态 R²/AUC 更高的 MLP 的决策指标和在线都更差：
  top1 0.220 vs theory 0.298，mean regret 0.0130 vs 0.0105，在线 0.025 vs 0.308；
- 所有模型的 **within-decision Q R² 都是负的**：它们拟合“局面多好”的绝对水平，
  却没预测“同一局面下哪个候选更好”；候选间 Q 方差只占总方差 0.45%。

Phase 6 的下一步是：**在候选 afterstate 的 Q 标签上训练排序蒸馏模型**；这次也补上了
候选特征（mean feature）数据集，做同一特征/同一模型容量下的控制实验。

## 2. 数据

- 教师 value-head agent 在 dev10 的 10 对 = 20 局上按自己的策略下棋；对每个根状态记录
  top-K 候选、教师 Q（world average）、v1 base，以及每个候选的 **166 维理论特征在
  8 个采样世界上的均值**（这些特征正是 166 维 theory-linear 程序使用的特征）。
- **3,836 个决策、44,196 个候选**；20 局的 outcome/plies 与 Phase 5
  `dev10_value_openbook.jsonl` 完全一致（0 mismatch）；Q 数据集与 Phase 6 的
  `q_dataset_dev.jsonl` 决策、teacher、base 对齐。
- 16 个决策（166 个候选）包含“立即终局”的候选，特征均值与 teacher 的终局处理不一致，
  全部排除；实际训练/评估 **3,820 个决策、44,030 个候选**。
- 交叉验证按 `pair_id % 5` 做 **5 折游戏级 CV**：每折 2 对（4 局）验证、8 对（16 局）训练，
  所有 3,820 个决策恰好被验证一次。

**为什么用 mean feature？** 对线性模型，先在每个世界算特征、再平均预测，等价于先平均
特征、再预测；因此“mean feature + 线性”与部署时 `DistilledValueSearchAgent` 的
“per-world 线性、再平均”完全等价。这是一个干净的控制实验：特征、容量、数据相同，
只改变目标/损失。

## 3. 模型与损失

模型：`g(X)=z·w+b`，z 为标准化后的 166 维特征，g 预测 **我们的期望分数**
（teacher Q 的 our-score；部署时转成 opponent-value 线性模型）。

| 方法 | 目标/损失 | 初始化 |
|---|---|---|
| `theory`（基线） | Phase 1 状态价值 MSE；166 维 theory-linear | 既有模型 |
| `mlp`（基线） | Phase 1 状态价值 MSE；1486 维 MLP | 既有模型 |
| `mse_q` | 候选 Q MSE（Ridge alpha=1） | 无 |
| `pairwise_all` | 所有候选对 pairwise logistic，等权 | `mse_q` |
| `pairwise_margin` | pairwise logistic，按 teacher Q margin 加权 | `mse_q` |
| `pairwise_top` | pairwise logistic，top 参与对 ×6 权重 | `mse_q` |
| `listnet` | listwise softmax，teacher Q 作为软目标，T=0.01 | `mse_q` |
| `top1` | top-1 cross-entropy（teacher 选中候选），T=0.01 | `mse_q` |

损失定义（每个根状态，k 个候选）：
- `pairwise_all`：\(\frac{1}{|\mathcal P|}\sum_{(i,j)\in\mathcal P}\log(1+e^{-(g_i-g_j)})\)，
  \(\mathcal P=\{i,j:Q_i>Q_j\}\)；
- `pairwise_margin`：权重 \(Q_i-Q_j\)；
- `pairwise_top`：权重 \(1+5\cdot 1[i\text{ 或 }j=chosen]\)；
- `listnet`：\(-\sum_i q_i\log p_i\)，\(q=\mathrm{softmax}(Q/T)\)，
  \(p=\mathrm{softmax}(g/T)\)；
- `top1`：\(-\log p_{chosen}\)。
- 所有 ranking 模型从 `mse_q` 参数初始化，Adam(lr=0.01, weight decay=1e-4)，200 epoch；
  最终做单调线性校准 `a*g+c` 并 clip 到 [0,1]（a>0，不改变排序），再转成部署的
  opponent-value 线性模型（`coef_v=-a*w, intercept_v=1-(a*b+c)`）。

## 4. 离线结果（5 折游戏级 CV，3,820 决策）

| 方法 | top1 | mean regret | regret>0.01 | captured | within-Q R² | mean rank |
|---|---:|---:|---:|---:|---:|---:|
| theory 166（状态价值） | 0.2961 | 0.01054 | 0.178 | 0.3612 | −0.109 | 3.22 |
| MLP 1486（状态价值） | 0.2170 | 0.01305 | 0.220 | 0.2094 | −1.279 | 4.65 |
| **mse_q（候选 Q MSE）** | **0.2141** | **0.01386** | 0.265 | 0.1599 | −0.220 | 4.03 |
| **pairwise_all** | **0.3243** | **0.00883** | **0.157** | **0.4647** | **+0.053** | 3.04 |
| pairwise_margin | 0.3183 | 0.00956 | 0.164 | 0.4208 | +0.006 | 3.17 |
| pairwise_top | **0.3272** | 0.00990 | 0.162 | 0.3998 | −0.209 | **2.93** |
| listnet | 0.3037 | 0.01090 | 0.187 | 0.3393 | −0.003 | 3.11 |
| top1 | 0.2649 | 0.01207 | 0.232 | 0.2687 | −0.005 | 3.78 |

**主要发现：**

1. **只把目标从状态价值换成候选 Q 的 MSE 会显著变差。**
   `mse_q` 相对 theory：top1 −0.082（game-clustered 95% CI [−0.125, −0.039]，p=0.0008），
   mean regret 反而增加 0.0033（p=0.0021）。候选 Q 的 MSE 仍被绝对水平/决策均值主导，
   没有学到真正的候选差分（within-Q R² −0.220）。
2. **换成 pairwise ranking 后明显改善；损失本身是关键。**
   `pairwise_all` 相对 `mse_q`：top1 +0.110（CI [0.052, 0.162]，p=0.0001），
   mean regret 降低 0.00503（CI [0.00276, 0.00820]，p<0.0001）。
   两者使用完全相同的特征、数据、模型容量和初始化，只改变了损失。
3. **相对状态价值 theory 基线，点估计改善但统计上尚不显著，在线也没有兑现。**
   `pairwise_all` 相对 theory：top1 +0.028（CI [−0.007, +0.055]，p=0.149），
   mean regret 降低 0.00171（CI [−0.00042, +0.00424]，p=0.190）。
   20 局（3,820 决策）的 game-clustered 检验下，这个提升还不足以超过 5% 显著线。
   在线 holdout30 上 ranking 模型 0.217 vs theory 0.308（p=0.217）；离线 CV 的点估计
   提升没有转化为在线收益。
4. **不是所有“更决策导向”的损失都更好。**
   - `pairwise_top` top1 最高（0.327）、mean rank 最好（2.93），但 mean regret
     0.00990、captured 0.400，不如 `pairwise_all`（0.00883、0.465）；
   - `top1` 损失 top1 只有 0.265、regret 0.01207；只优化 top-1 标签没有优化 regret；
   - `pairwise_margin` 与 `pairwise_all` 接近；`pairwise_all` 在 regret/captured 上略好
     （对 pairwise_margin 的 regret 差 +0.00072，CI [0.00008, 0.00175]，p=0.059）。
5. **只有 pairwise 模型把 within-Q R² 做到正数。**
   `pairwise_all` +0.053、`pairwise_margin` +0.006；其余模型仍为负。说明 pairwise 损失
   确实在学候选差分，而不是只拟合决策均值。
6. **从强状态价值先验初始化（theory init）并不优于从 `mse_q` 初始化。**
   `pairwise_all_theory_init` 的 CV：top1 0.3228、regret 0.00903、captured 0.4529、
   within-Q R² +0.052；与 `pairwise_all` 几乎相同，未超过它。排序损失的最终解
   似乎对初始化不敏感，主要由候选 Q 数据和 ranking 目标决定。

## 5. 在线 holdout30

**最终模型：** `phase7/models/ranking_pairwise_all_linear.npz`（CV 上 regret/captured 最好的
pairwise-all；基于 dev10 教师候选 Q，部署时不加载 value head）。fresh holdout30，30 对 = 60 局。

| 条件 | W–D–L | score | pair-bootstrap 95% CI |
|---|---:|---:|---|
| `llm_openbook` (v1) | 11–1–48 | 0.192 | [0.083, 0.317] |
| **ranking pairwise_all** | **11–4–45** | **0.217** | [0.108, 0.342] |
| `distilled_theory`（Phase 6 纯程序） | 16–5–39 | **0.308** | [0.183, 0.442] |
| value head teacher | 33–4–23 | **0.583** | [0.467, 0.700] |
| policy mirror | 16–30–14 | 0.517 | [0.433, 0.600] |

Pairwise (pair-level) comparisons:

- `ranking − theory` = **−0.092**，95% CI [−0.217, +0.033]，p=0.217；**不显著**。
- `ranking − openbook` = **+0.025**，95% CI [−0.092, +0.150]，p=0.792；**不显著**。
- `ranking − value teacher` = −0.367（p=0.00005）；`ranking − policy mirror` = −0.300（p=0.00075）。
- ranking 的在线 score 略高于 v1 openbook，但远低于状态价值 theory 和 value head；
  它没有复现教师搜索收益。

**如何解读：** 这次在线结果与 20 局 CV 的“不显著”一致：pairwise ranking 相对 theory 的
离线点估计提升没有转化为在线 P&L。与此同时，它相对候选 Q MSE 的离线提升是高度显著的
（top1 +0.110，p<0.0001；mean regret −0.00503，p<0.0001），说明**损失/目标确实改变了
决策质量**；但 teacher-occupancy 的决策指标仍不等于在线收益。可能原因：

1. **occupancy shift**：排序模型是在教师的 top-K 候选上训练的；它自己下棋时访问的
   状态和候选分布不同。理论模型用 180 局 Phase 1 状态（多 v1 代理）训练，泛化可能更好。
2. **teacher-Q 标签依赖教师策略**：在教师轨迹上教师 Q 是好的排序目标，但在排序模型
   自己的状态上不一定；off-policy 目标没有覆盖自己的 occupancy。
3. **mean-feature 线性模型的容量**：候选特征为 8 个世界均值，线性模型无法表达教师
   value head 对真实隐藏类型的非线性依赖；教师 Q 的候选差分本身只有 ~0.001 量级。
4. **20 局训练数据/模型选择**：ranking 模型训练数据少，离线 CV 相对 theory 的提升
   本身不显著（p≈0.15–0.19）；在线结果进一步说明它可能只是噪声/过拟合。
5. **校准/部署**：模型在 teacher Q 上做单调校准，但在自己的状态分布上可能偏离；
   严格检查需记录 ranking agent 自己的候选分数与 clip 比例。

**结论：** 这次实验把“状态价值 MSE vs 候选 Q ranking”的控制对比做出来了：
- 候选 Q MSE **显著差于**状态价值（top1 0.214 vs 0.296）；
- pairwise ranking **显著优于**候选 Q MSE（top1 0.324 vs 0.214），并在离线 top1/regret/
  captured/within-Q R² 上超过 theory 的点估计；
- 但相对 theory 的离线提升不显著，在线 holdout 也没有改善。**ranking 损失是必要的，
  但 teacher-occupancy 的 Q 排序仍不足以提升在线搜索；目前最好的纯程序仍是 theory
  （0.308），teacher value head 是 0.583。**

### 5.1 theory-init 消融（未在线）

`pairwise_all_theory_init` 从状态价值 theory 模型初始化，再 pairwise 微调：
CV top1 0.3228、mean regret 0.00903、captured 0.4529、within-Q R² +0.0515；与
`pairwise_all`（0.3243/0.00883/0.4647/+0.0530）几乎相同。**初始化不是关键，候选 Q
数据和 ranking 目标才是。** 该模型未跑在线；可作为下一步“保留 theory 行为、再做
ranking 微调”的候选。


## 6. 理论解释

**为什么候选 Q 的 MSE 不够？** 候选 Q 的绝对水平在决策之间变化很大（Phase 6：候选间
方差只占总方差 0.45%）。MSE 的最优解会优先拟合决策间均值；候选排序所需的差分信号很小，
在 20 局训练数据上很容易被正则化/噪声淹没。Q-MSE 的 top1 0.214 甚至低于状态价值
theory 0.296，说明“把目标换成 Q”本身不等于决策对齐。

**为什么 pairwise 有效？** pairwise 损失只消费候选之间的相对顺序，不受决策间均值影响；
每个决策贡献 66 对候选，等权训练会让模型把容量集中到“哪个更好”的差分上。`pairwise_all`
的 within-Q R² 转正、top1/regret/captured 同时改善，说明它学到了状态价值模型没有的
候选差分。`pairwise_top`/`top1` 过度关注 top-1，反而牺牲了 regret；`pairwise_all` 的
全对目标更接近“选错会损失多少”的 decision regret。

**一个统计上的提醒：** 20 局的 game-clustered CV 对“relative to theory”的提升还没有
显著性；3,820 个决策不是 3,820 个独立样本。在线 holdout30 的结果才是最终判断。

## 7. 限制

- 166 维 theory 特征（没有官方 `threatened/evaded/actively_adj/deathstatus/protected`
  通道；没有完整 move memory）；特征为 8 个采样世界的均值。
- 线性模型容量有限；没有训练非线性 ranker。
- 20 局 dev10 教师 occupancy；16 个含终局候选的决策被排除；Q 数据集与在线策略的
  occupancy 仍不同（off-policy）。
- 离线 CV 相对 theory 的提升不显著；可能需要更多游戏/更多特征/更强模型。
- 在线对手仍是 policy-only Ataraxos；openbook 信念仍是 T2；教师只在训练时使用，
  部署模型不加载 value head。
- 排序模型仍可能利用 value head 的标签偏差；教师自身不是完美值函数。

## 8. 下一步

1. **官方 tactical 通道/history**：加入 value head 使用的 43–354 通道的聚合特征，
   而不是只用 166 维手写理论特征。
2. **非线性 ranker**：用 pairwise/listwise 损失训练 MLP/transformer，直接在
   per-world 特征上（而非 mean feature）做候选排序。
3. **on-policy Q 数据**：用排序模型自己的 occupancy 采数据，DAgger；检查 Q 指标与
   在线相关性。**这是解释本次离线→在线落差的直接下一步。**
4. **更强正则/集成**：`pairwise_all` + `pairwise_margin` 集成；理论和排序损失联合；
   更多游戏。
5. **继续用决策指标选模型**：top1、decision regret、captured、within-Q R²；不要回到
   只用状态 R²/AUC。

## 9. 文件与复现

- 数据：`experiments/new/q_features_dev.npz`、`q_features_dev_meta.json`
  （候选 mean feature + teacher Q；3,836 决策/44,196 候选）。
- 训练：`phase7/train_ranking_models.py`（CV + 6 种最终模型）；
  `phase7/train_theory_init_ranker.py`（theory-init 消融）。
- 结果：`phase7/analysis/ranking_cv.json`、`ranking_cv_preds.npz`、
  `ranking_cv_paired.json`、`ranking_theory_init_cv.json`。
- 模型：`phase7/models/ranking_*_linear.npz`（含 `pairwise_all` 和
  `pairwise_all_theory_init`）。
- 图：`phase7/figures/ranking_cv_models.png`。
- 在线：`phase7/results/holdout_ranked_pairwise_all.jsonl`、`phase7/analysis/online_ranking_pairwise_all.json`。

```bash
cd /home/wtyopenclaw/project/西洋陆军棋研究/work/root
source ../tools/miniconda3/etc/profile.d/conda.sh && conda activate ataraxos24
export PYTHONPATH=$PWD:$PWD/repos/ataraxos OMP_NUM_THREADS=4

python scripts_new/q_features_probe.py --max-pairs 10 \
  --out experiments/new/q_features_dev.npz \
  --meta-out experiments/new/q_features_dev_meta.json
python phase7/train_ranking_models.py --cv --final --epochs 200
python phase7/analyze_cv_paired.py
python phase7/train_theory_init_ranker.py

python scripts_new/run_agents.py --agent distilled_openbook --opponent ataraxos \
  --scenario experiments/new/holdout30.json \
  --out experiments/new/holdout_ranked_pairwise_all.jsonl \
  --run-id holdout_ranked_pairwise_all \
  --distilled-model phase7/models/ranking_pairwise_all_linear.npz
```
