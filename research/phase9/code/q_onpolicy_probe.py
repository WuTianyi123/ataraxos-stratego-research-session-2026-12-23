"""Collect on-policy teacher Q labels at the student ranking model's own states.

The student (Phase 7 pairwise_all) chooses the actions; the official value head
is queried on the same top-K candidates for Q labels and for the student-vs-
teacher decision diagnostics.  Output is a candidate-level on-policy Q dataset
with 166 mean theory features.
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
from study.agents.diagnostic_distilled import DiagnosticDistilledValueAgent
from study.agents.value_features import build_feature_meta
from pyengine.utils import set_seed_everywhere


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default=str(ROOT / "experiments/new/dev10.json"))
    ap.add_argument("--student-model", default=str(ROOT / "phase7/models/ranking_pairwise_all_linear.npz"))
    ap.add_argument("--out", default=str(ROOT / "experiments/new/q_onpolicy_dev.npz"))
    ap.add_argument("--meta-out", default=str(ROOT / "experiments/new/q_onpolicy_dev_meta.json"))
    ap.add_argument("--max-pairs", type=int, default=10)
    args = ap.parse_args()
    sc = json.load(open(args.scenario, encoding="utf-8"))
    pairs = sc["pairs"][:args.max_pairs]
    base_names, _ = build_feature_meta()
    th = np.load(ROOT / "experiments/new/distill/distilled_theory_only_linear.npz", allow_pickle=True)
    sel_names = [str(x) for x in th["selected_features"]]
    feat_idx = np.asarray([base_names.index(n) for n in sel_names], dtype=np.int64)
    student = DiagnosticDistilledValueAgent(
        mode="openbook", seed=0, model_path=args.student_model, model_kind="linear",
        feature_indices=feat_idx, use_official=False, top_k=12, n_worlds=8,
        name="onpolicy_student",
    )
    opponent = AtaraxosPolicyAgent()
    env = make_eval_env(1)
    Xs, Ts, Ss, Bs, CIdx, DIds = [], [], [], [], [], []
    meta = []
    n_dec = 0
    for pair in pairs:
        pid = int(pair["pair_id"])
        a, b = pair["arr_challenger"], pair["arr_opponent"]
        for color in (0, 1):
            if color == 0:
                p0_setup, p1_setup = a, b
                agent_p0, agent_p1 = student, opponent
            else:
                p0_setup, p1_setup = b, a
                agent_p0, agent_p1 = opponent, student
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
                if ag is student and student.last_search_info:
                    info = student.last_search_info[0]
                    sv = info.get("value_score")
                    tv = info.get("teacher_value_score")
                    feats = student._diag_last_features
                    term = student._diag_last_terminal
                    if sv and tv and len(sv) >= 2 and len(tv) == len(sv) and feats is not None and len(feats) == len(sv):
                        k = len(sv)
                        base = np.asarray(info.get("base"), dtype=np.float64)
                        tv_np = np.asarray(tv, dtype=np.float64)
                        Xs.append(np.asarray(feats, dtype=np.float32))
                        Ts.append(tv_np)
                        Ss.append(np.asarray(sv, dtype=np.float64))
                        Bs.append(base)
                        CIdx.append(np.arange(k, dtype=np.int16))
                        DIds.append(np.full(k, n_dec, dtype=np.int32))
                        meta.append({
                            "decision_id": n_dec, "game_id": game_id, "pair_id": pid,
                            "color": color, "ply": plies, "k": k,
                            "student_chosen_idx": int(info.get("chosen_idx", 0)),
                            "teacher_chosen_idx": int(np.argmax(tv_np + 1e-9 * base)),
                            "has_terminal": bool(np.any(term)) if term is not None else False,
                            "candidates": info.get("candidates"),
                        })
                        n_dec += 1
                a_t = act.reshape(-1).to(dtype=torch.int32, device=env.device) if isinstance(act, torch.Tensor) else torch.as_tensor(act, dtype=torch.int32, device=env.device).reshape(-1)
                env.apply_actions(a_t)
                plies += 1
    X = np.concatenate(Xs, axis=0) if Xs else np.zeros((0, len(feat_idx)), dtype=np.float32)
    T = np.concatenate(Ts) if Ts else np.zeros(0)
    S = np.concatenate(Ss) if Ss else np.zeros(0)
    B = np.concatenate(Bs) if Bs else np.zeros(0)
    C = np.concatenate(CIdx) if CIdx else np.zeros(0, dtype=np.int16)
    D = np.concatenate(DIds) if DIds else np.zeros(0, dtype=np.int32)
    np.savez_compressed(args.out, X=X, teacher=T, student=S, base=B,
                        candidate_idx=C, decision_id=D,
                        feature_indices=feat_idx, feature_names=np.asarray(sel_names))
    json.dump({"scenario": str(args.scenario), "student_model": str(args.student_model),
               "n_decisions": n_dec, "n_candidates": int(len(T)),
               "feature_names": sel_names, "feature_indices": feat_idx.tolist(),
               "decisions": meta}, open(args.meta_out, "w"), ensure_ascii=False, indent=2)
    print("decisions", n_dec, "candidates", len(T), "features", X.shape, "->", args.out, flush=True)


if __name__ == "__main__":
    main()
