import sys, time
from pathlib import Path
ROOT = Path("/mnt/e/project/双陆棋研究")
sys.path[:0] = [str(ROOT), str(ROOT/"repos"/"ataraxos")]
from study.arena import make_eval_env, make_pairs, run_duplicate_pairs, AtaraxosPolicyAgent
from study.agents.heuristic import HeuristicAgent

def main():
    env = make_eval_env(1)
    ch = HeuristicAgent(mode="generic", seed=0)
    opp = AtaraxosPolicyAgent()
    pairs = make_pairs(1, seed=12345)
    recs = run_duplicate_pairs(env, ch, opp, pairs, "experiments/results/dev_generic_vs_ataraxos.jsonl", run_id="dev_generic", seed_base=12345, resume=False, verbose=True)
    for r in recs: print({k:r[k] for k in ("pair_id","challenger_color","outcome","plies","termination","duration_sec","think_sec","error")})
if __name__ == "__main__": main()