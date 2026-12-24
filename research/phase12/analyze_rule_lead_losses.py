"""Clean (non-flag material) post-peak causes for rule lead losses."""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT/'repos'/'ataraxos'):
    if str(p) not in sys.path: sys.path.insert(0,p)
from study.arena import make_eval_env
from study.agents.search_v2 import decode_world_board_types, material_diff_from_world
from study.agents.heuristic import decode_action, states_from_env, DEFAULT_MATERIAL, FLAG
import torch
VAL=DEFAULT_MATERIAL.copy(); VAL[FLAG]=0.0
env=make_eval_env(1)
rs=[json.loads(l) for l in open('experiments/new/rule_v5_dev_base.jsonl') if l.strip()]
for rec in rs:
    c=int(rec['challenger_color']); env.change_reset_behavior_to_random_initial_arrangement([[rec['p0_setup']],[rec['p1_setup']]]); env.reset()
    diffs=[]; ev=[]
    for t,a in enumerate(rec['actions']):
        snap=env.snapshot_state(int(env.current_step)); types,colors=decode_world_board_types(snap.boards); m0=float(material_diff_from_world(types,colors,c,VAL)[0])
        acting=int(env.current_player)
        env.apply_actions(torch.tensor([int(a)],dtype=torch.int32,device=env.device))
        snap=env.snapshot_state(int(env.current_step)); types2,colors2=decode_world_board_types(snap.boards); m1=float(material_diff_from_world(types2,colors2,c,VAL)[0])
        diffs.append(m1); ev.append((t,'us' if acting==c else 'opp',m1-m0))
    if rec['outcome']==-1 and max(diffs)>=10:
        maxt=int(np.argmax(diffs)); mx=max(diffs); final=diffs[-1]
        op=sum(e[2] for e in ev if e[0]>maxt and e[2]<-.5)
        us=sum(e[2] for e in ev if e[0]>maxt and e[2]<-.5 and e[1]=='us')
        opn=sum(1 for e in ev if e[0]>maxt and e[2]<-.5 and e[1]=='opp')
        usn=sum(1 for e in ev if e[0]>maxt and e[2]<-.5 and e[1]=='us')
        print(rec['game_id'],'max',round(mx,1),'maxt',maxt,'final',round(final,1),'term',rec['termination'],'opp_after',opn,round(op,1),'us_after',usn,round(us,1))
