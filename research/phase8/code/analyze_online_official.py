"""Statistics for the official-feature online holdout run."""
from __future__ import annotations
import json, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path:
    sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))

import numpy as np
from study.stats import compare_paired_scores, cluster_bootstrap_score_ci, outcome_summary

RES = ROOT / "experiments/new/holdout_ranked_official_pairwise_margin.jsonl"
OUT = ROOT / "phase8/analysis/online_official_pairwise_margin.json"


def load(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def pair_scores(recs):
    d = defaultdict(list)
    for r in recs:
        d[int(r["pair_id"])].append((r["outcome"] + 1) / 2)
    return {k: float(np.mean(v)) for k, v in d.items()}


def main():
    recs = load(RES)
    out = {"n_records": len(recs), "score": outcome_summary([r["outcome"] for r in recs])}
    ci = cluster_bootstrap_score_ci([r["outcome"] for r in recs], [r["pair_id"] for r in recs], seed=0)
    out["score"].update({"boot_low": ci["ci_low"], "boot_high": ci["ci_high"],
                         "n_pairs": len({r["pair_id"] for r in recs})})
    base = pair_scores(recs)
    for name, path in {
        "theory": ROOT / "experiments/new/holdout_distilled_theory.jsonl",
        "openbook": ROOT / "experiments/new/holdout_openbook.jsonl",
        "value_teacher": ROOT / "experiments/new/holdout_value_openbook.jsonl",
        "policy_mirror": ROOT / "experiments/new/holdout_ataraxos.jsonl",
        "phase7_pairwise": ROOT / "experiments/new/holdout_ranked_pairwise_all.jsonl",
    }.items():
        if not path.exists():
            continue
        other = pair_scores(load(path))
        common = set(base) & set(other)
        c = compare_paired_scores({k: base[k] for k in common},
                                  {k: other[k] for k in common}, n_perm=20000, seed=0)
        out[f"vs_{name}"] = c
    json.dump(out, open(OUT, "w"), indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
