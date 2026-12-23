"""CLI for the local LLM-authored Stratego vs Ataraxos evaluation.

Examples (run inside WSL; see scripts/run_*.sh for environment setup):
  python -m study.run_eval make-scenarios --pairs 30 --seed 12345 \
      --out experiments/scenarios/dev.json
  python -m study.run_eval run --agent llm_generic --opponent ataraxos \
      --scenario-file experiments/scenarios/dev.json \
      --out experiments/results/dev_generic.jsonl --run-id dev_generic
"""
from __future__ import annotations

import argparse
import json
import secrets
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
    AtaraxosPolicyAgent, arr_pool, make_eval_env, make_pairs, run_duplicate_pairs, write_manifest,
)
from study.agents.baselines import GreedyAgent, RandomAgent
from study.agents.oracle import OracleAgent
from study.agents.heuristic import HeuristicAgent


def build_agent(key: str, *, oracle_name: str = "llm_heuristic_oracle"):
    """Construct an agent by short key and return (agent, canonical_name)."""
    if key == "ataraxos":
        return AtaraxosPolicyAgent(deterministic=False, name="ataraxos_ema_policy"), "ataraxos_ema_policy"
    if key == "ataraxos_greedy":
        return AtaraxosPolicyAgent(deterministic=True, name="ataraxos_ema_greedy"), "ataraxos_ema_greedy"
    if key == "random":
        a = RandomAgent(name="random")
        return a, a.name
    if key == "greedy":
        a = GreedyAgent(name="greedy")
        return a, a.name
    if key in ("llm_generic", "llm_openbook", "llm_oracle"):
        mode = key.split("_", 1)[1]
        a = HeuristicAgent(mode=mode)
        if mode == "oracle":
            a.name = oracle_name
        else:
            a.name = key
        return a, a.name
    if key == "oracle_greedy":
        a = OracleAgent(name="oracle_greedy")
        return a, a.name
    raise ValueError(f"unknown agent key: {key}")


def cmd_make_scenarios(args) -> int:
    seed = args.seed if args.seed is not None else secrets.randbits(64)
    if args.seed_file is not None:
        # Never overwrite or leak carelessly; this is only for reproducibility of a finished run.
        pass
    pairs = make_pairs(args.pairs, seed)
    payload = {
        "schema": "strategro-study-scenarios-v1",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "seed": int(seed),
        "n_pairs": int(args.pairs),
        "arrangement_pool": "repos/ataraxos/pretrained/final_run/ema_arrangements42400.pkl",
        "pairs": pairs,
    }
    out = Path(args.out)
    write_manifest(out, payload)
    print(f"wrote {out} with {len(pairs)} pairs; seed={seed}")
    return 0


def cmd_run(args) -> int:
    with open(args.scenario_file, "r", encoding="utf-8") as f:
        sc = json.load(f)
    pairs = list(sc["pairs"])
    if args.start:
        pairs = [p for p in pairs if int(p["pair_id"]) >= args.start]
    if args.end is not None:
        pairs = [p for p in pairs if int(p["pair_id"]) < args.end]
    pairs = sorted(pairs, key=lambda p: int(p["pair_id"]))
    if not pairs:
        print("no pairs selected", file=sys.stderr)
        return 2
    challenger, cname = build_agent(args.agent)
    if args.opponent == "ataraxos":
        opponent, oname = build_agent("ataraxos")
    else:
        opponent, oname = build_agent(args.opponent)
    env = make_eval_env(1)
    out = Path(args.out)
    run_id = args.run_id or f"{cname}_vs_{oname}"
    manifest = {
        "run_id": run_id,
        "agent": cname,
        "opponent": oname,
        "scenario_file": str(args.scenario_file),
        "scenario_seed": int(sc["seed"]),
        "pairs_requested": [int(p["pair_id"]) for p in pairs],
        "out": str(out),
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "host": "WSL2 Debian, RTX 2060 6GB, torch 2.4.1+cu124",
        "note": "sequential single-env protocol; Ataraxos EMA policy-only (no search)",
    }
    meta_path = out.with_suffix(out.suffix + ".meta.json") if out.suffix else out.with_suffix(".meta.json")
    write_manifest(meta_path, manifest)
    print(f"[run_eval] run_id={run_id} agent={cname} opponent={oname} pairs={len(pairs)}", flush=True)
    t0 = time.perf_counter()
    records = run_duplicate_pairs(
        env, challenger, opponent, pairs, out,
        run_id=run_id, seed_base=int(sc["seed"]), resume=not args.no_resume, verbose=True,
    )
    print(f"[run_eval] done in {time.perf_counter()-t0:.1f}s; total records in memory={len(records)}", flush=True)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Stratego local evaluation CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    ms = sub.add_parser("make-scenarios")
    ms.add_argument("--pairs", type=int, required=True)
    ms.add_argument("--seed", type=int, default=None)
    ms.add_argument("--seed-file", type=str, default=None, help="optional file containing seed (unused placeholder)")
    ms.add_argument("--out", type=str, required=True)
    ms.set_defaults(func=cmd_make_scenarios)

    rr = sub.add_parser("run")
    rr.add_argument("--agent", choices=["llm_generic", "llm_openbook", "llm_oracle", "oracle_greedy", "random", "greedy", "ataraxos"], required=True)
    rr.add_argument("--opponent", choices=["ataraxos", "random", "greedy"], default="ataraxos")
    rr.add_argument("--scenario-file", type=str, required=True)
    rr.add_argument("--out", type=str, required=True)
    rr.add_argument("--run-id", type=str, default=None)
    rr.add_argument("--start", type=int, default=0)
    rr.add_argument("--end", type=int, default=None)
    rr.add_argument("--no-resume", action="store_true")
    rr.set_defaults(func=cmd_run)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())