"""Collect candidate mean features + teacher Q including official tactical channels.

Same teacher occupancy as q_dataset_probe.py / q_features_probe.py, but the
candidate mean features contain the 166 selected theory features plus the
sums of official infostate channels 43..440 (threatened/evaded/actively_adj/
dead/deathstatus/protected/move-memory).  All channels are public infostate.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path:
    sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))

import torch
import numpy as np

from study.arena import make_eval_env, AtaraxosPolicyAgent
from study.agents.diagnostic_value import DiagnosticValueAgent
from study.agents.value_features import (build_feature_meta, build_extended_feature_meta,
                                         N_OFFICIAL_CHANNELS, OFFICIAL_CHANNEL_START, OFFICIAL_CHANNEL_END)
from pyengine.utils import set_seed_everywhere


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default=str(ROOT / "experiments/new/dev10.json"))
    ap.add_argument("--out", default=str(ROOT / "experiments/new/q_features_official_dev.npz"))
    ap.add_argument("--meta-out", default=str(ROOT / "experiments/new/q_features_official_dev_meta.json"))
    ap.add_argument("--max-pairs", type=int, default=10)
    args = ap.parse_args()
    sc = json.load(open(args.scenario, encoding="utf-8"))
    pairs = sc["pairs"][:args.max_pairs]
    base_names, _ = build_feature_meta()
    ext_names, _ = build_extended_feature_meta()
    th = np.load(ROOT / "experiments/new/distill/distilled_theory_only_linear.npz", allow_pickle=True)
    theory_names = [str(x) for x in th["selected_features"]]
    base_idx = [base_names.index(n) for n in theory_names]
    official_idx = list(range(len(base_names), len(ext_names)))
    feat_idx = np.asarray(base_idx + official_idx, dtype=np.int64)
    sel_names = [ext_names[i] for i in feat_idx]
    teacher = DiagnosticValueAgent(mode="openbook", seed=0, top_k=12, n_worlds=8,
                                   distilled_models={}, feature_indices=feat_idx,
                                   use_official=True, name="diagnostic_teacher_official")
    opponent = AtaraxosPolicyAgent()
    env = make_eval_env(1)
    Xs, Qs, Bs, CIdx, DIds = [], [], [], [], []
    meta = []
    n_dec = 0
    for pair in pairs:
        pid = int(pair["pair_id"])
        a, b = pair["arr_challenger"], pair["arr_opponent"]
        for color in (0, 1):
            if color == 0:
                p0_setup, p1_setup = a, b
                agent_p0, agent_p1 = teacher, opponent
            else:
                p0_setup, p1_setup = b, a
                agent_p0, agent_p1 = opponent, teacher
            env.change_reset_behavior_to_random_initial_arrangement([[p0_setup], [p1_setup]])
            env.reset()
            seed = int((int(sc["seed"]) + 7919 * pid + 1009 * color + 17) % (2**32 - 1))
            set_seed_everywhere(seed)
            for ag in (agent_p0, agent_p1):
                hook = getattr(ag, "on_episode_start", None)
                if callable(hook):
                    hook(env)
                hook = getattr(ag, "reset", None)
                if callable(hook):
                    hook(env)
            game_id = f"p{pid:04d}_{chr(65+color)}"
            plies = 0
            while not bool(env.current_is_terminal[0].item()):
                acting = int(env.current_player)
                ag = agent_p0 if acting == 0 else agent_p1
                act = ag.act(env)
                if ag is teacher and teacher.last_search_info:
                    info = teacher.last_search_info[0]
                    vs = info.get("value_score")
                    feats = teacher._diag_last_features
                    term = teacher._diag_last_terminal
                    if vs and len(vs) >= 2 and feats is not None and len(feats) == len(vs):
                        k = len(vs)
                        Xs.append(np.asarray(feats, dtype=np.float32))
                        Qs.append(np.asarray(vs, dtype=np.float64))
                        Bs.append(np.asarray(info.get("base"), dtype=np.float64))
                        CIdx.append(np.arange(k, dtype=np.int16))
                        DIds.append(np.full(k, n_dec, dtype=np.int32))
                        meta.append({
                            "decision_id": n_dec, "game_id": game_id, "pair_id": pid,
                            "color": color, "ply": plies, "k": k,
                            "chosen_idx": int(info.get("chosen_idx", 0)),
                            "has_terminal": bool(np.any(term)) if term is not None else False,
                            "candidates": info.get("candidates"),
                        })
                        n_dec += 1
                a_t = act.reshape(-1).to(dtype=torch.int32, device=env.device) if isinstance(act, torch.Tensor) else torch.as_tensor(act, dtype=torch.int32, device=env.device).reshape(-1)
                env.apply_actions(a_t)
                plies += 1
    X = np.concatenate(Xs, axis=0) if Xs else np.zeros((0, len(feat_idx)), dtype=np.float32)
    Q = np.concatenate(Qs) if Qs else np.zeros(0)
    B = np.concatenate(Bs) if Bs else np.zeros(0)
    C = np.concatenate(CIdx) if CIdx else np.zeros(0, dtype=np.int16)
    D = np.concatenate(DIds) if DIds else np.zeros(0, dtype=np.int32)
    np.savez_compressed(
        args.out, X=X, teacher=Q, base=B, candidate_idx=C, decision_id=D,
        feature_indices=feat_idx, feature_names=np.asarray(sel_names),
    )
    json.dump({
        "scenario": str(args.scenario), "n_decisions": n_dec, "n_candidates": int(len(Q)),
        "feature_indices": feat_idx.tolist(), "feature_names": sel_names,
        "n_theory_features": len(base_idx), "n_official_features": len(official_idx),
        "decisions": meta,
    }, open(args.meta_out, "w"), ensure_ascii=False, indent=2)
    print("decisions", n_dec, "candidates", len(Q), "features", X.shape, "->", args.out, flush=True)


if __name__ == "__main__":
    main()
