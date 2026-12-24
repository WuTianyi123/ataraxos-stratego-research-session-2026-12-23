"""Student-action ValueSearchAgent that also records teacher Q on its candidates.

Used for on-policy Q/DAgger diagnostics: the actions come from a distilled
ranking model, while the official value head supplies candidate Q labels on the
student's own occupancy.  The teacher is used for labels only; deployment still
uses the distilled model.
"""
from __future__ import annotations
from typing import Any, Sequence, Optional

import numpy as np

from .distilled_value import DistilledValueSearchAgent
from .heuristic import _as_numpy, states_from_env
from .value_features import extract_features, extract_features_extended
from .value_search import ValueSearchAgent

__all__ = ["DiagnosticDistilledValueAgent"]


class DiagnosticDistilledValueAgent(DistilledValueSearchAgent):
    def __init__(self, mode: str = "openbook", seed: int = 0, *,
                 model_path: str, model_kind: Optional[str] = None,
                 feature_indices: Optional[Sequence[int]] = None,
                 use_official: bool = False,
                 top_k: int = 12, n_worlds: int = 8,
                 name: Optional[str] = None, **kwargs: Any):
        super().__init__(mode=mode, seed=seed, model_path=model_path,
                         model_kind=model_kind, use_official=use_official,
                         top_k=top_k, n_worlds=n_worlds, name=name, **kwargs)
        self.feature_indices = None if feature_indices is None else np.asarray(feature_indices, dtype=np.int64)
        self._diag_root_player = None
        self._diag_teacher_last = None
        self._diag_last_features = None
        self._diag_last_terminal = None

    def _search_choice(self, state, belief, acts, vals, base, player, snapshot1):
        self._diag_root_player = int(player)
        self._diag_teacher_last = None
        self._diag_last_features = None
        self._diag_last_terminal = None
        chosen, info = super()._search_choice(state, belief, acts, vals, base, player, snapshot1)
        if self._diag_teacher_last is not None:
            info["teacher_value_score"] = self._diag_teacher_last
        return chosen, info

    def _value_scores(self, env: Any, mask: np.ndarray) -> np.ndarray:
        idx = np.flatnonzero(np.asarray(mask, dtype=bool))
        if idx.size == 0:
            return np.zeros(0, dtype=np.float64)
        states, legal, _ = states_from_env(env)
        states_sub = [states[i] for i in idx]
        legal_sub = legal[idx]
        nm = _as_numpy(env.current_num_moves).reshape(-1).astype(np.float64)[idx]
        msa = _as_numpy(env.current_num_moves_since_last_attack).reshape(-1).astype(np.float64)[idx]
        if self.use_official:
            X, _names, _groups = extract_features_extended(
                states_sub, legal_sub, nm, msa, env.current_infostate_tensor[idx])
        else:
            X, _names, _groups = extract_features(states_sub, legal_sub, nm, msa)
        student = 1.0 - np.clip(self.distilled_model.predict(X), 0.0, 1.0)
        teacher = ValueSearchAgent._value_scores(self, env, mask)
        E = int(env.num_envs)
        W = int(self.n_worlds)
        if W > 0 and E % W == 0:
            K = E // W
            nonterm = np.asarray(mask, dtype=bool).reshape(E)
            rw = _as_numpy(env.current_reward_pl0).reshape(E).astype(np.float64)
            sign = 1.0 if int(self._diag_root_player or 0) == 0 else -1.0
            full_t = np.full(E, np.nan, dtype=np.float64)
            full_t[nonterm] = teacher
            full_t[~nonterm] = 0.5 + 0.5 * sign * rw[~nonterm]
            self._diag_teacher_last = [float(x) for x in np.nanmean(full_t.reshape(K, W), axis=1)]
            if self.feature_indices is not None:
                sel = X[:, self.feature_indices]
                full_f = np.full((E, sel.shape[1]), np.nan, dtype=np.float32)
                full_f[nonterm] = sel
                self._diag_last_features = np.nanmean(full_f.reshape(K, W, -1), axis=1)
                self._diag_last_terminal = (~nonterm).reshape(K, W).any(axis=1)
        return student
