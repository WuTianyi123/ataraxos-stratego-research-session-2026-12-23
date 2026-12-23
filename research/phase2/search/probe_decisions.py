"""Probe: SearchAgent decisions on dev-seeded states + per-act timings."""
import sys, time
from pathlib import Path
ROOT = Path("/mnt/e/project/双陆棋研究")
sys.path[:0] = [str(ROOT), str(ROOT / "repos" / "ataraxos")]

import numpy as np
import torch
from study.arena import make_eval_env, arr_pool
from study.agents.heuristic import HeuristicAgent
from study.agents.search_v2 import SearchAgent


def main():
    env = make_eval_env(1)
    pool = arr_pool()
    env.change_reset_behavior_to_random_initial_arrangement([[pool[0]], [pool[1]]])
    env.reset()
    h = HeuristicAgent(mode="generic", name="probe_h")
    s = SearchAgent(mode="generic", n_worlds=16, top_k=8, search_weight=1.0, seed=0)
    checkpoints = {5, 15, 30, 45, 60, 80, 100, 130, 160, 200}
    t0 = time.perf_counter()
    for t in range(220):
        if bool(env.current_is_terminal[0]):
            print("terminal at", t); break
        if t in checkpoints:
            ts = time.perf_counter()
            a = s.act(env)
            dt = time.perf_counter() - ts
            d = s.last_diagnostics[0]; info = d["search"]
            b = np.array(info["base"]); sd = np.array(info["search_delta"]); im = np.array(info["immediate_delta"]); lf = np.array(info["leaf_delta"]); f = np.array(info["final"])
            print("== step", t, "player", env.current_player, "nlegal", d["n_actions"], "sec", round(dt, 3), "chose", int(a[0]), "changed", info["changed"])
            print("   base   ", np.round(b, 2).tolist())
            print("   imm    ", np.round(im, 2).tolist())
            print("   leaf   ", np.round(lf, 2).tolist())
            print("   delta  ", np.round(sd, 2).tolist())
            print("   final  ", np.round(f, 2).tolist())
            print("   terms after ours:", info["n_terminal_after_ours"], "after reply:", info["n_terminal_after_reply"], "meanreplygain", round(info["mean_reply_gain"],2))
        env.apply_actions(h.act(env))
    print("total sim time", round(time.perf_counter()-t0, 1))
    print("DONE")

if __name__ == "__main__":
    main()
