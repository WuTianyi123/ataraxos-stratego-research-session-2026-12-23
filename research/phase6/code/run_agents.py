"""Evaluate new experimental agents with the frozen arena protocol.

Usage:
  python scripts_new/run_agents.py --agent value_generic \
      --scenario experiments/new/dev10.json --out experiments/new/out.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path:
    sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))

import torch

from study.arena import (
    AtaraxosPolicyAgent,
    make_eval_env,
    run_duplicate_pairs,
)
from study.agents.heuristic import HeuristicAgent


def build_agent(key: str, top_k: int = 12, n_worlds: int = 8, distilled_model=None, distilled_kind=None):
    if key in ("generic", "openbook", "oracle"):
        return HeuristicAgent(mode=key, name=f"llm_{key}")
    if key.startswith("value_"):
        from study.agents.value_search import ValueSearchAgent
        mode = key.split("_", 1)[1]
        return ValueSearchAgent(mode=mode, seed=0, top_k=top_k, n_worlds=n_worlds, name=f"llm_value_search_{mode}")
    if key.startswith("distilled_"):
        from study.agents.distilled_value import DistilledValueSearchAgent
        mode = key.split("_", 1)[1]
        if not distilled_model:
            raise ValueError("--distilled-model is required for distilled_* agents")
        return DistilledValueSearchAgent(mode=mode, seed=0, model_path=distilled_model,
                                         model_kind=distilled_kind, top_k=top_k,
                                         n_worlds=n_worlds, name=f"llm_distilled_{mode}")
    if key == "ataraxos":
        return AtaraxosPolicyAgent()
    if key == "ataraxos_greedy":
        return AtaraxosPolicyAgent(deterministic=True)
    raise ValueError(f"unknown agent {key}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", required=True)
    ap.add_argument("--opponent", default="ataraxos")
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=None)
    ap.add_argument("--no-resume", action="store_true")
    ap.add_argument("--top-k", type=int, default=12)
    ap.add_argument("--n-worlds", type=int, default=8)
    ap.add_argument("--distilled-model", type=str, default=None)
    ap.add_argument("--distilled-kind", choices=["linear", "mlp"], default=None)
    args = ap.parse_args()

    sc = json.load(open(args.scenario, encoding="utf-8"))
    pairs = [p for p in sc["pairs"] if int(p["pair_id"]) >= args.start and
             (args.end is None or int(p["pair_id"]) < args.end)]
    chal = build_agent(args.agent, args.top_k, args.n_worlds, args.distilled_model, args.distilled_kind)
    opp = build_agent(args.opponent, args.top_k, args.n_worlds, args.distilled_model, args.distilled_kind)
    env = make_eval_env(1)
    out = Path(args.out)
    run_id = args.run_id or f"{getattr(chal, 'name', args.agent)}_vs_{getattr(opp, 'name', args.opponent)}"
    t0 = time.perf_counter()
    recs = run_duplicate_pairs(
        env, chal, opp, pairs, out, run_id=run_id,
        seed_base=int(sc["seed"]), resume=not args.no_resume, verbose=True,
    )
    print(f"[eval] done {len(recs)} records in {time.perf_counter()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
