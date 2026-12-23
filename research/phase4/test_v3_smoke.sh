#!/usr/bin/env bash
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
python - <<'PY'
import numpy as np, torch
from study.arena import make_eval_env
from study.agents import heuristic as H, heuristic_v2 as V2
from study.agents.heuristic_v3 import HeuristicV3Agent, score_legal_actions_v3
env=make_eval_env(1); env.reset()
st, legal, pl=H.states_from_env(env)
s=st[0]; b=H.estimate_generic_belief(s); acts=np.flatnonzero(legal[0])
base=V2.score_legal_actions_v2(s,b,acts,None,None,V2.FEATURES_V1)
v3=score_legal_actions_v3(s,b,acts,None,None,V2.FEATURES_V1,None)
print('zero-weight diff', np.max(np.abs(base-v3)), 'acts',len(acts))
v=HeuristicV2Agent=V2.HeuristicV2Agent(mode='generic',feature_preset='v1')
g=HeuristicV3Agent(mode='generic',feature_preset='v1',v3_weights={})
print('act match', int(v.act(env)[0])==int(g.act(env)[0]))
print('terms nonzero', {k:float(np.max(np.abs(x))) for k,x in score_legal_actions_v3(s,b,acts,None,None,V2.FEATURES_V1,{'miner_discipline':1.0,'bomb_hunt':0.5,'tie_aversion':0.3,'ace_risk':1.0,'flag_miner_threat':1.0},True)[1].items() if k.startswith('v3')})
print('v3 ok')
PY