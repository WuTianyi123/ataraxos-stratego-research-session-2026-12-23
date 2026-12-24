# Ataraxos / Stratego 研究 session 经验教训

**材料**：只读归档 `ataraxos-stratego-research-session-2026-12-23`。主 session 5,148 events / 6 turns（2026-12-23 15:04–19:41 +08），8 个 subagent 共 12,622 events。本文没有修改归档，也没有联网。

**证据记号**：`【事实】`=报告/代码/工具结果直接支持；`【推断】`=我对证据的解释；`【未验证】`=已提出但没做实验。  
**引用方式**：`turn N / seq M` 指主会话；`report_phase*.md §X` 指对应报告；行号按归档当前版本。为便于对照原工作区，文中保留了 `study/`、`phase2/`、`phase3/`、`phase4/`、`env/` 这些**原工作区路径**；在归档里它们都在 `research/` 下（例如 `study/AUDIT.md` → `research/study/AUDIT.md`）。`session/` 与 `work/` 不在 `research/` 下。

---

## 0. 最有价值的 10 条教训

1. **先把对象和对手核实清楚，再谈“战胜”。** 用户第一轮把 Ataraxos 叫“双陆棋”，实际是 Stratego；本地对手只是公开的 EMA move network（policy-only，2095 Elo 档），不是论文的 2218 分完整系统。全文结论必须锁在“对 Ataraxos-42400 EMA policy-only”上。`turn 1 / seq 9`、`report.md §0–§1`。
2. **标签 bug 会污染整份诊断。** 官方 env 把 P1 偷旗记成 `wipe_out`（bool/uint8 位运算），180 局里 48 局错标；修正后 17 场胜局全部是 flag capture。先修标签，再做机制分析。`report_phase2.md §0`。
3. **小样本“筛选正向”几乎都不是真的。** `safety=1.0` 在 10 对上是 2W vs v1 的 1W，在 30 对上是 3W1D，但 fresh final2 是 0/40；`search_openbook` 在 10 对上是 3W2D 的正向，final2 却 21.2% vs 28.7%。`report_phase2.md §4–§5`。
4. **配对 + fresh holdout 是唯一可信的比较方式。** 同一 pair 换色、pair-level bootstrap、sign-flip，并在候选冻结后生成新场景；openbook 在 final2 领先 generic +26.2pp（p=.0039）是唯一稳健的大信号，但它是 T2 开卷。`phase2/final2/report.md`、`report_phase3.md §5`。
5. **不要把“单集绝对 score”当总体估计。** 同一份 `v1_openbook` 代码在 phase1 30 对是 13.3%，在 final2 20 对是 28.7%；合并 100 局才约 19.5%。原来的 95% CI 覆盖不了这个 setup 抽样波动。`report_phase2.md §5.1`。
6. **1-ply 评估本身有天花板，信息不是唯一瓶颈。** 给 oracle 真实隐藏类型、oracle-regret 恒 0，仍只有 7–0–53；openbook 几乎把 setup 收敛到 1，仍约 13–29%。需要搜索/防守/交易纪律，不只是“读心”。`report_phase2.md §2.4`。
7. **“少打 hidden”是过度简化。** 胜局的突破链 62 次攻击中 61 次打 hidden；`risk=1` 把隐藏损失砍掉，也把胜局一起删掉。必须按“这枚子能否承受失败 tail / 是否在突破链上”条件化。`phase4/THEORY_OF_VICTORY.md §2`、`phase4/ERRATA_chain.md`。
8. **用户的“理论优先”批评是对的，但理论必须可证伪。** top2 先失、突破链、MINER 资本是很好的观察规律；v3 用硬 penalty 实现后反而更差，说明“理论正确”不等于“这一项形式正确”。`report_phase4.md §3`、`turn 5 / seq 4349`。
9. **信任边界不是沙箱。** raw env 暴露 `current_board_strs` 的大写真类型、`snapshot_state().boards`、`piece_type_onehot`、`env.conf.initial_arrangements`；本次公平性靠源码审计 + 访问追踪，不是架构隔离。`study/AUDIT.md §2–§3.4`。
10. **可复现做得不错，但发布安全与文档一致性还要补。** 冻结、hash、action 级重放都做到了；但 session 曾把 Feishu secret 打进了 transcript，后仅做精确匹配脱敏；turn 6 的 GitHub 上传又因账号 suspended 失败。归档不是“可以直接公开”的代名词。`seq 5015`、`seq 4981`、`seq 5119`。

---

## 1. 用户明确提出过的要求、批评、纠正

| Turn / seq | 用户原话要点 | 实际响应 | 结果/评价 |
|---|---|---|---|
| 1 / seq 9 | “想探索……前沿大模型通过对双陆棋本身进行研究……写出的程序（不限制程序规模，几百万行逻辑判断/状态机也行）是否有在不完全信息博弈的情况下战胜强化学习模型的可能性”；“先收集 Ataraxos 相关信息及模型，在本机搭建好模拟环境” | 先把“双陆棋”纠正为 Stratego；审计 Nature 论文/权重；WSL 编译官方引擎；写 v1 启发式；跑 360 局 | 【事实】对象纠正是本轮最重要的前置事实；v1 没有接近 50%（最高合法 13.3%）。`turn 2` 回复见 `main_events.v4.dialogue.md` 行 398–434 |
| 2 / seq 134 | “github 不好访问就用 github 的镜像” | 直连 `git clone` 因本机代理 127.0.0.1:7890 失效报 Connection refused；改用 codeload 下载 zip/镜像 | 【事实】用户要求被遵守；环境坑见 `seq 104`、`env/engine_build.md §1` |
| 3 / seq 2444 | “能不能进一步深入研究这个棋……分析每一局是怎么输的，针对性增加程序补丁提高性能” | 逐局重放 180 局；发现 termination bug；H1–H7；v2 六特征、risk/safety 消融；2-ply PIMC 原型；fresh final2 | 【事实】诊断很有价值；补丁在 fresh holdout 没有可靠提升。`report_phase2.md §0–§6` |
| 3 后 | 用户确认“确实就是这个西洋陆军棋” | 接受纠正，不再讨论 Backgammon | 【事实】`turn 3 / seq 2444` 开头 |
| 4 / seq 4016 | “会不会是对手太强，你的新策略其实有用，但对手及时换策略导致你的新策略不起效了呢？进一步分析一下” | 读 `AtaraxosPolicyAgent` 代码；按 pair 前/后段检查；做不加载 Ataraxos 的直接对决；重放 final2 机制指标 | 【事实】对手是固定 EMA 策略、无 optimizer/buffer/对手模型；不会跨局换招；safety1 对 v1 18–4–18=.500，防守有用但进攻代价抵消。`report_phase3.md §1–§4` |
| 5 / seq 4349 | “更深入研究，而不是对着消融实验的结果说，统计数据会模糊掉很多重要的细节；应该在理论上更深入分析胜负规律，并以此指导程序” | 回到 17 胜局/81 次被偷旗，按 piece_id 重放；写 top2 分水岭、突破链、MINER 资本；按理论实现 v3 并 screen | 【事实】这是全 session 最有价值的方法论纠偏；但 v3 的硬项失败。`report_phase4.md`、`turn 5 / seq 4349` |
| 6 / seq 4896 | “把当前的研究成果和 session 完整内容打包成一个压缩包上传到 github，本机有 github token” | 本地生成归档、脱敏；查 git credential / GitHub CLI / VS Code 的 token；尝试建 repo | 【事实】可用 token 属于 `WuTianyi321`，GitHub API 返回 403 `account suspended`；快照内上传未完成；归档在本地。`seq 4981`、`seq 5001`、`seq 5035`；`session/README.md` |

**用户批评里最值得后续继承的三点**：① 不要只报聚合/p 值，要回到逐局转折点；② 先写机制，再写程序；③ 对“对手会适应”这类假设要做可证伪的对照，而不是靠直觉接受或否认。

---

## 2. 已经做过/默认接受的假设登记

| ID | 假设或前提 | 证据/核验 | 状态 |
|---|---|---|---|
| A1 | 研究对象是 Stratego（西洋陆军棋），不是 Backgammon | 论文/官方 repo；用户 turn 3 确认 | 【事实】已纠正；不要再重复错误 |
| A2 | 本地对手 = 官方 `model42400.pthm`（EMA move net，policy-only，no search，无 57.1M belief） | `study/arena.py:85–118`；`study/README.md`；`report.md §1` | 【事实】结论必须限定；不是完整 2218 系统 |
| A3 | 论文评测用 EMA 权重，所以加载 `pthm` + `ema_arrangements42400.pkl` 而非 `pthw` | `ataraxos_dossier.md`/`report.md`；`seq 728` | 【事实】论文 SI/官方 loader 支持 |
| A4 | 双方 setup 都由 evaluator 从官方 EMA 1000 条 setup 池抽；结论是固定 setup 分布下的走子比较 | `study/PROTOCOL.md §1–§2` | 【事实】不是 LLM 设计布阵的评测 |
| A5 | 合法观测 = infostate ch0–42 + ch120–130、`unknown_piece_counts`、`piece_ids`、legal mask、`current_player` | `study/AUDIT.md §2.1`；`study/agents/heuristic.py:645–660` | 【事实】审计白名单；还要区分“官方给了”与“机制上公平” |
| A6 | openbook = 把官方公开 setup 池当先验做 hard-constraint 粒子过滤（T2 开卷） | `heuristic.py` openbook 分支；`study/AUDIT.md §3.4.6` | 【事实】能收敛到 n_kept=1；不能叫 closed-book |
| A7 | oracle = 同一评分器 + 真实 hidden types；是信息消融，不是所有程序的通用上界 | `report_phase2.md §2.4`；`report.md §5` | 【事实】其结果 7–0–53 常被误读；必须单列“作弊/非合法” |
| A8 | 对局用 pair 换色 + 同 pair 同 seed；pair 为统计 cluster | `study/PROTOCOL.md §2`；`study/stats.py` | 【事实】统计用 pair-cluster 是正确的；但“common random numbers”不等于样本级配对（AUDIT §3.4.5） |
| A9 | 1-ply 评分足以接近强对手 | oracle 7–0–53；openbook mean regret 0.023、blunder 0.34% | 【已被推翻】1-ply 是天花板；需要搜索/更深的评估 |
| A10 | “领先 material = 好局面” | us-first 的 68 负里 29 局领先≥+5、22 局≥+10；17 胜全 flag capture | 【已被推翻】flag 才是唯一货币，leading 是暂时现象 |
| A11 | 对手会跨局适应/换策略 | `AtaraxosPolicyAgent` 无 optimizer/buffer/对手模型；前后段没有变差 | 【已被推翻】至少在本地固定 policy 环境中不成立 |
| A12 | 高价值子盲攻 hidden 是纯粹坏事 | 胜局链 61/62 打 hidden；risk=1 删掉隐藏损失也删掉胜局 | 【部分推翻】要按棋子/链状态条件化 |
| A13 | generic 的 IPF/手工 flag 先验可信 | v1 FLAG 行 6–9 约 [.06,.17,.26,.52]，真实约 [0,0,.016,.984]；hidden 攻击预测 p_win .56 vs 实际 .437 | 【事实】先验失准；但强改 `flag_prior_strong` 在 10 对 screen 0/20，说明“校准好”不等于“下得好” |
| A14 | 2012 年强传统 bot 的规则/搜索可以直接搬 | 2012 manager 允许重复、无 two-square enforce，官方 env 默认 two-square + chase；2012 五 bot 被 Ataraxos 97–99/100 击败 | 【事实】只借思想不搬规则；别指望复制到 50% |

### 2.1 H1–H7：假设与最终状态

| 假设 | 内容 | 实际测试 | 状态 |
|---|---|---|---|
| H1 | 高价值子盲攻 hidden 是第一败因，应禁/重罚并给 BOMB 单独定价 | v2 的 `risk`/`safety`、v3 的 `ace_risk`；risk=1 太保守 | 【部分测试，失败】不能禁掉 hidden；见 §4、§5 |
| H2 | 旗防：敌方 MINER 逼近、旗旁炸弹链、常驻可动守卫 | v3 有 `flag_miner_threat` 代码，但 screen 四个 arm 没有包含它 | 【未验证】需要条件触发，不是固定 defense 权重 |
| H3 | 同级 tie 厌恶（高子不要平换） | v3 `tie_aversion=.3`：generic +1 胜、openbook −1 胜 | 【未确认】不能称提升 |
| H4 | 2-ply 应手 / PIMC | `SearchAgent` 原型（top-K×worlds；对手“最佳即时 material reply”） | 【部分实现，未证明】final2 反而低于 v1 openbook |
| H5 | Scout 长程威胁与侦察盲区 | 未实现；只有 `reach_threat` 在 v2 单因子中测过 | 【未验证】v2 加回没有额外收益 |
| H6 | 提升 generic 信念质量 | openbook 有收益；但 `flag_prior_strong` 单独 0/20；经验 hidden prior 未入代码 | 【未实现/负面】先验校准与胜率不是同一件事 |
| H7 | 领先保护/磨血期动态权重 | 未实现 | 【未验证】但 122/161 负局曾领先≥+5，值得做 |

### 2.2 R1–R10：旧强 bot 经验的实际落地情况

| R | 建议 | 落地/测试 | 状态 |
|---|---|---|---|
| R1 | recapture-aware safety（把回吃算真损失） | `safety=1.0` / `safety_prob` | 【已测，fresh 失败】10 对正向，final2 0/40 |
| R2 | unknown 探测纪律 + stealth 定价 + expendable gate | v2 `risk`/`reveal` + 默认过保守；未实现“只让 expendable 子探未知” | 【部分测，负面】risk=1 删掉胜局 |
| R3 | lake-aware 追击/目标势 | 未并入 v2/v3 | 【未验证】高 ROI 建议 |
| R4 | 动态材料值（miner 稀缺、指数层级） | 未做（只在 strong-bot 文档讨论） | 【未验证】 |
| R5 | flag 距离–结构–bomb 环/miner 经济 | 部分：`flag_miner_threat`、`bomb_hunt` 代码存在 | 【部分未验证】screen 未覆盖 flag_miner_threat |
| R6 | 多步危险场 / opponent will-attack 折扣 | 未做 | 【未验证】 |
| R7 | mobility/终局/被钉死 | 未做 | 【未验证】 |
| R8 | top-K 2-ply / quiescence | `SearchAgent` 做了简化 2-ply | 【部分】未证明 |
| R9 | 行为历史 → 怀疑 rank | 未做；因 oracle≈openbook 被压低优先级 | 【未验证】 |
| R10 | 重复/振荡、Spy-Marshal 特判、阶段策略 | 未做（v1 无 repetition 惩罚） | 【未验证】 |

---

## 3. 实验、补丁与结论总账

| ID | 做了什么 | 样本/设计 | 最终结果 | 结论 |
|---|---|---|---|---|
| E1 | 论文/权重/仓库审计 | Nature 2026、GitHub、issue #1 | move/setup 权重公开；belief 57.1M 未公开；无 API、无文本棋谱；官方 eval 脚本 import 缺失（`pyengine.belief.naive`、未定义 `args.search_iterations`） | 【事实】本地只能做 policy-only；官方不是 turnkey |
| E2 | WSL 编译官方 CUDA 引擎 + smoke | RTX 2060 6GB；CUDA 12.4 + torch 2.4.1 | configure 47s + ninja 513s；0 source patch；3117 plies 完整局；forward 8–12ms；peak 70.6MiB | 【成功】`env/engine_build.md` |
| E3 | `random` / `greedy` 基线 | 各 30 对=60 局 vs Ataraxos | random 0–0–60 (.000)；greedy 1–0–59 (.017) | 【事实】Ataraxos 不是摆设；greedy 极弱但非零 |
| E4 | v1 `llm_generic` / `llm_openbook` / `llm_oracle` | 各 30 对=60 局 vs Ataraxos | generic 3–0–57 (.050)；openbook 7–2–51 (.133)；oracle 7–0–53 (.117) | 【事实】远未战胜；openbook−generic +8.3pp，未校正 p=.031，3 项 Holm 后约 .094（exploratory）；oracle 不比 openbook 强 |
| E5 | 正对照 `llm_generic vs random` | 30 对=60 局 | 56–3–1 (.958) | 【事实】程序确实会下棋，不是随机 |
| E6 | 泄漏/公平性/复现独立审计 | 31 states × 6 agents；360 记录 | access tracer 0 违规、0 非法；3 局 action 级重放全等；8 条 warning（5 条关键） | 【通过】但 trust boundary 非沙箱；oracle 需单列 |
| E7 | 180 局逐 ply 重放（LLM 三条件） | 32,631 决策、8,687 战斗 | 发现 termination bug；重标 98 flag/80 wipe/2 timeout；H1–H7 | 【成功诊断】最大的数据资产；但只重放了 180 局 LLM 条件 |
| E8 | 旧强 bot 源码调研 | 2012 Evaluator bots + Demon | R1–R10；recapture/unknown/pursuit 等 | 【事实】只做调研；多数未实测；2012 bot 也打不过 Ataraxos |
| E9 | v2 六特征 + risk 的初版 dev | dev 4 对=8 局 | v1 0–8；v2core 0–8（material −40.1→−23.8）；v2risk 0–8（−30.1，plies 359→487） | 【负面】material 改善但不转胜利；v2risk 太保守 |
| E10 | 10 对单因子 screen（generic/openbook） | 20 局/臂 | v1 1W；safety1 2W；safety_prob 2W；risk1 0W；flagprior 0W；advance_cap/tie_break 1W；v2core 0/1；v2 default 0/0；`risk_high`/`bomb_risk` 默认 0、未测 | 【弱信号】只有 safety1 方向性；后续被推翻 |
| E11 | safety1 全 30 对 | 60 局 | 3W1D56L (.058) vs v1 3W0D57L (.050) | 【事实】+0.8pp，不可称提升 |
| E12 | `SearchAgent` 2-ply PIMC 原型 | snapshot→clone→assign worlds；dev + 10 对 | 可行，0.09–0.16s/step；dev 对 v1 W2D1L1（n=4）；10 对 search_openbook 3W2D；final2 反而差 | 【技术可行，性能未证明】搜索只做了 top-K 的“即时 material reply”，不是真 PIMC |
| E13 | fresh final2 | 20 对=40 局/条件；4 条件 | generic 1–0–39 (.025)；safety1 0–0–40；openbook 11–1–28 (.287)；search 8–1–31 (.212) | 【事实】两个候选都未复制；openbook−generic 约 +26pp（p=.0039） |
| E14 | “对手会换招”检验 + 直接对决 | 80 局 direct duel | safety1 vs v1 18–4–18=.500；search vs openbook 20–6–14=.575（p=.514） | 【事实】无适应证据；search 小幅方向性但不显著、不传导 |
| E15 | final2 机制重放 | 160 局 | safety1 对手攻击胜率 70.7→63.4%；但我方攻击失败 +1.73/局、胜率 47.5→42.5%；search 我方攻击胜率 −10.5pp | 【重要】局部收益被另一侧代价抵消；解释 .500 |
| E16 | Phase4 结构重放 | 17 胜 + 81 被偷旗；piece_id | top2 首失：none 13W–0D–9L（22）、same 4–0–72（76）、us 0–1–68（69）、them 0–1–12（13）；链 10/17 Colonel、14/17 高子；链均长 3.65，61/62 hidden；MINER 资本差距 | 【强观察规律】观察性，非因果；初版链统计有 bug |
| E17 | v3 理论项 screen | 20 局/臂，pairs0–9 | tie: generic 2W/openbook 2W（基线 1/3）；ace 无变化；miner 0/0；all 0/0 | 【负面】硬 miner penalty 明显伤害；tie/ace 不能称提升 |
| E18 | session 归档与发布 | main + 8 child；turn 6 | 本地 zip/脱敏完成；GitHub 上传因账号 suspended 阻塞 | 【未完成】需要活跃账号/token；且原始 session 含内部推理，发布前必须脱敏 |

---

## 4. 负面结果、小样本假阳性、后来被推翻的东西

### 4.1 确定是负面的实验

- **v2 全量默认（6 features + risk=1 + reveal=.10）**：10 对 screen generic/openbook 均 0/20；author 判断“太保守”。`phase2/patches/README.md §1、§7`。
- **`risk=1` 单独**：10 对 0/20；隐藏攻击亏损从 −143.5→−40，但 visible 收益 +113.5→+36、平均手数 359→487。`phase2/patches/README.md §6–§7`。
- **`flag_prior_strong` 单独**：0/20。`phase2/patches/README.md §6`。
- **v3 `miner_discipline` / `all`**：两模式 0/20；硬禁止 MINER 打非 BOMB 把合法防卫/信息攻击一起禁掉。`report_phase4.md §3`。
- **v3 `ace_risk`**：outcome 不变；openbook 17/20 局动作与 baseline 完全相同，term 几乎不 binding。`report_phase4.md §3`。
- **“对手换招”解释**：代码和前后段都不支持；不能拿它解释候选失败。`report_phase3.md §1`。
- **“信息是主要瓶颈”**：oracle 仍是 7–0–53；openbook 的 mean regret 0.023；主要瓶颈是 1-ply 自身的评估/搜索。`report_phase2.md §2.4`。

### 4.2 小样本假阳性（后被 fresh 数据打回）

- **safety1**：10 对 2W vs 1W → 全 30 对 3W1D56L（+0.8pp）→ final2 0/40。这是最典型的“screen 信号”。`report_phase2.md §4–§5`。
- **search_openbook**：10 对 3W2D（.200）vs v1 openbook 3W（.150）→ final2 21.2% vs 28.7%；pair 差 −7.5pp。`report_phase2.md §5.1`。
- **safety_prob**：10 对与 safety1 同样 2W；没有独立验证。`phase2/patches/README.md §6`。
- **v3 `tie`**：generic 2W vs 基线 1W，但 openbook 2W vs 基线 3W；不能叫提升。`report_phase4.md §3`。
- **v2core 的 material 改善**：−40.1→−23.8，但 0 胜；material proxy 会误导。`phase2/patches/README.md §5`。
- **oracle−generic 的 CI 看似显著**：CI [0.017,0.133] 不含 0，但 sign-flip p=.125；两种推断口径不一致，不能只挑 CI。`seq 2021`、`seq 2033`。

### 4.3 被推翻/修正的事实（后续引用不要再错）

- **termination 标签**：P1 偷旗被记成 wipe_out；48/180 错标；原“generic 47 wipe/13 flag”应改 32/28。`report_phase2.md §0`。
- **突破链“33/33 visible、均长 2.94”**：`actions[s0:s1+1]` 把双方交替动作一起切片；正确是 62 攻/61 hidden、均长 3.65、最长 10、45 次非旗击杀中 44 hidden。`phase4/ERRATA_chain.md`。
- **`structures.json` 的 `streak_kills` / `streak_hidden_targets`**：仍是 bug 产生的 inflated 字段；ERRATA 只说“已同步改 THEORY”，没有重生成 JSON。引用时以 ERRATA/重算为准。`phase4/structures.json` 的 p0007_B 中 `streak_len=7, streak_kills=26` 可见。
- **`THEORY_OF_VICTORY.md §5` 的 LAW 2**：正文仍写“33/33 visible/2.94/1.94”，与 §2 和 ERRATA 矛盾；属于纠错未做全局一致性检查。`phase4/THEORY_OF_VICTORY.md:121–123`。
- **material 起点**：早期写成 53.0，实际非 FLAG 12 类之和是 142.0；`report_phase2.md §2.1` 已改。`seq 4060`。
- **报告算术**：曾写 `3W1D46L`（合计 50 局），实际 3W1D56L（60 局）；`seq 3911`。
- **颜色结论**：曾写“三个主条件都在 P0 更高”，实际 generic 是 P1 更高；`seq 2211`。
- **“oracle 是强上界”**：`llm_heuristic_oracle` 只是“同一 1-ply heuristic + 真值”；另有独立的 `OracleAgent` 是 greedy-strength + 真值。它们都不是所有程序的上界。报告已强调，但仍容易被后续误读。`report.md §5`。
- **“DIVAT 是 Stratego agent”**：没有证据；同名 DIVAT 是扑克分析工具；不要写进参考文献。`main_events.v4.dialogue.md` 行 27、118。
- **“Ataraxos vs DeepNash 有正式 head-to-head”**：没有；DeepNash 代码已不可运行。`ataraxos_dossier.md` 摘要。

---

## 5. 实现与评测踩过的坑

### 5.1 环境、GPU、依赖、镜像

- **代理/镜像**：本机全局代理 127.0.0.1:7890 失效，`git clone` 报 Connection refused；codeload zip/镜像可用。用户明确要求“不好访问就用镜像”。`seq 104`、`turn 2 / seq 134`。
- **PowerShell 调 WSL 会吞 `$`、引号和管道**：所有长命令必须写成 `.sh` 再 `wsl -- bash ...`；临时脚本目录要先 `mkdir -p`，否则 `No such file`。`seq 4212` 附近、`seq 1440`。
- **CMake 的 `-DCMAKE_CUDA_ARCHITECTURES=75` 被官方 `set(CMAKE_CUDA_FLAGS ...)` 重置吞掉**：实际 .so 是 sm_52 cubin + PTX，在 sm_75 上靠 PTX JIT；首次 forward 0.73–0.86s，之后 8–12ms。功能正常，但别把首次延迟当推理速度。`env/engine_build.md §2.4`。
- **内存/并行**：16GB RAM、-j4 编译；6 路并发跑 GPU 评测会让 `think_sec` 不可比；`OMP_NUM_THREADS=1` 更快；replay 4 workers 会占 ~3.2GB GPU，和 search/v2 并行会挤爆。`study/README.md`、`seq 4212`。
- **依赖组合**：torch 2.4.1+cu124、numpy 1.26.4、wandb 0.16.1、matplotlib 等；NumPy 2.x + 旧 wandb 会在 `np.float_` 处 import 失败。可用降级 numpy，或在 runner 入口加兼容 shim / no-op wandb stub。`seq 1586`、`study/README.md`。
- **`actions_to_abs_coordinates` 对 dtype 极苛刻**：要求 1-D `torch.int32` + 普通 int player；传 int64/tensor 会 pybind FATAL 直接 abort 整个进程。`env/engine_build.md §5`。
- **`load_rl_model` 返回的 model 仍是 training=True**：dropout=0 所以数值一样，但正式评测要 `eval_mode`/`no_grad`。`env/engine_build.md §5`。
- **官方 eval 脚本不是 turnkey**：没有 learned belief；`eval_search_vs_other.py` import 不存在的 `pyengine.belief.naive`，`eval_search_vs_search.py` 用未定义 `args.search_iterations`；SearchBot 无 belief 时会用 ground-truth → 不能当合法评测。`main_events.v4.dialogue.md` 行 66、84。
- **6GB VRAM 与官方 search**：默认 `num_envs=1024` + 无条件创建的 auxiliary env ≈3.3GB 静态 buffer，再加桌面占用/激活几乎必然 OOM；论文的 40-ply×1000 rollout 在 H100 上 1.26s/move，2060 上不能照搬。`main_events.v4.dialogue.md` 行 80、42。
- **bf16 在 2060 是慢路径**：4096³ matmul fp32 29.2ms / fp16 6.8ms / bf16 49.0ms；SearchBot 默认 bfloat16，不要盲用。`main_events.v4.dialogue.md` 行 82。
- **GitHub token 可用性**：git credential 和 gh CLI 的 token 都是 `WuTianyi321`；API `/user`、`/repos` 均 403 `Sorry. Your account was suspended`；没有 SSH key，VS Code state 里也没找到可用的 repo token。`seq 4981`、`seq 5001`、`seq 5035`。
- **会话/打包环境**：session JSONL 是 zstd；Node 的 `process.env` 在 PTC 里可能为空，需要显式路径/ID；系统 `.credentials.yaml` 有多个 credential-like 值。`seq 5107`、`seq 5113`。

### 5.2 代码、标注、数据、报告 bug

- **termination 标签**（见 §4.3）：bool/uint8 bug 是分析前必须修的“数据基础”。`report_phase2.md §0`。
- **突破链切片**（见 §4.3）：同一个 `actions` 数组里双方动作交错，不能用连续区间代替同一 piece 的 index 列表。`phase4/ERRATA_chain.md`。
- **v3 的 `p_win` 写错**：`dp[outcome == 1].sum(axis=1)` 会把矩阵摊平；正确写法是 `(dp * (outcome == 1)).sum(axis=1)`。在 screen 前发现并修。`seq 4542`、`study/agents/heuristic_v3.py:135`。
- **`Path(__file__).resolve().parents[2]` 层级错**：phase3 的 `duel_eval.py`/`final2_replay_metrics.py` 把根目录算成 `/mnt/e/project`，导致 `FileNotFoundError: /mnt/e/project/experiments/scenarios/final2.json`；应 `parents[1]`。`seq 4059`、`seq 4075`。
- **同 `game_id` 跨条件冲突**：分析脚本按 `game_id` 找记录时，`p0005_A` 在 generic/openbook/oracle 下都存在，取到第一条会分析错 agent；必须同时过滤 `agent`。`seq 2467`。
- **64-bit seed 被 JS `JSON.parse` 精度截断**：`17115025433075270886` 在 Node 里会舍入，报告曾写成 `...272000`；写 JSON/报告要用 Python 大整数或原始字符串。`seq 1934`。
- **material 起点 53.0 笔误**：真实 142.0；`loss_metrics.meta` 也有类似笔误，报告最终修正。`seq 4060`。
- **v1 的 safety 项未条件化“棋子是否存活”**：攻击平/负时仍用 `threat_dst - threat_src` 给 dying action 加分；这是静态审查中发现的潜在瑕疵，v1 未改，后续 v2/v3 继承需注意。`seq 2599`、`study/agents/heuristic.py:1045`。
- **v2 默认在 screen 过程中被修改**：17:24 的 screen 用的是 risk=0/reveal=.04 的旧快照，17:26 之后默认变成 risk=1/reveal=.10；lead 和 author 一度在比较不同配置。必须在每次 screen 记录代码 hash，冻结后再跑，别在运行中改权重。`seq 3015`、`seq 3132`。
- **中间 log vs 最终 JSONL**：`abl_safety1_reach` 中途显示 0W，最终 jsonl 是 1W；只能引用最终 JSONL。`seq 3602`、`seq 3737`。
- **报告算术/颜色**：见 §4.3；写完做一次“N 求和 + 按 color 分层复算 + 关键数交叉检查”。

### 5.3 统计方法

- **score 和二项 CI 不是一回事**：`score=(W+.5D)/N`，Wilson 是 `W vs 非W`（和棋算非赢），0 胜用 Clopper–Pearson 上界 `1−.05^(1/n)`。别把 Wilson 直接套在含平局的 score 上。`study/stats.py`、`phase2/final2/report.md §5`。
- **必须按 pair 聚类**：同 pair 两局相关；bootstrap 要重抽 pair 而不是单局；sign-flip 在 pair-level 差值上做；非零 pair 数 ≤18 时精确枚举，否则 Monte Carlo。`study/stats.py:271–455`。
- **CI 与置换 p 可能不一致**：oracle−generic 的 CI 不含 0 但 sign-flip p=.125；两者检验对象/零假设不同，报告应同时给、解释差异，不要只挑一个。`seq 2021`。
- **多重比较**：phase1 三个主比较做了 Holm，最小 p=.031→.094；额外比较都只是 exploratory。`report.md §5.3`。后续 screen 又多又小，不能把 p<.05 当结论。
- **“same seed”不是 common random numbers**：同一 pair/seed 只保证随机流起点相同；agent 动作不同会让状态轨迹不同，对手的采样序列无法配平。真正的配对是共享 setup pair + pair 统计。`study/AUDIT.md §3.4.5`。
- **absolute score 的 setup 方差被低估**：phase1 30 对 .133 → final2 20 对 .287；95% CI [0.042,0.242] 覆盖不了新场景的结果。`report_phase2.md §5.1`。以后至少同时报告“同场景配对差”和“跨场景合并”，别只报单集。
- **selection/winner’s curse**：safety1/search 都是在同一批 pairs0–9 上筛选的；fresh holdout 才暴露它们。`report_phase2.md §7`。
- **小样本 + 二值胜负**：n=20/40 的 CI 很宽；不能用“0 胜”或“2 vs 1 胜”说强。至少报 CI 和完整分母。`report_phase2.md §7`。
- **聚合指标掩盖机制**：material 差改善 16 分、hidden 亏损减半，但胜率没有提高；必须配 case study/转折点。`turn 5 / seq 4349`。
- **Observation ≠ causation**：top2 先失 0/68、突破链 61/62 hidden 都是观察性；可能有“本来已经差”的共因。`report_phase4.md 局限`。
- **材料/meta 错误**：报告中的“Both sides start at 53.0”与 per-game 142.0 不一致；这是“meta 没被消费”的典型。`seq 4060`。

### 5.4 泄漏、公平性、样本污染

- **`current_board_strs` 大写真类型**：`StrategoBoard::BoardString()` 只按 visible 小写，hidden 大写仍是真 type；80/80 匹配 truth。`study/AUDIT.md §2.3`。
- **其它 truth 面**：`current_piece_type_onehot`、`current_unknown_piece_type_onehot`、`current_zero_board*`、`snapshot_state().boards`、`env.conf.initial_arrangements` 都可从 raw env 读到；`arena` 没有 proxy。`study/AUDIT.md §2.4、§3.4.1`。
- **generic/openbook 实际只读 5 个白名单字段**：动态 tracer 0 违规；generic act 0 文件打开；清空非白名单 infostate 通道后动作不变。`study/AUDIT.md §2.5`。
- **T2 openbook 的边界**：评测 setup 同样来自公开池；openbook 只是“在该池 + 公开约束下过滤”，不是额外私有信息。若要写“closed-book”，只能引用 generic；openbook 必须标 T2。`study/AUDIT.md §3.4.6`。
- **不要用论文 20 局 Pim setups 做测试**：已被公开，会污染；当前用的是官方 1000 池。`main_events.v4.dialogue.md` 行 46–47。
- **配对设计的推理风险**：如果候选能读 scenario 文件，可以从自己的 setup 反推出对手 setup（有限池 + 配对规则）；本轮候选没拿 scenario，但 raw env 仍可读 `initial_arrangements`。别把“扫描文件”当阻挡。`seq 1235`、`study/AUDIT.md §3.4.1`。
- **oracle 汇总污染**：自动 `final_report.md` 把 oracle 与合法条件并列，`Overall` 还混入 oracle/不同 opponent；审计要求单列并注“作弊”。`study/AUDIT.md §3.4.2`。
- **T2 与测试集划分**：报告建议 500/500 或 fresh seed 避免 test-set 复用；phase2 用了 fresh final2，但 openbook 仍用同一公开池；没有做 500/500 严格 split。`main_events.v4.dialogue.md` 行 46–47。
- **session 日志是敏感数据**：含内部 reasoning、工具输出、本地路径、Windows 用户名；本轮曾把 `.credentials.yaml` 里的 Feishu secret 打进 transcript（正则只匹配 `secret`，漏了 `DSH_FEISHU_*`），后来在归档副本中做了精确匹配替换（main 2 处），标准 token 形态 0 命中。`seq 5015`、`seq 5115`、`seq 5119`、`session/redaction_report.json`。
- **脱敏的局限**：精确值替换不能清理原 session 文件、截图/base64、其他隐私；如果公开，建议轮换已经暴露的凭证、扩大扫描范围。`【推断】` 基于本轮事件。
- **GitHub 账号 suspended**：使用本地 token 前先 `/user` 验证；否则会把精力花在拷贝/打包，最终仍不能上传。`seq 4981`。

---

## 6. 被反复证明有效的做法

1. **独立审计角色**：审计者独立于实现/统计作者；用 `AccessTracer`、`FakeEnv`、AST 禁止属性、sanitized infostate 通道等价测试、audit hook（generic act 打开 0 文件）证明“没读真值”，而不是只看代码。`study/AUDIT.md §2`。
2. **先冻结、后生成测试场景；同 pair 换色；pair-cluster 统计**。这是让“补丁到底有没有用”可回答的前提。`study/PROTOCOL.md §2`。
3. **用 fresh holdout 验证 screen**：候选冻结后才生成 final2；发现 safety1/search 都不可复制；保留失败结果。`report_phase2.md §5`。
4. **重放校验优先于相信 JSONL**：180/180 outcome/plies/termination 对齐、797,279 可见性检查 0 mismatch、oracle regret 恒 0；这些校验同时抓出了标签 bug 和评分器问题。`report_phase2.md §1`。
5. **双指标 + 机制指标**：对 Ataraxos 的胜率 + 对 v1 的直接对决 + 逐 ply 机制重放。只看一个指标，会把“防守收益被进攻代价抵消”误判为“对手适应”。`report_phase3.md §3–§4`。
6. **case study / 转折点优于只看均值**：p0005_A、p0016_B、openbook p0016_B 三个案例直接给出“Marshal 被 Spy 杀”“MINER 沿列吃 BOMB 到旗”“+17.5 仍输”的机制。`phase2/analysis/loss_diagnostics.md §7`。
7. **同口径比较**：MINER 的“我方 89 攻”是 generic 单条件，对手 357 是三条件合并；纠正后结论才成立。任何汇总先问“分母/条件一致吗”。`report_phase4.md §2.2`。
8. **把规则与 API 从 C++ 源码核实**：Spy/Marshal 规则、`BoardString()` 大写、`actions_to_abs_coordinates` dtype、`termination_reason` 位运算，都是源码级事实，不能靠直觉/文档摘要。`study/AUDIT.md §2`、`env/engine_build.md §5`。
9. **用 source-level 证据提取旧 bot 经验**：strong-bot 文档给函数/行号（`IsLowlyRank`、`stealthValue`、`riskOfLoss`），比“它们很强”可操作。`phase2/analysis/strong_bot_lessons.md`。
10. **明确角色与条件**：oracle 单列“作弊上界”，openbook 标 T2，generic 才叫 closed-book；报告里把 limitations 写前面。`report.md §7`、`study/README.md`。
11. **小步测试 + 逐位回退**：v2 `feature_preset='v1'` 与 v1 逐位一致；153 个测试；v1 文件 hash 不动；这是能反复做消融的基础。`phase2/patches/README.md`。
12. **保存原始数据与 hash/命令**：`decision_events.jsonl`、`combat_events.jsonl`、`loss_metrics.json`、freeze manifest、audit logs 让后来人能复核，而不是只留结论。`report_phase2.md §8`。
13. **写 WSL bash 脚本而不是在 PowerShell 内拼长命令**；固定 PATH/PYTHONPATH/OMP；后台任务记录 job id。`seq 4212`。
14. **对用户质疑做“可证伪”的检验**：turn4 的对手适应假说，通过代码检查 + 前后段 + direct duel + 机制拆解被否定；这比争论更有力。`report_phase3.md`。

---

## 7. 已提出但尚未实现（或未验证）的下一步

| 优先级 | 建议 | 证据/出处 | 状态 |
|---|---|---|---|
| P0 | **combo/momentum 状态**：同一枚刚赢过的棋子继续攻击给 bonus；敌方同枚连杀高子接近己旗时 flag threat 加倍 | 17 胜链 10/17 Colonel、14/17 高子；62 攻中 61 hidden；`THEORY_OF_VICTORY.md §2`、`report_phase4.md §4.1` | 【未实现】v3 没有；且理论 §5 LAW2 还残留“visible”旧说法，先修正 |
| P0 | **软 MINER role**：只罚低 p_win 的非 BOMB 攻击；BOMB 明确 bonus；miner→疑似 BOMB 路径梯度；保留防卫/信息功能 | 对手 MINER 59% 攻 BOMB、70 次拿旗；我方 33% 死；硬 penalty 0/20 | 【未实现】硬约束失败，soft 版未测 |
| P0 | **防 top2 被“对手攻来”**：用敌方 Marshal/Spy 的位置/信念概率到己方 top2 的邻接威胁，而不是只罚我们盲攻 | top2 首损 48/68 来自对手攻击（Marshal 37/Spy 11）；ace_risk 17/20 不 binding | 【未实现】需要 opponent threat，不是更低的我们攻击风险 |
| P0 | **条件旗防**：敌方 MINER 距旗≤2、或旗旁只剩 BOMB 时触发守卫/攻击；把 `defense=0.15` 变成 case-based | 70/81 偷旗是 MINER；58/81 链吃 BOMB；76/81 链期间 0 攻击、76/81 最后一步不是攻击 | 【未实现】只有静态 defense/新的 flag_miner_threat(未验证) |
| P1 | **belief-aware 2–4 ply search**：不是只对 v1 top-K 做“最佳即时 material reply”；要真正的世界采样/对手应手/leaf eval；openbook 与 generic 分别评估 | 1-ply oracle 7–53；search 只 0.09–0.16s，final2 反而 −7.5pp；phase2 §5.2 | 【部分实现】原型跑通，但未证明；`search_weight` 未调，n_worlds=8/16 |
| P1 | **H2** 旗防/MINER 威胁、**H3** tie 厌恶、**H7** 领先保护 | loss_diagnostics H1–H7；phase2 §5.2 明确 H2/H3/H7 未实现 | 【未实现】H3 在 v3 试了弱版 |
| P1 | **H4** 真正 PIMC/IS-MCTS；**H5** Scout 长程威胁；**H6** generic belief 校准 | `report_phase2.md §2.4、§5.2` | 【未实现/部分】H4 仅 2-ply 原型；H5/H6 未做 |
| P1 | 旧强 bot 的 **R3 pursuit、R4 动态材料、R6 多步危险场、R7 mobility、R9 行为历史、R10 重复/特殊规则** | `strong_bot_lessons.md §5–§6` | 【未验证】R1/R2 有试验；其余多数未测 |
| P1 | **双指标评估 + 先写预测**：direct duel 与 vs Ataraxos 同时看；每次先写“哪类局/哪个转折会变” | phase3 §6.2；phase4 §4.5 | 【未完全执行】phase3 开始做，后续应制度化 |
| P2 | 更大样本、power、跨场景合并；至少 60–100 pairs? | final2 20 对 CI 仍宽；phase1 30 对绝对 score 漂移 | 【未做】当前所有结论是 exploratory |
| P2 | 修复/补全文档：`PROTOCOL §5`、`final2` termination 重标、`THEORY §5` 旧数、`structures.json` 旧字段 | `study/AUDIT.md §3.4.4`；`ERRATA`；`seq 4060` | 【未做】影响“可审计”的完整性 |
| P2 | GitHub 发布：换活跃账号/token；继续脱敏并轮换暴露凭证；发布前复核 `redaction_report.json` | turn6；`seq 4981`、`seq 5015` | 【阻塞】本地归档已建，快照内上传未完成 |
| P2 | 500/500 setup split 或 fresh-setup 条件；避免 test-set 复用 | methods dossier / `report.md §7`；openbook T2 | 【未做】目前只能用公开池 + fresh scenario |
| P2 | 若要回答“完整 Ataraxos”或“人类冠军”，需要单独条件：uniform-belief search / 真实 belief / 时控 / 人机；本机 6GB 不现实 | report.md §1、§7；ataraxos_dossier | 【未做】不要拿当前结论外推 |

**最值得先做的顺序（我的建议）**：先修文档/数据标签（P2），再做 combo + 软 miner + top2 威胁 + 条件旗防（P0）；用“direct duel + vs Ataraxos + 机制指标”做 60+ pair 的 fresh 验证；最后再投入 belief-aware search。理由是：当前证据最厚的失败机制是“攻防交换/旗防”，不是“再多几个 weight”。

---

## 8. 关键文件地图

| 问题 | 文件（相对归档根） | 用途/关键内容 |
|---|---|---|
| 研究问题、phase1 主结果、范围限制 | `research/report.md` | 5% / 13.3% / 11.7%；§7 限制；§5.3 Holm |
| Phase2 诊断、termination bug、v2、final2 | `research/report_phase2.md` | §0 标签；§2 机制；§4 消融；§5 否定 |
| 逐局损失机制、H1–H7、case studies | `research/phase2/analysis/loss_diagnostics.md` | §1 校验；§3 损失来源；§7 案例；§8 假设 |
| 损失数据/决策证据 | `research/phase2/analysis/loss_metrics.json`、`decision_events.jsonl`、`combat_events.jsonl`、`case_studies.json` | 32,631 决策；8,687 战斗；重放分析输入 |
| 旧强 bot 经验、R1–R10 | `research/phase2/analysis/strong_bot_lessons.md` | 源码行号；S1–S4 复算；ROI 表 |
| v2 设计/消融/negative results | `research/phase2/patches/README.md`、`study/agents/heuristic_v2.py` | 6 features；risk；safety1；命令 |
| v3 理论项 | `research/study/agents/heuristic_v3.py`、`research/phase4/screen/summary.json` | tie/ace/miner/all 结果 |
| 2-ply search | `research/study/agents/search_v2.py`、`research/phase2/search/README.md` | snapshot→clone；timing；API；限制 |
| final2 holdout | `research/phase2/final2/report.md`、`design.json`、`phase2/freeze_manifest.json` | 20 对；seed；配对统计 |
| Phase3 适应/direct duel/机制 | `research/report_phase3.md`、`research/phase3/duels/report.md`、`research/phase3/final2_metrics/summary.json` | .500/.575；防守/进攻抵销 |
| Phase4 理论 | `research/phase4/THEORY_OF_VICTORY.md`、`phase4/ERRATA_chain.md`、`phase4/structures.json` | top2/链/miner；注意旧字段 |
| 理论重放脚本 | `research/phase4/scripts/replay_win_theory.py` | piece_id 链；脚本已修 slice bug，但 `structures.json` 旧字段未重生成 |
| v1 主启发式 | `research/study/agents/heuristic.py` | 评分项；公开字段切片；openbook |
| 统计与报告 | `research/study/stats.py`、`analyze.py`、`tests/test_stats.py` | Wilson/CP/bootstrap/sign-flip/Holm |
| 评测协议 | `research/study/PROTOCOL.md` | 计划 vs 实际（§5 待填） |
| 独立审计 | `research/study/AUDIT.md`、`study/audit_*.py`、`study/audit_logs/*` | leak/repro/replay；5 warnings |
| 引擎/依赖 | `research/env/engine_build.md`、`scripts/build_ataraxos.sh` | 编译、sm_52 PTX、dtype、OOM |
| Phase1 自动报告 | `research/experiments/analysis/final_report.{md,json}`、`final_summary.csv` | 注意 Overall 注入 oracle；termination 原值 |
| 主会话对话 | `session/main_events.v4.dialogue.md` | 6 个用户 turn；assistant 最终回复；队友要点 |
| 主会话原始事件 | `session/main_events.v4.jsonl` | reasoning/tool 参数/结果/错误；`seq` 来源 |
| 子 agent | `session/subagents/*.dialogue.md` / `.jsonl` | 8 个独立角色的实现/审计细节 |
| 归档说明 | `README.md`、`session/README.md`、`session/session_summary.json` | 结构、数量、时间、redaction |
| 本文件（不在归档内） | `work/session_lessons.md` | 本份经验教训 |

---

## 9. 建议的后续路线（按依赖关系）

1. **先做文档/数据卫生**：补 `PROTOCOL §5`、重标 final2 的 termination、修 `THEORY_OF_VICTORY.md §5`、重生成/标注 `structures.json`；否则后续会继续引用错数。`【事实】` 这些已经造成过实际错误。
2. **做 P0 四项**：combo/momentum、软 MINER、top2 对方威胁、条件旗防。每项单独开关，先在 dev（phase1 pairs）筛，再在 fresh 60+ pair 上做 direct duel + vs Ataraxos + 机制指标。`【推断】` 根据现有证据，这些比继续调 weight 更可能改变“攻防交换”。
3. **把 search 做“真”**：至少 2–4 ply、多世界、对手应手，而不是只替换 1-ply material EV；在 openbook 的近似 exact belief 上先做，generic 上再评估；记录 search 对攻击胜率的副作用。`【未验证】`
4. **扩大样本**：60–100 pairs/条件；报告跨场景合并，不只报单个场景；把 setup 抽样方差纳入。`【未验证】`
5. **再考虑 openbook 的合法性边界**：500/500 split 或 fresh setup；不要把 openbook 结果写成 closed-book。`【事实】` T2 限制。
6. **发布**：等活跃 GitHub 账号；发布前重新脱敏、轮换凭证；保留 `SHA256SUMS`、MANIFEST。`【阻塞】`
7. **若要“战胜完整 Ataraxos/人类冠军”**：需要 learned belief（未公开）/search 基础设施/时控/更大预算；本工作区 6GB + 1 天预算的现有实验不应外推到这个结论。`【事实】`

### 9.1 复现/核验命令（按归档最终版本；路径换成自己的机器）

> 下面按**原工作区布局**写；在归档中把 `research/` 当作工作区根（即这些脚本在 `research/phase2/...`）。不要直接对只读归档执行写命令。

```bash
# WSL；先固定环境，避免 conda/pip 漂移
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=$PWD:$PWD/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

python -m unittest discover -s study/tests -v          # 153 tests（phase2）
python phase2/scripts/replay_analysis.py --workers 4 --out-dir phase2/analysis
bash phase2/final2/run_final2.sh
bash phase3/run_duels.sh
bash phase3/run_final2_replay_metrics.sh
bash phase4/run_v3_screen.sh
```

**不要**在已有多路并发时再叠 GPU 任务；Phase2 的 replay 与 search/v2 同时跑会抢 6GB 显存。先看 `env/engine_build.md` 的环境、`study/README.md` 的依赖和 `study/AUDIT.md` 的 warning。

### 9.2 报告/发布前检查清单（本轮实际踩过的）

- [ ] 每个条件的 N、W/D/L、score 求和正确；`N` 与所有分层/对比的分母一致（曾出现 3W1D46L=50 而非 60）。
- [ ] `score=(W+.5D)/N`、Wilson（W vs 非W）、pair-bootstrap、sign-flip 都标清楚；没有把 Wilson 当 score CI。
- [ ] 没有引用 `Overall pooled` 行做跨条件推断；oracle 单列并标“作弊/非合法/信息消融”。
- [ ] 所有表都标了“配对差”还是“单集绝对分数”；跨场景/跨 setup 的变化有解释。
- [ ] 每个候选都有代码 hash/配置（feature flags/weights）；没有在运行中悄悄改默认。
- [ ] termination 等自动标签已修正或明示未修正；`final2` 的 label bug 仍存在。
- [ ] 报告里的数字与最终 JSONL/JSON 一致，没有引用中途 log；中间结果不写结论。
- [ ] `THEORY_OF_VICTORY.md`、`structures.json`、`report_phase4.md` 的纠错已全局一致（LAW2 旧句仍待修）。
- [ ] 没有把 openbook 叫 closed-book，没有把 policy-only EMA 叫完整 Ataraxos，没有把 20 局 Pim setups 当测试。
- [ ] 公开前：重新脱敏、扫描 token 形态、轮换已暴露凭证、确认原始 session 文件不会被一并上传。

---

## 10. 附：turn / seq / 事件索引

- 主会话：5,148 events，turn 1–6；窗口 2026-12-23 15:04:57–19:41:50 +08（`session/session_summary.json`）。
- 用户消息：turn1 `seq 9`；turn2 `seq 134`；turn3 `seq 2444`；turn4 `seq 4016`；turn5 `seq 4349`；turn6 `seq 4896`。
- assistant 最终回复：turn2 `seq 2436`；turn3 `seq 4008`；turn4 `seq 4341`；turn5 `seq 4888`；turn1 被用户 aborted，无 final；turn6 在上传阻塞后未见 final（快照）。
- 关键 compaction：`seq 4212`。
- 关键错误/泄漏 seq：`104`（代理）、`1440/1796`（脚本不存在）、`4059/4075`（ROOT 路径）、`4542`（v3 p_win）、`4771`（chain slice）、`4981/5001`（GitHub suspended）、`5015`（secret 暴露）、`5119`（脱敏）。
- 子 agent：`ataraxos-auditor`（论文/权重/统计/审计）、`strategy-researcher`（方法/基线/oracle）、`engine-builder`（编译/审计）、`heuristic-author`（v1）、`strong-bot-scout`（R1–R10）、`loss-analyst`（H1–H7/phase4 theory）、`search-engineer`（SearchAgent）、`heuristic-v2-author`（v2）。
- 读 JSONL 时用 `python`/`grep` 定点抽取，不要整文件读；reasoning 行可能几十 KB、tool 输出含完整命令/报错。`session/README.md`。
