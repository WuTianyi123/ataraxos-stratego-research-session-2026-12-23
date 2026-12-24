"""Analyze terminal flag captures: material context, attacker type, ply."""
from __future__ import annotations
import json, sys
from collections import Counter
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT/'repos'/'ataraxos'):
    if str(p) not in sys.path: sys.path.insert(0,p)
from study.arena import make_eval_env
from study.agents.search_v2 import decode_world_board_types, material_diff_from_world
from study.agents.heuristic import PIECE_NAMES, decode_action, states_from_env, DEFAULT_MATERIAL
import torch
from phase12.analyze_loss_etiology import typname
FILES={
 'rule_v1_safety1_def05':'experiments/new/rule_v5_dev_base.jsonl',
 'phase9_linear':'phase9/results/holdout_ranking_onpolicy_finetune.jsonl',
 'teacher_value':'experiments/new/holdout_value_openbook.jsonl',
}
env=make_eval_env(1)
for name,path in FILES.items():
    rs=[json.loads(l) for l in open(path) if l.strip()]
    wins=[]; losses=[];
    for rec in rs:
        if rec['termination']!='flag_capture': continue
        c=int(rec['challenger_color']); env.change_reset_behavior_to_random_initial_arrangement([[rec['p0_setup']],[rec['p1_setup']]]); env.reset()
        mat=0.0; attacker=None; target_type=None; attachidden=False
        for i,a in enumerate(rec['actions']):
            states,_,_=states_from_env(env); st=states[0]
            src,dst=decode_action(int(a)); attacker=int(st.own[src]); target_type=int(st.opp_vis[dst]); th=bool(st.opp_hidden[dst])
            if target_type<0 and th:
                snap=env.snapshot_state(int(env.current_step)); types,_=decode_world_board_types(snap.boards); target_type=int(types[0][dst])
            acting=int(env.current_player)
            snap=env.snapshot_state(int(env.current_step)); types,colors=decode_world_board_types(snap.boards); m0=float(material_diff_from_world(types,colors,c,DEFAULT_MATERIAL)[0])
            env.apply_actions(torch.tensor([int(a)],dtype=torch.int32,device=env.device))
            mat=m0
            if i==len(rec['actions'])-1:
                actor='us' if acting==c else 'opp'
                if actor=='us': wins.append({'ply':i,'mat_before':m0,'attacker':typname(attacker),'target_hidden':th})
                else: losses.append({'ply':i,'mat_before':m0,'attacker':typname(attacker),'target_hidden':th})
    print('\n###',name,'flag wins',len(wins),'flag losses',len(losses))
    for label,es in [('win',wins),('loss',losses)]:
        if not es: continue
        vals=[e['mat_before'] for e in es]
        print(label,'n',len(es),'material<0',sum(v<0 for v in vals),'material>=0',sum(v>=0 for v in vals),
              'median',round(float(np.median(vals)),1),'min',round(min(vals),1),'max',round(max(vals),1),
              'median_ply',float(np.median([e['ply'] for e in es])))
        print('  attackers',Counter(e['attacker'] for e in es),'target_hidden',Counter(e['target_hidden'] for e in es))
