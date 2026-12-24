# Phase 9：On-policy Q / DAgger（ranking 模型自己的 occupancy）

> **Correction (2026-12-24, Phase 10/13):** The `target_type=-1`→BOMB label bug invalidates the target=BOMB counts and hidden-BOMB conclusions in this report; the Phase 12 material-per-capture conclusion is also superseded by the wipeout terminal-flag-cleanup correction. See [`../CORRECTIONS.md`](../CORRECTIONS.md), [`../phase10/REPORT.md`](../phase10/REPORT.md), and [`../phase13/REPORT.md`](../phase13/REPORT.md). Historical text below is retained for audit.


**日期：** 2026-12-24  
**前作：** Phase 7（ranking distillation）、Phase 8（逐局失败复盘 + 官方通道尝试）  
**目标：** 解释 Phase 7 ranking 模型在 holdout 的失败是否来自 occupancy shift；在
ranking 模型自己的状态下采集 teacher Q，做 on-policy 微调。

**一句话结论：** ranking 模型在自己的 occupancy 上明显退化：top1 从 teacher-occupancy
CV 的 **0.324** 降到 **0.209**；theory 状态价值模型在同一些状态上仍有 **0.261**，
比 ranking 模型更稳。on-policy 微调离线把 top1 提到 **0.233**（仍低于同状态 theory
0.261），但 **在线 holdout30 达到 0.325（18–3–39）**：高于 Phase 7 学生 0.217
（+0.108，p=0.099）和 theory 0.308（+0.017，p=0.924）；是当前最好的**蒸馏纯程序**
点估计，但与 theory 的差距在 30 对样本下不显著，且仍低于 policy mirror 0.517、
teacher 0.583。

![onpolicy models](figures/onpolicy_models.png)

---

## 1. 数据与方法

- **学生/行为策略：** Phase 7 `ranking_pairwise_all`（166 维 theory 特征、线性 pairwise
  ranker；在线 holdout 0.217）。
- **数据：** 该学生自己在 dev10 的 20 局对局（不是 teacher 的 occupancy）：
  **5,554 个决策 / 65,029 个候选**；其中 10 个含终局候选决策排除，5,544 个用于评估。
- 在学生的每个决策上，用官方 value head 对同一批 top-K 候选计算 teacher Q；同时计算
  166 维候选 mean feature。学生的动作、teacher Q、候选集合全部对齐。
- **诊断：** 学生在这批自己 occupancy 状态上的决策质量；teacher 的候选 margin；
  与 Phase 7 teacher-occupancy CV 对比。
- **DAgger 微调：** 从 Phase 7 学生模型参数初始化（our-score `w=-coef_v`,
  `b=1-intercept`，使用学生的 feature mean/std 保持初始行为），在 on-policy 数据上
  用 pairwise-all 损失微调 200 epoch；5 折游戏级 CV（`pair_id % 5`）。最终模型在全部
  on-policy 数据上训练，用于 holdout30 在线评测。

## 2. 诊断：occupancy shift 有多大

| 指标（学生自己的 occupancy 状态） | top1 | mean regret | regret>0.01 |
|---|---:|---:|---:|
| **student（行为）** | **0.2087** | **0.01176** | 0.2217 |
| theory 状态价值（同一批状态） | **0.2614** | **0.00900** | 0.1726 |
| on-policy fine-tuned（student init，CV） | **0.2327** | **0.01092** | 0.1982 |
| on-policy fine-tuned（theory init，CV） | **0.2339** | **0.01087** | 0.1975 |

- 学生自己在 teacher-occupancy CV 的 top1 是 **0.3243**；到自己的 occupancy 只剩
  **0.2087**（−11.6pp）。theory 从 teacher-occupancy 的 0.2961 到学生状态 0.2614
  （−3.5pp）。**ranking 模型对 occupancy shift 明显更敏感。**
- teacher 在这些学生状态上的 top1–top2 margin 中位数 **0.00093**、83.2%<0.01、
  95.7%<0.05，与 teacher-occupancy Q 数据（0.00105）接近；状态难度相近，但学生
  模型在这些状态上的排序更差。
- theory 在学生的状态上 top1 0.2614、regret 0.00900，明显优于学生（0.2087/0.0176?），
  说明**在当前特征/数据下，状态价值理论模型比 Phase 7 ranking 模型更稳**。

## 3. on-policy 微调

- 微调从学生参数初始化，只改变参数；在 training folds 的 on-policy teacher Q 上
  用 pairwise-all 损失训练。
- 从 student 初始化：top1 **0.2087 → 0.2327**，mean regret **0.01176 → 0.01092**，
  regret>0.01 **0.2217 → 0.1982**；改善了学生自己的 occupancy 决策。
- 从 theory 初始化再在 on-policy 数据上微调：top1 **0.2339**、regret **0.01087**；
  与 student-init 结果几乎相同，但**低于微调前的 theory（0.2614 / 0.00900）**。
  即 theory 在这批学生状态上的原始 teacher-Q 排序更好，pairwise 微调反而退化。
- 两种初始化在**离线学生 occupancy CV** 上都收敛到约 0.233，仍低于 theory
  （0.2614 / 0.00900 / 0.1726）；但注意：离线是在"学生行为产生的状态"上评估，
  不等于微调后策略自己的在线表现。
- 5 折 top1：0.179、0.241、0.255、0.191、0.341；方差大，on-policy 数据只有 20 局。
- 这说明 DAgger 对 student 自身有效，但**仅用当前学生 occupancy + 166 维 mean feature +
  线性模型，还不足以超过 theory**；theory-init 微调甚至退化，说明这批 on-policy 数据
  不能把 theory 的排序优势保留下来。需要更强的表示/更大的行为策略覆盖（例如从 theory
  occupancy 采数据）。

## 4. 在线 holdout30

微调后的 student-init 模型（`phase9/models/ranking_onpolicy_finetune_linear.npz`，
166 维 theory 特征、线性 ranker，部署不加载 value head）对 holdout30 的 60 局：

| 程序 | 记录 | score |
|---|---|---:|
| **on-policy fine-tuned（本阶段）** | **18–3–39** | **0.325** |
| theory（Phase 6 状态价值） | 16–5–39 | 0.308 |
| openbook | 11–1–48 | 0.192 |
| Phase 7 pairwise_all（学生） | 11–4–45 | 0.217 |
| policy mirror | 31–0–29 | 0.517 |
| teacher value head（model access） | 35–0–25 | 0.583 |

配对（30 对，permutation/boot）：

- vs theory：+0.0167（p=0.924；boot CI −0.150…+0.183）——点估计略高，**不显著**。
- vs Phase 7 pairwise（学生）：+0.1083（p=0.099；boot CI 0.000…+0.225）——**接近显著**。
- vs openbook：+0.1333（p=0.127）。
- vs policy mirror：−0.1917（p=0.019）；vs teacher：−0.2583（p=0.0016）。
- 60 局 score 的 Wilson 95% CI 0.199–0.425；bootstrap 0.208–0.450。
- 训练只用 dev10 的 on-policy 数据；holdout30 未参与训练；这是同一 holdout 上的比较。

**这是 on-policy Q/DAgger 的直接收益：** 同一架构、同一特征、同一 teacher Q 目标，
从 Phase 7 学生参数初始化，仅用学生自己的 20 局 occupancy 数据微调，就在线从
0.217 提升到 0.325；超过 theory 的点估计但未达统计显著。

## 5. 解读与下一步

1. **occupancy shift 是 Phase 7 在线失败的直接证据，也是 on-policy 微调生效的证据。**
   同一个 ranking 模型在 teacher 状态上 top1 0.324，在自己的状态上 0.209；theory
   仅从 0.296 降到 0.261。用学生自己的 occupancy 数据微调后，在线从 0.217 提升到
   0.325；离线学生 occupancy CV 仍低于 theory，但**在线**点估计已略高于 theory。
   这说明离线在行为策略状态上的 top1/regret 不是微调后策略的充分指标；必须做在线
   策略评估。
2. **on-policy 微调能补一部分（+2.4pp top1），但仍不如 theory。** 原因可能是：
   - 学生自己的状态大多是长局、hidden BOMB/top2/flag 劣势（见 Phase 8 失败复盘）；
   - 166 维 mean feature + 线性模型容量有限；
   - on-policy 数据只有 20 局，且 teacher Q 标签不一定是学生 occupancy 上的好目标。
3. **下一步优先尝试：**
   - **重复/多种子**：当前 30 对、p=0.924 vs theory、p=0.099 vs student；需要更多
     holdout 对和多种子确认 0.325 是否是稳定提升。
   - **theory 行为策略的 DAgger**：theory 在线 0.308 是最强蒸馏基线；从其 occupancy
     采 Q 再微调，可能比从较弱 student 采数据更有效。theory-init 微调在离线为
     0.234，需在线验证。
   - **局部空间/per-world 非线性 ranker**：Phase 8 的 hidden BOMB/top2/flag 失败模式
     仍未解决；官方 global channel sum 不足，需要保留 10×10 空间结构。
   - 把 teacher-occupancy Q 与 on-policy Q 合并，防止 on-policy 微调忘掉教师分布。
   - 对 on-policy 微调模型本身的 **holdout 输局**再做一次 Phase 8 式复盘，确认它
     是否还输在 hidden BOMB/top2/flag。

## 6. 限制

- on-policy 数据来自 Phase 7 ranking 学生，不是从 theory 或新的学生策略；
- 5,554 决策 / 20 局；5 折 CV 的 top1 方差大；
- 166 维 mean feature + 线性模型；没有官方局部通道/per-world 非线性；
- 在线结果 18–3–39 / 0.325 只基于 30 对；vs theory 不显著，vs 学生 p=0.099；
- theory-init 微调模型未做在线；官方特征 ranker 的在线未完成；
- 训练只用 20 局 dev10 on-policy 数据；离线 CV 的 top1 方差大；
- teacher Q 来自公开 value head（训练/诊断），部署模型不加载 value head。

## 7. 文件

- 数据：`experiments/new/q_onpolicy_dev.npz`、`_meta.json`（5,554 决策 / 65,029 候选）。
- 诊断：`phase9/analysis/onpolicy_diagnostic.json`、`onpolicy_diagnostic.log`。
- 训练/评估：`phase9/train_onpolicy_finetune.py`、`phase9/analysis/onpolicy_cv.json`。
- 模型：`phase9/models/ranking_onpolicy_finetune_linear.npz`。
- 在线：`experiments/new/holdout_ranking_onpolicy_finetune.jsonl`（18–3–39，0.325）、
  `phase9/analysis/online_onpolicy_finetune.json`。
- theory-init 微调：`phase9/analysis/onpolicy_theory_init_cv.json`、
  `phase9/models/ranking_onpolicy_theory_init_linear.npz`。
