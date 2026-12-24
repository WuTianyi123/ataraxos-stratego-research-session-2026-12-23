"""v6: value-aware high-value rescue on top of frozen v1.

Evidence (Phase 12): 99% of opponent single-sided captures target pieces that
were not moved on our previous turn; the differently strong programs differ in
the *value* lost per capture.  The v1 `safety` term only scores the piece being
moved.  This agent adds one explicit, information-safe rule:

    high_value_rescue:
        For an own piece with material value >= threshold (default Major+),
        add extra reward when moving it from a more dangerous cell to a safer
        cell.  p_kill is the v2 public-belief kill map (includes hidden beliefs
        and enemy SCOUT lines).

No neural network, no training.  All v1 weights and terms remain unchanged.
"""
from __future__ import annotations

from typing import Any, Mapping, Optional

import numpy as np

from study.agents import heuristic as H
from study.agents import heuristic_v2 as V2

SPY, SCOUT, MINER, SERGEANT, LIEUTENANT, CAPTAIN = (H.SPY, H.SCOUT, H.MINER,
                                                   H.SERGEANT, H.LIEUTENANT, H.CAPTAIN)
MAJOR, COLONEL, GENERAL, MARSHAL, FLAG, BOMB = (H.MAJOR, H.COLONEL, H.GENERAL,
                                                H.MARSHAL, H.FLAG, H.BOMB)
DEFAULT_WEIGHTS_V6 = {"high_value_rescue": 0.0, "high_value_threshold": 5.5}


class HeuristicV6Agent(H.HeuristicAgent):
    def __init__(self, mode: str = "openbook", seed: int = 0, *,
                 weights: Optional[Mapping[str, float]] = None,
                 v6_weights: Optional[Mapping[str, float]] = None,
                 name: Optional[str] = None, **kwargs: Any):
        if name is None:
            name = {"generic": "rule_v6_generic", "openbook": "rule_v6_openbook",
                    "oracle": "rule_v6_oracle"}.get(mode, "rule_v6")
        super().__init__(mode=mode, seed=seed, weights=weights, name=name, **kwargs)
        self.v6_weights = dict(DEFAULT_WEIGHTS_V6)
        if v6_weights:
            bad = [k for k in v6_weights if k not in DEFAULT_WEIGHTS_V6]
            if bad:
                raise KeyError(f"unknown v6 weight(s): {bad}; allowed: {sorted(DEFAULT_WEIGHTS_V6)}")
            self.v6_weights.update({str(k): float(v) for k, v in v6_weights.items()})

    def act(self, env: Any) -> Any:
        states, legal, player = H.states_from_env(env)
        b = len(states)
        truths = None
        if self.mode == "oracle":
            truths = self._read_oracle_truth(env, player, b)
        choices = np.zeros(b, dtype=np.int64)
        diags = []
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
            scores = H.score_legal_actions(st, belief, acts, vals, self.weights).astype(np.float64)
            scores, term = self._add_high_value_rescue(st, belief, acts, vals, scores)
            noise = float(self.weights.get("noise", 0.0))
            if noise > 0.0:
                scores = scores + self.rng.uniform(0.0, noise, size=scores.size)
            temp = float(self.weights.get("temperature", 0.0))
            if temp > 0.0:
                z = (scores - scores.max()) / temp; p = np.exp(z); p /= p.sum()
                j = int(self.rng.choice(scores.size, p=p))
            else:
                j = int(np.argmax(scores))
            choices[i] = int(acts[j]); d["chosen"] = int(acts[j])
            d["chosen_score"] = float(scores[j]); d["v6_high_value_rescue"] = float(term[j])
            diags.append(d)
        self.last_diagnostics = diags
        return H._actions_to_tensor(choices, env)

    def _add_high_value_rescue(self, st, belief, acts, vals, scores):
        w = float(self.v6_weights["high_value_rescue"])
        thr = float(self.v6_weights["high_value_threshold"])
        if w == 0.0:
            return scores, np.zeros(len(acts))
        src, dst = H.decode_actions(acts)
        raw = st.own[src].astype(np.int64)
        valid = (raw >= 0) & (st.own[dst] < 0) & (~st.lake[dst])
        at = np.where(valid, raw, 0).astype(np.int64)
        is_high = vals[at] >= thr
        p_kill = V2.kill_probability_map(
            st, belief, features={"safety_prob": True, "reach_threat": True})
        p_src = p_kill[src, at]; p_dst = p_kill[dst, at]
        term = np.where(valid & is_high, w * vals[at] * (p_src - p_dst), 0.0)
        return scores + term, term
