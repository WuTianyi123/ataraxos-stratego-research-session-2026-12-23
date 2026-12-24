"""Replay games and record the openbook candidate count at each challenger decision."""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "repos/ataraxos"))
import torch
from study.arena import make_eval_env
from study.agents.heuristic import HeuristicAgent, states_from_env

def main(rel, out):
    agent = HeuristicAgent(mode="openbook", name="belief_probe")
    env = make_eval_env(1)
    rows = []
    for line in open(ROOT / rel, encoding="utf-8"):
        if not line.strip(): continue
        rec = json.loads(line)
        if rec.get("error"): continue
        c = int(rec["challenger_color"])
        env.change_reset_behavior_to_random_initial_arrangement([[rec["p0_setup"]],[rec["p1_setup"]]])
        env.reset()
        first_one = None
        counts = []
        for i, a in enumerate(rec["actions"]):
            acting = int(env.current_player)
            if acting == c:
                states, legal, player = states_from_env(env)
                belief, source, extra = agent._belief_for_state(states[0])
                n = int(extra.get("n_kept", -1))
                counts.append(n)
                if first_one is None and n == 1:
                    first_one = i
            env.apply_actions(torch.tensor([a], dtype=torch.int32, device=env.device))
        rows.append({"game_id": rec["game_id"], "outcome": rec["outcome"], "n_decisions": len(counts),
                     "counts": counts, "first_unique_ply": first_one,
                     "final_n": counts[-1] if counts else None})
    flat = np.array([x for r in rows for x in r["counts"] if x >= 0])
    summary = {
        "n_games": len(rows), "n_decisions": int(flat.size),
        "unique_frac": float((flat == 1).mean()) if flat.size else None,
        "le10_frac": float((flat <= 10).mean()) if flat.size else None,
        "median": float(np.median(flat)) if flat.size else None,
        "p90": float(np.percentile(flat, 90)) if flat.size else None,
        "games_reached_unique": int(sum(r["first_unique_ply"] is not None for r in rows)),
        "median_first_unique_ply": float(np.median([r["first_unique_ply"] for r in rows if r["first_unique_ply"] is not None])) if any(r["first_unique_ply"] is not None for r in rows) else None,
    }
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps({"summary": summary, "games": rows}, indent=2), encoding="utf-8")
    print(summary)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
