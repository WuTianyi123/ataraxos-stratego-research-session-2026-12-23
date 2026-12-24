"""v7: lead-aware closing mode on top of frozen v1.

Phase-12/13 evidence:
  * The rule can obtain material leads but converts materially-ahead games to
    wins much less often than strong references (5/14 vs 33/49 at lead>=10).
  * The value-head teacher's 14 flag wins all occur while material>=0.
  * Adding defense (safety 2/3, high-value rescue) lowers score and increases
    flag_capture losses.

This agent adds one explicit, interpretable closing rule:

    If estimated own material - enemy material >= lead_threshold, add extra
    weight to moving toward the opponent-flag posterior (closing mode).

No network, no training.  v1 base unaffected when weight=0.
"""
from __future__ import annotations

from typing import Any, Mapping, Optional

import numpy as np

from study.agents import heuristic as H

SPY, SCOUT, MINER, SERGEANT, LIEUTENANT, CAPTAIN = (H.SPY, H.SCOUT, H.MINER,
                                                   H.SERGEANT, H.LIEUTENANT, H.CAPTAIN)
MAJOR, COLONEL, GENERAL, MARSHAL, FLAG, BOMB = (H.MAJOR, H.COLONEL, H.GENERAL,
                                                H.MARSHAL, H.FLAG, H.BOMB)
DEFAULT_WEIGHTS_V7 = {
    "close_lead_threshold": 10.0,
    "close_advance_bonus": 0.0,
    "close_flag_attack_bonus": 0.0,
}


class HeuristicV7Agent(H.HeuristicAgent):
    def __init__(self, mode: str = "openbook", seed: int = 0, *,
                 weights: Optional[Mapping[str, float]] = None,
                 v7_weights: Optional[Mapping[str, float]] = None,
                 name: Optional[str] = None, **kwargs: Any):
        if name is None:
            name = {"generic": "rule_v7_generic", "openbook": "rule_v7_openbook",
                    "oracle": "rule_v7_oracle"}.get(mode, "rule_v7")
        super().__init__(mode=mode, seed=seed, weights=weights, name=name, **kwargs)
        self.v7_weights = dict(DEFAULT_WEIGHTS_V7)
        if v7_weights:
            bad = [k for k in v7_weights if k not in DEFAULT_WEIGHTS_V7]
            if bad:
                raise KeyError(f"unknown v7 weight(s): {bad}; allowed: {sorted(DEFAULT_WEIGHTS_V7)}")
            self.v7_weights.update({str(k): float(v) for k, v in v7_weights.items()})

    def _lead(self, st) -> float:
        vals = self.values
        own = st.own[st.own >= 0]
        vis = st.opp_vis[st.opp_vis >= 0]
        own_mat = float(vals[own].sum())
        enemy_mat = float(vals[vis].sum())
        uc = np.asarray(st.unknown_counts, dtype=np.float64)
        enemy_mat += float((vals * uc).sum())
        return own_mat - enemy_mat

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
            lead = self._lead(st)
            d["material_lead_est"] = lead
            bonus = float(self.v7_weights["close_advance_bonus"]) if lead >= float(self.v7_weights["close_lead_threshold"]) else 0.0
            flag_attack_bonus = float(self.v7_weights["close_flag_attack_bonus"]) if lead >= float(self.v7_weights["close_lead_threshold"]) else 0.0
            if bonus or flag_attack_bonus:
                src, dst = H.decode_actions(acts)
                valid = (st.own[src] >= 0) & (st.own[dst] < 0) & (~st.lake[dst])
                pflag = belief[:, FLAG].copy()
                pflag[st.opp_vis == FLAG] = 1.0
                pot = H.FLAG_POTENTIAL @ pflag
                scores = scores + np.where(valid, bonus * (pot[dst] - pot[src]), 0.0)
                if flag_attack_bonus:
                    target_pflag = pflag[dst]
                    # extra reward for actually attacking / reaching a high-posterior flag cell
                    scores = scores + np.where(valid, flag_attack_bonus * target_pflag * (st.opp_hidden[dst] | (st.opp_vis[dst] >= 0)), 0.0)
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
            d["chosen_score"] = float(scores[j]); d["close_mode"] = bool(bonus or flag_attack_bonus)
            diags.append(d)
        self.last_diagnostics = diags
        return H._actions_to_tensor(choices, env)
