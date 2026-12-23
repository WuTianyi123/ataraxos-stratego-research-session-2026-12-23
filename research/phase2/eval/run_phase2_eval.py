"""Phase-2 evaluation runner for HeuristicV2Agent configs (dev scenarios only by default).

Usage (inside WSL, from repo root):
  export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
  python phase2/eval/run_phase2_eval.py --agent v2 --mode generic \
    --name v2_generic_default --scenario-file experiments/scenarios/final.json \
    --pair-ids 0 1 2 3 4 5 6 7 8 9 --out phase2/eval/results/screen_v2_generic.jsonl
"""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path: sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))
import torch  # noqa
from study.arena import AtaraxosPolicyAgent, make_eval_env, run_duplicate_pairs, write_manifest

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", choices=["v1", "v2", "v3"], default="v2")
    ap.add_argument("--mode", choices=["generic", "openbook", "oracle"], default="generic")
    ap.add_argument("--name", type=str, required=True)
    ap.add_argument("--scenario-file", default=str(ROOT/"experiments"/"scenarios"/"final.json"))
    ap.add_argument("--pair-ids", nargs="*", type=int, default=None)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=None)
    ap.add_argument("--out", type=str, required=True)
    ap.add_argument("--run-id", type=str, default=None)
    ap.add_argument("--preset", default="v2")
    ap.add_argument("--features", default=None, help="JSON dict of v2 feature overrides")
    ap.add_argument("--weights", default=None, help="JSON dict of weight overrides")
    ap.add_argument("--v3-weights", default=None, help="JSON dict of v3 theory-term weights")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--no-resume", action="store_true")
    args = ap.parse_args(argv)
    with open(args.scenario_file, encoding="utf-8") as f: sc = json.load(f)
    pairs = sorted(sc["pairs"], key=lambda p: int(p["pair_id"]))
    if args.pair_ids: pairs = [p for p in pairs if int(p["pair_id"]) in set(args.pair_ids)]
    elif args.end is not None: pairs = [p for p in pairs if args.start <= int(p["pair_id"]) < args.end]
    if not pairs: raise SystemExit("no pairs")
    features = json.loads(args.features) if args.features else None
    weights = json.loads(args.weights) if args.weights else None
    v3_weights = json.loads(args.v3_weights) if args.v3_weights else None
    if args.agent == "v3":
        from study.agents.heuristic_v3 import HeuristicV3Agent
        challenger = HeuristicV3Agent(mode=args.mode, seed=args.seed, feature_preset=args.preset,
                                      features=features, weights=weights, v3_weights=v3_weights, name=args.name)
    elif args.agent == "v2":
        from study.agents.heuristic_v2 import HeuristicV2Agent
        challenger = HeuristicV2Agent(mode=args.mode, seed=args.seed, feature_preset=args.preset,
                                      features=features, weights=weights, name=args.name)
    else:
        from study.agents.heuristic import HeuristicAgent
        challenger = HeuristicAgent(mode=args.mode, seed=args.seed, weights=weights, name=args.name)
    opponent = AtaraxosPolicyAgent(deterministic=False, name="ataraxos_ema_policy")
    env = make_eval_env(1)
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    rid = args.run_id or args.name
    meta = {"agent": args.name, "agent_class": args.agent, "mode": args.mode,
            "preset": args.preset, "features": features, "weights": weights, "v3_weights": v3_weights,
            "scenario_file": str(args.scenario_file), "scenario_seed": int(sc["seed"]),
            "pair_ids": [int(p["pair_id"]) for p in pairs], "out": str(out),
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "opponent": "ataraxos_ema_policy"}
    write_manifest(out.with_suffix(out.suffix + ".meta.json"), meta)
    print(f"[phase2-eval] {args.name} mode={args.mode} pairs={meta['pair_ids']}", flush=True)
    t0 = time.perf_counter()
    recs = run_duplicate_pairs(env, challenger, opponent, pairs, out, run_id=rid,
                               seed_base=int(sc["seed"]), resume=not args.no_resume, verbose=True)
    print(f"[phase2-eval] done in {time.perf_counter()-t0:.1f}s records={len(recs)}", flush=True)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())