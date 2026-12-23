#!/usr/bin/env python3
"""Replay a recorded final game exactly from its JSONL record.

Checks end-to-end reproducibility: same scenario pair + same seed + same
agents reconstructed from run_eval.build_agent must reproduce the full
actions list, outcome, plies and termination reason.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "repos" / "ataraxos")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from study.arena import make_eval_env, play_game
from study.run_eval import build_agent

AGENT_TO_KEY = {
    "llm_generic": "llm_generic",
    "llm_openbook": "llm_openbook",
    "llm_heuristic_oracle": "llm_oracle",
    "random": "random",
    "greedy": "greedy",
}
OPP_TO_KEY = {"ataraxos_ema_policy": "ataraxos", "random": "random", "greedy": "greedy"}


def replay(record: dict) -> dict:
    key = AGENT_TO_KEY[record["agent"]]
    okey = OPP_TO_KEY[record["opponent"]]
    challenger, cname = build_agent(key)
    opponent, oname = build_agent(okey)
    assert cname == record["agent"], (cname, record["agent"])
    assert oname == record["opponent"], (oname, record["opponent"])

    env = make_eval_env(1)
    color = int(record["challenger_color"])
    if color == 0:
        a0, a1 = challenger, opponent
    else:
        a0, a1 = opponent, challenger

    t0 = time.time()
    rec = play_game(
        env, a0, a1,
        record["p0_setup"], record["p1_setup"],
        challenger_color=color,
        agent_name=record["agent"],
        opponent_name=record["opponent"],
        pair_id=int(record["pair_id"]),
        game_id=str(record["game_id"]),
        seed=int(record["seed"]),
        run_id=str(record["run_id"]),
    )
    dt = time.time() - t0

    same = {
        "actions": rec.actions == record["actions"],
        "n_actions": len(rec.actions) == len(record["actions"]),
        "outcome": int(rec.outcome) == int(record["outcome"]),
        "reward_pl0": float(rec.reward_pl0) == float(record["reward_pl0"]),
        "plies": int(rec.plies) == int(record["plies"]),
        "termination": rec.termination == record["termination"],
        "seed": int(rec.seed) == int(record["seed"]),
        "game_id": rec.game_id == record["game_id"],
        "error": rec.error is None,
        "all": False,
    }
    same["all"] = all(v for k, v in same.items() if k != "all")

    # first differing action (for diagnostics)
    first_diff = None
    for i, (a, b) in enumerate(zip(record["actions"], rec.actions)):
        if int(a) != int(b):
            first_diff = {"index": i, "recorded": int(a), "replayed": int(b)}
            break
    return {
        "file": record.get("_file"),
        "game_id": record["game_id"],
        "agent": record["agent"],
        "pair_id": record["pair_id"],
        "challenger_color": color,
        "seed": record["seed"],
        "recorded_plies": record["plies"],
        "replayed_plies": rec.plies,
        "replayed_wall_sec": round(dt, 1),
        "matches": same,
        "first_difference": first_diff,
        "replayed_termination": rec.termination,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", action="append", default=[], help="final result jsonl file")
    ap.add_argument("--game-id", action="append", default=[], help="game_id to replay (with --file)")
    ap.add_argument("--shortest-per-agent", action="store_true",
                    help="replay the shortest record for each of the three LLM agents")
    ap.add_argument("--json-out", default=str(ROOT / "study" / "audit_logs" / "replay_audit.json"))
    args = ap.parse_args(argv)

    to_replay = []
    if args.shortest_per_agent:
        files = sorted((ROOT / "experiments" / "results" / "final").glob("llm_*_vs_ataraxos_s*.jsonl"))
        by_agent: dict[str, dict] = {}
        for fp in files:
            for line in fp.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                if r.get("error") is not None:
                    continue
                a = r["agent"]
                if a not in by_agent or r["plies"] < by_agent[a]["plies"]:
                    r["_file"] = fp.name
                    by_agent[a] = r
        to_replay = list(by_agent.values())
    else:
        for fp in args.file:
            recs = [json.loads(x) for x in Path(fp).read_text(encoding="utf-8").splitlines() if x.strip()]
            for gid in args.game_id:
                found = [r for r in recs if r.get("game_id") == gid]
                if not found:
                    raise SystemExit(f"game_id {gid} not found in {fp}")
                for r in found:
                    r["_file"] = Path(fp).name
                    to_replay.append(r)
    if not to_replay:
        raise SystemExit("nothing to replay: use --shortest-per-agent or --file/--game-id")

    results = []
    for r in to_replay:
        print(f"[replay] {r['_file']} {r['game_id']} agent={r['agent']} plies={r['plies']} ...", flush=True)
        res = replay(r)
        results.append(res)
        print("[replay] matches:", json.dumps(res["matches"]),
              "first_diff:", res.get("first_difference"), flush=True)

    outp = Path(args.json_out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[replay] wrote", outp)
    return 0 if all(x["matches"]["all"] for x in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
