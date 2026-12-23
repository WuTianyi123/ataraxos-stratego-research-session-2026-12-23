import sys, time
from pathlib import Path
ROOT = Path("/mnt/e/project/双陆棋研究")
sys.path[:0] = [str(ROOT), str(ROOT/"repos"/"ataraxos")]
import torch
from study.arena import make_eval_env, arr_pool
from study.agents.heuristic import HeuristicAgent
env=make_eval_env(1); pool=arr_pool()
env.change_reset_behavior_to_random_initial_arrangement([[pool[5]],[pool[6]]]); env.reset()
oracle=HeuristicAgent(mode="oracle"); gen=HeuristicAgent(mode="generic")
for i in range(15):
    ag = oracle if i%2==0 else gen
    t=time.perf_counter(); a=ag.act(env); dt=time.perf_counter()-t
    print(i, "oracle" if i%2==0 else "gen", round(dt,4), "action", int(a.item()))
    env.apply_actions(a)
print("max cuda MB", torch.cuda.max_memory_allocated()/2**20)