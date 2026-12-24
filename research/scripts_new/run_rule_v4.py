"""Evaluate interpretable rule agents on the frozen arena."""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "repos" / "ataraxos"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from study.arena import AtaraxosPolicyAgent, make_eval_env, run_duplicate_pairs
from study.agents.heuristic_v4 import HeuristicV4Agent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=None)
    ap.add_argument("--top2-delta", type=float, default=0.0)
    ap.add_argument("--top2-abs", type=float, default=0.0)
    ap.add_argument("--flag-miner", type=float, default=0.0)
    ap.add_argument("--miner-discipline", type=float, default=0.0)
    ap.add_argument("--ace-risk", type=float, default=0.0)
    ap.add_argument("--tie-aversion", type=float, default=0.0)
    ap.add_argument("--safety", type=float, default=1.0)
    ap.add_argument("--defense", type=float, default=0.5)
    ap.add_argument("--feature-preset", default="v1")
    ap.add_argument("--no-resume", action="store_true")
    args = ap.parse_args()
    sc = json.load(open(args.scenario, encoding="utf-8"))
    pairs = [p for p in sc["pairs"] if int(p["pair_id"]) >= args.start and
             (args.end is None or int(p["pair_id"]) < args.end)]
    v3 = {"flag_miner_threat": args.flag_miner, "miner_discipline": args.miner_discipline,
          "ace_risk": args.ace_risk, "tie_aversion": args.tie_aversion}
    v4 = {"top2_extra_safety": args.top2_delta, "top2_abs_exposure": args.top2_abs}
    chal = HeuristicV4Agent(mode="openbook", seed=0,
                            weights={"safety": args.safety, "defense": args.defense},
                            v3_weights=v3, v4_weights=v4,
                            feature_preset=args.feature_preset, name=args.run_id)
    opp = AtaraxosPolicyAgent()
    env = make_eval_env(1)
    t0 = time.perf_counter()
    recs = run_duplicate_pairs(env, chal, opp, pairs, args.out, run_id=args.run_id,
                               seed_base=int(sc["seed"]), resume=not args.no_resume, verbose=True)
    print(f"[eval] done {len(recs)} records in {time.perf_counter()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
