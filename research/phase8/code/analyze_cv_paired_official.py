"""Paired cluster comparison for the official-feature CV predictions."""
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

sys.path.insert(0, str(ROOT / "phase7"))
from train_ranking_models import load_all
from analyze_cv_paired import per_decision, cluster_bootstrap, cluster_signflip

OUT = ROOT / "phase8/analysis/official_cv_paired.json"
rng = np.random.default_rng(20261224)


def main():
    X, Q, base, did, decs, offsets, qrows, q_for = load_all()
    kept = [d for d in range(len(decs)) if not decs[d]["has_terminal"]]
    preds = np.load(ROOT / "phase8/analysis/ranking_official_cv_preds.npz")
    data = {name: per_decision(preds[name], kept, offsets, Q, base, decs) for name in preds.files}
    clusters = np.asarray([decs[d]["game_id"] for d in kept])
    out = {"n_decisions": len(kept), "n_games": len(set(clusters)), "comparisons": {}}
    for a, b in [("pairwise_margin", "theory"), ("pairwise_all", "theory"),
                 ("pairwise_margin", "phase7_pairwise"), ("pairwise_all", "phase7_pairwise"),
                 ("pairwise_margin", "mse_q")]:
        if a not in data or b not in data:
            continue
        ta, ra, sa, _, _ = data[a]
        tb, rb, sb, _, _ = data[b]
        out["comparisons"][f"{a}_vs_{b}"] = {
            "delta_top1": cluster_bootstrap(ta - tb, clusters),
            "delta_regret_reduction": cluster_bootstrap(rb - ra, clusters),
            "delta_selected_value": cluster_bootstrap(sa - sb, clusters),
            "top1_signflip": cluster_signflip(ta - tb, clusters),
            "regret_signflip": cluster_signflip(rb - ra, clusters),
        }
    json.dump(out, open(OUT, "w"), indent=2)
    for key, c in out["comparisons"].items():
        print(key, "dTop1", round(c["delta_top1"]["mean"], 4), c["delta_top1"]["ci"],
              "p", round(c["top1_signflip"]["p_two_sided"], 4),
              "dRegret", round(c["delta_regret_reduction"]["mean"], 5),
              c["delta_regret_reduction"]["ci"], "p", round(c["regret_signflip"]["p_two_sided"], 4))


if __name__ == "__main__":
    main()
