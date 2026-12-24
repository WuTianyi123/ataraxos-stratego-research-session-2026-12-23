"""Deployable interfaces for value programs distilled from the Ataraxos value head.

The runtime object here never loads or calls the pretrained Ataraxos value
network.  It loads either
  * `distilled_linear.npz`  -> tiny linear program with theory features, or
  * `distilled_mlp.pt`      -> small MLP trained on the value-head labels.

The agent is a drop-in for ValueSearchAgent's afterstate evaluation: candidate
actions are expanded with the same v1 top-K / world-sampling search, but the
leaf score is produced by the distilled program.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import numpy as np
import torch
import torch.nn as nn

from .heuristic import _as_numpy, states_from_env
from .value_features import extract_features, extract_features_extended
from .value_search import ValueSearchAgent

__all__ = ["LinearValueModel", "MLPValueModel", "load_value_model", "DistilledValueSearchAgent"]


class LinearValueModel:
    def __init__(self, path: str | Path):
        d = np.load(path, allow_pickle=True)
        self.coef = d["coef"].astype(np.float64).reshape(-1)
        self.intercept = float(np.asarray(d["intercept"]).reshape(-1)[0])
        self.mean = d["mean"].astype(np.float64).reshape(-1)
        self.std = d["std"].astype(np.float64).reshape(-1)
        self.feature_names = list(d["feature_names"]) if "feature_names" in d.files else None
        self.path = str(path)

    def predict(self, X: np.ndarray) -> np.ndarray:
        X = np.asarray(X, dtype=np.float64)
        if X.shape[1] != self.coef.size:
            raise ValueError(f"feature mismatch: got {X.shape[1]}, expected {self.coef.size}")
        z = (X - self.mean[None, :]) / self.std[None, :]
        return np.clip(z @ self.coef + self.intercept, 0.0, 1.0)


class MLPValueModel:
    def __init__(self, path: str | Path, device: str = "cpu"):
        ckpt = torch.load(str(path), map_location=device, weights_only=False)
        self.mean = ckpt["mean"].astype(np.float64).reshape(-1)
        self.std = ckpt["std"].astype(np.float64).reshape(-1)
        hidden = tuple(ckpt.get("hidden", (256, 128)))
        self.feature_names = list(ckpt["feature_names"]) if "feature_names" in ckpt else None
        layers = []
        last = self.mean.size
        for h in hidden:
            layers += [nn.Linear(last, h), nn.ReLU(), nn.Dropout(0.1)]
            last = h
        layers.append(nn.Linear(last, 1))
        self.model = nn.Sequential(*layers).to(device)
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.eval()
        self.device = device
        self.path = str(path)

    @torch.inference_mode()
    def predict(self, X: np.ndarray) -> np.ndarray:
        X = np.asarray(X, dtype=np.float64)
        if X.shape[1] != self.mean.size:
            raise ValueError(f"feature mismatch: got {X.shape[1]}, expected {self.mean.size}")
        z = (X - self.mean[None, :]) / self.std[None, :]
        t = torch.from_numpy(z.astype(np.float32)).to(self.device)
        out = torch.sigmoid(self.model(t)).detach().cpu().numpy().reshape(-1)
        return out.astype(np.float64)


def load_value_model(path: str | Path, kind: Optional[str] = None):
    p = Path(path)
    if kind is None:
        kind = "linear" if p.suffix == ".npz" else "mlp"
    if kind == "linear":
        return LinearValueModel(p)
    if kind == "mlp":
        return MLPValueModel(p)
    raise ValueError(f"unknown distilled model kind: {kind}")


class DistilledValueSearchAgent(ValueSearchAgent):
    """1-step afterstate search whose leaf value is a distilled program."""

    def __init__(self, mode: str = "openbook", seed: int = 0, *,
                 model_path: str | Path, model_kind: Optional[str] = None,
                 use_official: Optional[bool] = None,
                 top_k: int = 12, n_worlds: int = 8,
                 name: Optional[str] = None, **kwargs: Any):
        super().__init__(
            mode=mode, seed=seed, top_k=top_k, n_worlds=n_worlds,
            name=name or f"llm_distilled_{mode}",
            **kwargs,
        )
        self.distilled_model = load_value_model(model_path, model_kind)
        self.model_path = str(model_path)
        self.model_kind = model_kind or ("linear" if str(model_path).endswith(".npz") else "mlp")
        if use_official is None:
            n_feat = int(np.asarray(self.distilled_model.mean).reshape(-1).size)
            use_official = n_feat > 1486
        self.use_official = bool(use_official)

    def _value_scores(self, env: Any, mask: np.ndarray) -> np.ndarray:
        """Return our expected score for rows in ``mask`` (bool [E])."""
        idx = np.flatnonzero(np.asarray(mask, dtype=bool))
        if idx.size == 0:
            return np.zeros(0, dtype=np.float64)
        states, legal, _player = states_from_env(env)
        states_sub = [states[i] for i in idx]
        legal_sub = legal[idx]
        nm = _as_numpy(env.current_num_moves).reshape(-1).astype(np.float64)[idx]
        msa = _as_numpy(env.current_num_moves_since_last_attack).reshape(-1).astype(np.float64)[idx]
        if self.use_official:
            X, _names, _groups = extract_features_extended(
                states_sub, legal_sub, nm, msa, env.current_infostate_tensor[idx])
        else:
            X, _names, _groups = extract_features(states_sub, legal_sub, nm, msa)
        # The distilled model predicts the *current player's* (opponent's) expected
        # score; our score is the complement.
        return 1.0 - np.clip(self.distilled_model.predict(X), 0.0, 1.0)
