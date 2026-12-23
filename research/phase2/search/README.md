# phase2/search — shallow PIMC search prototype (SearchAgent)

Status: **feasible & runnable** on the official Ataraxos env build (WSL, RTX 2060).
Written by search-engineer, phase 2.  Scope: `study/agents/search_v2.py`,
`phase2/search/`, `study/tests/test_search_v2.py`.  No v1 file was modified.

## TL;DR

* Official env **can** clone/restore a single-env state cheaply:
  `env.snapshot_state(step)` → `Clone()` → `pystratego.util.assign_opponent_hidden_pieces(...)`
  → sibling env `change_reset_behavior_to_env_state(...)` → `reset()` → `apply_actions(...)`.
  After reset the aux env reproduces the real env infostate **exactly**
  (`max abs diff == 0.0`) and the legal-action mask is identical.
* `SearchAgent(HeuristicAgent)` is implemented at `study/agents/search_v2.py`.
  It keeps the v1 belief/1-ply heuristic and adds a 2-ply PIMC reply lookahead.
* Measured on B=1 (top_k=8, n_worlds=16; 128-world aux batch):
  **~0.09–0.16 s per act** (mean 0.138 s, p95 0.161 s over 30 bench states;
  ~0.09–0.11 s/decision inside a real dev game); one-time aux-env init ~0.4 s
  on the first act.  Well inside the ≤0.2–0.5 s/step target.
* Legality verified: dev pair 0, 2 complete games vs Ataraxos EMA policy,
  no errors/illegal actions (296 and 395 plies).  Search changed ~19–20% of
  decisions relative to the v1 argmax.
* dev outcome (n=2, only a smoke test): 0 wins / 2 losses — same as the v1
  dev2 baseline on this pair (v1 also lost both).  **Not** a performance claim;
  next round needs proper scoring on the agreed eval set.

## Files

| path | what |
|---|---|
| `study/agents/search_v2.py` | `SearchAgent(HeuristicAgent)` + pure helper functions |
| `study/tests/test_search_v2.py` | 22 tests (pure numpy + env integration; full suite 153 OK) |
| `phase2/search/run_search_eval.py` | CLI: reuse `arena.run_duplicate_pairs`, same JSONL schema |
| `phase2/search/benchmark_latency.py` / `timings_n16_k8.json` | v1-vs-search latency, GPU memory |
| `phase2/search/analyze_decisions.py` | replay a JSONL and count how often search != v1 argmax |
| `phase2/search/probe_clone.py`, `probe_pimc.py`, `probe_flow.py`, `probe_decisions.py` | feasibility probes |
| `phase2/search/results/dev_pair0_search_generic.jsonl` | dev smoke run (pair 0 vs Ataraxos) |
| `phase2/search/_wsl_env.sh` | PATH/PYTHONPATH used (same env as study/README.md) |

## API

```python
from study.agents.search_v2 import SearchAgent

agent = SearchAgent(
    mode="generic",          # "generic" | "openbook" | "oracle" (oracle = diagnostic upper bound only)
    seed=0,
    n_worlds=16,             # sampled hidden worlds
    top_k=8,                 # v1-top-scored candidate actions expanded by search
    search_weight=1.0,       # 0.0 == exactly the v1 argmax; 1.0 == full 2-ply correction
    terminal_value=100.0,    # terminal win/loss value in material units (= DEFAULT_MATERIAL[FLAG])
    # all HeuristicAgent kwargs still work: weights=, values=, arrangement_*, temperature=, name=
)
agent.name                  # "llm_search_generic" / "llm_search_openbook"
actions = agent.act(env)    # torch.int32 [num_envs], same interface as HeuristicAgent
agent.last_diagnostics      # per-env dict; [0]["search"] has candidates/base/search_delta/final/elapsed_sec/...
agent.reset(env)            # arena hook (re-seeds the world RNG deterministically per episode)
```

CLI (inside WSL from the repo root):

```bash
source phase2/search/_wsl_env.sh
# challenger = SearchAgent(generic) vs official Ataraxos EMA policy on dev pair 0
python phase2/search/run_search_eval.py --mode generic --pairs 0 \
    --out phase2/search/results/dev_pair0_search_generic.jsonl
# quick A/B: SearchAgent vs v1 HeuristicAgent (same belief, same seed) on dev pairs 0,1
python phase2/search/run_search_eval.py --mode generic --opponent heuristic --pairs 0 1 \
    --out phase2/search/results/dev_p01_search_vs_heuristic.jsonl
```

`run_search_eval.py` reuses `study.arena.run_duplicate_pairs` and writes the same
JSONL schema (plus a `.meta.json`) as `study.run_eval`.  `study/run_eval.py` itself
was not modified (out of my write scope): to register the agent there, add a
`build_agent` branch returning this `SearchAgent`.

## Search algorithm (what the 2 plies are)

For one B=1 state:
1. Compute the v1 public state/belief/base score (`states_from_env`, `_belief_for_state`,
   `score_legal_actions`).  Candidates = top `top_k` legal actions by v1 score.
2. Sample `n_worlds` hidden-type assignments from the *public* belief:
   * generic: count-constrained sequential sampling from the v1 IPF marginal
     (`sample_belief_worlds`; exact unknown-piece counts, moved=>not FLAG/BOMB);
   * openbook: uniform rows from the kept arrangement candidates (`filter_openbook_candidates`);
   * oracle: true hidden types (diagnostic only; `uses_hidden_info=True`).
3. `assign_opponent_hidden_pieces(snapshot.clone(), onehot[N,40,14])` → tile `top_k` →
   aux env `reset()` → one batched `apply_actions` of the candidates.
4. If our action ends the game → terminal value (`sign * reward_pl0 * terminal_value`).
   Otherwise the opponent in each world takes its **best immediate material reply**:
   decode the sampled-world board bytes, enumerate its legal actions, take
   argmax of exact combat payoff (flag capture = `terminal_value`).  One more
   `apply_actions` then gives the leaf (terminal or material difference).
5. `final(a) = base(a) + search_weight * (mean_w leaf_util(a,w) - mat_ev(a))`
   where `mat_ev(a)` is the v1 analytic material-EV component of `base(a)`
   (so weight=1 replaces the 1-ply material term with the 2-ply MC leaf value and
   keeps the v1 positional terms: info/reveal/advance/safety/defense).
   `search_weight=0` reproduces the v1 argmax exactly (unit-tested).

Search diagnostics (`last_diagnostics[i]["search"]`) include `candidates`, `base`,
`mat_ev`, `immediate_delta`, `leaf_delta`, `search_delta` (= mean_leaf - mat_ev),
`final`, `chosen_idx`, `changed`, `elapsed_sec`, `term1_rewards`, `term2_rewards`.

## Feasibility evidence (official build)

Sequence verified in `probe_clone.py` / `probe_pimc.py` / `probe_flow.py`:

| step | API | measured |
|---|---|---|
| snapshot 1 env | `env.snapshot_state(step)` (EnvState, 1920B boards + history) | 0.9 ms |
| overwrite hidden types | `pystratego.util.assign_opponent_hidden_pieces(state1, onehot[N,40,14])` | 6.8 ms @ N=16 |
| tile K | `EnvState.tile(K)` (block order: world-contiguous blocks k*N+w) | 0.3 ms |
| reset aux env 128 | `aux.change_reset_behavior_to_env_state(worlds); aux.reset()` | 23.5 ms |
| apply our candidates | `aux.apply_actions(actions[128])` | 4.0 ms |
| read mask / infostate / rewards | `aux.current_*` (cached clones) | <1 ms |
| aux env creation | `make_eval_env(128)` (once per agent) | ~0.15–0.3 s |

Correctness checks:
* after aux reset: `current_infostate_tensor` equals root infostate exactly (max abs diff 0.0),
  and `current_legal_action_mask` equal (probe_flow).
* decoded sampled-world board types equal the sampled types at hidden cells (probe_flow).
* after `assign_opponent_hidden_pieces` the visible/public infostate is unchanged.
* sampler unbiased in bulk (n=2000 mean |empirical-belief| = 0.005; flag cell 0.0382 vs 0.0386);
  count histogram exact; no FLAG/BOMB on moved cells.
* terminal handling: after our action `current_is_terminal`/`current_reward_pl0` are read
  immediately; rows terminal after our move are not trusted after the reply apply
  (the aux env auto-resets them when to_play returns to the snapshot player).

## Measured latency (B=1, top_k=8, n_worlds=16, 128-env batch)

From `timings_n16_k8.json` (30 states after 20 heuristic plies; interleaved):

| | mean | p50 | p95 | max |
|---|---|---|---|---|
| HeuristicAgent v1 `act` | 0.0134 s | 0.0112 s | 0.0281 s | – |
| SearchAgent `act` | 0.1378 s | 0.1373 s | 0.1613 s | 0.1632 s |

* one-time first SearchAgent act (includes aux-env creation): 0.402 s
* full dev game (pair 0, vs Ataraxos): think_sec 13.77 s / 148 decisions = **0.093 s**;
  20.61 s / 197 decisions = **0.105 s** (plies 296 / 395).
* GPU `torch.cuda.memory_allocated()` after search: 0.095 GB.
* Scaling: time is roughly linear in `top_k * n_worlds` (env-batch overhead);
  e.g. halve both for ~2× cheaper.  Default (8,16) is comfortably under 0.2 s.

## Dev smoke run (not a performance claim)

`results/dev_pair0_search_generic.jsonl` — dev scenario pair 0 (same scenario seed as
dev2, same seeds) vs Ataraxos EMA policy:

| game | outcome | plies | termination | think_sec | decisions |
|---|---|---|---|---|---|
| p0000_A | -1 | 296 | wipe_out | 13.77 | 148 |
| p0000_B | -1 | 395 | flag_capture | 20.61 | 197 |

* baseline `dev2_llm_generic` on the same pair: p0000_A -1 (436 plies, wipe_out),
  p0000_B -1 (309 plies, wipe_out).  Both lost — n=2, no change.
* `analyze_decisions.py`: SearchAgent differed from the v1 argmax on 29/148 (19.6%)
  and 37/197 (18.8%) challenger decisions → search is actually influencing play.
* A/B vs v1 HeuristicAgent (same belief, same v1 base score; dev pairs 0–1, 4 games,
  duplicate color-swapped): **W2 D1 L1, score 0.625**.

  | game | outcome | plies | termination | think_sec |
  |---|---|---|---|---|
  | p0000_A | -1 | 282 | wipe_out | 21.26 |
  | p0000_B | +1 | 285 | wipe_out | 19.99 |
  | p0001_A | +1 | 251 | flag_capture | 17.48 |
  | p0001_B | 0 | 453 | battle_timeout | 26.96 |

  n=4 → no statistical claim, only a smoke signal that the search correction does
  not obviously break the v1 policy (and maybe helps).  Think time 0.12–0.15 s/decision
  in these games.

## Information safety

* `SearchAgent` (generic/openbook) reads only the same public fields as v1 plus
  `env.snapshot_state(step)` used as an **opaque** object for cloning.  It never
  reads the snapshot boards to choose an action.
* Board bytes decoded inside the search are those of worlds we constructed by
  `assign_opponent_hidden_pieces` from sampled belief worlds — no live truth.
* `mode="oracle"` intentionally uses true hidden types (same as v1 oracle) and is
  **upper-bound diagnostic only**; never report it as a fair result.

## Known limitations / next steps

* 2-ply only; opponent model = best immediate material gain (plus flag-capture terminal).
  It ignores positional replies / threat build-up / the real Ataraxos policy.
* No transposition table; candidates only from v1 top-K (other actions cannot be picked).
* Generic world sampler is from IPF *marginals* (not an exact joint); N=16 is noisy
  for low-probability events (one 16-world draw had 3 flags where E=0.6).
  Raise `n_worlds` (32) if acceptable at ~0.2 s/step.
* `search_weight` and `terminal_value` were not tuned on data (no held-out use):
  pass `search_weight=0.5` etc. for a milder correction.
* Openbook search uses the kept arrangement candidates as exact posterior samples
  (verified it runs; not yet evaluated in a game).
