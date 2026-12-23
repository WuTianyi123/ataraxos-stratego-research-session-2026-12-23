"""Replay a SearchAgent JSONL record and compare its actions to the v1 argmax."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "repos" / "ataraxos")]
import numpy as np, torch
from study.arena import make_eval_env
from study.agents.heuristic import HeuristicAgent, states_from_env, effective_values, estimate_generic_belief, score_legal_actions


def analyze(path):
    env = make_eval_env(1)
    h = HeuristicAgent(mode="generic")
    for line in open(path):
        rec = json.loads(line)
        if rec.get("error"):
            print("ERR", rec["game_id"], rec["error"]); continue
        env.change_reset_behavior_to_random_initial_arrangement([[rec["p0_setup"]], [rec["p1_setup"]]])
        env.reset()
        changed = same = 0
        for t, a in enumerate(rec["actions"]):
            mover_is_challenger = int(env.current_player) == int(rec["challenger_color"])
            if mover_is_challenger:
                states, legal, player = states_from_env(env)
                st = states[0]; belief = estimate_generic_belief(st)
                acts = np.flatnonzero(legal[0]); vals = effective_values(st, h.values)
                base = score_legal_actions(st, belief, acts, vals, h.weights)
                v1a = int(acts[int(np.argmax(base))])
                if v1a == int(a): same += 1
                else: changed += 1
            env.apply_actions(torch.tensor([int(a)], dtype=torch.int32, device=env.device))
        print(rec["game_id"], "outcome", rec["outcome"], "plies", rec["plies"], "term", rec["termination"],
              "challenger decisions", same+changed, "same-as-v1", same, "changed", changed)


if __name__ == "__main__":
    for p in sys.argv[1:]: analyze(p)
