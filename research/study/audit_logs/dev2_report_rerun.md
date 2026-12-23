# Stratego 本地实验 — 统计结果

- 生成时间：（未记录）
- 输入： `experiments/results/dev/dev2_llm_generic_vs_ataraxos.jsonl`; `experiments/results/dev/dev2_llm_openbook_vs_ataraxos.jsonl`; `experiments/results/dev/dev2_llm_oracle_vs_ataraxos.jsonl`
- 记录： loaded **24**； analyzed **24**； error excluded **0**； error included **0**
- 设置： group_by=matchup; level=0.95; n_boot=10000; n_perm=20000; seed=0
- 数据： agents=llm_generic, llm_heuristic_oracle, llm_openbook; opponents=ataraxos_ema_policy; clusters=12

## 1. 主结果

score = (W + 0.5·D) / N；Wilson CI 是「赢 vs 非赢」的 95% 二项比例区间（和局算非赢，**不是** score 的 CI）。0-win CP upper 仅在 W=0 时给出。

| Group | N | pairs | W | D | L | score | Wilson 95% CI (W vs non-W) | 0-win CP 95% upper | pair-bootstrap 95% CI | sign-flip p (2-sided) | sign-flip p (1-sided, >0.5) |
|---|---:|---:|---:|---:|---:|---:|---|---|---|---:|---:|
| Overall (all valid games, pooled) | 24 | 12 | 1 | 0 | 23 | 0.042 | [0.007, 0.202] | — | [0.000, 0.125] | 9.77e-04 | 1.0000 |
| llm_generic vs ataraxos_ema_policy | 8 | 4 | 0 | 0 | 8 | 0.000 | [0.000, 0.324] | 0.312 | [0.000, 0.000] | 0.1250 | 1.0000 |
| llm_heuristic_oracle vs ataraxos_ema_policy | 8 | 4 | 0 | 0 | 8 | 0.000 | [0.000, 0.324] | 0.312 | [0.000, 0.000] | 0.1250 | 1.0000 |
| llm_openbook vs ataraxos_ema_policy | 8 | 4 | 1 | 0 | 7 | 0.125 | [0.022, 0.471] | — | [0.000, 0.375] | 0.2500 | 1.0000 |

说明：Overall 行把所有有效对局混在一起，仅作描述；跨不同对手/条件时不要把它当主估计。配对推断以各组为准。

## 2. 按 challenger_color 分层

challenger_color 为挑战者本局执色编号（0/1，按 JSONL 原值；本分析不假设哪一个是先手）。

| Group | color | N | pairs | W | D | L | score | Wilson 95% CI (W vs non-W) | 0-win CP 95% upper | pair-bootstrap 95% CI | sign-flip p (2-sided) | sign-flip p (1-sided, >0.5) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---:|---:|
| Overall (all valid games) | 0 | 12 | 12 | 1 | 0 | 11 | 0.083 | [0.015, 0.354] | — | [0.000, 0.250] | 0.0063 | 0.9998 |
| Overall (all valid games) | 1 | 12 | 12 | 0 | 0 | 12 | 0.000 | [0.000, 0.242] | 0.221 | [0.000, 0.000] | 4.88e-04 | 1.0000 |
| llm_generic vs ataraxos_ema_policy | 0 | 4 | 4 | 0 | 0 | 4 | 0.000 | [0.000, 0.490] | 0.527 | [0.000, 0.000] | 0.1250 | 1.0000 |
| llm_generic vs ataraxos_ema_policy | 1 | 4 | 4 | 0 | 0 | 4 | 0.000 | [0.000, 0.490] | 0.527 | [0.000, 0.000] | 0.1250 | 1.0000 |
| llm_heuristic_oracle vs ataraxos_ema_policy | 0 | 4 | 4 | 0 | 0 | 4 | 0.000 | [0.000, 0.490] | 0.527 | [0.000, 0.000] | 0.1250 | 1.0000 |
| llm_heuristic_oracle vs ataraxos_ema_policy | 1 | 4 | 4 | 0 | 0 | 4 | 0.000 | [0.000, 0.490] | 0.527 | [0.000, 0.000] | 0.1250 | 1.0000 |
| llm_openbook vs ataraxos_ema_policy | 0 | 4 | 4 | 1 | 0 | 3 | 0.250 | [0.046, 0.699] | — | [0.000, 0.750] | 0.6250 | 0.9375 |
| llm_openbook vs ataraxos_ema_policy | 1 | 4 | 4 | 0 | 0 | 4 | 0.000 | [0.000, 0.490] | 0.527 | [0.000, 0.000] | 0.1250 | 1.0000 |

注：颜色分层是描述性；每层做了同样的 score/pair 推断，但未做多重比较校正。

## 3. 配对比较（agent A − agent B，同 opponent、同 pair_id）

只使用双方共有的 pair_id；pair 分数 = 该 pair 两局 outcome 的均值映射到 [0,1]（0.5 + 0.5×mean outcome）。Δ = mean(pair score A − pair score B)。paired bootstrap 重采样 pair；sign-flip 对 pair 差值做符号翻转。

| A | B | opponent | matched pairs | score A | score B | Δ (A−B) | paired bootstrap 95% CI | sign-flip p (2-sided) | p (1-sided A>B) | unmatched A/B | setup match |
|---|---|---|---:|---:|---:|---:|---|---:|---:|---|---|
| llm_generic | llm_openbook | ataraxos_ema_policy | 4 | 0.000 | 0.125 | -0.125 | [-0.375, 0.000] | 1.0000 | 1.0000 | 0/0 | 4/4 |

- llm_generic vs llm_oracle: no common opponent between the two selected agents

## 4. 诊断

### 4.1 终局原因

| termination | count | share |
|---|---:|---:|
| wipe_out | 18 | 75.0% |
| flag_capture | 6 | 25.0% |

### 4.2 手数 / 时长

| metric | n | mean | median | min | max |
|---|---:|---:|---:|---:|---:|
| plies | 24 | 380.50 | 367.00 | 141.00 | 645.00 |
| duration_sec | 24 | 24.47 | 24.49 | 9.33 | 38.07 |
| think_sec | 24 | 15.88 | 15.74 | 5.86 | 24.62 |

- 配对完整性：clusters=12，both-color complete=12，partial=0
- setup 数：challenger unique=4；opponent unique=4；challenger×opponent unique=4
- 无 15+3 时钟：本协议只记录 wall-clock / think time，不能把结果外推到线上时控条件。

## 5. 方法与读表说明

- outcome：+1 挑战者胜，0 和，−1 挑战者负；score = (W + 0.5·D)/N = (1 + mean outcome)/2。
- Wilson 95% CI：二项比例 W/N 的 Wilson score interval（赢 vs 非赢；和棋计非赢）。它不是 3 元 score 的 CI；不要直接套在含平局的 score 上。
- 0-win CP 95% upper：当 W=0 时给出单侧精确 Clopper–Pearson 上界 1 − 0.05^(1/n)；表里 W>0 的行显示 —（JSON 中总有 cp_upper 数值）。
- pair-cluster bootstrap：以 pair 为 cluster，有放回重抽整个 cluster；percentile 95% CI；n_boot 与 seed 见上。
- sign-flip permutation：H0: E[pair-level score] = 0.5。对每对的 (pair score − 0.5) 做符号翻转；统计量是 ∑ sign_i · d_i。非零对数 ≤18 时精确枚举 2^k，否则 Monte Carlo（加一修正 (1+#extreme)/(n_perm+1)）。p(2-sided) 与 p(1-sided, >0.5) 同时给出。
- 配对比较：Δ = mean(pair score A − pair score B)；paired bootstrap 重采样 pair；sign-flip 检验 H0: E[Δ]=0。
- 这是探索性 pilot（内部事前计划，非第三方预注册）；p 值是探索性的；多重比较请用 Holm 或当作假设生成。

