import sys
from pathlib import Path
ROOT=Path("/mnt/e/project/双陆棋研究"); sys.path[:0]=[str(ROOT), str(ROOT/"repos"/"ataraxos")]
from study.arena import make_eval_env, arr_pool
from study.agents.heuristic import HeuristicAgent, states_from_env, _as_numpy
from study.agents.oracle import read_truth_board
import numpy as np
env=make_eval_env(1); pool=arr_pool()
env.change_reset_behavior_to_random_initial_arrangement([[pool[0]],[pool[1]]]); env.reset()
agent=HeuristicAgent(mode="oracle")
states, legal, player = states_from_env(env)
truth=read_truth_board(env)
pt = truth.piece_type[0].copy()
if player==1: pt=pt[::-1]
st=states[0]
hidden=np.flatnonzero(st.opp_hidden)
print("hidden", len(hidden), "true types", np.unique(pt[hidden], return_counts=True))
oracle_truth=agent._read_oracle_truth(env, player, 1)[0]
print("oracle truth matches visible truth:", np.array_equal(oracle_truth[hidden], pt[hidden]), "unique", np.unique(oracle_truth[hidden], return_counts=True))
print("oracle support type counts:", np.bincount(oracle_truth[hidden], minlength=12))
print("unknown_counts", st.unknown_counts)
# after some moves compare again
for t in range(20):
    a=HeuristicAgent(mode="generic").act(env) if t%2==0 else HeuristicAgent(mode="generic").act(env)
    env.apply_actions(a)
states,legal,player=states_from_env(env); truth=read_truth_board(env); pt=truth.piece_type[0].copy();
if player==1: pt=pt[::-1]
st=states[0]; hidden=np.flatnonzero(st.opp_hidden); ot=agent._read_oracle_truth(env,player,1)[0]
print("t",t,"player",player,"hidden",len(hidden),"match",np.array_equal(ot[hidden],pt[hidden]), "true counts",np.bincount(pt[hidden],minlength=12).tolist())