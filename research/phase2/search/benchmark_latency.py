"""Benchmark act() latency: HeuristicAgent v1 vs SearchAgent (B=1)."""
import sys, time, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "repos" / "ataraxos")]
import numpy as np, torch
from study.arena import make_eval_env, arr_pool
from study.agents.heuristic import HeuristicAgent
from study.agents.search_v2 import SearchAgent

def main(n_worlds=16, top_k=8, n_bench=30):
    env = make_eval_env(1); pool = arr_pool()
    env.change_reset_behavior_to_random_initial_arrangement([[pool[0]], [pool[1]]]); env.reset()
    h = HeuristicAgent(mode="generic"); s = SearchAgent(mode="generic", n_worlds=n_worlds, top_k=top_k, seed=0)
    for _ in range(20): env.apply_actions(h.act(env))
    t0 = time.perf_counter(); s.act(env); first = time.perf_counter() - t0
    hv = []; sv = []
    for _ in range(n_bench):
        if bool(env.current_is_terminal[0]): break
        t0 = time.perf_counter(); ha = h.act(env); hv.append(time.perf_counter() - t0)
        t0 = time.perf_counter(); sa = s.act(env); sv.append(time.perf_counter() - t0)
        env.apply_actions(ha)
    hv = np.array(hv); sv = np.array(sv)
    res = {
        "n_worlds": n_worlds, "top_k": top_k, "n_bench": len(sv),
        "first_search_act_sec": first,
        "heuristic_mean_sec": float(hv.mean()), "heuristic_p50": float(np.median(hv)), "heuristic_p95": float(np.percentile(hv, 95)),
        "search_mean_sec": float(sv.mean()), "search_p50": float(np.median(sv)), "search_p95": float(np.percentile(sv, 95)), "search_max": float(sv.max()),
        "gpu_alloc_gb": float(torch.cuda.memory_allocated() / 1e9),
    }
    print(json.dumps(res, indent=2))
    return res

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--n-worlds", type=int, default=16); ap.add_argument("--top-k", type=int, default=8); ap.add_argument("--out", default=None)
    a = ap.parse_args(); r = main(a.n_worlds, a.top_k)
    if a.out: Path(a.out).write_text(json.dumps(r, indent=2))
