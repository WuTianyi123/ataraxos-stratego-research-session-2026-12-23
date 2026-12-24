# Phase 5–9 综合整理：从 value-head 蒸馏到 on-policy DAgger

> **后续更正（2026-12-24，Phase 10–13）：** Phase 8 的 `target=BOMB` 统计因 `target_type=-1` 标签 bug 撤回；Phase 12 的 material “每次被吃价值”因 wipeout 终局旗清理污染而撤回。以 [`CORRECTIONS.md`](CORRECTIONS.md) 与 [`PHASE10_13_SYNTHESIS.md`](PHASE10_13_SYNTHESIS.md) 为准。

**整理日期：** 2026-12-24（Asia/Shanghai）  
**范围：** Phase 1–4 之后的继续研究；Phase 1–4 的报告与原始归档见 `report.md`、
`report_phase2.md`、`report_phase3.md`、`report_phase4.md`。

**一句话结论：** Phase 5 证明“一步之后的非即时价值评估”是之前启发式的核心瓶颈：
把公开 Ataraxos value head 接到同一个 afterstate 候选集上，holdout 从 0.192 提升到
0.583（model-access）。Phase 6–7 把 value head 蒸馏为程序：离线状态价值拟合很好，
但状态 R²/AUC 不能预测搜索/排序；候选 Q 排序蒸馏在离线决策指标上修复了 Q-MSE，却
没有带来在线收益。Phase 8 逐局复盘把失败定位到长局物质消耗、top2 丢失、高子攻击
hidden BOMB 和旗防问题；官方 398 个通道的全局和在 CV 上没有改善。Phase 9 用
ranking 学生自己的 occupancy 采 teacher Q 做 DAgger，微调后在线 holdout 达到
**0.325（18–3–39）**，是目前**蒸馏/排序纯程序**的最佳点估计，但与 theory 0.308
的 +0.017 不显著，仍低于 policy mirror 0.517 和 teacher 0.583。

> **信息边界：** Phase 5–9 的 teacher 是公开的 Ataraxos value head（model access），
> 部署模型不加载 value head；对手是公开的 Ataraxos-42400 EMA **policy-only** 对手，
> 不是完整 Ataraxos；openbook 使用公开 setup 池（T2）；holdout 是 30 对/60 局，
> 多个关键差异在 30 对下不显著；带“on-policy”的模型只用 dev10 的 20 局训练。

---

## 1. 阶段总览

| 阶段 | 做法 | 关键结果 |
|---|---|---|
| Phase 5 | 用公开 value head 做 1 步 afterstate 搜索（K=12, W=8, openbook 信念）；同一批候选对比 openbook 启发式 | holdout30：teacher **0.583**（33–4–23）；openbook **0.192**（11–1–48）；generic .017；policy mirror .517；teacher−openbook +39.2pp（p=0.0001） |
| Phase 6 | 收集 65,310 状态 / 28,292 dev；蒸馏 value head 状态价值（166 维 theory linear、1486 维 MLP 等）；再接入 afterstate 搜索 | 离线：theory R² .876 / AUC .948；MLP R² .935 / AUC .950；teacher AUC .959。在线：theory **0.308**，MLP dev .025；教师 .583。Q 数据集 3,836 决策：theory top1 .298/regret .0105，MLP .220/.0130，但 MLP 状态 R²/AUC 更高 |
| Phase 7 | 候选 Q 排序蒸馏（pairwise_all / margin / top / listnet / top1 / Q-MSE），3,820 决策 / 44,030 候选，5 折游戏 CV | CV：pairwise_all **top1 .3243 / regret .00883 / captured .4647 / within Q R² +.053**；theory .2961/.01054/.3612/−.109；Q-MSE .2141/.01386/.1599/−.220。在线：ranking **0.217**，theory .308，openbook .192；ranking−theory p=.217，ranking−openbook p=.792 |
| Phase 8 | 逐局失败复盘（teacher value 轨迹、终局、top2/material/flag、最差步）；官方 infostate 398 个通道求和作为新特征 | 输局 45 vs 39；64% wipe-out；中位 739 vs 590 plies；top2 37/45 vs 38/39；最差 25 步 target BOMB 17/25 vs 15/25；flag_capture 且 material≥0 4/16 vs 0/14。official channel sum CV 未改善；official online 未完成 |
| Phase 9 | 在 Phase 7 ranking 学生自己的 dev10 occupancy 上采 teacher Q（5,554 决策 / 65,029 候选）；on-policy 微调（student-init / theory-init）；holdout30 在线 | 学生自己 occupancy top1 **.2087**（teacher-occupancy CV .3243）；同状态 theory .2614；微调 .2327/.2339。在线 student-init 微调 **0.325（18–3–39）**；vs theory .308 +.017 (p=.924)，vs Phase 7 学生 .217 +.108 (p=.099)，vs openbook .192 +.133 (p=.127) |

---

## 2. 关键结果

### 2.1 Phase 5：瓶颈是 afterstate 价值

- 同样候选集/信念，纯启发式 holdout 0.192；换成 value head 的 1 步 afterstate
  评估后 0.583；value head 对胜负的 AUC 在 ply 10 约 0.49，ply 50 约 0.85，
  ply 100 约 0.92——真正的分水岭在中盘。
- 这证明之前“规则不够/信息不足”不是唯一瓶颈；主要缺口是**无法评估非即时价值**。
- 但 0.583 是 model-access 条件，且与 policy mirror .517 的差异 +0.067 不显著；
  不能称为稳定战胜 policy-only Ataraxos。

### 2.2 Phase 6：状态价值可蒸馏，但状态指标不等于决策质量

- 166 维 theory 线性程序对 teacher 价值 R² .876、对实际胜负 AUC .948；1486 维
  MLP R² .935 / AUC .950；teacher AUC .959。
- 但接回在线搜索：theory .308，MLP dev .025；teacher .583。
- 候选 Q 数据集（3,836 决策）中 teacher 的 top1–top2 margin 中位数仅 **.00105**；
  候选间 Q 方差只占总方差的约 **0.45%**，within-decision Q R² 对所有模型为负。
- **结论：** 状态 R²/AUC 主要拟合“局面有多好”，不能预测“同一局面下哪个候选动作
  更好”；需要候选 Q/排序目标。

### 2.3 Phase 7：排序损失显著改善离线决策指标

- 5 折游戏级 CV：pairwise_all 相对 Q-MSE：top1 +.110（p=.0001）、regret
  −.00503（p<.0001）、captured 显著更好；relative to theory：top1 +.028（p=.149）、
  regret −.00171（p=.190），未显著。
- 在线：ranking 0.217 vs theory 0.308（−.092，p=.217）；ranking 相对 openbook
  +.025（p=.792）；相对 teacher 显著更差（p=.00005）。state-value theory
  仍是当时最好的纯程序。
- **结论：** 损失对齐很重要，但候选 Q 排序蒸馏仍未转化为在线收益；需要解释
  occupancy shift。

### 2.4 Phase 8：失败模式

- 用 teacher value head 重放 Phase 7 的 holdout：
  - 输局：ranking 45（29 wipe-out / 16 flag-capture），theory 39（25/14）。
  - 输局中位 plies：739 vs 590；输局 material_diff 末次均值 −17.5 vs −22.9。
  - top2 丢失：37/45 vs 38/39；top2 丢失 ply 中位数 237 vs 107.5。
  - 最负单步：ranking 17/25、theory 15/25 的 target 是真值 BOMB；多由
    General/Colonel/Marshal 等高级棋子攻击 hidden/unknown 目标造成。
  - ranking 有 4/16 个 flag-capture 输局在最后决策时 material≥0；theory 0/14。
- 官方 398 个通道（threatened/evaded/actively_adj/dead/deathstatus/protected +
  86 move-memory）的**全局和**加入后，CV 未改善：official pairwise margin
  0.3047/0.01005/0.3908，与 theory 0.2961/0.01054/0.3612 无显著差异；低于
  Phase 7 pairwise_all 0.3243/0.00883/0.4647；official vs Phase 7 更差。
- **结论：** hidden-cell 风险/保护/旗防是局部空间关系；全局 channel sum 抹掉了
  结构。官方特征在线评测没有完成（模型对局极长，且 CV 已显示无改善）。

### 2.5 Phase 9：on-policy Q/DAgger 的在线收益

- 学生自己的 occupancy 上，student top1 **.2087** / regret .01176；同一批状态上
  theory .2614/.00900。学生从 teacher-occupancy CV 的 .3243 掉到 .2087；theory 只从
  .2961 掉到 .2614——occupancy shift 对 ranking 学生更致命。
- on-policy 微调：student-init .2327/.01092；theory-init .2339/.01087；离线都低于
  theory，但注意离线是在行为策略状态上评估。
- 在线 holdout30（student-init 微调模型）：

| 程序 | W–D–L | score |
|---|---:|---:|
| **on-policy fine-tuned** | **18–3–39** | **0.325** |
| theory | 16–5–39 | 0.308 |
| openbook | 11–1–48 | 0.192 |
| Phase 7 pairwise_all | 11–4–45 | 0.217 |
| policy mirror | 31–0–29 | 0.517 |
| teacher value head | 35–0–25 | 0.583 |

- vs theory +0.0167（p=0.924）；vs Phase 7 学生 +0.1083（p=0.099）；vs openbook
  +0.1333（p=0.127）；vs policy mirror −0.1917（p=0.019）；vs teacher −0.2583
  （p=0.0016）。60 局 Wilson 95% CI 0.199–0.425。
- **结论：** on-policy DAgger 是明确有效的程序改进（同一架构/特征/标签，仅换
  学生自己的 occupancy 数据），把 Phase 7 学生从 .217 提到 .325；但 30 对下相对
  theory 不显著，不能称为超越 theory 或 policy mirror。

---

## 3. 综合解释

1. **“评估一步之后”是价值问题，不是规则问题。** Phase 5 的 0.192→0.583 是整条
   研究线中最大的单次提升；它用公开 value head，不是纯 LLM 程序。
2. **状态价值 R²/AUC 是错误目标。** Phase 6 的 MLP 状态拟合最好，在线最差；候选
   Q 方差只占 0.45%，within-decision R² 关键。Phase 7 的排序损失在决策指标上
   显著优于 Q-MSE，说明“损失对齐”是正确方向。
3. **离线决策指标仍不保证在线收益。** Phase 7 ranking CV 显著优于 Q-MSE、点估计
   优于 theory，但在线只有 .217；Phase 8 的 occupancy shift 诊断表明模型在
   teacher 状态上学到的排序，在它自己的状态上不成立。
4. **失败模式是长局消耗 + 局部战术。** 64% 输局是 wipe-out；top2 丢失、hidden
   BOMB、旗防是核心。Phase 8 官方通道全局和无法捕获局部结构，指向 per-world
   非线性/空间表示。
5. **DAgger 是有效的下一层。** Phase 9 用学生自己的 occupancy 采 Q，在线从 .217
   到 .325；这是目前蒸馏纯程序的最好点估计。但 teacher/policy mirror 仍高很多，
   且 30 对统计功效不足。

## 4. 当前不能声称的事情

- 不能声称“纯 LLM 无训练程序战胜 Ataraxos”：Phase 5–9 的最好纯 LLM/启发式条件
  仍是 openbook 0.192；0.325 是训练了 value-head 蒸馏/on-policy Q 的程序。
- 不能声称“on-policy 微调稳定超过 theory”：+0.017，p=.924；Phase 9 是
  “点估计最好”的蒸馏程序。
- 不能声称“已战胜完整 Ataraxos”：对手是 public Ataraxos-42400 EMA policy-only；
  policy mirror 0.517 仍显著高于 on-policy 0.325。
- 不能把 official channel sum 的 CV 无改善解释成“官方通道无用”：只是 398 个全局
  和 + 线性模型没有改善；通道的空间结构/非线性尚未充分测试。
- official feature 的在线评测没有完成；报告中明确为限制。

## 5. 下一步

1. **更多 holdout 对/多种子**：确认 Phase 9 的 0.325 与 +1.7pp vs theory 是否稳定。
2. **theory 行为策略的 DAgger**：theory 在线 0.308；从它的 occupancy 采 Q 再
   微调，可能比从 weaker student 采数据更有效。
3. **局部空间/per-world 非线性 ranker**：保留 10×10 官方通道，在候选目标格、
   旗周边、top2 周边做局部聚合；解决 hidden BOMB/top2/flag。
4. **合并数据**：teacher-occupancy Q + on-policy Q，避免 DAgger 忘掉教师分布。
5. **对 Phase 9 模型的 holdout 输局再做一次 Phase 8 式复盘**，看它是否仍输在
   hidden BOMB/top2/flag。

## 6. 文件导航

- Phase 5：[`phase5/REPORT.md`](phase5/REPORT.md)、`phase5/results/`
- Phase 6：[`phase6/REPORT.md`](phase6/REPORT.md)、[`phase6/DECISION_METRICS.md`](phase6/DECISION_METRICS.md)
- Phase 7：[`phase7/REPORT.md`](phase7/REPORT.md)、`phase7/analysis/`
- Phase 8：[`phase8/REPORT.md`](phase8/REPORT.md)、[`phase8/LOSS_ANALYSIS.md`](phase8/LOSS_ANALYSIS.md)
- Phase 9：[`phase9/REPORT.md`](phase9/REPORT.md)、[`phase9/SUMMARY_FOR_FEISHU.md`](phase9/SUMMARY_FOR_FEISHU.md)
