"""Phase-5 result summaries and paired statistics.

Usage:
  python phase5/analyze_results.py --out phase5/analysis/summary.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np

from study.stats import (
    cluster_bootstrap_score_ci,
    compare_paired_scores,
    holm_bonferroni,
    outcome_summary,
)


def load(path):
    recs = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    return [r for r in recs if not r.get("error")]


def pair_scores(recs):
    d = defaultdict(list)
    for r in recs:
        d[int(r["pair_id"])].append((r["outcome"] + 1) / 2.0)
    return {k: float(np.mean(v)) for k, v in d.items()}


def summarize(recs):
    outcomes = [r["outcome"] for r in recs]
    s = outcome_summary(outcomes)
    ci = cluster_bootstrap_score_ci(outcomes, [r["pair_id"] for r in recs], seed=0)
    s.update({
        "n_pairs": len({r["pair_id"] for r in recs}),
        "boot_low": ci["ci_low"], "boot_high": ci["ci_high"],
        "terminations": dict(sorted((str(k), sum(r["termination"] == k for r in recs))
                                    for k in {r["termination"] for r in recs})),
        "mean_plies": float(np.mean([r["plies"] for r in recs])),
        "mean_think_sec": float(np.mean([r.get("think_sec", 0.0) for r in recs])),
    })
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "phase5/analysis/summary.json"))
    args = ap.parse_args()

    sets = {
        "dev10": {
            "generic": "experiments/new/dev10_generic.jsonl",
            "openbook": "experiments/new/dev10_openbook.jsonl",
            "value_generic": "experiments/new/dev10_value_generic.jsonl",
            "value_openbook": "experiments/new/dev10_value_openbook.jsonl",
            "policy_mirror": "experiments/new/dev10_policy_mirror.jsonl",
        },
        "holdout30": {
            "generic": "experiments/new/holdout_generic.jsonl",
            "openbook": "experiments/new/holdout_openbook.jsonl",
            "value_generic": "experiments/new/holdout_value_generic.jsonl",
            "value_openbook": "experiments/new/holdout_value_openbook.jsonl",
            "policy_mirror": "experiments/new/holdout_ataraxos.jsonl",
            "pure_miner03": "experiments/new/holdout_pure_miner03.jsonl",
            "pure_safety1_def05": "experiments/new/holdout_pure_safety1_def05.jsonl",
        },
    }
    out = {"sets": {}}
    for sname, files in sets.items():
        data = {}
        for name, f in files.items():
            p = ROOT / f
            if p.exists():
                data[name] = load(p)
        res = {"conditions": {}, "comparisons": {}}
        for name, recs in data.items():
            res["conditions"][name] = summarize(recs)
        # primary and exploratory paired comparisons
        comparisons = [
            ("value_openbook", "openbook"),
            ("value_openbook", "generic"),
            ("openbook", "generic"),
            ("value_generic", "generic"),
            ("value_openbook", "value_generic"),
            ("value_openbook", "policy_mirror"),
            ("pure_miner03", "openbook"),
            ("pure_safety1_def05", "openbook"),
        ]
        for a, b in comparisons:
            if a in data and b in data:
                ps_a = pair_scores(data[a])
                ps_b = pair_scores(data[b])
                common = set(ps_a) & set(ps_b)
                # Restrict to shared pairs only.
                c = compare_paired_scores({k: ps_a[k] for k in common},
                                          {k: ps_b[k] for k in common})
                res["comparisons"][f"{a}_minus_{b}"] = c
        if comparisons:
            pvals = []
            labels = []
            for a, b in comparisons:
                key = f"{a}_minus_{b}"
                if key in res["comparisons"]:
                    pvals.append(res["comparisons"][key]["permutation"]["p_two_sided"])
                    labels.append(key)
            if pvals:
                adj = holm_bonferroni(pvals)
                for key, q in zip(labels, adj):
                    res["comparisons"][key]["holm_p"] = float(q)
        out["sets"][sname] = res
    outp = Path(args.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    # console table
    for sname, res in out["sets"].items():
        print("==", sname)
        for name, s in res["conditions"].items():
            print(f"{name:22s} n={s['n']:3d} W-D-L={s['wins']}-{s['draws']}-{s['losses']} "
                  f"score={s['score']:.3f} boot=[{s['boot_low']:.3f},{s['boot_high']:.3f}]")
        for key, c in res["comparisons"].items():
            print(f"  {key:36s} delta={c['delta']:+.3f} "
                  f"boot=[{c['bootstrap']['ci_low']:+.3f},{c['bootstrap']['ci_high']:+.3f}] "
                  f"p={c['permutation']['p_two_sided']:.4g}"
                  + (f" holm={c.get('holm_p'):.4g}" if 'holm_p' in c else ""))
    print("wrote", outp)


if __name__ == "__main__":
    main()
