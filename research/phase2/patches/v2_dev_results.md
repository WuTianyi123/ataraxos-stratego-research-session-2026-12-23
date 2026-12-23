# v2 DEV 结果记录（dev-only）

场景：`experiments/scenarios/dev.json`（4 pairs = 8 局，scenario seed = 20261224），
与 phase-1 `dev2_llm_generic_vs_ataraxos` 完全同场景同 seed；因此 v1 generic baseline 可直接复用：
`experiments/results/dev/dev2_llm_generic_vs_ataraxos.jsonl`（0W-0D-8L）。

评估器：`phase2/patches/eval_v2_dev.py`（`run_duplicate_pairs`, 同 seed 公式），输出
`phase2/patches/results/dev_<tag>.jsonl` + `.summary.json`。
材料 statistics：`phase2/patches/summarize_dev_replay.py`（真值仅用于事后测量）→
`phase2/patches/results/dev_replay_summary_round1.json`。

## Round 1（2026-12-23，dev.json 4 pairs）

| config | W-D-L | mean plies | mean final material diff | mean time-avg diff | hidden attack Δ (n) | visible attack Δ (n) |
|---|---|---|---|---|---|---|
| v1 baseline | 0-0-8 | 359 | −40.1 | −20.5 | −143.5 (159) | +113.5 (74) |
| v2core: 6 features, risk=0, reveal=.04 | 0-0-8 | 394 | **−23.8** | −12.7 | −119.0 (158) | +105.5 (70) |
| v2risk: v2 default (risk=1, reveal=.10) | 0-0-8 | 487 | −30.1 | −16.9 | −40.0 (116) | +36.0 (63) |

（final material diff = 终局我方材料 − 敌方材料，FLAG 不计，起始 0；由 truth replay 测量。）

### 读法

- **v2core 把最终材料差从 −40.1 改善到 −23.8（+16.3），time-avg −20.5→−12.7**；hidden attack 亏损 −143.5→−119，
  visible 收益基本不变（+113.5→+105.5）。8 局仍 0 胜（v1 也是 0/8，此 dev 集 v1 无胜），所以胜负无信号、材料差有信号。
- **v2risk（risk=1.0, reveal=.10）把 hidden 亏损砍到 −40**，但 visible 收益从 +113.5 掉到 +36，手数 359→487：
  **过于保守**（少打了很多仗 → 也少了 visible 的收益）。全量 v2 默认可能不是最佳；risk 0.3–0.5 或先关掉更稳。
- 与 lead 10-pair screen 一致：v2 默认（risk=1）generic 0/20（v1 1/20），openbook 0/20（v1 3/20）——
  胜局消失，怀疑是 risk/reveal 太保守或某个 feature 起反作用；正做单因子消融。

## Round 2 — 单因子消融（phase1 final pairs 0-9，generic，20 局/配置）

| tag | config | W-D-L | wins | mean plies |
|---|---|---|---|---|
| v1_def1（lead） | v1 baseline | 1-0-19 | p0007_B | — |
| abl_v1_risk | preset v1 + weights risk=1.0 | 0-0-20 | — | 407 |
| abl_v1_advcap | preset v1 + advance_cap=true, weights safety=.5 reveal=.04 risk=0 | 1-0-19 | p0007_B | 416 |
| abl_v1_flagprior | preset v1 + flag_prior_strong=true, 同上 weights | 0-0-20 | — | 409 |
| abl_v1_tiebreak | preset v1 + tie_break=true, 同上 weights | 1-0-19 | p0007_B | 366 |
| v1_safety1（lead） | preset v1 + weights safety=1.0（count 版） | **2-0-18** | p0007_A, p0007_B | — |

读法：**唯一正向信号 = safety 权重 1.0（count 版）**（2/20，含 v1 的 p0007_B + 新的 p0007_A）。
risk=1 only、flag_prior only 均 0/20（可能负作用或噪声）；advance_cap、tie_break 中性。
与 dev 材料差一致（v2core 材料差改善但胜局 0/20）。→ 下一批以 safety=1.0 为基座，逐个加回 feature。

## Round 3 — safety=1.0 基座（phase1 final pairs 0-9，generic，20 局/配置）

| tag | config | W-D-L | wins | mean plies |
|---|---|---|---|---|
| abl_v1_safetyprob | preset v1 + safety_prob=true, weights safety=1.0 reveal=.04 risk=0 | **2-0-18** | p0007_A, p0007_B | 407 |
| abl_safety1_reach | preset v1 + reach_threat=true, weights safety=1.0 reveal=.04 risk=0 | 1-0-19 | p0007_B | 545 |
| abl_safety1_advcap | preset v1 + advance_cap=true, weights safety=1.0 reveal=.04 risk=0 | 1-0-19 | p0007_B | 433 |
| abl_safety1_bfs | preset v1 + bfs_flag_distance=true, weights safety=1.0 reveal=.04 risk=0 | 1-0-19 | p0007_B | 486 |

结论（lead 裁决）：**唯一稳定正向 = v1 + safety=1.0（count 版）**；safety_prob 2/20 与它并列但
没有额外优势；在 safety1 基座上再加 reach / advance_cap / bfs 都回到 1/20。其余（risk / flag_prior）
0/20、advance_cap / tie_break 单独 1/20。→ 冻结候选：v1_generic + v1_safety1（含 openbook 版），
**不把 v2 全量 default 放进候选**。`phase2/patches/README.md` 是交接总结。
