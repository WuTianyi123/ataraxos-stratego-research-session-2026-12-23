"""Value-guided 1-ply search on top of the frozen heuristic (experiment v4).

This is a *model-access* condition, not a pure no-network LLM heuristic.  It is
meant to be reported separately from the original generic/openbook/oracle
conditions.

Idea
----
The phase-2/phase-4 diagnosis showed that the 1-ply heuristic's own score is
the binding constraint: even given the exact hidden types (oracle), it only
scores ~12%, and its "oracle regret" is zero by construction.  This module
replaces the 1-ply analytical material term with the official Ataraxos move
network's **value head** evaluated after the candidate action.

At our turn:
  1. compute the frozen heuristic's top-k candidate actions (v1 score);
  2. sample hidden worlds from the same public belief the heuristic uses
     (generic: count-constrained IPF sampling; openbook: exact setup-pool
     filtering; oracle: diagnostic only);
  3. clone the public env state, assign the sampled hidden types to the
     opponent's hidden cells, apply each candidate action;
  4. if a candidate ends the game, use the terminal outcome; otherwise the
     opponent is now to move, so query the Ataraxos value network on the
     *opponent's* information state and convert the categorical value
     (lose/tie/win from the opponent's point of view) to our expected score;
  5. average over worlds and pick the candidate with the highest expected
     score.

The value network is used only as an evaluator.  We never read the true
opponent setup; the hidden types in each evaluated world come from the same
public belief as the heuristic.  This is therefore an "open-model" condition
in the same spirit as openbook (public setup pool) and must be reported
separately.
"""
from __future__ import annotations

import time
from typing import Any, Optional

import numpy as np
import torch

from .search_v2 import SearchAgent, build_onehot_assignments
from .heuristic import (
    N_TYPES,
    effective_values,
    score_legal_actions,
    states_from_env,
    _actions_to_tensor,
    _as_numpy,
)

__all__ = ["ValueSearchAgent"]


class ValueSearchAgent(SearchAgent):
    """SearchAgent whose leaf value is the official Ataraxos value head."""

    def __init__(
        self,
        mode: str = "generic",
        seed: int = 0,
        *,
        value_model_path: Optional[str] = None,
        value_model: Any = None,
        top_k: int = 12,
        n_worlds: int = 8,
        device: Optional[str] = None,
        name: Optional[str] = None,
        **kwargs: Any,
    ):
        super().__init__(
            mode=mode,
            seed=seed,
            top_k=top_k,
            n_worlds=n_worlds,
            name=name or f"llm_value_search_{mode}",
            **kwargs,
        )
        self._value_model_path = value_model_path
        self._value_model = value_model
        self._value_device = device
        self._value_model_name = None

    # ------------------------------------------------------------------
    def _ensure_value_model(self):
        if self._value_model is not None:
            return self._value_model
        from study.arena import EMA_POLICY_PATH
        from pyengine.utils.loading import load_rl_model

        path = self._value_model_path or str(EMA_POLICY_PATH)
        model, _ = load_rl_model(str(path))
        model.eval()
        self._value_model = model
        self._value_model_path = path
        self._value_model_name = path
        return model

    @torch.inference_mode()
    def _value_scores(self, env: Any, mask: np.ndarray):
        """Return our expected score for rows in ``mask`` (bool [E])."""
        from pyengine.utils import eval_mode

        model = self._ensure_value_model()
        idx = torch.from_numpy(np.flatnonzero(mask).astype(np.int64)).to(env.device)
        if idx.numel() == 0:
            return np.zeros(0, dtype=np.float64)
        infostate = env.current_infostate_tensor.index_select(0, idx)
        piece_ids = env.current_piece_ids.index_select(0, idx)
        legal = env.current_legal_action_mask.index_select(0, idx)
        with eval_mode(model):
            _, v = model.forward_main(infostate, piece_ids, legal)
        # value head: log-probabilities over [lose, tie, win] for player to move
        p = torch.exp(v.to(torch.float32)).detach().cpu().numpy()
        # expected score of the current player (opponent): 0.5*P(draw)+P(win)
        opp_score = 0.5 * p[:, 1] + 1.0 * p[:, 2]
        # our score = 1 - opponent's score
        return (1.0 - opp_score).astype(np.float64)

    # ------------------------------------------------------------------
    def _search_choice(self, state, belief, acts, vals, base, player, snapshot1):
        t0 = time.perf_counter()
        n = int(self.n_worlds)
        k_top = int(min(self.top_k, acts.size))
        order = np.argsort(-base, kind="stable")[:k_top]
        cand = acts[order].astype(np.int64)
        if k_top <= 1:
            return int(cand[0]), {
                "enabled": True, "k": 1, "n_worlds": n,
                "reason": "single_candidate",
                "chosen": int(cand[0]), "changed": False,
            }

        # sample worlds from the same public belief the heuristic used
        types = self._sample_worlds(state, belief, n)     # [n, K_hidden]
        oh = build_onehot_assignments(types, 40)
        if torch is None:
            raise RuntimeError("torch required")
        device = snapshot1.boards.device
        from pyengine.utils import get_pystratego

        pystratego = get_pystratego()
        worlds = pystratego.util.assign_opponent_hidden_pieces(
            snapshot1.clone(), torch.from_numpy(oh).to(device=device)
        )
        worlds.tile(k_top)
        e = k_top * n
        aux = self._ensure_aux(e)
        aux.change_reset_behavior_to_env_state(worlds)
        aux.reset()

        our_actions = np.repeat(cand.astype(np.int32), n)
        aux.apply_actions(torch.from_numpy(our_actions).to(device=device))

        term = _as_numpy(aux.current_is_terminal).astype(bool).reshape(e)
        rw = _as_numpy(aux.current_reward_pl0).astype(np.float64).reshape(e)
        sign = 1.0 if int(player) == 0 else -1.0
        # terminal value from our point of view (reward_pl0 in {-1,0,+1})
        score = np.full(e, np.nan, dtype=np.float64)
        score[term] = 0.5 + 0.5 * (sign * rw[term])

        nonterm = ~term
        if nonterm.any():
            score[nonterm] = self._value_scores(aux, nonterm)

        mean = score.reshape(k_top, n).mean(axis=1)
        # tiny base tie-break
        final = mean + 1e-9 * base[order]
        j = int(np.argmax(final))
        chosen = int(cand[j])
        info = {
            "enabled": True,
            "kind": "value_search",
            "k": int(k_top),
            "n_worlds": int(n),
            "candidates": cand.tolist(),
            "base": [float(x) for x in base[order]],
            "value_score": [float(x) for x in mean],
            "final": [float(x) for x in final],
            "chosen_idx": j,
            "chosen": chosen,
            "changed": bool(j != 0),
            "elapsed_sec": float(time.perf_counter() - t0),
            "n_terminal": int(term.sum()),
        }
        return chosen, info

    def __repr__(self) -> str:
        return (f"ValueSearchAgent(mode={self.mode!r}, top_k={self.top_k}, "
                f"n_worlds={self.n_worlds}, seed={self.seed})")
