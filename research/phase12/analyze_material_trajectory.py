"""Material lead trajectories and missed conversion."""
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
from study.agents.heuristic import DEFAULT_MATERIAL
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
        diff=0.0; maxd=-1e9; maxt=0; mind=1e9; mint=0; lead10=False; lead18=False; lead10_t=[]; lead18_t=[]
        for i,a in enumerate(rec['actions']):
            env.apply_actions(torch.tensor([int(a)],dtype=torch.int32,device=env.device))
            snap=env.snapshot_state(int(env.current_step)); types,colors=decode_world_board_types(snap.boards)
            diff=float(material_diff_from_world(types,colors,c,DEFAULT_MATERIAL)[0])
            if diff>maxd: maxd=diff; maxt=i
            if diff<mind: mind=diff; mint=i
            if diff>=10: lead10=True; lead10_t.append(i)
            if diff>=18: lead18=True; lead18_t.append(i)
        rows.append({'outcome':rec['outcome'],'term':rec['termination'],'plies':rec['plies'],'final':diff,'maxd':maxd,'maxt':maxt,'mind':mind,'lead10':lead10,'lead18':lead18,'lead10_first':lead10_t[0] if lead10_t else None,'lead18_first':lead18_t[0] if lead18_t else None})
    print('\n###',name,'games',len(rows))
    for outlabel,out in [('win',1),('loss',-1),('draw',0)]:
        rr=[r for r in rows if r['outcome']==out]
        if not rr: continue
        print(outlabel,'n',len(rr),'lead10',sum(r['lead10'] for r in rr),'lead18',sum(r['lead18'] for r in rr),
              'final_median',round(float(np.median([r['final'] for r in rr])),1),
              'max_median',round(float(np.median([r['maxd'] for r in rr])),1),
              'max_ply_median',float(np.median([r['maxt'] for r in rr])))
        if out==-1:
            for r in rr:
                if r['lead10']: print('  loss with lead10',r)
        if out==1:
            for r in rr: print('  win',{'plies':r['plies'],'final':round(r['final'],1),'max':round(r['maxd'],1),'maxt':r['maxt'],'lead18_first':r['lead18_first']})
