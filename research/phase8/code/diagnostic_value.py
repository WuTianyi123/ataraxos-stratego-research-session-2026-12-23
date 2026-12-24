"""Teacher ValueSearchAgent that also scores the same candidate afterstates
with distilled value programs, for decision-metric diagnostics.

The teacher's action selection is unchanged (it still uses the official value
head).  Only extra predictions on the same top-K candidate worlds are recorded.
"""
from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

import numpy as np

from .heuristic import _as_numpy, states_from_env
from .value_features import extract_features, extract_features_extended
from .value_search import ValueSearchAgent

__all__ = ["DiagnosticValueAgent"]


class DiagnosticValueAgent(ValueSearchAgent):
    def __init__(self, mode: str = "openbook", seed: int = 0, *,
                 distilled_models: Mapping[str, Any],
                 feature_indices: Optional[Sequence[int]] = None,
                 use_official: bool = False,
                 top_k: int = 12, n_worlds: int = 8,
                 name: Optional[str] = None, **kwargs: Any):
        super().__init__(mode=mode, seed=seed, top_k=top_k, n_worlds=n_worlds,
                         name=name or f"llm_diagnostic_{mode}", **kwargs)
        self.distilled_models = dict(distilled_models)
        self.feature_indices = None if feature_indices is None else np.asarray(feature_indices, dtype=np.int64)
        self.use_official = bool(use_official)
        self._diag_root_player = None
        self._diag_last = None
        self._diag_last_features = None
        self._diag_last_terminal = None

    def _search_choice(self, state, belief, acts, vals, base, player, snapshot1):
        self._diag_root_player = int(player)
        self._diag_last = None
        self._diag_last_features = None
        self._diag_last_terminal = None
        chosen, info = super()._search_choice(state, belief, acts, vals, base, player, snapshot1)
        if self._diag_last is not None:
            info["distilled_value_score"] = self._diag_last
        return chosen, info

    def _value_scores(self, env: Any, mask: np.ndarray) -> np.ndarray:
        teacher = super()._value_scores(env, mask)
        idx = np.flatnonzero(np.asarray(mask, dtype=bool))
        if idx.size:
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
            E = int(env.num_envs)
            W = int(self.n_worlds)
            if W > 0 and E % W == 0:
                K = E // W
                rw = _as_numpy(env.current_reward_pl0).reshape(E).astype(np.float64)
                nonterm = np.asarray(mask, dtype=bool).reshape(E)
                sign = 1.0 if int(self._diag_root_player or 0) == 0 else -1.0
                if self.feature_indices is not None:
                    sel = X[:, self.feature_indices]
                    full_f = np.full((E, sel.shape[1]), np.nan, dtype=np.float32)
                    full_f[nonterm] = sel
                    self._diag_last_features = np.nanmean(full_f.reshape(K, W, -1), axis=1)
                    self._diag_last_terminal = (~nonterm).reshape(K, W).any(axis=1)
                means = {}
                for name, model in self.distilled_models.items():
                    pred = np.clip(model.predict(X), 0.0, 1.0)
                    ours = 1.0 - pred
                    full = np.full(E, np.nan, dtype=np.float64)
                    full[nonterm] = ours
                    full[~nonterm] = 0.5 + 0.5 * sign * rw[~nonterm]
                    means[name] = [float(x) for x in np.nanmean(full.reshape(K, W), axis=1)]
                self._diag_last = means
        return teacher
