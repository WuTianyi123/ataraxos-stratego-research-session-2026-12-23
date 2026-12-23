#!/usr/bin/env python
"""DEV-ONLY evaluation harness for heuristic_v2 candidates (phase 2).

Uses the existing phase-1 dev scenario (experiments/scenarios/dev.json, 4 pairs =
8 games) or a phase-2 dev scenario.  NEVER point this at experiments/scenarios/final.json
(that is the phase-1 held-out set).  Same seed protocol as study.run_eval, so the
Ataraxos sampling stream is identical to phase-1 dev2 records (llm_generic dev2 baseline:
8 games, 0W-0D-8L).

Examples (inside WSL torch env):
  python phase2/patches/eval_v2_dev.py --tag v2core --weights '{"risk":0.0,"reveal":0.04}'
  python phase2/patches/eval_v2_dev.py --tag v2risk
"""
from __future__ import annotations

import argparse, json, sys, time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "repos" / "ataraxos")):
    if p not in sys.path:
        sys.path.insert(0, p)

import torch
from study.arena import (AtaraxosPolicyAgent, make_eval_env, run_duplicate_pairs)
from study.agents.heuristic_v2 import HeuristicV2Agent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default=str(ROOT / "experiments" / "scenarios" / "dev.json"))
    ap.add_argument("--out", default=None)
    ap.add_argument("--tag", default="v2")
    ap.add_argument("--mode", default="generic", choices=["generic", "openbook", "oracle"])
    ap.add_argument("--preset", default="v2")
    ap.add_argument("--features", default=None, help="JSON dict of feature overrides")
    ap.add_argument("--weights", default=None, help="JSON dict of weight overrides")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--name", default=None)
    ap.add_argument("--limit-pairs", type=int, default=None)
    args = ap.parse_args(argv)

    sc = json.loads(Path(args.scenario).read_text(encoding="utf-8"))
    pairs = list(sc["pairs"])
    if args.limit_pairs is not None:
        pairs = pairs[: args.limit_pairs]
    out = Path(args.out) if args.out else (ROOT / "phase2" / "patches" / "results" / f"dev_{args.tag}.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    feats = json.loads(args.features) if args.features else None
    wts = json.loads(args.weights) if args.weights else None
    name = args.name or f"llm_heuristic_v2_{args.mode}_{args.tag}"
    challenger = HeuristicV2Agent(mode=args.mode, seed=args.seed, features=feats,
                                  feature_preset=args.preset, weights=wts, name=name)
    opponent = AtaraxosPolicyAgent()
    env = make_eval_env(1)
    print(f"[eval_v2_dev] tag={args.tag} scenario={args.scenario} pairs={len(pairs)} "
          f"features={challenger.features} weights={challenger.weights}", flush=True)
    t0 = time.perf_counter()
    records = run_duplicate_pairs(env, challenger, opponent, pairs, out,
                                  run_id=f"dev_{args.tag}", seed_base=int(sc["seed"]),
                                  resume=False, verbose=True)
    w = sum(1 for r in records if r["outcome"] == 1)
    d = sum(1 for r in records if r["outcome"] == 0)
    l = sum(1 for r in records if r["outcome"] == -1)
    n = len(records)
    summary = {
        "tag": args.tag, "mode": args.mode, "name": name,
        "scenario": str(args.scenario), "scenario_seed": int(sc["seed"]), "n_games": n,
        "w": w, "d": d, "l": l, "score": (w + 0.5 * d) / n if n else None,
        "termination": dict(Counter(r["termination"] for r in records)),
        "outcome_by_color": {str(c): dict(Counter(r["outcome"] for r in records if r["challenger_color"] == c)) for c in (0, 1)},
        "mean_plies": sum(r["plies"] for r in records) / n if n else None,
        "mean_think_sec": sum(r["think_sec"] for r in records) / n if n else None,
        "mean_duration_sec": sum(r["duration_sec"] for r in records) / n if n else None,
        "errors": [r["error"] for r in records if r.get("error")],
        "features": challenger.features, "weights": challenger.weights,
        "features_overrides": feats, "weights_overrides": wts,
        "wall_sec": time.perf_counter() - t0,
        "out": str(out),
    }
    (out.with_suffix(out.suffix + ".summary.json")).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[eval_v2_dev] SUMMARY " + json.dumps(summary, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
