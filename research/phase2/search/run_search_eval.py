"""Run a SearchAgent in the existing arena (phase-2 prototype; dev scenarios only).

Usage (inside WSL, from the repo root):
  source phase2/search/_wsl_env.sh
  python phase2/search/run_search_eval.py --mode generic --pairs 0 --out phase2/search/results/dev_search_generic_p0.jsonl

It reuses study.arena.run_duplicate_pairs (same JSONL schema / seed derivation
as study.run_eval) and the official Ataraxos EMA policy opponent.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path:
    sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))

import torch  # noqa: E402

from study.arena import (  # noqa: E402
    AtaraxosPolicyAgent, make_eval_env, run_duplicate_pairs, write_manifest,
)
from study.agents.heuristic import HeuristicAgent  # noqa: E402
from study.agents.search_v2 import SearchAgent  # noqa: E402


def build_challenger(args):
    if args.agent == "heuristic":
        return HeuristicAgent(mode=args.mode, name=f"llm_{args.mode}" if args.mode != "oracle" else args.oracle_name)
    kw = dict(n_worlds=args.n_worlds, top_k=args.top_k,
              search_weight=args.search_weight, terminal_value=args.terminal_value,
              seed=args.seed)
    if args.name:
        kw["name"] = args.name
    return SearchAgent(mode=args.mode, **kw)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", choices=["search", "heuristic"], default="search")
    ap.add_argument("--mode", choices=["generic", "openbook", "oracle"], default="generic")
    ap.add_argument("--opponent", choices=["ataraxos", "random", "greedy", "heuristic"], default="ataraxos")
    ap.add_argument("--opponent-mode", choices=["generic", "openbook", "oracle"], default="generic")
    ap.add_argument("--scenario-file", default=str(ROOT / "experiments" / "scenarios" / "dev.json"))
    ap.add_argument("--pairs", type=int, nargs="*", default=None, help="pair ids to play (default: all in scenario)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--n-worlds", type=int, default=16)
    ap.add_argument("--top-k", type=int, default=8)
    ap.add_argument("--search-weight", type=float, default=1.0)
    ap.add_argument("--terminal-value", type=float, default=100.0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--name", default=None)
    ap.add_argument("--oracle-name", default="llm_heuristic_oracle")
    ap.add_argument("--no-resume", action="store_true")
    args = ap.parse_args(argv)

    with open(args.scenario_file, "r", encoding="utf-8") as f:
        sc = json.load(f)
    pairs = list(sc["pairs"])
    if args.pairs:
        sel = set(int(x) for x in args.pairs)
        pairs = [p for p in pairs if int(p["pair_id"]) in sel]
    pairs = sorted(pairs, key=lambda p: int(p["pair_id"]))
    if not pairs:
        print("no pairs selected", file=sys.stderr)
        return 2

    challenger = build_challenger(args)
    if args.opponent == "ataraxos":
        opponent = AtaraxosPolicyAgent(deterministic=False, name="ataraxos_ema_policy")
    elif args.opponent == "random":
        from study.agents.baselines import RandomAgent
        opponent = RandomAgent(name="random")
    elif args.opponent == "heuristic":
        opponent = HeuristicAgent(mode=args.opponent_mode, name=f"llm_{args.opponent_mode}")
    else:
        from study.agents.baselines import GreedyAgent
        opponent = GreedyAgent(name="greedy")
    cname = getattr(challenger, "name", args.agent)
    oname = getattr(opponent, "name", args.opponent)
    run_id = args.run_id or f"{cname}_vs_{oname}"
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_manifest(out.with_suffix(out.suffix + ".meta.json"), {
        "run_id": run_id, "agent": cname, "opponent": oname,
        "scenario_file": str(args.scenario_file),
        "scenario_seed": int(sc["seed"]),
        "pairs": [int(p["pair_id"]) for p in pairs],
        "search": {"n_worlds": args.n_worlds, "top_k": args.top_k,
                   "search_weight": args.search_weight, "terminal_value": args.terminal_value,
                   "seed": args.seed, "mode": args.mode},
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    })
    print(f"[search-eval] run_id={run_id} agent={cname} opponent={oname} pairs={[int(p['pair_id']) for p in pairs]}", flush=True)
    env = make_eval_env(1)
    t0 = time.perf_counter()
    recs = run_duplicate_pairs(
        env, challenger, opponent, pairs, out,
        run_id=run_id, seed_base=int(sc["seed"]), resume=not args.no_resume, verbose=True,
    )
    print(f"[search-eval] done in {time.perf_counter()-t0:.1f}s; records={len(recs)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
