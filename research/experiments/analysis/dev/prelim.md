# Stratego 本地实验 — 统计结果

- 生成时间：（未记录）
- 输入： `experiments/results/smoke_ataraxos_vs_random.jsonl`; `experiments/results/dev_generic_vs_ataraxos.jsonl`
- 记录： loaded **4**； analyzed **4**； error excluded **0**； error included **0**
- 设置： group_by=matchup; level=0.95; n_boot=10000; n_perm=20000; seed=0
- 数据： agents=challenger, random_smoke; opponents=ataraxos_ema_policy; clusters=2

## 1. 主结果

score = (W + 0.5·D) / N；Wilson CI 是「赢 vs 非赢」的 95% 二项比例区间（和局算非赢，**不是** score 的 CI）。0-win CP upper 仅在 W=0 时给出。

| Group | N | pairs | W | D | L | score | Wilson 95% CI (W vs non-W) | 0-win CP 95% upper | pair-bootstrap 95% CI | sign-flip p (2-sided) | sign-flip p (1-sided, >0.5) |
|---|---:|---:|---:|---:|---:|---:|---|---|---|---:|---:|
| Overall (all valid games, pooled) | 4 | 2 | 0 | 0 | 4 | 0.000 | [0.000, 0.490] | 0.527 | [0.000, 0.000] | 0.5000 | 1.0000 |
| challenger vs ataraxos_ema_policy | 2 | 1 | 0 | 0 | 2 | 0.000 | [0.000, 0.658] | 0.776 | [0.000, 0.000] | 1.0000 | 1.0000 |
| random_smoke vs ataraxos_ema_policy | 2 | 1 | 0 | 0 | 2 | 0.000 | [0.000, 0.658] | 0.776 | [0.000, 0.000] | 1.0000 | 1.0000 |

说明：Overall 行把所有有效对局混在一起，仅作描述；跨不同对手/条件时不要把它当主估计。配对推断以各组为准。

## 2. 按 challenger_color 分层

challenger_color 为挑战者本局执色编号（0/1，按 JSONL 原值；本分析不假设哪一个是先手）。

| Group | color | N | pairs | W | D | L | score | Wilson 95% CI (W vs non-W) | 0-win CP 95% upper | pair-bootstrap 95% CI | sign-flip p (2-sided) | sign-flip p (1-sided, >0.5) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---:|---:|
| Overall (all valid games) | 0 | 2 | 2 | 0 | 0 | 2 | 0.000 | [0.000, 0.658] | 0.776 | [0.000, 0.000] | 0.5000 | 1.0000 |
| Overall (all valid games) | 1 | 2 | 2 | 0 | 0 | 2 | 0.000 | [0.000, 0.658] | 0.776 | [0.000, 0.000] | 0.5000 | 1.0000 |
| challenger vs ataraxos_ema_policy | 0 | 1 | 1 | 0 | 0 | 1 | 0.000 | [0.000, 0.793] | 0.950 | [0.000, 0.000] | 1.0000 | 1.0000 |
| challenger vs ataraxos_ema_policy | 1 | 1 | 1 | 0 | 0 | 1 | 0.000 | [0.000, 0.793] | 0.950 | [0.000, 0.000] | 1.0000 | 1.0000 |
| random_smoke vs ataraxos_ema_policy | 0 | 1 | 1 | 0 | 0 | 1 | 0.000 | [0.000, 0.793] | 0.950 | [0.000, 0.000] | 1.0000 | 1.0000 |
| random_smoke vs ataraxos_ema_policy | 1 | 1 | 1 | 0 | 0 | 1 | 0.000 | [0.000, 0.793] | 0.950 | [0.000, 0.000] | 1.0000 | 1.0000 |

注：颜色分层是描述性；每层做了同样的 score/pair 推断，但未做多重比较校正。

## 4. 诊断

### 4.1 终局原因

| termination | count | share |
|---|---:|---:|
| wipe_out | 2 | 50.0% |
| flag_capture | 2 | 50.0% |

### 4.2 手数 / 时长

| metric | n | mean | median | min | max |
|---|---:|---:|---:|---:|---:|
| plies | 4 | 567.50 | 405.50 | 384.00 | 1075.00 |
| duration_sec | 4 | 13.84 | 14.77 | 7.02 | 18.78 |
| think_sec | 4 | 8.10 | 8.74 | 3.92 | 11.02 |

- 配对完整性：clusters=2，both-color complete=2，partial=0
- setup 数：challenger unique=2；opponent unique=2；challenger×opponent unique=2
- 无 15+3 时钟：本协议只记录 wall-clock / think time，不能把结果外推到线上时控条件。

## 5. 方法与读表说明

- outcome：+1 挑战者胜，0 和，−1 挑战者负；score = (W + 0.5·D)/N = (1 + mean outcome)/2。
- Wilson 95% CI：二项比例 W/N 的 Wilson score interval（赢 vs 非赢；和棋计非赢）。它不是 3 元 score 的 CI；不要直接套在含平局的 score 上。
- 0-win CP 95% upper：当 W=0 时给出单侧精确 Clopper–Pearson 上界 1 − 0.05^(1/n)；表里 W>0 的行显示 —（JSON 中总有 cp_upper 数值）。
- pair-cluster bootstrap：以 pair 为 cluster，有放回重抽整个 cluster；percentile 95% CI；n_boot 与 seed 见上。
- sign-flip permutation：H0: E[pair-level score] = 0.5。对每对的 (pair score − 0.5) 做符号翻转；统计量是 ∑ sign_i · d_i。非零对数 ≤18 时精确枚举 2^k，否则 Monte Carlo（加一修正 (1+#extreme)/(n_perm+1)）。p(2-sided) 与 p(1-sided, >0.5) 同时给出。
- 配对比较：Δ = mean(pair score A − pair score B)；paired bootstrap 重采样 pair；sign-flip 检验 H0: E[Δ]=0。
- 这是探索性 pilot（内部事前计划，非第三方预注册）；p 值是探索性的；多重比较请用 Holm 或当作假设生成。

