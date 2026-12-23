# Ataraxos 官方文献与可用模型/权重审计

**审计日期：2026-12-23（Asia/Shanghai）**  
**审计对象：** Nature 2026 论文 *Scalable decision-making for games of imperfect information*、补充材料、arXiv:2511.07312、AtaraxosAI 官方 GitHub 与 ataraxosai.github.io 项目页。

> **访问日期：** 本文件出现的全部 URL 均在 **2026-12-23** 访问（Asia/Shanghai）。
> 原始 PDF、补充材料、GitHub API 返回快照及其 SHA-256 在 `research/sources/evidence_manifest.json`；
> 官方仓库解包在 `research/repos/stratego-master/`。文中【论文】= Nature 正文或补充材料（SI）；【仓库】= 官方代码；【项目页】= ataraxosai.github.io；【静态分析】= 本审计据源码计算，**未在 GPU 上实测**；【推断】会明确标注。

## 0. 一页结论

1. **Ataraxos 是 Stratego（西洋陆军棋）AI，不是双陆棋（backgammon）。** 论文研究对象是 10×10、每方 40 枚身份隐藏棋子的 Stratego；双陆棋只在相关工作中被引用（TD-Gammon, ref. 25），没有任何双陆棋实验。【论文 [Methods/References](https://www.nature.com/articles/s41586-026-11036-y)】
2. **论文书目：** Nature **658**(8134), **55–59** (2026)，DOI **10.1038/s41586-026-11036-y**；2026-09-30 在线发表（期号日期 2026-10-01）；Received 2025-11-20 / Accepted 2026-08-13；开放获取 CC BY 4.0。作者：Samuel Sokota、Eugene Vinitsky、Hengyuan Hu、Zhiyuan Fan、J. Zico Kolter、Gabriele Farina（CMU / NYU / Stanford / MIT）。PMID 42816558，PMCID PMC13626944。预印本 arXiv:2511.07312（v1 2025-11-10；v2 2026-10-04）。
3. **人机赛结果：** 对 Pim Niemeijer 的 20 局系列赛 **15 胜 1 负 4 和**，effective win rate = **85%**（和棋计半胜）；2025-07-08 至 2025-07-27 跨 3 周在 Strategus 平台下 15+3 时间控制；Ataraxos 用固定策略（不能适应 Pim），Pim 知晓并可跨局针对；Pim 获 US$1,000 出场费 + 胜 US$100/局 + 和 US$50/局。另有 2025-08-01 至 03 世锦赛现场 40 局 demo：**38 胜 2 负 0 和（95% EWR）**。【论文 [Evaluation](https://www.nature.com/articles/s41586-026-11036-y)】
4. **没有 Ataraxos vs DeepNash 的对局。** DeepNash 2022-04 在 Gravon 42/50 胜但未登顶（当时只有 25 人排名），2023 世锦赛 demo 19 胜 9 负且输给包括 Pim 在内的多数顶级选手；论文作者提出搭建评测基础设施，DeepMind 回复 DeepNash 的代码已不可运行。DeepNash 用 1,024 个 TPU v3 节点训练 2–3 个月，论文估 2025 价 US$3–4.5M；Ataraxos 用 16×H100 1 周（policy RL）+ 4×H100 4 天（belief），**< US$8,000**（2025 价）。【论文 [Contextualization vis-à-vis DeepNash](https://www.nature.com/articles/s41586-026-11036-y)】
5. **方法：** setup 网络（4 层 transformer，12.6M 参数）+ move 网络（8 层，14.7M）+ belief 网络（6 层 encoder + 4 层 decoder，57.1M）。自博弈 RL 靠动态阻尼（strong regularization/aggressive updates → weak regularization/small updates）+ λ-return + advantage filtering；测试时用 belief 采样约 1,000 个隐藏配置、1,000 条 depth-40 rollout，再做一次 tabular magnetic mirror descent 作为 search（update-equivalence）。评测搜索在单张 H100 上约 **1.26 秒/步**。【论文 [Methods](https://www.nature.com/articles/s41586-026-11036-y)、[SI](https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-11036-y/MediaObjects/41586_2026_11036_MOESM1_ESM.pdf) S3.7】
6. **公开的权重是「policy/value 网络 + set-up 网络」两套，不含 belief 网络。** 官方仓库 `pretrained/final_run/` 有 `model42400.pthw/.pthm`（各 59,145,319 字节，14,776,323 参数，move 网络）、`init_model42400.pthw/.pthm`（各 50,614,557 字节，12,647,954 参数，setup 网络）以及 2×1,000 个 setup 字符串的 `arrangements42400.pkl` / `ema_arrangements42400.pkl`。**没有 belief 权重**（57.1M 的第三个网络）。【仓库：[pretrained/final_run](https://github.com/AtaraxosAI/stratego/tree/master/pretrained/final_run)】
7. **belief 权重未公开有作者明说：** GitHub issue #1（2026-03-05 提问，2026-04-07 ssokota 回复，closed）：*“The belief weights we used exceed GitHub's file size limit. It's pretty quick/cheap to train decent belief models so don't have plans for a workaround at the moment.”* 即官方短期不打算补传。【[issue #1](https://github.com/AtaraxosAI/stratego/issues/1)】
8. **官方仓库不是一键可玩的完整系统：** 无 release、无 tag；需要 Linux + CUDA 11.8 + PyTorch 2.5.1，自行编译 CUDA C++ 模拟器（`pystratego`）；无人类对弈 UI/脚本、无在线评测 API；`eval_search_vs_other.py` import 了仓库内不存在的 `pyengine.belief.naive`，`eval_search_vs_search.py` 用了未定义的 `args.search_iterations`（研究代码，非 turnkey）；`SearchBot` 在无 belief 时会直接用 ground-truth 隐藏状态（不是合法评测）。【仓库：[search.py](https://github.com/AtaraxosAI/stratego/blob/master/pyengine/core/search.py)、[eval_search_vs_other.py](https://github.com/AtaraxosAI/stratego/blob/master/scripts/eval/eval_search_vs_other.py)】
9. **本机（RTX 2060 6GB / i7-4800H 8C16T / 31.4GB RAM）：** 模型本身极小（fp32 59MB，bf16 约 30MB），权重加载不成问题；瓶颈在 search 的 CUDA buffer：按源码静态估算，默认 eval 配置（search env 1,024 + 一个**无条件创建**的 auxiliary env 2,000）光 buffer 就约 **3.33GB**，再加 WDDM 桌面占用约 1.0–1.2GB 和 1,024 批量前向激活，6GB 很可能 OOM。可把 `num_envs` 降到 256 左右并 patch 掉不用的 `auxiliary_env`；此外 RTX 2060 上 bf16 为模拟实现（实测 4096³ matmul：bf16 49.0ms vs fp16 6.8ms vs fp32 29.2ms），`SearchBot` 默认 `bfloat16` 应改 `float16` 并验数值。**没有离线实测，以上是源码静态分析与本机 benchmark。**
10. **对局记录：** 项目页公开 20 局视频（20 个 mp4）+ 每步截图（6,141 个 AVIF）+ `assets/games.json`（outcome/date/plies）+ `Nortrom/summary.csv`；**没有可机读的原始棋谱或 move 序列**（summary.csv 里的 `logs/...` 路径不在仓库中）。【[ataraxosai.github.io](https://ataraxosai.github.io/)、[games.json](https://ataraxosai.github.io/assets/games.json)】

---

## 1. 论文书目信息（多源交叉核对）

| 字段 | 值 | 来源 |
|---|---|---|
| 标题（Nature 拼写） | *Scalable decision-making for games of imperfect information* | [Nature](https://www.nature.com/articles/s41586-026-11036-y)、[Crossref](https://api.crossref.org/works/10.1038/s41586-026-11036-y) |
| 作者 | Samuel Sokota¹✉, Eugene Vinitsky², Hengyuan Hu³, Zhiyuan Fan⁴, J. Zico Kolter¹, Gabriele Farina⁴✉ | 论文首页；[Crossref](https://api.crossref.org/works/10.1038/s41586-026-11036-y) |
| 单位 | ¹CMU Machine Learning Dept；²NYU Civil, Urban & Environmental Engineering；³Stanford CS；⁴MIT EECS | 论文首页 |
| DOI | 10.1038/s41586-026-11036-y | [doi.org](https://doi.org/10.1038/s41586-026-11036-y) |
| 期刊卷期页 | **Nature 658, 8134, 55–59 (2026)** | 论文页眉 & [Crossref](https://api.crossref.org/works/10.1038/s41586-026-11036-y) |
| 日期 | Received **2025-11-20**；Accepted **2026-08-13**；Published online **2026-09-30**；期号 **2026-10-01** | 论文首页；Crossref |
| 标识 | PMID **42816558**；PMCID **PMC13626944** | [PubMed esummary](https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&id=42816558&retmode=json)、[Europe PMC](https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=EXT_ID:42816558&format=json) |
| 许可 | **CC BY 4.0**（open access） | 论文首页版权行；[Crossref license](https://api.crossref.org/works/10.1038/s41586-026-11036-y) |
| 预印本 | arXiv:2511.07312；v1 **2025-11-10**；v2 **2026-10-04**；cs.LG/cs.AI；CC BY 4.0 | [arXiv abs](https://arxiv.org/abs/2511.07312) |
| 通讯作者 | ssokota@andrew.cmu.edu；gfarina@mit.edu | 论文首页 |
| 补充材料 | MOESM1：Supplementary Information（37 页）；MOESM2：Peer Review File（15 页） | [MOESM1](https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-11036-y/MediaObjects/41586_2026_11036_MOESM1_ESM.pdf)、[MOESM2](https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-11036-y/MediaObjects/41586_2026_11036_MOESM2_ESM.pdf) |

**摘要（原文，节录）：**

> “Here we introduce Ataraxos, an AI for Stratego based on general techniques that we developed for both self-play reinforcement learning and test-time search under hidden information. Ataraxos defeated the most decorated human Stratego player of all time by a large margin—achieving, to our knowledge, the first superhuman result in the game's history—while consuming orders of magnitude less compute and data than previous efforts. Using the same techniques, we built a superhuman AI for Barrage Stratego and state-of-the-art AIs for Hanabi and dou dizhu, all with low cost and high sample efficiency.”

**中文摘要（意译）：** 现实决策普遍涉及隐藏信息，而隐藏信息规模一大，既有 RL 与搜索就失效。本文提出 Ataraxos：面向大规模隐藏信息的自博弈 RL 与测试时搜索的通用技术。它大幅击败史上荣誉最多的 Stratego 人类选手，据作者所知是该游戏史上首个超人级结果，同时算力与数据比之前的工作低若干个数量级。同一套方法还造出 Barrage Stratego 的超人 AI，以及 Hanabi 与斗地主的最先进 AI。

**版本说明：** Nature 版标题为句首大写（decision-making），arXiv v2 为 Title Case 的 “Scalable Decision Making for Games of Imperfect Information”。**arXiv v1（2025-11-10）摘要与 v2/Nature 完全不同**（只讲 “a step change in both performance and cost … vastly superhuman level … merely a few thousand dollars”，没有 15-1-4 等具体数字），所以引用数字一律以 Nature 版 + MOESM1 为准；arXiv v2（2026-10-04）已与 Nature 对齐。arXiv 全文 67 页，Nature 正文 + 扩展数据 20 页。

**数据/代码可用性声明（原文）：** “No static training datasets were used in this project; all training data were generated from scratch by the agents as they learned. Static records of the 20 evaluation games against Pim Niemeijer are available at https://ataraxosai.github.io.”；“Code used for the Stratego, Hanabi and dou dizhu experiments is publicly available at https://github.com/AtaraxosAI.”【Nature Data/Code availability】

---

## 2. 核心结果与评测协议

### 2.1 对 Pim Niemeijer 的 20 局系列赛（主结果）

- **对手：** Pim Niemeijer —— 4 次世界冠军、15 次荷兰全国冠军、2 次线上世界冠军、600+ 周世界第一（“the most decorated player”）。【论文 [Evaluation](https://www.nature.com/articles/s41586-026-11036-y)；[项目页](https://ataraxosai.github.io/)】
- **赛制：** 20 局，**3 周内**打完；Strategus 平台；默认 **15+3** 时间控制（每人 15 分钟底池，每步 3 秒免费）；胜=1、和=0.5、负=0 的 **effective win rate（EWR）**；Ataraxos 每局从 setup 网络采样一次布阵，**用固定策略、不随 Pim 调整**；Pim 事先被告知这一点，因此可以跨局找弱点。论文明确说这是不利的（“a large handicap”，引 3 次世界冠军 Vincent de Boer）。
- **结果：** **15 胜、1 负、4 和** → EWR = (15 + 0.5×4)/20 = **85%**。论文称这是最高水平对抗中前所未有的差距。
- **统计：** 因人类会适应，各局非同分布；**若假设 iid**，单边精确二项检验（胜 vs 负）给出 **P < 2.6 × 10⁻⁴**。作者把 iid 假设写明为假设，没有当作成立。
- **激励：** Pim 收 US$1,000 出场费，另每胜 US$100、每和 US$50。
- **日期（官方归档）：** 2025-07-08 至 2025-07-27；20 局的 outcome/date/plies 见 [games.json](https://ataraxosai.github.io/assets/games.json) 与 [Nortrom/summary.csv](https://github.com/AtaraxosAI/AtaraxosAI.github.io/blob/main/Nortrom/summary.csv)。

**20 局归档逐局表**（来自项目页 [games.json](https://ataraxosai.github.io/assets/games.json) 的 `record`：15-1-4；`empiricalValue` 为 0.7）：

| 局 | 日期（2025） | 结果 | plies | 局 | 日期（2025） | 结果 | plies |
|---|---|---|---|---|---|---|---|
| 1 | 07-08 | W | 461 | 11 | 07-23 | D | 274 |
| 2 | 07-15 | W | 545 | 12 | 07-23 | W | 595 |
| 3 | 07-15 | W | 215 | 13 | 07-26 | W | 379 |
| 4 | 07-15 | W | 581 | 14 | 07-26 | D | 794 |
| 5 | 07-21 | W | 445 | 15 | 07-26 | W | 817 |
| 6 | 07-21 | L | 406 | 16 | 07-26 | W | 1071 |
| 7 | 07-21 | W | 661 | 17 | 07-27 | D | 416 |
| 8 | 07-22 | W | 365 | 18 | 07-27 | W | 167 |
| 9 | 07-22 | W | 893 | 19 | 07-27 | D | 1422 |
| 10 | 07-23 | W | 731 | 20 | 07-27 | W | 1051 |

注：`games.json` 的 `empiricalValue: 0.7` 是 (15−1)/20 的净胜率，**不是** 85% EWR。站点 [app.js](https://github.com/AtaraxosAI/AtaraxosAI.github.io/blob/main/assets/app.js) 自己用 `(wins + 0.5*draws)/total` 计算 85%。`plies` 与论文 Fig.3 的 “moves” 有 2–4 的差别（如 Game 1：461 vs 459），引用时以论文数字为准。

**归档数据：** 20 个 mp4（约 0.7–4.4MB/个）、6,141 个 AVIF 逐帧截图（`Nortrom/frames_cropped/game{1..20}/move{N}.avif`）、games.json、summary.csv；**没有 move string / PGN 式文本棋谱**，summary.csv 里 `logs/...` 路径不在仓库。

### 2.2 2025 世锦赛现场 demo

- 2025-08-01 至 08-03，Stratego 世界锦标赛现场；**40 局：38 胜 2 负 0 和 → 95% EWR**。
- 注意：MIT EECS 新闻稿写 “39-2 record”，与论文 38-2-0（40 局）不一致，新闻稿还写 “10^66 configurations”（论文写 10^33），应以论文为准。【[MIT EECS 新闻](https://www.eecs.mit.edu/this-game-playing-ai-is-the-new-champ-at-stratego/)】

### 2.3 DeepNash 对比（不是 head-to-head）

- **DeepNash**（Perolat et al., *Science* 2022）2022-04 在 Gravon 上 42/50 胜，但没有拿到站点第一。论文解释：当时 Gravon 已衰败（2022 final ranking 只有 25 人），对手远非顶级；不知道是正式评测，可能未尽全力；不知道 DeepNash 策略固定；当时也没人知道可以针对 bot 找漏洞。
- 2023 世锦赛 demo：**19 胜 9 负**，输给多数排名最高的选手，包括 Pim。
- **没有 Ataraxos vs DeepNash 的对局：** 作者主动联系 DeepMind 愿意搭任何基础设施做评测；DeepMind 回复 “the code for DeepNash is no longer functional”。【论文 Contextualization vis-à-vis DeepNash】
- **DeepNash 训练：** 1,024 个 TPU v3 节点，2–3 个月；5.5B 局、5–10T 训练样本；2025 价约 US$3.0–4.5M。
- **Ataraxos 训练：** 16×H100 1 周（RL）+ 4×H100 4 天（belief）；约 163M 局、208B environment steps、8.56M move 网络梯度步、99.5k setup 网络梯度步、~50B 训练样本；**< US$8,000（2025 价）**；约 DeepNash 的 **1/500 算力、1/30 局数、1/100 训练样本**。
- 注意：这是论文自己的成本估算，价格基于 2025 年公开报价；不是同一硬件/同一计费口径下的实测账单。

### 2.4 Barrage Stratego（4 个 50 局系列赛）

- 4 个 50 局系列赛（对 world #3、#4 各一，对 world #1 两）；Strategus；默认 **5+1** 时间控制；按 EWR 计；选手同样被告知 Ataraxos 不 adapt。
- 起初因为 belief 训练尚未完成，先评 **policy network（无 search）**：对 #4 Axel Hangg **29-17-4**；对 #3 Sébastien Crot **36-12-2**；对 #1 Pim **26-21-3**。
- 随后对 Pim 再打 50 局 **search policy**：**31-14-5**（比 policy net 明显更好；对手已见过共享 setup 策略，故对 search 不利）。
- 4 个系列全胜；“aggregate record” 单边精确二项检验（同 iid caveat）P < 1.3 × 10⁻⁵。论文称这是 Barrage Stratego 首个 AI 超过顶级人类的结果。
- 训练：policy 4×H100 12 天，belief 1×H100 2 天；move net 6.1M，belief 56.9M，setup 12.6M；Barrage search depth 10（比经典版浅）。【SI S5】

### 2.5 Hanabi 与斗地主

- **Hanabi**（2–5 人，全合作）：强 SOTA（所有人数都有统计显著性）；2 人局比之前 SOTA 少两个数量级算力。全部玩家用 search 时平均分：2p 24.654±0.007（完美 77.53%±0.42%）；3p 24.863±0.005（89.90%±0.30%）；4p 24.852±0.005（88.40%±0.32%）；5p 24.410±0.009（58.05%±0.49%）；每格 10,000 局。
- **Dou dizhu**（斗地主）：10,000 duplicated deals。role-averaged score：Ataraxos vs PerfectDou **0.199±0.015**，vs DouZero **0.350±0.016**；policy-only 对 PerfectDou **0.152±0.004**，对 DouZero **0.286±0.004**；Ataraxos vs policy-only 0.107±0.012。
- 其它 sanity check：对 Stratego Evaluator 的 5 个 bot（Asmodeus, Celsius, Celsius1.1, Vixen, Peternlewis）分别 100 局赢 99、98、97、99、98 局。

---

## 3. Stratego 规则与变体（论文口径）

来源：论文 Methods “Rules of Stratego”、Extended Data Fig. 3（我按原图核对）、SI S3.1、仓库 constants。

- **棋盘：** 10×10 = 100 格，其中 2 个湖（共 8 格）不能进入，可占 **92 格**；每方 **40 枚**棋子，开局前 4 行秘密部署（`N_ARRANGEMENT_ROW=4`、`N_ARRANGEMENT_COL=10`、`N_CLASSIC_PIECE=40`，见 [constants.py](https://github.com/AtaraxosAI/stratego/blob/master/pyengine/utils/constants.py)）。
- **行动：** 轮流走一枚棋子（正交方向）；除 Scout 外每次 1 格；Scout 可沿正交方向走任意格（不能越过湖/棋子）。走到对方棋子上发生战斗，双方棋子暴露，至少一方被吃。吃 Flag 或令对手无合法着法获胜；若轮到的一方无合法着法且另一方也无则和棋。
- **棋子表（Extended Data Fig. 3b，原图逐项核对）：**

| 棋子 | 数量 | 移动 | 战斗规则 |
|---|---:|---|---|
| Flag | 1 | 不能移动 | 被任意攻击方吃掉 |
| Spy | 1 | 1 格 | 同阶比较；**主动进攻 Marshal 时胜** |
| Scout | 8 | ≥1 格 | 同阶比较 |
| Miner | 5 | 1 格 | 同阶比较；**胜 Bomb** |
| Sergeant | 4 | 1 格 | 同阶比较 |
| Lieutenant | 4 | 1 格 | 同阶比较 |
| Captain | 4 | 1 格 | 同阶比较 |
| Major | 3 | 1 格 | 同阶比较 |
| Colonel | 2 | 1 格 | 同阶比较 |
| General | 1 | 1 格 | 同阶比较 |
| Marshal | 1 | 1 格 | 同阶比较；**作为防守方时输给 Spy** |
| Bomb | 6 | 不能移动 | **击败除 Miner 以外的所有攻击方** |

- **同阶相撞双方都死；高级胜低级。** “By rank” 即数字大者胜。
- **竞技附加规则：**
  - **two-square rule**：同一棋子不能在其所有者连续 3 回合中重复跨过同一格边界（原文：“prohibits a piece from crossing the same square boundary on more than three consecutive turns of its owner”）。
  - **continuous-chasing rule**：对威胁/逃避/追赶的序列作限制（论文有形式定义）。
  - **200-move rule（Strategus 线上）**：连续 200 步无战斗则和棋。**训练时用 100-move rule**，作者说这比 200-move 训练更强但评测用 200（SI S3.1）；训练还设了 **max game length = 4,000**（论文说这是防止边界的实现设定，不是正式规则）。
  - 评测时间控制：经典版 **15+3**；Barrage **5+1**。
- **Barrage Stratego 变体：** 每方 **8 枚**（不是 40 枚）；按仓库 `COUNTERS["barrage"]`：Spy 1、Scout 2、Miner 1、General 1、Marshal 1、Flag 1、Bomb 1；同一 10×10/湖的引擎（代码 `n_piece_per_player=8`）；规则/竞技规则同经典，训练用 100-move rule、`max_num_moves=2000`；search 更浅（depth 10）。【[init_helpers.py](https://github.com/AtaraxosAI/stratego/blob/master/pyengine/utils/init_helpers.py)、SI S5】

---

## 4. Ataraxos 方法（论文 + SI 细节）

### 4.1 三个网络

| 组件 | 架构 | 规模 | 输入/输出 |
|---|---|---|---|
| **set-up network** | decoder-only transformer，4 层，embed 512，8 heads，FF 2,048 | **12.6M** | 行主序自回归放 40 枚棋子；同时输出 win/loss/draw 预测、conditional entropy、下一枚棋子分布 |
| **move network** | encoder-only transformer，8 层，embed 384，8 heads，FF 1,536，learned absolute positional embedding；action logits 用 key–query 矩阵积 | **14.7M** | 输入 355 board-state channels + 32 历史 move 平面 + piece-ID one-hot 256（合计 643）；输出 move 分布 + 3-way value（win/loss/draw） |
| **belief network** | 6 层 encoder + 4 层 decoder，embed 512，8 heads，FF 2,048，dropout 0.2 | **57.1M** | 输入当前 info state，teacher forcing 自回归预测对手未知棋子的类型（row-major）；输出可采样隐藏配置 |

表中参数量来自 SI 表 S9–S11；本审计用 `torch.load` 实测 checkpoint 参数量：move 14,776,323、setup 12,647,954，与 14.7M / 12.6M 吻合；belief 57.1M 无 checkpoint 可验。

### 4.2 自博弈强化学习（self-play RL）

- **两个耦合的自博弈过程**：setup 与 move 分开训练，但通过游戏互相供给——setup 决定 move 的开局，move 的胜负更新两个网络。并非 end-to-end。
- **动态阻尼（dynamic damping）**：早期强正则+大更新，后期弱正则+小更新；让策略优化在隐藏信息下保持稳定。具体机制：
  - set-up 用 max-entropy 正则；move 用对 “magnet policy”（随机可动棋子、随机合法目标）的 reverse-KL 正则。正则系数按 power law 退火。
  - 更新侧：对数据收集策略的 reverse-KL、importance ratio clipping（0.8–1.2）、gradient norm clipping、Adam 学习率退火。
- **λ-return 与 advantage filtering**：move 用 λ=0.5 的 advantage 估计、λ=0.8 的 outcome 估计；只用 advantage 绝对值在 0.75 分位以上且 ≥0.01 的走法训练（约筛掉 3/4 数据，但 wall-clock 迭代快约 2.5×，且样本效率反而上升）。set-up 用 Monte Carlo 回报，不筛。
- **训练数据全部自产**，无静态数据集；每个 GPU 1,536 个并行环境，每次迭代 202 步。
- **自博弈时不使用 search**（据 reviewer summary）；search 只在测试时。

### 4.3 测试时 search（update-equivalence）

1. 用 **belief network** 从当前信息状态采样隐藏配置（约 1,000 个；大致 `1,000 / 合法着法数` 每个候选动作）。
2. 对每个候选动作做 **1,000 条 depth-40 的 rollout**（首步强制为该候选，其后 39 步都用 move network 对双方采样）。
3. 用 rollout 到达位置的 value 预测平均得到各候选动作的 q̂。
4. 在根节点做一次**表格化 magnetic mirror descent**（update-equivalence）：  
   π_search ∝ [exp(q̂) · ρ^α · π_θ^β]^(1/(α+β))，α=0.002（magnet KL），β=0.02（policy KL）；temperature/stepsize 等见源码；从 π_search 采样落子。
5. set-up 直接采样自 setup 网络（search 全程不参与布阵）。

**评测配置 = depth 40 / 1,000 rollouts / learned belief / network KL 0.02 / magnet KL 0.002**；在单张 H100 上约 **1.26 秒/步**（比人类快）。Extended Data Table 1（我按原图核对）的关键行：

| belief | network KL | magnet KL | depth | rollouts | H100 秒/步 | Elo (95% CI) |
|---|---:|---:|---:|---:|---:|---|
| N/A（直接采样＝无 search） | ∞ | N/A | N/A | N/A | ≈0.004 | 2095 (2091, 2100) |
| Learned（评测用的 search） | 0.02 | 0.002 | 40 | 1,000 | ≈1.26 | **2218 (2177, 2266)** |
| Learned | 0.02 | 0.002 | 10 | 1,000 | ≈0.46 | 2189 (2165, 2215) |
| Learned | 0.02 | 0.002 | 40 | 200 | ≈0.50 | 2189 (2164, 2216) |
| Learned | 0.02 | 0.002 | 10 | 200 | ≈0.26 | 2169 (2153, 2186) |
| Learned | 0.05 | 0.002 | 40 | 1,000 | ≈1.26 | 2160 (2124, 2201) |
| Learned（无 policy KL） | 0 | 0.002 | 40 | 1,000 | ≈1.26 | 1733 (1701, 1761) |
| Learned（无 magnet KL） | 0.02 | 0 | 40 | 1,000 | ≈1.26 | 2174 (2138, 2215) |
| **Uniform**（随机策略的 belief） | 0.02 | 0.002 | 40 | 1,000 | ≈1.07 | **2148 (2108, 2188)** |

这张表对本地复现非常重要：**没有 learned belief，也能用代码里现成的 uniform belief 做 search（Elo 2148，比无 search 的 2095 高 53）**；depth 40/200 rollouts 也有 2189。Elo 是相对固定 reference 的内部刻度，不可当人类 Elo 解释。

### 4.4 训练规模/成本（正文原话）

- **RL 训练：** 16 NVIDIA H100，1 周；**belief：** 4 张 H100，4 天；合计 **< US$8,000**（2025 价）。
- **RL 训练量：** 163M 局完成、208B environment steps、move 8.56M gradient steps、setup 99.5k gradient steps。
- **效率对比：** 约 DeepNash 的 1/500 算力、1/30 自博弈局数、1/100 训练样本（论文自己的叙述）。
- 版本：训练跑到了 42k（42,400）步；SI 图 S6 的 22 个 checkpoint 评测到 42k。官方公开的 checkpoint 名就是 `model42400` → 即末尾 checkpoint。

---

## 5. 官方代码、权重与许可证审计

### 5.1 组织与仓库

GitHub 组织 [AtaraxosAI](https://github.com/AtaraxosAI)（API 2026-12-23 快照）：

| repo | 语言 | 大小(API) | license | 创建 | 最后 push | stars |
|---|---|---:|---|---|---|---:|
| [stratego](https://github.com/AtaraxosAI/stratego) | C++ | 204,125 KB | MIT | 2025-12-11 | 2026-02-18 | 124 |
| [hanabi](https://github.com/AtaraxosAI/hanabi) | Python | 179 KB | MIT | 2026-05-26 | 2026-10-08 | 4 |
| [doudizhu](https://github.com/AtaraxosAI/doudizhu) | Python | 328 KB | MIT | 2026-05-26 | 2026-05-26 | 19 |
| [AtaraxosAI.github.io](https://github.com/AtaraxosAI/AtaraxosAI.github.io) | CSS | 743,791 KB | 无 license 字段 | 2026-07-06 | 2026-09-18 | 1 |

- 组织只有这 4 个 repo；**stratego 没有 releases、没有 tags，只有一个 branch `master`**（API 查询 releases=[], tags=[], branches=[master]）。
- stratego 的 commit 共 **4 个**：`86148d78` initial commit（2025-12-11）、`45124e8a` support for checkpoint models（2026-01-28）、`ae6239e8` remove outdated scripts（2026-02-18）、`92db29e8` add log for belief training（2026-02-18）。HEAD = `92db29e8ffc323b1b8a2804b5c3f84695d036b05`。
- 我核对的完整树：728 entries / 233,660,315 blob bytes（tree API，不含 .git）；官方 zip 209,153,191 字节（SHA-256 见 manifest）。
- **License：** [LICENSE](https://github.com/AtaraxosAI/stratego/blob/master/LICENSE) 为 MIT（“Copyright (c) 2023 Gabriele Farina”）；`pyproject.toml` 写 `license = "MIT license"`。论文本身 CC BY 4.0。网站 repo 无 license 字段。

### 5.2 仓库结构与运行要求

- `README.md` 明确 Requirements：**Linux**、**GPU supporting CUDA 11.8**；`environment.yml` 锁 Python 3.11、PyTorch 2.5.1、cuda-toolkit 11.8、CUDA nvcc 11.8 等（linux-64 依赖）。
- 安装：`micromamba env create -f environment.yml` → `make` → `pip install -e .`。`make` 用 CMake 编译 CUDA/C++ 的 `pystratego` 扩展（含 hand-written CUDA kernels、two-square/chase state machines 等）。
- 训练入口：`scripts/train/rl_main.py`（policy）、`scripts/train/belief_main.py`（belief）、`scripts/train/remember_main.py`。评估入口：`scripts/eval/*.py`（如 eval_search_vs_other.py、eval_search_vs_search.py）；数据收集：`scripts/collect/collect_games.py`。
- **没有人类对弈 UI、没有 server/API、没有一条命令能“和 Ataraxos 下一盘”的脚本。** 仓库只有 research 代码、eval 脚本与权重。
- 多个 eval 脚本有瑕疵（我按快照核对）：
  - `scripts/eval/eval_search_vs_other.py` 顶部 `from pyengine.belief.naive import get_beta_belief`，但 `pyengine/belief/` 只有 `__init__.py, belief.py, buffer.py, masking.py, sampling.py, uniform.py`，**没有 naive.py** → import 时即 ImportError。
  - `scripts/eval/eval_search_vs_search.py` 用了未定义的 `args.search_iterations`。
  - 第三方 issue 评论也抱怨若干 eval 脚本需要修（issue #1 第二条评论）。
- 无官方 Docker 镜像/二进制；无 Windows 说明；代码里大量 `device="cuda"` 硬编码（不是可选 CPU 路径）。

### 5.3 官方预训练权重（`pretrained/final_run/`）

| 文件 | 字节 | 内容 | 参数 | 说明 |
|---|---:|---|---:|---|
| model42400.pthw | 59,145,319 | OrderedDict, 105 tensors | 14,776,323 | move 网络，**当前**权重（w） |
| model42400.pthm | 59,145,319 | 同上 | 14,776,323 | move 网络，**EMA** 权重（m） |
| init_model42400.pthw | 50,614,557 | OrderedDict, 59 tensors | 12,647,954 | set-up 网络，当前权重 |
| init_model42400.pthm | 50,614,557 | 同上 | 12,647,954 | set-up 网络，EMA |
| arrangements42400.pkl | 86,031 | tuple(2 lists of 1000 str) | — | 当前权重的 2×1,000 个布阵采样 |
| ema_arrangements42400.pkl | 43,020 | 同上 | — | EMA 对应布阵 |
| train.log | 559 | YAML 片段 | — | 训练配置（depth 8、8 heads、embed_dim_per_head_over8=6 → 384、plane_history_len 32、move_memory 86、max_num_moves 4000） |

- **pthw/pthm 的语义**（[saver.py](https://github.com/AtaraxosAI/stratego/blob/master/pyengine/utils/saver.py)）：`weight_name = f"{model_name}{model_id}.pthw"`；`ema_name = weight_name.replace("pthw", "pthm")` → **pthm = EMA**。`loading.py` 也在读 pthm 时自动找 `ema_arrangements`。
- **论文评测用的是 EMA。** SI S3.3/S3.4 原话：“we updated an exponential moving average of the parameters—which was used for evaluation”（smoothing 0.999）。**因此若要复现论文的评测强度，优先用 `model42400.pthm` + `ema_arrangements42400.pkl`**（以及 `init_model42400.pthm`）。checkpoint 42400 与训练曲线到 42k、目录名 `final_run` 吻合。
- `pretrained_loading.py` 开头注释：**“Utilities for loading Ataraxos July 2025 checkpoint weights.”** 对局日期为 2025-07-08 ~ 07-27 → 时间吻合。论文没有逐字点名 checkpoint 42400，严谨表述：“官方以 `pretrained/final_run` 名义发布的 July 2025 checkpoint”。
- `pretrained_loading.py` 里有**硬编码的 PRETRAINED_*_CONFIG**（depth 8、n_head 8、embed_dim_per_head_over8 6 → 384、plane_history_len 32；init depth 4、n_head 8、512）且注册了 PRETRAINED_BELIEF_CONFIG（6 层 encoder + 4 层 decoder、512、8 heads）——**但没有 belief 权重文件**。**只有路径恰好等于仓库内的 pretrained 路径时**才会走这个特判；文件挪走后需要另外加载或复制配置。
- `pretrained_loading.py` 还写着 configs “from microstratego training”并引用 `load_pretrained_rl_model` → 加载时会 `torch.load(..., weights_only=True)`；测试文件 `tests/test_pretrained_loading.py` 会在 CUDA 上验证 logits/value 与保存的 test data 一致。
- **没有公开：** belief 网络权重（57.1M）、Barrage 的权重、任何 release 资产、任何官方镜像、任何在线评测 API。
- **issue #1 全文要点**（[链接](https://github.com/AtaraxosAI/stratego/issues/1)）：2026-03-05 用户问 “Can you put belief weights for me inside pretrained/final_run?”；2026-04-07 ssokota 答：“The belief weights we used exceed GitHub's file size limit. It's pretty quick/cheap to train decent belief models so don't have plans for a workaround at the moment.”（closed, completed）。后续评论者（GTX 1660 Super 用户）说训练 belief 并不便宜，并称若干 eval 脚本需要修——这是用户报告，不是作者确认。

#### 权重文件 SHA-256（便于校验）

- `model42400.pthm`：7815ed65145642cdd08efbcda0271935f75be33ac4a807d391e7ce2c005f8fe8
- 全部 8 个 final_run 文件及 PDF 的 hash 见 `research/sources/evidence_manifest.json`。

---

## 6. 可用性判断：能跑什么、不能直接跑什么

| 项目 | 状态 | 证据 |
|---|---|---|
| 论文全文/补充/评审 | 公开 OA，可下载 | Nature CC BY 4.0；MOESM1/2 |
| Stratego 源码 | 公开，MIT，C++/CUDA/Python | [repo](https://github.com/AtaraxosAI/stratego) |
| Move 网络 + setup 网络权重 | **公开**（pthw + pthm） | `pretrained/final_run/` |
| Belief 网络权重 | **不公开**（作者说超大、无计划补） | issue #1；树中无 belief 文件 |
| 完整 Ataraxos 系统 | **不能直接复现**；要自己拼 belief + search | 见下 |
| 一键人机对弈/在线 API | **未发现** | 仓库无 UI/server；web_search 无公开 API |
| 对局记录 | 视频 + 逐帧 AVIF + games.json | [项目页](https://ataraxosai.github.io/) |
| 原始文本棋谱 | **未公开** | site tree 无 move log；只有 summary.csv 的悬空 log 路径 |
| 更小模型 | **无公开的经典 Stratego 小模型权重**；Barrage 架构有（move 6.1M）但无权重 | SI S19；final_run 只有 classic |
| 评测 API | 无 | 同上 |

**没有 belief 的几条合法替代路径：**

1. **Uniform belief search**：仓库 [pyengine/belief/uniform.py](https://github.com/AtaraxosAI/stratego/blob/master/pyengine/belief/uniform.py) 提供 `uniform_belief`（以及 `marginalized_uniform_belief`）；`tests/test_search.py` 就是 `belief_model=uniform_belief` 的用法。ED Table 1：40-ply/1000-rollout 的 Uniform 行 Elo **2148 (2108–2188)**，比 learned 2218 低 70，但明显高于 policy-only 2095。
2. **Policy-only（无 search）**：直接采样 move 网络 + setup 网络，ED Table 1 首行 Elo 2095 (2091–2100)，H100 上 0.004 s/步。这是最容易跑起来的“官方网络”；但**不是**论文里 85% 战绩对应的系统。
3. **自己训练 belief**：`scripts/train/belief_main.py`，论文是 4×H100×4 天；本机 6GB 不可同日而语（issue 评论者用 1660 Super 反映吃力）。作者说“quick/cheap”，但没有给本机可行性的证据。
4. 用 `belief_model=None` 让 SearchBot 用 ground-truth 隐藏状态：`SearchBot` 会警告 “No belief model provided, will use ground truth state for search.”。**这是作弊/上限实验，不是合法评测**，不能作为强弱结论。

**可用代码中的 bug 提醒（复现前要改）：** 见 §5.2；如果要跑 `eval_search_vs_other.py`，把 `get_beta_belief` 的 import 改为 `from pyengine.belief.uniform import uniform_belief`，然后传 `uniform_belief`；`eval_search_vs_search.py` 需补 `--search_iterations` 定义。其它 eval 脚本未逐个审。

---

## 7. 本机可行性审计：RTX 2060 6GB + 32GB RAM + i7-4800H

**本机实测到的硬件（2026-12-23）：**

- `nvidia-smi`：NVIDIA GeForce RTX 2060，**6144 MiB** 总显存，驱动 581.57，CUDA Version 13.0（WDDM）；系统空闲时显存已用 1028–1181 MiB → **可用约 4.9 GiB**。
- `torch.cuda.get_device_properties`：compute capability **(7,5)**，30 SMs，L2 3MB。`torch.cuda.is_bf16_supported()` = True（软件模拟）。
- CPU：AMD Ryzen 7 4800H（8 核 16 线程）；内存 31.4 GB；WSL Debian 已存在且能看见同一张 RTX 2060；Windows 原生环境未编译官方扩展。
- **WDDM 桌面占用**：有浏览器/IDE/桌面 compositor 占 ~1GB；跑长时间评测前应关闭。

### 7.1 权重加载：肯定能放下

| 项 | 大小 |
|---|---:|
| move 网络 fp32 | 59.1 MB |
| setup 网络 fp32 | 50.6 MB |
| 两者 bf16 | ~30 MB + ~25 MB |
| belief（若要自己训） | 57.1M 参数 ≈ 228 MB fp32（无公开权重） |

14.8M 参数对 6GB 完全不是问题；`load_state_dict` 是 CPU/GPU 内存少到 MB 级。**“6GB 能不能跑官方网络”要分 “policy-only” 与 “search” 两问。**

### 7.2 Search 的 VRAM 静态估算（**未实测**）

`SearchBot`（[search.py](https://github.com/AtaraxosAI/stratego/blob/master/pyengine/core/search.py)）会创建：

- 传入的 `search_env`：`num_envs` 默认 1,024（`eval_search_vs_other.py` 的 `--num_envs` 默认 1024）；`num_row=max(210, 2*traj_len+2)=210`；`move_memory=86` → `buf_size=296`；
- 一个 **无条件的** `auxiliary_env = Stratego(num_envs=env.conf.max_num_moves // 2=2000, traj_len_per_player=2, nonsteppable=True)` → `num_row=6`，`buf_size=92`。**它只在 TemporalBeliefTransformer 分支被用到；用 uniform_belief / 静态 belief 时纯浪费。**

按 [stratego.cu](https://github.com/AtaraxosAI/stratego/blob/master/src/env/stratego.cu) 的 CUDA 分配逐项计算（`StrategoBoard`=1920B、`MAX_CHASE_LENGTH`=210、`NUM_INFOSTATE_CHANNELS`=355+86=441）：

| 环境 | num_envs | buf_size | CUDA buffer 估算 |
|---|---:|---:|---:|
| eval search env（默认） | 1024 | 296 | **≈1.78 GB**（其中 d_boards+d_zero_boards≈1.16GB、illegal_chase≈255MB、infostate≈181MB、boardstate≈145MB） |
| auxiliary_env（默认） | 2000 | 92 | **≈1.55 GB**（boards≈707MB、infostate≈353MB、boardstate≈284MB、chase≈155MB） |
| **默认合计** |  |  | **≈3.33 GB**（未含 CUDA context、PyTorch 缓存、激活） |
| 若 num_envs 降到 256 | 256 | 296 | ≈0.45GB + aux1.55GB = **≈2.0 GB** |
| 若再 patch 掉 auxiliary_env | 256 | 296 | **≈0.45 GB** |
| 若 num_envs 512 + 去掉 aux | 512 | 296 | ≈0.89 GB |

**结论（静态推算，待 WSL 实测）：** 默认的 1,024+2,000 配置仅 buffer 就 3.33GB；加上约 1.1GB 桌面占用、CUDA context 和 batch 1024 前向激活（输入 1024×643×100 fp32≈263MB，8 层 93 token×384 的激活），**6GB 很可能 OOM**。把 `num_envs` 降到 256 左右、`depth` 10–20、并 patch 掉不需要的 `auxiliary_env` 后，内存上有可能，但要牺牲搜索质量（不再是论文的 1000-rollout/depth-40 设置）。
**注意：** 默认 eval 脚本用的是 depth=10、max_num_samples=100 的默认参数，并非论文评测的 depth=40/1000 rollout；要复现论文强度在 6GB 上更难。

### 7.3 速度现实：H100 基准与 RTX 2060 的 bf16 坑

- 论文（ED Fig.2d / Table 1）：评测用的 **depth-40/1000-rollout search 在单张 H100 约 1.26 秒/步**；depth 10/1000 ≈0.46s；depth 10/200 ≈0.26s；depth 40/200 ≈0.50s；**无 search 0.004 s/步**。
- 本机实测：在 conda 的 torch 2.10.0+cu126、RTX 2060 上，4096³ matmul：fp32 29.2ms、fp16 6.8ms、**bf16 49.0ms**。Turing (sm_75) 没有原生 bf16 tensor core；`is_bf16_supported()` 为 True 但走的可能是较慢的模拟路径。**仓库默认用 `torch.bfloat16`（SearchBot 默认，eval_search_vs_other.py 写死）→ 本机很吃亏**；可把 `dtype` 改 `torch.float16`，但必须测与 bf16 logits/value 的数值一致性。以 H100→2060 的差距，把 1.26s/步放大两位数的量级是合理预期（**未实测，不要当实测数字**）。
- 另外，评测使用 200-move rule、15+3 时间控制。本地“每步几十秒”的搜索**不能算**复现了线上 15+3 下的对局条件；论文的 1.26 秒/步是在 H100 上得到的。

### 7.4 软件前提

- 官方 README 要 **Linux**；`environment.yml` 是 linux-64 的 CUDA 11.8/PyTorch 2.5.1 锁版本；native Windows 没有说明（不要期待）。**WSL2 Debian 是正路**（本机已有，且 WSL 里 nvidia-smi 可见 2060）。
- 需要 CUDA toolkit（nvcc）来编译 `pystratego`。**如果 CUDA toolkit / torch 版本混搭（例如 torch 2.5.1+cu124 vs env 的 CUDA 11.8），要自己解决 ABI**；官方 `environment.yml` 用 micromamba 可在 WSL 内复刻。
- 编译时间/一次性环境成本：官方说 typical installation 几分钟（但需先下载数 GB 的 CUDA/torch）；本机网络/镜像已由 lead 处理。
- 至少先跑 `tests/test_pretrained_loading.py`（CUDA-only，验证 pthw logits/value 与保存的测试数据一致）和 `tests/test_search.py`（用 uniform_belief，验证 SearchBot），确认扩展和 search 都 OK。

---

## 8. 可执行的本机复现建议（按优先级）

> 前提：先在 WSL2 里按官方 `environment.yml` 建环境、`make` 编译 `pystratego`。以下都是建议，**尚未在本机完整实测**（WSL 环境在审计时仍在安装）。

### 路线 A（最先做，小而确定）：加载官方权重，跑 policy-only 自对弈/评测

- 用 `load_rl_model(".../pretrained/final_run/model42400.pthm")`（**EMA=pthm**，配 `ema_arrangements42400.pkl`）和 `load_arrangement_model(".../init_model42400.pthm")`。`load_pretrained_*_model` 不需要 belief。
- 目标：确认 2060 + WSL 跑得动、`load_state_dict`/forward 正确、测量每步延迟、显存峰值。预期只占几百 MB 级别（batch 1）。
- 对照：ED Table 1 的 policy-only Elo 是 2095（固定 reference），不是 85% EWR 的 search 系统；所以这步只证明“官方网络可加载可运行”，不是复现主结果。
- 最小骨架（**未实测**，仅示意 API 用对）：

~~~python
# 在 WSL 里、repo 根目录运行
import torch
from pyengine.utils.loading import load_rl_model, load_env
from pyengine.core.evaluation import evaluate
from pyengine import utils

p = ".../pretrained/final_run/model42400.pthm"
m, arr = load_rl_model(p)                 # (TransformerRL, (setup0, setup1))
env = load_env(p, num_envs=4, traj_len_per_player=101)
with utils.eval_mode(m):
    out = evaluate(m, arr, m, arr, env)   # 自对弈，仅作 smoke test
print(out.mean(), out.numel())
~~~

（若要做“对随机合法着法”的基线，可用 `evaluate()` 传入实现 `ActionTaker` 协议的 callable；`pyengine/core/evaluation.py` 的 `extract_action` 说明了接口。）

### 路线 B（最现实的“官方 search”替代）：uniform belief + 缩小 search

1. Patch `scripts/eval/eval_search_vs_other.py`：把 `from pyengine.belief.naive import get_beta_belief` 改为 `from pyengine.belief.uniform import uniform_belief`，`--belief_model_path beta` 的分支改成 `belief_model = uniform_belief`。
2. 把 `--num_envs` 从 1024 降到 256（或 128），`--depth 10`（SearchBot 必须先 even），`--max_num_samples` 8–16；`--stepsize 10`、`--temperature 0.001`、`--td_lambda 1.0`（脚本默认）。`--num_positions` 先设 2–4 做 smoke。
3. Patch `SearchBot.__init__`：只有 `belief_model` 是 temporal 模型时才构造 `auxiliary_env`，否则 `self.auxiliary_env = None`（可省 1.55GB）。
4. Patch dtype：在 `SearchBot(... dtype=torch.bfloat16)` 改 `torch.float16` 试速度；在改前先用小 batch 对比 bf16 输出，确认可接受。
5. 记下每步耗时与 `torch.cuda.max_memory_allocated()`；这就是“能跑的分界线”数据。
- 预期：Uniform belief 的 full search 是 Elo 2148；你降到 256 rollouts/depth 10 的强度会低于此（ED Table 1 中 200 rollouts 约 2169–2189），但仍是合法 search。**不要把它称为 85% EWR 的那个 Ataraxos。**
- 先别用 `eval_search_vs_search.py`（有未定义 args），用 `eval_search_vs_other.py` 对手可以是同一 checkpoint 或 random。

### 路线 C（重）：自己训练 belief

- `python scripts/train/belief_main.py --rl_model_path .../model42400.pthm --init_model_path .../init_model42400.pthm ...`；参考 issue #1 评论里 user 的参数（num_envs 32、belief.dtype float16、belief.max_num_train 100000 等）。
- 论文用 4×H100×4 天；本机 6GB 可能连训练 batch 都要缩小，不能假设“cheap”。**不要将作者一句 “quick/cheap” 当成本机可复现证据。**
- 如果一定要 learned belief：可先用小 belief 架构或较小 max_num_train 训练并评估 `eval_belief.py`，再回路线 B 的 search；先设可接受门槛，再报结果。
- 另一条零成本路线：**只用公开对局记录**做行为分析（见路线 D）。

### 路线 D（不跑模型也有产出）：用官方 20 局记录

- [games.json](https://ataraxosai.github.io/assets/games.json) 有 outcome/date/plies/framesDir；[summary.csv](https://github.com/AtaraxosAI/AtaraxosAI.github.io/blob/main/Nortrom/summary.csv) 有每局 log 路径（但日志本体不在 site repo）。逐帧截图在 `Nortrom/frames_cropped/game{n}/move{k}.avif`，视频在 `Nortrom/videos/Game{n}.mp4`。
- 若想从截图还原棋步，需要 OCR/视觉解析（AVIF 为 1600px 宽、质量 55）；成本不低，且无真值可校验，**不如**直接引用论文与 games.json 的 outcome 统计。可以作为“对局过程可视化/行为观察”素材。
- 也可用官方 repo 的 `collect_games.py` 自采 policy 对局（无 search，速度快），做局面统计，但仍是 policy-only。

### 路线 E（不推荐先做）：尝试按论文 depth-40/1000 全配 search

- 需要 **>4GB GPU** 的 buffer（见 §7.2）。在 2060 6GB 上只剩 ~4.9GB，大概率 OOM；即使侥幸，H100 1.26秒/步 → 本机可能要几十秒/步、且 `bf16` 还会慢。**这不是第一优先级。**

---

## 9. 不确定性与事实核查备注

1. **“Ataraxos 的 85% / 15-1-4”是论文报告，不是第三方独立复验。** 作者把 iid 假设与 P 值写明，并承认人类适应违反 iid。我们未独立复查棋谱（归档无文本棋谱）。
2. **官方权重 = 哪个系统？** 论文明确“评测用 EMA 权重”（SI），checkpoint 42400 + `final_run` + loader 注释（July 2025）与对局日期一致 → 我们称之为“官方 final_run 的 July 2025 checkpoint”。论文未写“checkpoint 42400”这个文件名；这是基于证据的强推断，非逐字确认。
3. **“6GB 能否跑”没有 GPU 实测数据（本审计时点）。** 结论基于源码公式的静态评估与本机 benchmark。WSL 实测完成后应回填：能否 import、pystratego 是否编译、`torch.cuda.max_memory_allocated`、每步耗时。
4. **新闻稿数字有出入：** MIT EECS 的 “39-2” 与 “10^66” 与论文 “38-2-0 / 40” 和 “10^33” 不一致；以论文为准。新闻稿还说 “blueprint strategy” + decision-time planning——这是媒体措辞，与论文的 policy network / search 对应，但术语不是论文的。
5. **官网 `empiricalValue: 0.7`** 不是 EWR；用户容易误读。85% 来自 `app.js` 的 `(wins+0.5*draws)/total`。
6. **arXiv v1 vs Nature：** v1（2025-11-10）摘要/内容与最终版差异大（旧摘要没有 15-1-4 等数字，且措辞更激进）；v2（2026-10-04）与 Nature 对齐。引用数字以 Nature 版为准。
7. **无正式发表的 Ataraxos vs DeepNash 对局**；“谁更强”只能引用权威叙述与训练成本，不能当成实测胜负。
8. **“官方是否公开模型权重”** 要分拆：公开了 policy/value + setup 网络（MIT）；未公开 belief，因此完整系统不完整。
9. **对局记录不含可机读棋谱。** 项目页说 “static records”；实际是视频与 AVIF 帧，没有 action string；summary.csv 的 `logs` 路径不在仓库。若要复算胜率/置信区间，需要另行 OCR 或向作者索取。
10. **Eval 脚本的 bug 是快照状态**（HEAD 92db29e8，2026-12-23 抓取）；未来可能被作者修。issue 评论里用户报告的问题我们只验证了其中两处。
11. **Elo** 是固定 reference 的内部 Elo，不能和 chess 人类 Elo 比；ED Fig 2a 说 n=16,000 games/estimate。

---

## 10. 主要来源 URL（访问 2026-12-23）

**论文/摘要/元数据**

- Nature 文章：https://www.nature.com/articles/s41586-026-11036-y
- PDF：https://www.nature.com/articles/s41586-026-11036-y.pdf
- DOI：https://doi.org/10.1038/s41586-026-11036-y
- Crossref：https://api.crossref.org/works/10.1038/s41586-026-11036-y
- PubMed：https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&id=42816558&retmode=json
- Europe PMC：https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=EXT_ID:42816558&format=json
- arXiv：https://arxiv.org/abs/2511.07312 ｜ PDF：https://arxiv.org/pdf/2511.07312
- SI（MOESM1）：https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-11036-y/MediaObjects/41586_2026_11036_MOESM1_ESM.pdf
- Peer review file（MOESM2）：https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-11036-y/MediaObjects/41586_2026_11036_MOESM2_ESM.pdf

**官方代码/权重/issue**

- 组织：https://github.com/AtaraxosAI
- stratego：https://github.com/AtaraxosAI/stratego
- 权重目录：https://github.com/AtaraxosAI/stratego/tree/master/pretrained/final_run
- 加载器：https://github.com/AtaraxosAI/stratego/blob/master/pyengine/utils/pretrained_loading.py
- saver：https://github.com/AtaraxosAI/stratego/blob/master/pyengine/utils/saver.py
- search：https://github.com/AtaraxosAI/stratego/blob/master/pyengine/core/search.py
- uniform belief：https://github.com/AtaraxosAI/stratego/blob/master/pyengine/belief/uniform.py
- 常量：https://github.com/AtaraxosAI/stratego/blob/master/pyengine/utils/constants.py
- 棋子数量：https://github.com/AtaraxosAI/stratego/blob/master/pyengine/utils/init_helpers.py
- README：https://github.com/AtaraxosAI/stratego/blob/master/README.md ｜ environment：https://github.com/AtaraxosAI/stratego/blob/master/environment.yml ｜ LICENSE：https://github.com/AtaraxosAI/stratego/blob/master/LICENSE
- eval：https://github.com/AtaraxosAI/stratego/blob/master/scripts/eval/eval_search_vs_other.py
- issue #1：https://github.com/AtaraxosAI/stratego/issues/1
- GitHub API（快照）：https://api.github.com/orgs/AtaraxosAI/repos ；https://api.github.com/repos/AtaraxosAI/stratego/git/trees/master?recursive=1 ；https://api.github.com/repos/AtaraxosAI/stratego/commits?per_page=100 ；https://api.github.com/repos/AtaraxosAI/stratego/issues/1/comments

**项目页/对局归档**

- https://ataraxosai.github.io/
- https://ataraxosai.github.io/assets/games.json
- https://github.com/AtaraxosAI/AtaraxosAI.github.io
- https://github.com/AtaraxosAI/AtaraxosAI.github.io/blob/main/Nortrom/summary.csv
- https://github.com/AtaraxosAI/AtaraxosAI.github.io/blob/main/README.md

**新闻（仅背景，非主要事实来源）**

- MIT EECS：https://www.eecs.mit.edu/this-game-playing-ai-is-the-new-champ-at-stratego/ （2026-10-19）
- CMU：https://www.cs.cmu.edu/news/2026/ai-tackles-stratego （2026-10-08）

**本地证据（相对此工作区）**

- `research/sources/nature_paper.pdf`、`nature_paper.txt`（pypdf 文本抽取，仅供检索；以 PDF 为准）
- `research/sources/nature_MOESM1_ESM.pdf`、`nature_MOESM1_ESM.txt`
- `research/sources/nature_MOESM2_ESM.pdf`、`nature_MOESM2_ESM.txt`
- `research/sources/arxiv_2511.07312.pdf`、`arxiv_2511.07312.txt`
- `research/sources/nature_ed_fig3_page.png`、`nature_ed_page20.png`（ED Fig.3、ED Table 1 原图渲染）
- `research/sources/stratego_tree.json`、`ataraxosai_site_tree.json`、`ataraxos_games.json` 等
- `research/sources/evidence_manifest.json`（SHA-256）
- `research/repos/stratego-master/`（来自 lead 下载的 `downloads/ataraxos-master.zip` 解包；zip SHA-256 见 manifest）
