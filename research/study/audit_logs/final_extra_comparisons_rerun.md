# Stratego 本地实验 — 统计结果

- 生成时间：2026-12-23T16:24:41+08:00
- 输入： `experiments/results/final/final_greedy_vs_ataraxos_s0.jsonl`; `experiments/results/final/final_greedy_vs_ataraxos_s1.jsonl`; `experiments/results/final/final_llm_generic_vs_random_s0.jsonl`; `experiments/results/final/final_llm_generic_vs_random_s1.jsonl`; `experiments/results/final/final_random_vs_ataraxos_s0.jsonl`; `experiments/results/final/final_random_vs_ataraxos_s1.jsonl`; `experiments/results/final/llm_generic_vs_ataraxos_s0.jsonl`; `experiments/results/final/llm_generic_vs_ataraxos_s1.jsonl`; `experiments/results/final/llm_openbook_vs_ataraxos_s0.jsonl`; `experiments/results/final/llm_openbook_vs_ataraxos_s1.jsonl`; `experiments/results/final/llm_oracle_vs_ataraxos_s0.jsonl`; `experiments/results/final/llm_oracle_vs_ataraxos_s1.jsonl`
- 记录： loaded **360**； analyzed **360**； error excluded **0**； error included **0**
- 设置： group_by=matchup; level=0.95; n_boot=10000; n_perm=20000; seed=0
- 数据： agents=greedy, llm_generic, llm_heuristic_oracle, llm_openbook, random; opponents=ataraxos_ema_policy, random; clusters=180

## 1. 主结果

score = (W + 0.5·D) / N；Wilson CI 是「赢 vs 非赢」的 95% 二项比例区间（和局算非赢，**不是** score 的 CI）。0-win CP upper 仅在 W=0 时给出。

| Group | N | pairs | W | D | L | score | Wilson 95% CI (W vs non-W) | 0-win CP 95% upper | pair-bootstrap 95% CI | sign-flip p (2-sided) | sign-flip p (1-sided, >0.5) |
|---|---:|---:|---:|---:|---:|---:|---|---|---|---:|---:|
| Overall (all valid games, pooled) | 360 | 180 | 74 | 5 | 281 | 0.212 | [0.167, 0.250] | — | [0.158, 0.269] | 5.00e-05 | 1.0000 |
| greedy vs ataraxos_ema_policy | 60 | 30 | 1 | 0 | 59 | 0.017 | [0.003, 0.089] | — | [0.000, 0.050] | 5.00e-05 | 1.0000 |
| llm_generic vs ataraxos_ema_policy | 60 | 30 | 3 | 0 | 57 | 0.050 | [0.017, 0.137] | — | [0.000, 0.133] | 5.00e-05 | 1.0000 |
| llm_generic vs random | 60 | 30 | 56 | 3 | 1 | 0.958 | [0.841, 0.974] | — | [0.908, 1.000] | 5.00e-05 | 5.00e-05 |
| llm_heuristic_oracle vs ataraxos_ema_policy | 60 | 30 | 7 | 0 | 53 | 0.117 | [0.058, 0.222] | — | [0.033, 0.217] | 5.00e-05 | 1.0000 |
| llm_openbook vs ataraxos_ema_policy | 60 | 30 | 7 | 2 | 51 | 0.133 | [0.058, 0.222] | — | [0.042, 0.242] | 5.00e-05 | 1.0000 |
| random vs ataraxos_ema_policy | 60 | 30 | 0 | 0 | 60 | 0.000 | [0.000, 0.060] | 0.049 | [0.000, 0.000] | 5.00e-05 | 1.0000 |

说明：Overall 行把所有有效对局混在一起，仅作描述；跨不同对手/条件时不要把它当主估计。配对推断以各组为准。

## 2. 按 challenger_color 分层

challenger_color 为挑战者本局执色编号（0/1，按 JSONL 原值；本分析不假设哪一个是先手）。

| Group | color | N | pairs | W | D | L | score | Wilson 95% CI (W vs non-W) | 0-win CP 95% upper | pair-bootstrap 95% CI | sign-flip p (2-sided) | sign-flip p (1-sided, >0.5) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---:|---:|
| Overall (all valid games) | 0 | 180 | 180 | 40 | 3 | 137 | 0.231 | [0.168, 0.288] | — | [0.172, 0.292] | 5.00e-05 | 1.0000 |
| Overall (all valid games) | 1 | 180 | 180 | 34 | 2 | 144 | 0.194 | [0.138, 0.252] | — | [0.139, 0.253] | 5.00e-05 | 1.0000 |
| greedy vs ataraxos_ema_policy | 0 | 30 | 30 | 1 | 0 | 29 | 0.033 | [0.006, 0.167] | — | [0.000, 0.100] | 5.00e-05 | 1.0000 |
| greedy vs ataraxos_ema_policy | 1 | 30 | 30 | 0 | 0 | 30 | 0.000 | [0.000, 0.114] | 0.095 | [0.000, 0.000] | 5.00e-05 | 1.0000 |
| llm_generic vs ataraxos_ema_policy | 0 | 30 | 30 | 1 | 0 | 29 | 0.033 | [0.006, 0.167] | — | [0.000, 0.100] | 5.00e-05 | 1.0000 |
| llm_generic vs ataraxos_ema_policy | 1 | 30 | 30 | 2 | 0 | 28 | 0.067 | [0.018, 0.213] | — | [0.000, 0.167] | 5.00e-05 | 1.0000 |
| llm_generic vs random | 0 | 30 | 30 | 28 | 2 | 0 | 0.967 | [0.787, 0.982] | — | [0.917, 1.000] | 5.00e-05 | 5.00e-05 |
| llm_generic vs random | 1 | 30 | 30 | 28 | 1 | 1 | 0.950 | [0.787, 0.982] | — | [0.867, 1.000] | 5.00e-05 | 5.00e-05 |
| llm_heuristic_oracle vs ataraxos_ema_policy | 0 | 30 | 30 | 5 | 0 | 25 | 0.167 | [0.073, 0.336] | — | [0.033, 0.300] | 3.50e-04 | 1.0000 |
| llm_heuristic_oracle vs ataraxos_ema_policy | 1 | 30 | 30 | 2 | 0 | 28 | 0.067 | [0.018, 0.213] | — | [0.000, 0.167] | 5.00e-05 | 1.0000 |
| llm_openbook vs ataraxos_ema_policy | 0 | 30 | 30 | 5 | 1 | 24 | 0.183 | [0.073, 0.336] | — | [0.067, 0.317] | 6.00e-04 | 0.9999 |
| llm_openbook vs ataraxos_ema_policy | 1 | 30 | 30 | 2 | 1 | 27 | 0.083 | [0.018, 0.213] | — | [0.000, 0.183] | 5.00e-05 | 1.0000 |
| random vs ataraxos_ema_policy | 0 | 30 | 30 | 0 | 0 | 30 | 0.000 | [0.000, 0.114] | 0.095 | [0.000, 0.000] | 5.00e-05 | 1.0000 |
| random vs ataraxos_ema_policy | 1 | 30 | 30 | 0 | 0 | 30 | 0.000 | [0.000, 0.114] | 0.095 | [0.000, 0.000] | 5.00e-05 | 1.0000 |

注：颜色分层是描述性；每层做了同样的 score/pair 推断，但未做多重比较校正。

## 3. 配对比较（agent A − agent B，同 opponent、同 pair_id）

只使用双方共有的 pair_id；pair 分数 = 该 pair 两局 outcome 的均值映射到 [0,1]（0.5 + 0.5×mean outcome）。Δ = mean(pair score A − pair score B)。paired bootstrap 重采样 pair；sign-flip 对 pair 差值做符号翻转。

| A | B | opponent | matched pairs | score A | score B | Δ (A−B) | paired bootstrap 95% CI | sign-flip p (2-sided) | p (1-sided A>B) | unmatched A/B | setup match |
|---|---|---|---:|---:|---:|---:|---|---:|---:|---|---|
| greedy | llm_generic | ataraxos_ema_policy | 30 | 0.017 | 0.050 | -0.033 | [-0.117, 0.033] | 0.7500 | 0.8750 | 0/0 | 30/30 |
| greedy | llm_openbook | ataraxos_ema_policy | 30 | 0.017 | 0.133 | -0.117 | [-0.225, -0.033] | 0.0312 | 1.0000 | 0/0 | 30/30 |
| random | greedy | ataraxos_ema_policy | 30 | 0.000 | 0.017 | -0.017 | [-0.050, 0.000] | 1.0000 | 1.0000 | 0/0 | 30/30 |
| llm_generic | random | ataraxos_ema_policy | 30 | 0.050 | 0.000 | +0.050 | [0.000, 0.133] | 0.5000 | 0.2500 | 0/0 | 30/30 |


## 4. 诊断

### 4.1 终局原因

| termination | count | share |
|---|---:|---:|
| wipe_out | 251 | 69.7% |
| flag_capture | 104 | 28.9% |
| battle_timeout | 5 | 1.4% |

### 4.2 手数 / 时长

| metric | n | mean | median | min | max |
|---|---:|---:|---:|---:|---:|
| plies | 360 | 374.71 | 339.50 | 28.00 | 1172.00 |
| duration_sec | 360 | 11.62 | 10.42 | 0.72 | 34.75 |
| think_sec | 360 | 5.48 | 4.91 | 0.18 | 17.04 |

- 配对完整性：clusters=180，both-color complete=180，partial=0
- setup 数：challenger unique=30；opponent unique=30；challenger×opponent unique=30
- 无 15+3 时钟：本协议只记录 wall-clock / think time，不能把结果外推到线上时控条件。

## 5. 方法与读表说明

- outcome：+1 挑战者胜，0 和，−1 挑战者负；score = (W + 0.5·D)/N = (1 + mean outcome)/2。
- Wilson 95% CI：二项比例 W/N 的 Wilson score interval（赢 vs 非赢；和棋计非赢）。它不是 3 元 score 的 CI；不要直接套在含平局的 score 上。
- 0-win CP 95% upper：当 W=0 时给出单侧精确 Clopper–Pearson 上界 1 − 0.05^(1/n)；表里 W>0 的行显示 —（JSON 中总有 cp_upper 数值）。
- pair-cluster bootstrap：以 pair 为 cluster，有放回重抽整个 cluster；percentile 95% CI；n_boot 与 seed 见上。
- sign-flip permutation：H0: E[pair-level score] = 0.5。对每对的 (pair score − 0.5) 做符号翻转；统计量是 ∑ sign_i · d_i。非零对数 ≤18 时精确枚举 2^k，否则 Monte Carlo（加一修正 (1+#extreme)/(n_perm+1)）。p(2-sided) 与 p(1-sided, >0.5) 同时给出。
- 配对比较：Δ = mean(pair score A − pair score B)；paired bootstrap 重采样 pair；sign-flip 检验 H0: E[Δ]=0。
- 这是探索性 pilot（内部事前计划，非第三方预注册）；p 值是探索性的；多重比较请用 Holm 或当作假设生成。

