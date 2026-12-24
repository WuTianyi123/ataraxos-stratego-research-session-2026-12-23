"""v1 heuristic + one interpretable top-2 exposure rule (no network / no training).

This is deliberately built directly on the frozen v1 HeuristicAgent, not on the
v2/v3 code path, so `top2_extra_safety=0` reproduces v1 exactly.  The added rule
is explicit and information-safe:

  For a non-attack move of GENERAL/MARSHAL, compute the public probability that
  the destination is captured by the opponent's immediate reply.  p_reply uses
  the v2 public-belief kill map (which includes enemy SCOUT line-of-sight).
  Extra penalty = weight * value(piece) * max(0, p_dst - p_src).

Optional absolute exposure is kept off by default.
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
DEFAULT_WEIGHTS_V5 = {"top2_extra_safety": 0.0, "top2_abs_exposure": 0.0, "top2_hidden_attack_risk": 0.0, "top2_tie_aversion": 0.0}


class HeuristicV5Agent(H.HeuristicAgent):
    def __init__(self, mode: str = "openbook", seed: int = 0, *,
                 weights: Optional[Mapping[str, float]] = None,
                 v5_weights: Optional[Mapping[str, float]] = None,
                 name: Optional[str] = None, **kwargs: Any):
        if name is None:
            name = {"generic": "rule_v5_generic", "openbook": "rule_v5_openbook",
                    "oracle": "rule_v5_oracle"}.get(mode, "rule_v5")
        super().__init__(mode=mode, seed=seed, weights=weights, name=name, **kwargs)
        self.v5_weights = dict(DEFAULT_WEIGHTS_V5)
        if v5_weights:
            bad = [k for k in v5_weights if k not in DEFAULT_WEIGHTS_V5]
            if bad:
                raise KeyError(f"unknown v5 weight(s): {bad}; allowed: {sorted(DEFAULT_WEIGHTS_V5)}")
            self.v5_weights.update({str(k): float(v) for k, v in v5_weights.items()})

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
            scores, terms = self._add_top2_rule(st, belief, acts, vals, scores)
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
            d["chosen_score"] = float(scores[j]); d["terms"] = terms
            diags.append(d)
        self.last_diagnostics = diags
        return H._actions_to_tensor(choices, env)

    def _add_top2_rule(self, st, belief, acts, vals, scores):
        w = self.v5_weights
        wd = float(w["top2_extra_safety"]); wa = float(w["top2_abs_exposure"])
        wace = float(w["top2_hidden_attack_risk"]); wtie = float(w["top2_tie_aversion"])
        if wd == 0.0 and wa == 0.0 and wace == 0.0 and wtie == 0.0:
            return scores, {}
        src, dst = H.decode_actions(acts)
        raw = st.own[src].astype(np.int64)
        valid = (raw >= 0) & (st.own[dst] < 0) & (~st.lake[dst])
        at = np.where(valid, raw, 0).astype(np.int64)
        vis = st.opp_vis[dst].astype(np.int64)
        hid = st.opp_hidden[dst].astype(bool)
        is_attack = (hid | (vis >= 0)).astype(np.float64)
        top2 = ((at == GENERAL) | (at == MARSHAL)).astype(np.float64)
        non_attack = 1.0 - is_attack
        p_kill = V2.kill_probability_map(
            st, belief, features={"safety_prob": True, "reach_threat": True})
        p_src = p_kill[src, at]; p_dst = p_kill[dst, at]
        t_delta = -wd * vals[at] * top2 * non_attack * (p_dst - p_src)
        t_abs = -wa * vals[at] * top2 * non_attack * p_dst
        t_delta = np.where(valid, t_delta, 0.0)
        t_abs = np.where(valid, t_abs, 0.0)
        # Defender distribution at the target: public belief for hidden cells,
        # truthful visible type for revealed cells.  No hidden information.
        dp = np.zeros((len(acts), H.N_TYPES), dtype=np.float64)
        if hid.any():
            dp[hid] = belief[dst[hid]]
        va = vis >= 0
        if va.any():
            dp[va, vis[va]] = 1.0
        sdp = dp.sum(axis=1)
        dpn = np.where(sdp[:, None] > 0, dp / np.maximum(sdp[:, None], 1e-12), dp)
        # equal-rank trade risk: only when the defender can be the same type.
        tie_mass = np.take_along_axis(dpn, np.clip(at, 0, H.N_TYPES - 1)[:, None], axis=1)[:, 0]
        t_tie = -wtie * tie_mass * top2 * is_attack * vals[at]
        # hidden top-2 attacks: expected material loss if the attacker dies.
        outcome = H.COMBAT_OUTCOME[at]
        p_loss = np.where(outcome == -1, dpn, 0.0).sum(axis=1)
        t_ace = -wace * p_loss * top2 * hid.astype(np.float64) * is_attack * vals[at]
        t_tie = np.where(valid, t_tie, 0.0)
        t_ace = np.where(valid, t_ace, 0.0)
        return scores + t_delta + t_abs + t_tie + t_ace, {
            "v5_top2_extra_safety": float(np.max(t_delta)) if t_delta.size else 0.0,
            "v5_top2_abs_exposure": float(np.max(t_abs)) if t_abs.size else 0.0,
            "v5_top2_tie_aversion": float(np.max(t_tie)) if t_tie.size else 0.0,
            "v5_top2_hidden_attack_risk": float(np.max(t_ace)) if t_ace.size else 0.0,
        }
