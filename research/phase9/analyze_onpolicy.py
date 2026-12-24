"""Analyze the on-policy Q diagnostic (student occupancy)."""
from __future__ import annotations
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path:
    sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))

import numpy as np

NPZ = ROOT / "experiments/new/q_onpolicy_dev.npz"
META = ROOT / "experiments/new/q_onpolicy_dev_meta.json"
THEORY = ROOT / "experiments/new/distill/distilled_theory_only_linear.npz"
OUT = ROOT / "phase9/analysis/onpolicy_diagnostic.json"


def eval_actual(chosen, meta, kept, T, base, offsets):
    """Actual choices (student) vs teacher Q."""
    top1, regret, selected, best = [], [], [], []
    for i in kept:
        s, e = int(offsets[i]), int(offsets[i + 1])
        q = T[s:e]; b = base[s:e]
        jt = int(meta[i]["teacher_chosen_idx"])
        jp = int(chosen[i])
        top1.append(int(jp == jt))
        regret.append(float(q.max() - q[jp]))
        selected.append(float(q[jp])); best.append(float(q.max()))
    return {"n": len(kept), "top1": float(np.mean(top1)),
            "mean_regret": float(np.mean(regret)), "median_regret": float(np.median(regret)),
            "regret_gt_0.01": float(np.mean(np.asarray(regret) > 0.01)),
            "mean_selected": float(np.mean(selected)), "mean_teacher_best": float(np.mean(best))}


def eval_pred(pred, meta, kept, T, base, offsets):
    top1, regret = [], []
    for i in kept:
        s, e = int(offsets[i]), int(offsets[i + 1])
        q = T[s:e]; b = base[s:e]
        jt = int(meta[i]["teacher_chosen_idx"])
        jp = int(np.argmax(pred[s:e] + 1e-9 * b))
        top1.append(int(jp == jt)); regret.append(float(q.max() - q[jp]))
    return {"n": len(kept), "top1": float(np.mean(top1)),
            "mean_regret": float(np.mean(regret)),
            "regret_gt_0.01": float(np.mean(np.asarray(regret) > 0.01))}


def main():
    d = np.load(NPZ, allow_pickle=True)
    X = d["X"].astype(np.float64); T = d["teacher"].astype(np.float64)
    S = d["student"].astype(np.float64); base = d["base"].astype(np.float64)
    did = d["decision_id"].astype(np.int64)
    meta = json.load(open(META, encoding="utf-8"))
    decs = meta["decisions"]
    n = len(decs)
    counts = np.bincount(did, minlength=n); offsets = np.concatenate([[0], np.cumsum(counts)])
    kept = [i for i, m in enumerate(decs) if not m["has_terminal"]]
    # student actual choice
    student_chosen = [m["student_chosen_idx"] for m in decs]
    out = {"n_decisions": len(decs), "n_candidates": int(len(T)), "n_kept": len(kept),
           "feature_names": meta["feature_names"]}
    out["student_actual"] = eval_actual(student_chosen, decs, kept, T, base, offsets)
    # theory model on the same on-policy features
    th = np.load(THEORY, allow_pickle=True)
    names = [str(x) for x in meta["feature_names"]]
    full_names = [str(x) for x in th["feature_names"]]
    idx = np.asarray([full_names.index(x) for x in names], dtype=np.int64)
    coef = th["coef"][idx].astype(np.float64); mean = th["mean"][idx].astype(np.float64)
    std = np.where(th["std"][idx] > 1e-8, th["std"][idx], 1.0)
    intc = float(np.asarray(th["intercept"]).reshape(-1)[0])
    theory_our = 1.0 - np.clip((X - mean) / std @ coef + intc, 0.0, 1.0)
    out["theory_on_student_occupancy"] = eval_pred(theory_our, decs, kept, T, base, offsets)
    # student's own candidate scores (actual chosen should be argmax; diagnostic)
    out["student_scores_argmax"] = eval_pred(S, decs, kept, T, base, offsets)
    # teacher margins on the student's states
    tm = []
    for i in kept:
        s, e = int(offsets[i]), int(offsets[i + 1])
        q = T[s:e]; jt = int(decs[i]["teacher_chosen_idx"])
        tm.append(float(q[jt] - np.max(np.delete(q, jt))) if len(q) > 1 else np.nan)
    tm = np.asarray(tm)
    out["teacher_margin_on_student_occupancy"] = {
        "median": float(np.median(tm)), "mean": float(np.mean(tm)),
        "lt_0.01": float(np.mean(tm < 0.01)), "lt_0.05": float(np.mean(tm < 0.05)),
    }
    json.dump(out, open(OUT, "w"), indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
