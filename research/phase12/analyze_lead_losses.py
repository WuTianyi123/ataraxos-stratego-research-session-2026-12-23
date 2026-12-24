"""What happens after a material lead is lost?"""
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
FILES={
 'rule':'experiments/new/rule_v5_dev_base.jsonl',
 'phase9':'phase9/results/holdout_ranking_onpolicy_finetune.jsonl',
 'teacher':'experiments/new/holdout_value_openbook.jsonl',
}
env=make_eval_env(1)
for name,path in FILES.items():
    rs=[json.loads(l) for l in open(path) if l.strip()]
    rows=[]
    for rec in rs:
        c=int(rec['challenger_color']); env.change_reset_behavior_to_random_initial_arrangement([[rec['p0_setup']],[rec['p1_setup']]]); env.reset()
        diffs=[]; events=[]
        for i,a in enumerate(rec['actions']):
            states,_,_=states_from_env(env); st=states[0]
            src,dst=decode_action(int(a)); acting=int(env.current_player); own_before=st.own
            snap=env.snapshot_state(int(env.current_step)); types,colors=decode_world_board_types(snap.boards)
            m0=float(material_diff_from_world(types,colors,c,DEFAULT_MATERIAL)[0])
            env.apply_actions(torch.tensor([int(a)],dtype=torch.int32,device=env.device))
            snap=env.snapshot_state(int(env.current_step)); types,colors=decode_world_board_types(snap.boards)
            m1=float(material_diff_from_world(types,colors,c,DEFAULT_MATERIAL)[0])
            diffs.append(m1)
            events.append({'ply':i,'actor':'us' if acting==c else 'opp','delta':m1-m0})
        if not diffs: continue
        maxd=max(diffs); maxt=int(np.argmax(diffs)); final=diffs[-1]
        rows.append({'outcome':rec['outcome'],'term':rec['termination'],'plies':rec['plies'],'maxd':maxd,'maxt':maxt,'final':final,'events':events,'diffs':diffs})
    print('\n###',name)
    # lead >=10 losses
    losses=[r for r in rows if r['outcome']==-1 and r['maxd']>=10]
    print('lead>=10 losses',len(losses),'of',sum(r['outcome']==-1 for r in rows))
    for r in losses:
        aft=[e for e in r['events'] if e['ply']>r['maxt']]
        by_actor=Counter(); val=Counter(); flag=0
        # classify material decreases; negative event after peak
        for e in aft:
            if e['delta']<-0.5:
                by_actor[e['actor']]+=1; val[e['actor']]+=e['delta']
        # largest negative event
        big=min(aft,key=lambda e:e['delta']) if aft else None
        print(' game max',round(r['maxd'],1),'at',r['maxt'],'final',round(r['final'],1),'term',r['term'],
              'after_peak_neg_events',dict(by_actor),'after_peak_neg_value',{k:round(v,1) for k,v in val.items()},
              'largest',None if big is None else (big['ply'],big['actor'],round(big['delta'],1)))
    # teacher lead>=10 losses summary only
    tloss=[r for r in rows if r['outcome']==-1 and r['maxd']>=10]
    if tloss:
        acts=Counter(); vals=0; peak_med=np.median([r['maxd'] for r in tloss])
        # event after last peak
        for r in tloss:
            for e in r['events']:
                if e['ply']>r['maxt'] and e['delta']<-0.5:
                    acts[e['actor']]+=1; vals+=e['delta']
        print('summary',len(tloss),'lead>=10 losses; peak_med',round(float(peak_med),1),'postpeak_neg_actors',dict(acts),'postpeak_neg_value',round(vals,1))
