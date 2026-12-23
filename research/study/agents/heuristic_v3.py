"""Heuristic v3 — theory-guided role discipline and break-through guard terms.

This is a small add-on on top of the frozen v1/v2 scorers.  It implements the
phase-4 "theory of victory" findings from phase-1 game replay:

* **miner_discipline** (law T1): a MINER is a bomb-clearing specialist, not a
  general combatant.  In phase-1 our miners made 89 attacks, only 21 vs BOMB,
  and 49 died; the opponent's miners made 357 attacks, 211 vs BOMB + 70 flag
  captures.  Penalise miner attacks on non-BOMB/non-FLAG targets.
* **bomb_hunt** (law T1): reward moving a MINER toward likely bombs.
* **tie_aversion** (law T2): high-value equal-rank trades are material-neutral
  but lose the ace that is needed for a break-through chain (17/17 wins were
  flag captures and 14/17 ended with one high piece chewing through defenders).
* **ace_risk** (law T2): extra loss-aversion on hidden attacks by GENERAL or
  MARSHAL, because no game was won after being the first side to lose a top-2
  piece (wins first_top_loss: null 13 / same 4 / us 0; losses: us 68).
* **flag_miner_threat** (law T3): reward reducing the number/quality of enemy
  MINERS within reach of our flag; 70/81 enemy flag captures were by MINER.

The default v3 weights are all zero: setting them all to 0 exactly reproduces
v1 (when feature_preset="v1").  This module is additive; it never changes
HeuristicAgent or HeuristicV2Agent.
"""
from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

import numpy as np

from study.agents import heuristic as H
from study.agents import heuristic_v2 as V2

SPY, SCOUT, MINER, SERGEANT, LIEUTENANT, CAPTAIN = (H.SPY, H.SCOUT, H.MINER,
                                                   H.SERGEANT, H.LIEUTENANT, H.CAPTAIN)
MAJOR, COLONEL, GENERAL, MARSHAL, FLAG, BOMB = (H.MAJOR, H.COLONEL, H.GENERAL,
                                                H.MARSHAL, H.FLAG, H.BOMB)
N_TYPES, N_CELLS = H.N_TYPES, H.N_CELLS
DEFAULT_MATERIAL = H.DEFAULT_MATERIAL
DEFAULT_WEIGHTS_V3 = {
    "miner_discipline": 0.0,   # penalty lambda * V(MINER) * P(target not BOMB/FLAG) on miner attacks
    "bomb_hunt": 0.0,          # bpot gradient for MINER moves
    "tie_aversion": 0.0,       # lambda * V(attacker) * P(equal-rank defender)
    "ace_risk": 0.0,           # lambda * p_loss * V(att) on hidden attacks by GENERAL/MARSHAL
    "flag_miner_threat": 0.0,  # lambda * expected reduction in miner threat near our flag
}
V3_WEIGHT_NAMES = tuple(DEFAULT_WEIGHTS_V3)


def _empty_result(a_n: int, return_terms: bool):
    z = np.zeros(a_n, dtype=np.float64)
    if return_terms:
        return z, {k: z for k in ("v3_miner_discipline", "v3_bomb_hunt", "v3_tie_aversion",
                                 "v3_ace_risk", "v3_flag_miner_threat")}
    return z


def score_legal_actions_v3(state: "H.PublicState", belief: np.ndarray,
                           actions: Sequence[int],
                           values: Optional[Sequence[float]] = None,
                           weights: Optional[Mapping[str, float]] = None,
                           features: Optional[Mapping[str, Any]] = None,
                           v3_weights: Optional[Mapping[str, float]] = None,
                           return_terms: bool = False):
    """Base v1/v2 score + phase-4 terms.  v3_weights all-zero => exactly base."""
    acts = np.asarray(actions, dtype=np.int64).reshape(-1)
    a_n = int(acts.size)
    if a_n == 0:
        return _empty_result(0, return_terms)
    if features is None:
        features = V2.FEATURES_V1
    base, terms = V2.score_legal_actions_v2(
        state, belief, acts, values, weights, features, return_terms=True)
    vw = dict(DEFAULT_WEIGHTS_V3); vw.update({str(k): float(v) for k, v in (v3_weights or {}).items()})
    vals = (DEFAULT_MATERIAL if values is None else np.asarray(values, dtype=np.float64).reshape(-1).copy())
    src, dst = H.decode_actions(acts)
    a_raw = state.own[src].astype(np.int64)
    valid = (a_raw >= 0) & (state.own[dst] < 0) & (~state.lake[dst])
    at = np.where(valid, a_raw, 0).astype(np.int64)
    vis = state.opp_vis[dst].astype(np.int64)
    hid = state.opp_hidden[dst].astype(bool)
    target_present = hid | (vis >= 0)

    # defender distribution (same construction as v2)
    dp = np.zeros((a_n, N_TYPES), dtype=np.float64)
    if hid.any(): dp[hid] = belief[dst[hid]]
    va = vis >= 0
    if va.any(): dp[va, vis[va]] = 1.0
    dp_sum = dp.sum(axis=1)
    dp_norm = np.where(dp_sum[:, None] > 0, dp / np.maximum(dp_sum[:, None], 1e-12), dp)
    is_miner = (at == MINER).astype(np.float64)
    is_attack = target_present.astype(np.float64)
    p_bomb = dp[:, BOMB]
    p_flag = dp[:, FLAG]
    p_other = np.clip(1.0 - p_bomb - p_flag, 0.0, 1.0)

    # T1: miner role discipline -- punish non-bomb/non-flag attacks by MINER
    t_miner = -float(vw["miner_discipline"]) * is_miner * is_attack * p_other * vals[at]

    # T1: bomb-hunting gradient for MINER toward likely BOMB cells
    t_bomb = np.zeros(a_n, dtype=np.float64)
    if float(vw["bomb_hunt"]) != 0.0:
        bp = V2.BFS_FLAG_POTENTIAL @ np.asarray(belief[:, BOMB], dtype=np.float64)
        t_bomb = float(vw["bomb_hunt"]) * is_miner * (bp[dst] - bp[src])

    # T2: tie aversion.  Equal-rank trade has zero material EV in v1; here it
    # loses the attacker's value (single high piece is the break-through tool).
    tie_mass = dp[np.arange(a_n), np.clip(at, 0, N_TYPES - 1)]
    t_tie = -float(vw["tie_aversion"]) * tie_mass * vals[at]

    # T2: ace risk: hidden attacks by top-2 only.
    t_ace = np.zeros(a_n, dtype=np.float64)
    if float(vw["ace_risk"]) != 0.0:
        outcome = H.COMBAT_OUTCOME[at]
        p_loss = (np.where(outcome == -1, dp_norm, 0.0)).sum(axis=1)
        is_ace = ((at == GENERAL) | (at == MARSHAL)).astype(np.float64)
        t_ace = -float(vw["ace_risk"]) * p_loss * vals[at] * hid.astype(np.float64) * is_ace

    # T3: flag miner threat.  Enemy MINER mass near our flag is danger.
    # We approximate the change in threat only for candidate actions that capture
    # the threatening target (attack on a cell with p_miner) -- this adds a
    # focused "kill the miner near my flag" bonus.
    t_fmt = np.zeros(a_n, dtype=np.float64)
    if float(vw["flag_miner_threat"]) != 0.0:
        flag_cells = np.flatnonzero(state.own == FLAG)
        if flag_cells.size:
            fc = int(flag_cells[0])
            # distance from every cell to our flag via lake-aware BFS
            dist = V2.BFS_DISTANCE[:, fc]
            near = np.exp(-dist / 2.0)  # high for near-flag miner mass
            pm = np.asarray(belief[:, MINER], dtype=np.float64)
            # expected danger mass at the target (before attack), weighted by closeness
            threat_at_dst = pm[dst] * near[dst]
            # capture probability of our attacker against this target
            outcome = H.COMBAT_OUTCOME[at]
            p_win = (dp * (outcome == 1)).sum(axis=1)
            t_fmt = float(vw["flag_miner_threat"]) * threat_at_dst * p_win * is_attack

    scores = base + t_miner + t_bomb + t_tie + t_ace + t_fmt
    scores = np.where(valid, scores, -1e9)
    if not return_terms:
        return scores
    terms = dict(terms)
    terms.update({"v3_miner_discipline": t_miner, "v3_bomb_hunt": t_bomb,
                  "v3_tie_aversion": t_tie, "v3_ace_risk": t_ace,
                  "v3_flag_miner_threat": t_fmt})
    return scores, terms


class HeuristicV3Agent(V2.HeuristicV2Agent):
    """v2 agent with an additive phase-4 v3 scorer.

    Parameters
    ----------
    v3_weights : dict over DEFAULT_WEIGHTS_V3.  All zero => exact base v1/v2
                 (given same feature_preset).
    feature_preset : default "v1" (v1 base + v3 terms).
    """

    def __init__(self, mode: str = "generic", seed: int = 0, *,
                 weights: Optional[Mapping[str, float]] = None,
                 v3_weights: Optional[Mapping[str, float]] = None,
                 features: Optional[Mapping[str, Any]] = None,
                 feature_preset: Any = "v1",
                 arrangement_path=None, arrangement_paths=None,
                 arrangement_lists=None, arrangement_side=None,
                 temperature=None, verbose: bool = False, name: Optional[str] = None,
                 **kwargs: Any):
        if name is None:
            name = {"generic": "llm_heuristic_v3_generic", "openbook": "llm_heuristic_v3_openbook",
                    "oracle": "llm_heuristic_v3_oracle"}.get(mode, "llm_heuristic_v3")
        super().__init__(mode=mode, seed=seed, weights=weights, features=features,
                         feature_preset=feature_preset, arrangement_path=arrangement_path,
                         arrangement_paths=arrangement_paths, arrangement_lists=arrangement_lists,
                         arrangement_side=arrangement_side, temperature=temperature,
                         verbose=verbose, name=name)
        self.v3_weights = dict(DEFAULT_WEIGHTS_V3)
        if v3_weights:
            bad = [k for k in v3_weights if k not in DEFAULT_WEIGHTS_V3]
            if bad: raise KeyError(f"unknown v3 weight(s): {bad}")
            self.v3_weights.update({str(k): float(v) for k, v in v3_weights.items()})

    def act(self, env: Any) -> Any:
        states, legal, player = H.states_from_env(env)
        b = len(states)
        truths = None
        if self.mode == "oracle":
            truths = self._read_oracle_truth(env, player, b)
        choices = np.zeros(b, dtype=np.int64)
        diags: list[dict] = []
        for i in range(b):
            st = states[i]
            truth = None if truths is None else truths[i]
            belief, source, extra = self._belief_for_state(st, truth)
            acts = np.flatnonzero(legal[i])
            d = {"env": i, "player": player, "belief": source, "n_actions": int(acts.size)}
            d.update(extra)
            if acts.size == 0:
                choices[i] = 0; d["chosen"] = 0; diags.append(d); continue
            vals = H.effective_values(st, self.values)
            scores, terms = score_legal_actions_v3(st, belief, acts, vals, self.weights,
                                                   self.features, self.v3_weights, return_terms=True)
            noise = float(self.weights.get("noise", 0.0))
            if noise > 0.0: scores = scores + self.rng.uniform(0.0, noise, size=scores.size)
            temp = float(self.weights.get("temperature", 0.0))
            mx = float(scores.max())
            tied = np.flatnonzero(scores >= mx - 1e-9)
            if temp > 0.0:
                z = (scores - mx) / temp; p = np.exp(z); p /= p.sum()
                j = int(self.rng.choice(scores.size, p=p))
            elif bool(self.features.get("tie_break", False)) and tied.size > 1:
                j = int(self.rng.choice(tied))
            else:
                j = int(np.argmax(scores))
            choices[i] = int(acts[j]); d["chosen"] = int(acts[j])
            d["chosen_score"] = float(scores[j]); d["ties"] = int(tied.size)
            d["terms"] = {k: float(v[j]) for k, v in terms.items()}
            diags.append(d)
        self._decisions += 1
        self.last_diagnostics = diags
        return H._actions_to_tensor(choices, env)
