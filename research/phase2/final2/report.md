# Stratego 本地实验 — 统计结果

- 生成时间：2026-12-23T18:03:45+08:00
- 输入： `phase2/final2/results/search_openbook_s0.jsonl`; `phase2/final2/results/search_openbook_s1.jsonl`; `phase2/final2/results/v1_generic_s0.jsonl`; `phase2/final2/results/v1_generic_s1.jsonl`; `phase2/final2/results/v1_openbook_s0.jsonl`; `phase2/final2/results/v1_openbook_s1.jsonl`; `phase2/final2/results/v1_safety1_s0.jsonl`; `phase2/final2/results/v1_safety1_s1.jsonl`
- 记录： loaded **160**； analyzed **160**； error excluded **0**； error included **0**
- 设置： group_by=matchup; level=0.95; n_boot=10000; n_perm=20000; seed=0
- 数据： agents=search_openbook, v1_generic, v1_openbook, v1_safety1; opponents=ataraxos_ema_policy; clusters=80

## 1. 主结果

score = (W + 0.5·D) / N；Wilson CI 是「赢 vs 非赢」的 95% 二项比例区间（和局算非赢，**不是** score 的 CI）。0-win CP upper 仅在 W=0 时给出。

| Group | N | pairs | W | D | L | score | Wilson 95% CI (W vs non-W) | 0-win CP 95% upper | pair-bootstrap 95% CI | sign-flip p (2-sided) | sign-flip p (1-sided, >0.5) |
|---|---:|---:|---:|---:|---:|---:|---|---|---|---:|---:|
| Overall (all valid games, pooled) | 160 | 80 | 20 | 2 | 138 | 0.131 | [0.082, 0.185] | — | [0.078, 0.191] | 5.00e-05 | 1.0000 |
| search_openbook vs ataraxos_ema_policy | 40 | 20 | 8 | 1 | 31 | 0.212 | [0.105, 0.348] | — | [0.075, 0.350] | 0.0018 | 0.9995 |
| v1_generic vs ataraxos_ema_policy | 40 | 20 | 1 | 0 | 39 | 0.025 | [0.004, 0.129] | — | [0.000, 0.075] | 5.00e-05 | 1.0000 |
| v1_openbook vs ataraxos_ema_policy | 40 | 20 | 11 | 1 | 28 | 0.287 | [0.161, 0.428] | — | [0.150, 0.438] | 0.0225 | 0.9968 |
| v1_safety1 vs ataraxos_ema_policy | 40 | 20 | 0 | 0 | 40 | 0.000 | [0.000, 0.088] | 0.072 | [0.000, 0.000] | 5.00e-05 | 1.0000 |

说明：Overall 行把所有有效对局混在一起，仅作描述；跨不同对手/条件时不要把它当主估计。配对推断以各组为准。

## 2. 按 challenger_color 分层

challenger_color 为挑战者本局执色编号（0/1，按 JSONL 原值；本分析不假设哪一个是先手）。

| Group | color | N | pairs | W | D | L | score | Wilson 95% CI (W vs non-W) | 0-win CP 95% upper | pair-bootstrap 95% CI | sign-flip p (2-sided) | sign-flip p (1-sided, >0.5) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---:|---:|
| Overall (all valid games) | 0 | 80 | 80 | 10 | 0 | 70 | 0.125 | [0.069, 0.215] | — | [0.062, 0.200] | 5.00e-05 | 1.0000 |
| Overall (all valid games) | 1 | 80 | 80 | 10 | 2 | 68 | 0.138 | [0.069, 0.215] | — | [0.069, 0.213] | 5.00e-05 | 1.0000 |
| search_openbook vs ataraxos_ema_policy | 0 | 20 | 20 | 4 | 0 | 16 | 0.200 | [0.081, 0.416] | — | [0.050, 0.400] | 0.0126 | 0.9992 |
| search_openbook vs ataraxos_ema_policy | 1 | 20 | 20 | 4 | 1 | 15 | 0.225 | [0.081, 0.416] | — | [0.050, 0.400] | 0.0180 | 0.9981 |
| v1_generic vs ataraxos_ema_policy | 0 | 20 | 20 | 1 | 0 | 19 | 0.050 | [0.009, 0.236] | — | [0.000, 0.150] | 1.00e-04 | 1.0000 |
| v1_generic vs ataraxos_ema_policy | 1 | 20 | 20 | 0 | 0 | 20 | 0.000 | [0.000, 0.161] | 0.139 | [0.000, 0.000] | 5.00e-05 | 1.0000 |
| v1_openbook vs ataraxos_ema_policy | 0 | 20 | 20 | 5 | 0 | 15 | 0.250 | [0.112, 0.469] | — | [0.100, 0.450] | 0.0426 | 0.9942 |
| v1_openbook vs ataraxos_ema_policy | 1 | 20 | 20 | 6 | 1 | 13 | 0.325 | [0.145, 0.519] | — | [0.125, 0.525] | 0.1668 | 0.9708 |
| v1_safety1 vs ataraxos_ema_policy | 0 | 20 | 20 | 0 | 0 | 20 | 0.000 | [0.000, 0.161] | 0.139 | [0.000, 0.000] | 5.00e-05 | 1.0000 |
| v1_safety1 vs ataraxos_ema_policy | 1 | 20 | 20 | 0 | 0 | 20 | 0.000 | [0.000, 0.161] | 0.139 | [0.000, 0.000] | 5.00e-05 | 1.0000 |

注：颜色分层是描述性；每层做了同样的 score/pair 推断，但未做多重比较校正。

## 3. 配对比较（agent A − agent B，同 opponent、同 pair_id）

只使用双方共有的 pair_id；pair 分数 = 该 pair 两局 outcome 的均值映射到 [0,1]（0.5 + 0.5×mean outcome）。Δ = mean(pair score A − pair score B)。paired bootstrap 重采样 pair；sign-flip 对 pair 差值做符号翻转。

| A | B | opponent | matched pairs | score A | score B | Δ (A−B) | paired bootstrap 95% CI | sign-flip p (2-sided) | p (1-sided A>B) | unmatched A/B | setup match |
|---|---|---|---:|---:|---:|---:|---|---:|---:|---|---|
| v1_generic | v1_safety1 | ataraxos_ema_policy | 20 | 0.025 | 0.000 | +0.025 | [0.000, 0.075] | 1.0000 | 0.5000 | 0/0 | 20/20 |
| v1_openbook | search_openbook | ataraxos_ema_policy | 20 | 0.287 | 0.212 | +0.075 | [-0.050, 0.225] | 0.4219 | 0.2109 | 0/0 | 20/20 |
| v1_generic | v1_openbook | ataraxos_ema_policy | 20 | 0.025 | 0.287 | -0.263 | [-0.412, -0.125] | 0.0039 | 1.0000 | 0/0 | 20/20 |
| v1_safety1 | v1_openbook | ataraxos_ema_policy | 20 | 0.000 | 0.287 | -0.287 | [-0.438, -0.150] | 0.0020 | 1.0000 | 0/0 | 20/20 |


## 4. 诊断

### 4.1 终局原因

| termination | count | share |
|---|---:|---:|
| wipe_out | 112 | 70.0% |
| flag_capture | 46 | 28.7% |
| battle_timeout | 2 | 1.2% |

### 4.2 手数 / 时长

| metric | n | mean | median | min | max |
|---|---:|---:|---:|---:|---:|
| plies | 160 | 391.69 | 360.00 | 42.00 | 1450.00 |
| duration_sec | 160 | 20.20 | 17.35 | 2.12 | 86.48 |
| think_sec | 160 | 12.27 | 9.96 | 1.08 | 66.58 |

- 配对完整性：clusters=80，both-color complete=80，partial=0
- setup 数：challenger unique=20；opponent unique=20；challenger×opponent unique=20
- 无 15+3 时钟：本协议只记录 wall-clock / think time，不能把结果外推到线上时控条件。

## 5. 方法与读表说明

- outcome：+1 挑战者胜，0 和，−1 挑战者负；score = (W + 0.5·D)/N = (1 + mean outcome)/2。
- Wilson 95% CI：二项比例 W/N 的 Wilson score interval（赢 vs 非赢；和棋计非赢）。它不是 3 元 score 的 CI；不要直接套在含平局的 score 上。
- 0-win CP 95% upper：当 W=0 时给出单侧精确 Clopper–Pearson 上界 1 − 0.05^(1/n)；表里 W>0 的行显示 —（JSON 中总有 cp_upper 数值）。
- pair-cluster bootstrap：以 pair 为 cluster，有放回重抽整个 cluster；percentile 95% CI；n_boot 与 seed 见上。
- sign-flip permutation：H0: E[pair-level score] = 0.5。对每对的 (pair score − 0.5) 做符号翻转；统计量是 ∑ sign_i · d_i。非零对数 ≤18 时精确枚举 2^k，否则 Monte Carlo（加一修正 (1+#extreme)/(n_perm+1)）。p(2-sided) 与 p(1-sided, >0.5) 同时给出。
- 配对比较：Δ = mean(pair score A − pair score B)；paired bootstrap 重采样 pair；sign-flip 检验 H0: E[Δ]=0。
- 这是探索性 pilot（内部事前计划，非第三方预注册）；p 值是探索性的；多重比较请用 Holm 或当作假设生成。

