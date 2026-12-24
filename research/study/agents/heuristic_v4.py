"""Heuristic v4 -- interpretable, rule-based top-2 exposure guard.

Built on the frozen v1 scorer and the Phase-5 best pure-rule baseline
(`safety=1.0, defense=0.5`).  It adds one explicitly interpretable term:

    top2_extra_safety:
        For a *non-attack* move of GENERAL or MARSHAL, compute the public
        probability that the destination can be captured on the opponent's
        immediate reply.  p_reply uses the same public belief as v2
        (`safety_prob` + enemy SCOUT line-of-sight), so it is information-safe.
        Penalise the increase p_dst - p_src with weight times the piece value.

    top2_abs_exposure:
        Optional absolute penalty w * p_dst for non-attack top-2 moves; useful
        when the source is already exposed, but kept off by default because it
        can make the agent too passive.

No network, no learning: the two weights are set by us and the term is fully
decomposable from public state/belief.  v3 weights remain available; all zero
reproduces the best Phase-5 pure baseline.
"""
from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

import numpy as np

from study.agents import heuristic as H
from study.agents import heuristic_v2 as V2
from study.agents.heuristic_v3 import (
    DEFAULT_WEIGHTS_V3, HeuristicV3Agent, score_legal_actions_v3,
)

SPY, SCOUT, MINER, SERGEANT, LIEUTENANT, CAPTAIN = (H.SPY, H.SCOUT, H.MINER,
                                                   H.SERGEANT, H.LIEUTENANT, H.CAPTAIN)
MAJOR, COLONEL, GENERAL, MARSHAL, FLAG, BOMB = (H.MAJOR, H.COLONEL, H.GENERAL,
                                                H.MARSHAL, H.FLAG, H.BOMB)

DEFAULT_WEIGHTS_V4 = {
    "top2_extra_safety": 0.0,
    "top2_abs_exposure": 0.0,
}


def score_legal_actions_v4(state: "H.PublicState", belief: np.ndarray,
                           actions: Sequence[int],
                           values: Optional[Sequence[float]] = None,
                           weights: Optional[Mapping[str, float]] = None,
                           features: Optional[Mapping[str, Any]] = None,
                           v3_weights: Optional[Mapping[str, float]] = None,
                           v4_weights: Optional[Mapping[str, float]] = None,
                           return_terms: bool = False):
    acts = np.asarray(actions, dtype=np.int64).reshape(-1)
    a_n = int(acts.size)
    if a_n == 0:
        z = np.zeros(0, dtype=np.float64)
        terms = {k: z for k in ("v4_top2_extra_safety", "v4_top2_abs_exposure")}
        return (z, terms) if return_terms else z
    scores, terms = score_legal_actions_v3(
        state, belief, acts, values, weights, features, v3_weights, return_terms=True)
    vw = dict(DEFAULT_WEIGHTS_V4)
    if v4_weights:
        bad = [k for k in v4_weights if k not in DEFAULT_WEIGHTS_V4]
        if bad:
            raise KeyError(f"unknown v4 weight(s): {bad}; allowed: {sorted(DEFAULT_WEIGHTS_V4)}")
        vw.update({str(k): float(v) for k, v in v4_weights.items()})
    vals = (H.DEFAULT_MATERIAL if values is None else
            np.asarray(values, dtype=np.float64).reshape(-1).copy())
    src, dst = H.decode_actions(acts)
    a_raw = state.own[src].astype(np.int64)
    valid = (a_raw >= 0) & (state.own[dst] < 0) & (~state.lake[dst])
    at = np.where(valid, a_raw, 0).astype(np.int64)
    vis = state.opp_vis[dst].astype(np.int64)
    hid = state.opp_hidden[dst].astype(bool)
    is_attack = (hid | (vis >= 0)).astype(np.float64)
    is_top2 = ((at == GENERAL) | (at == MARSHAL)).astype(np.float64)
    non_attack = 1.0 - is_attack

    # Public-information probability of an immediate opponent capture at a cell.
    p_kill = V2.kill_probability_map(
        state, belief, features={"safety_prob": True, "reach_threat": True})
    p_src = p_kill[src, at]
    p_dst = p_kill[dst, at]
    t_delta = -float(vw["top2_extra_safety"]) * vals[at] * is_top2 * non_attack * (p_dst - p_src)
    t_abs = -float(vw["top2_abs_exposure"]) * vals[at] * is_top2 * non_attack * p_dst
    t_delta = np.where(valid, t_delta, 0.0)
    t_abs = np.where(valid, t_abs, 0.0)

    final = scores + t_delta + t_abs
    final = np.where(valid, final, -1e9)
    if not return_terms:
        return final
    terms = dict(terms)
    terms.update({"v4_top2_extra_safety": t_delta, "v4_top2_abs_exposure": t_abs})
    return final, terms


class HeuristicV4Agent(HeuristicV3Agent):
    """v3 agent + public-information top-2 exposure rule."""

    def __init__(self, mode: str = "openbook", seed: int = 0, *,
                 weights: Optional[Mapping[str, float]] = None,
                 v3_weights: Optional[Mapping[str, float]] = None,
                 v4_weights: Optional[Mapping[str, float]] = None,
                 features: Optional[Mapping[str, Any]] = None,
                 feature_preset: Any = "v1",
                 name: Optional[str] = None,
                 **kwargs: Any):
        if name is None:
            name = {"generic": "rule_v4_generic", "openbook": "rule_v4_openbook",
                    "oracle": "rule_v4_oracle"}.get(mode, "rule_v4")
        super().__init__(mode=mode, seed=seed, weights=weights, v3_weights=v3_weights,
                         features=features, feature_preset=feature_preset,
                         name=name, **kwargs)
        self.v4_weights = dict(DEFAULT_WEIGHTS_V4)
        if v4_weights:
            bad = [k for k in v4_weights if k not in DEFAULT_WEIGHTS_V4]
            if bad:
                raise KeyError(f"unknown v4 weight(s): {bad}")
            self.v4_weights.update({str(k): float(v) for k, v in v4_weights.items()})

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
            scores, terms = score_legal_actions_v4(
                st, belief, acts, vals, self.weights, self.features,
                self.v3_weights, self.v4_weights, return_terms=True)
            noise = float(self.weights.get("noise", 0.0))
            if noise > 0.0:
                scores = scores + self.rng.uniform(0.0, noise, size=scores.size)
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
