# phase2/patches — heuristic v2 补丁、静态审查与消融（task-10 交接）

状态：**完成**（2026-12-23）。`study/agents/heuristic.py`（v1）未修改：
SHA-256 = `01e3a528ec577015957be7d64c3cab3033cb5c0e96c2813a7b60a343f79b9a44`，与 `experiments/freeze_manifest.json` 一致。

## 1. TL;DR（给 lead / 后续写报告的人）

- **v2 全量 default 不可作候选**：6 个 feature 全开 + `safety=1.0` + `risk=1.0` + `reveal=0.10`。
  phase1 final pairs 0-9 screen：generic 0/20（v1 1/20）、openbook 0/20（v1 3/20）→ 太保守，胜局消失。
- **唯一稳定正向的单项 = v1 + safety 权重 1.0（v1 的 count 版 safety；lead 的 `v1_safety1`）**：
  pairs 0-9 generic **2/20**（v1 1/20；新增 p0007_A，保留 p0007_B）；同样 2/20 的还有 v1+safety_prob（概率版）。
  在 safety1 基座上再加 reach / advance_cap / bfs 都回到 1/20；`risk` / `flag_prior` 单独 0/20；
  `advance_cap` / `tie_break` 单独 1/20（= v1 的那个胜局）。
- **建议冻结候选**：`v1_generic` 为基线，`v1_safety1`（`HeuristicAgent(weights={"safety": 1.0})`，
  openbook 同 weights）为改良候选。v2 代码保留为可复现的 feature-flag 消融框架，不放入主候选。
- **dev 材料差信号**：v2core（6 features、risk=0、reveal=.04）在 phase-1 dev.json（4 pairs=8 局）把
  最终材料差从 −40.1 改善到 −23.8，但 8 局仍是 0 胜；胜负有噪声，材料差是更敏感的量。
  8 局 dev 的 v1 baseline 也是 0/8（`dev2_llm_generic_vs_ataraxos`）。
- **negative results 明确**：`risk=1` 太保守（hidden 亏损 −143.5→−40 但 visible 收益 +113.5→+36，
  平均手数 359→487）；`flag_prior_strong` 0/20；全量 v2 0/20。详见 §6、§7。

## 2. 交付物（均在授权写作用域内）

| 文件 | 说明 |
|---|---|
| `study/agents/heuristic_v2.py` | HeuristicV2Agent：v1 同形接口 + 6 个 feature flag + 新 weights（risk/reveal/…）+ diagnostics |
| `study/tests/test_heuristic_v2.py` | 25 个单测（numpy-only，Windows 通过；含 v1 逐位等价 / leak FakeEnv / recapture / tie-break） |
| `phase2/patches/heuristic_v2_static_audit.md` | v1 静态战术审查 S1–S10 + 补丁设计 + 实测证据 |
| `phase2/patches/v2_dev_results.md` | dev 材料差 + 10-pair 单因子消融记录 |
| `phase2/patches/audit_v1_replay.py` / `.json` | 8 局 v1 generic 重放审计：1515 决策 / 226 攻击的逐项分解 + 概率校准（truth 仅事后测量） |
| `phase2/patches/summarize_dev_replay.py` | dev 候选的终局材料差 / hidden·visible·opponent attack delta（truth replay 测量） |
| `phase2/patches/eval_v2_dev.py` | DEV-only evaluator（同 `run_duplicate_pairs`、同 seed 公式；用 dev.json） |
| `phase2/patches/results/dev_*.jsonl(.summary.json)` | round-1 dev 结果（v2core / v2risk） |
| `phase2/patches/results/dev_replay_summary_round1.json` | dev 材料差汇总 |
| `phase2/patches/results/abl_*.jsonl` | round-2 / round-3 单因子消融（pairs 0-9，各 20 局） |
| `phase2/patches/logs/` | 上述运行日志 |
| `phase2/patches/run_dev_screen_round1.sh` / `run_ablation_screen.sh` / `run_ablation_screen2.sh` / `wsl_run.sh` | 复现脚本 |
| `phase2/patches/_probe_hidden_types.py` | 12 局 probe：hidden 类型按 moved/row 的真实分布（belief 失准证据） |

## 3. v2 接口（与 v1 同形，可逐位回退）

```python
from study.agents.heuristic_v2 import HeuristicV2Agent
agent = HeuristicV2Agent(mode="generic", seed=0)                  # v2 default (不建议当候选)
agent = HeuristicV2Agent(mode="generic", feature_preset="v1")     # = v1 逐位等价
agent = HeuristicV2Agent(mode="generic", feature_preset="v1", weights={"safety": 1.0})  # = v1_safety1
agent = HeuristicV2Agent(mode="generic", features={"advance_cap": True},
                         weights={"safety": 0.5, "reveal": 0.04, "risk": 0.0})  # 单因子消融
actions = agent.act(env)   # torch.int32 [B] (numpy fallback)
agent.last_diagnostics[0]["terms"]   # per-term decomposition of the chosen action
```

- 方法：`reset(env)` / `on_episode_start(env)` / `act(env)` / `last_diagnostics`；`openbook`/`oracle` 模式同 v1。
  `oracle` 仍只作作弊上界。
- `feature_preset="v1"`（features 全 False 且默认 weights = `H.DEFAULT_WEIGHTS`）与 v1 **逐位等价**
  （单测 `TestV1Equivalence`：belief、score 数组、agent 选择全部一致）。
- feature flags：`flag_prior_strong`, `advance_cap`, `safety_prob`, `reach_threat`, `bfs_flag_distance`, `tie_break`。
- v2 weights 新增：`safety`（v2 默认 1.0，v1 0.5）、`reveal`（v2 默认 0.10，v1 0.04）、`advance_max_delta`（1.0）、
  `risk`（1.0）、`risk_high`（0）、`risk_high_threshold`（5.5）、`bomb_risk`（0）、`bomb_hunt`（0）。
- 重要：用 `--preset v1` + 单个 feature override 时，base weights 会切到 v2 默认（safety1/reveal.1/risk1）；
  所以做「v1 + 单 feature」消融必须同时 `--weights` 把 safety/reveal/risk 调回 v1 值。命令见 §8。
- leak safety：只读 infostate ch0–42 + ch120–130、`current_unknown_piece_counts`、`current_piece_ids`、
  `current_legal_action_mask`、`current_player`；`FakeEnv`（禁止任何其它属性）下 generic 与 openbook 路径均通过。

## 4. 静态审计：最可疑的 v1 评分行为（证据见 heuristic_v2_static_audit.md）

| # | 可疑点 | 关键实测 | v2 patch |
|---|---|---|---|
| S1 | safety = 邻格期望个数×0.5×V → recapture 只抵一半 | recapture 例：v1 给 1.07 top，真 2-ply 材料 −1.0；safety=1.0 → −1.0 | `safety_prob`（概率 OR，weight 1.0） |
| S2 | hidden 攻击风险中性，EV 被 p(flag)×100 尾巴撑起 | 预测 p_win .56 实际 .437；p_loss .331→.461；60 局 hidden 攻击 −549 材料 | `risk`, `risk_high`, `bomb_risk`, reveal .04→.10 |
| S3 | advance 按 Manhattan 逐格发钱、无上限 | scout 6 格长跳 +7.2；低阶攻击 38 次 37L-1T 却平均 advance +3.92 | `advance_cap`（Δ≤1 格）；`bfs_flag_distance` |
| S4 | generic flag 先验严重失准 | v1 flag 行 6–9 = [.06,.17,.26,.52] vs 真 [0,0,.016,.984] | `flag_prior_strong` |
| S5 | threat 只看邻格，无视 scout 线视（唯一 >1 格棋子） | 只对 SPY/SCOUT 有效 | `reach_threat` |
| S6 | 32% 决策 top tile 有 exact tie → argmax 偏最小 action id | 1515 决策 ties>1 = 31.9% | `tie_break` |
| S7 | defense 项恒 ~0 | mean −0.00025；own_flag_adjacent 1/1515 | 未做（wipe_out 为主） |
| S8 | info 奖金 vs reveal 便宜 | reveal 0.44 at Marshal；低阶攻击 info=.51 | reveal→0.10 |

## 5. DEV round 1（`experiments/scenarios/dev.json`, 4 pairs=8 局, seed 20261224）

`v1 baseline` 直接取 phase-1 dev2 的 `llm_generic`（同场景同 seed，0W-0D-8L）。

| config | W-D-L | mean plies | mean final material diff | hidden attack Δ (n) | visible attack Δ (n) |
|---|---|---|---|---|---|
| v1 baseline | 0-0-8 | 359 | −40.1 | −143.5 (159) | +113.5 (74) |
| v2core (6 feats, risk=0, reveal=.04) | 0-0-8 | 394 | **−23.8** | −119.0 (158) | +105.5 (70) |
| v2risk (v2 default: risk=1, reveal=.10) | 0-0-8 | 487 | −30.1 | −40.0 (116) | +36.0 (63) |

- v2core 材料差改善 +16.3，但 0 胜（dev 里 v1 也 0/8，胜负信号弱）。
- v2risk hidden 亏损砍到 −40（好）但 visible 收益 +113→+36（过度保守），手数 359→487。

## 6. 10-pair 单因子消融（phase1 final pairs 0-9，generic，20 局/配置）

| tag | config | W-D-L | wins | mean plies |
|---|---|---|---|---|
| v1_def1 | v1 baseline | 1-0-19 | p0007_B | — |
| v1_safety1 | preset v1 + weights safety=1.0（count 版） | **2-0-18** | p0007_A, p0007_B | — |
| abl_v1_safetyprob | preset v1 + safety_prob=true; safety=1.0 reveal=.04 risk=0 | **2-0-18** | p0007_A, p0007_B | 407 |
| abl_v1_advcap | preset v1 + advance_cap=true; safety=.5 reveal=.04 risk=0 | 1-0-19 | p0007_B | 416 |
| abl_v1_tiebreak | preset v1 + tie_break=true; safety=.5 reveal=.04 risk=0 | 1-0-19 | p0007_B | 366 |
| abl_v1_flagprior | preset v1 + flag_prior_strong=true; safety=.5 reveal=.04 risk=0 | 0-0-20 | — | 409 |
| abl_v1_risk | preset v1 + weights risk=1.0 | 0-0-20 | — | 407 |
| abl_safety1_reach | preset v1 + reach_threat=true; safety=1.0 reveal=.04 risk=0 | 1-0-19 | p0007_B | 545 |
| abl_safety1_advcap | preset v1 + advance_cap=true; safety=1.0 reveal=.04 risk=0 | 1-0-19 | p0007_B | 433 |
| abl_safety1_bfs | preset v1 + bfs_flag_distance=true; safety=1.0 reveal=.04 risk=0 | 1-0-19 | p0007_B | 486 |
| screen_v2_generic_default（6 feats, risk=0, reveal=.04） | v2core | 0-0-20 | — | — |
| screen_v2_openbook_default（同上的 openbook） | v2core openbook | 1-0-19 | p0007_A | — |
| screen_v2r_generic_default（v2 default, risk=1, reveal=.10） | v2 默认 | 0-0-20 | — | — |
| screen_v2r_openbook_default | v2 默认 openbook | 0-0-20 | — | — |

（v2core/v2 默认/openbook 为 lead 的 10-pair screen：`phase2/eval/results/screen_*.jsonl`。）

## 7. 结论与 negative results

1. **v2 全量 default 太保守，不能作候选**。`risk=1.0` + `reveal=0.10` 把 hidden 攻击亏损削掉很多，
   但同时把 visible 攻击收益也削掉，平均手数拉长（dev 359→487），10-pair screen 0 胜。
2. **`risk=1.0` 单独 0/20、`flag_prior_strong` 单独 0/20**：在 20 局样本里是负信号/噪声。
   `advance_cap` 与 `tie_break` 单独 1/20（同 v1 胜局）→ 中性。
3. **`safety=1.0`（v1 的 count 版）是唯一稳定正向**：2/20 vs 1/20；`safety_prob`（概率版）也 2/20，
   同样两个胜局——两者在这个样本里没有差别。safety1 基座上再加任何 feature 都回到 1/20。
4. 统计 caveat：每 config n=20，2/20 vs 1/20 远不显著（仅探索性信号）。lead 的 fresh 20-pair final2
   将做确认。**不要用 v2 结果声称显著提升**。
5. 不做的/未验证：pursuit（R3）、empirical hidden-type prior、mobility/重复项、搜索（search-engineer 线）
   均未并入 v2；`_probe_hidden_types.py` 显示 moved/unmoved 条件类型分布与 IPF 先验差异很大（belief 失准证据），
   但未把经验先验写入代码（避免数据泄漏/过拟合）。

## 8. 复现命令（WSL torch env；`bash phase2/patches/wsl_run.sh ...` 已设 PATH/PYTHONPATH）

```bash
# 单测（Windows numpy-only 也可）
python -m unittest study.tests.test_heuristic_v2

# dev 候选（dev.json, 4 pairs）
python phase2/patches/eval_v2_dev.py --tag v2core --weights '{"risk":0.0,"reveal":0.04}'
python phase2/patches/eval_v2_dev.py --tag v2risk

# 单因子消融（pairs 0-9, generic）
python -m phase2.eval.run_phase2_eval --agent v2 --mode generic --name abl_v1_safetyprob \
  --preset v1 --features '{"safety_prob":true}' \
  --weights '{"safety":1.0,"reveal":0.04,"risk":0.0}' \
  --scenario-file experiments/scenarios/final.json --pair-ids 0 1 2 3 4 5 6 7 8 9 \
  --out phase2/patches/results/abl_v1_safetyprob.jsonl

# v1_safety1（推荐候选）
python -m phase2.eval.run_phase2_eval --agent v2 --mode generic --name v1_safety1 \
  --preset v1 --weights '{"safety":1.0}' --scenario-file experiments/scenarios/final.json \
  --pair-ids 0 1 2 3 4 5 6 7 8 9 --out phase2/patches/results/v1_safety1.jsonl
```

## 9. 文件位置速查

- 静态审查：`phase2/patches/heuristic_v2_static_audit.md`
- dev 拆解：`phase2/patches/v2_dev_results.md`、`dev_replay_summary_round1.json`
- 实现：`study/agents/heuristic_v2.py` · 测试：`study/tests/test_heuristic_v2.py`
