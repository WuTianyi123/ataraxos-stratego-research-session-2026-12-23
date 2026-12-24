"""Paired, game-clustered comparison of CV ranking models on the same decisions."""
from __future__ import annotations
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path:
    sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))

import numpy as np

from study.agents.diagnostic_value import DiagnosticValueAgent  # noqa: F401  (module import only)

sys.path.insert(0, str(ROOT / "phase7"))
from train_ranking_models import load_all

OUT = ROOT / "phase7/analysis/ranking_cv_paired.json"
rng = np.random.default_rng(20261224)


def per_decision(pred, kept, offsets, Q, base, decs):
    top1, regret, selected, teacher_best, base_best = [], [], [], [], []
    for d in kept:
        s, e = int(offsets[d]), int(offsets[d + 1])
        p = np.clip(pred[s:e], 0.0, 1.0)
        b = base[s:e]
        q = Q[s:e]
        jt = int(decs[d]["chosen_idx"])
        jp = int(np.argmax(p + 1e-9 * b))
        top1.append(int(jp == jt))
        regret.append(float(q.max() - q[jp]))
        selected.append(float(q[jp]))
        teacher_best.append(float(q.max()))
        base_best.append(float(q[np.argmax(b)]))
    return (np.asarray(top1, float), np.asarray(regret, float),
            np.asarray(selected, float), np.asarray(teacher_best, float),
            np.asarray(base_best, float))


def cluster_bootstrap(delta, clusters, n_boot=20000):
    uniq = sorted(set(clusters))
    groups = {c: np.flatnonzero(clusters == c) for c in uniq}
    obs = float(np.mean(delta))
    boots = []
    for _ in range(n_boot):
        pick = rng.integers(0, len(uniq), len(uniq))
        idx = np.concatenate([groups[uniq[i]] for i in pick])
        boots.append(float(np.mean(delta[idx])))
    boots = np.asarray(boots)
    return {"mean": obs, "ci": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))]}


def cluster_signflip(delta, clusters, n_perm=20000):
    # flip whole clusters' contribution to the total; preserve cluster sizes
    uniq = sorted(set(clusters))
    totals = np.asarray([delta[clusters == c].sum() for c in uniq], float)
    obs = abs(float(totals.sum()))
    null = []
    for _ in range(n_perm):
        signs = rng.choice([-1.0, 1.0], len(uniq))
        null.append(abs(float((totals * signs).sum())))
    null = np.asarray(null)
    return {"p_two_sided": float(np.mean(null >= obs - 1e-15)), "n_clusters": len(uniq)}


def main():
    X, Q, base, did, decs, offsets, qrows, q_for = load_all()
    kept = [d for d in range(len(decs)) if not decs[d]["has_terminal"]]
    preds = np.load(ROOT / "phase7/analysis/ranking_cv_preds.npz")
    data = {}
    for name in preds.files:
        data[name] = per_decision(preds[name], kept, offsets, Q, base, decs)
    clusters = np.asarray([decs[d]["game_id"] for d in kept])
    out = {"n_decisions": len(kept), "n_games": len(set(clusters)), "comparisons": {},
           "per_model": {}}
    for name, (top1, regret, selected, tv, bv) in data.items():
        out["per_model"][name] = {
            "top1": float(top1.mean()), "mean_regret": float(regret.mean()),
            "mean_selected": float(selected.mean()), "mean_teacher_best": float(tv.mean()),
            "mean_base": float(bv.mean()),
            "captured": float((selected.mean() - bv.mean()) / (tv.mean() - bv.mean())),
        }
    pairs = [
        ("pairwise_all", "theory"),
        ("pairwise_all", "mse_q"),
        ("pairwise_all", "pairwise_margin"),
        ("pairwise_all", "pairwise_top"),
        ("pairwise_all", "listnet"),
        ("pairwise_all", "top1"),
        ("pairwise_all", "mlp"),
        ("mse_q", "theory"),
    ]
    for a, b in pairs:
        ta, ra, sa, _, _ = data[a]
        tb, rb, sb, _, _ = data[b]
        key = f"{a}_vs_{b}"
        out["comparisons"][key] = {
            "delta_top1": cluster_bootstrap(ta - tb, clusters),
            "delta_regret_reduction": cluster_bootstrap(rb - ra, clusters),
            "delta_selected_value": cluster_bootstrap(sa - sb, clusters),
            "top1_signflip": cluster_signflip(ta - tb, clusters),
            "regret_signflip": cluster_signflip(rb - ra, clusters),
        }
    json.dump(out, open(OUT, "w"), indent=2)
    for key, c in out["comparisons"].items():
        print(key,
              "dTop1", round(c["delta_top1"]["mean"], 4), c["delta_top1"]["ci"],
              "p", round(c["top1_signflip"]["p_two_sided"], 4),
              "dRegret", round(c["delta_regret_reduction"]["mean"], 5), c["delta_regret_reduction"]["ci"],
              "p", round(c["regret_signflip"]["p_two_sided"], 4))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
