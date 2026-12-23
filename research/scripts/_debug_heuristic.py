import sys, time
from pathlib import Path
ROOT = Path("/mnt/e/project/双陆棋研究")
sys.path[:0] = [str(ROOT), str(ROOT/"repos"/"ataraxos")]
import torch
from study.arena import make_eval_env, arr_pool, EMA_POLICY_PATH, AtaraxosPolicyAgent
from study.agents.heuristic import HeuristicAgent
from study.agents.baselines import RandomAgent, GreedyAgent

env = make_eval_env(1)
pool = arr_pool()
print("pool", len(pool), "same?", pool[0][:20], pool[1][:20])
env.change_reset_behavior_to_random_initial_arrangement([[pool[0]], [pool[1]]])
env.reset()
for mode in ["generic", "openbook", "oracle"]:
    a = HeuristicAgent(mode=mode)
    t=time.perf_counter(); act=a.act(env); dt=time.perf_counter()-t
    ai=int(act.item()); legal=bool(env.current_legal_action_mask[0,ai].item())
    print(mode, "action", ai, "legal", legal, "sec", round(dt,4), "diag", a.last_diagnostics[0] if a.last_diagnostics else None)

# Play 30 plies generically and inspect openbook particles at each our-turn
env.change_reset_behavior_to_random_initial_arrangement([[pool[2]], [pool[3]]])
env.reset()
g = HeuristicAgent(mode="generic")
obs = HeuristicAgent(mode="openbook")
for t in range(40):
    if bool(env.current_is_terminal[0].item()): break
    pl = env.current_player
    if pl == 0:
        ag = obs
    else:
        ag = g
    tt=time.perf_counter(); a=ag.act(env); dt=time.perf_counter()-tt
    ai=int(a.item())
    if pl == 0:
        print("ply", t, "P0 openbook diag", obs.last_diagnostics[0], "t", round(dt,4))
    if t < 5 or t%5==0: print("ply",t,"player",pl,"action",ai,"think",round(dt,3))
    env.apply_actions(a)
print("terminal", bool(env.current_is_terminal[0].item()), "moves", int(env.current_num_moves[0].item()), "term", env.current_termination_reason)
print("reward", env.current_reward_pl0.tolist())