"""Compare rule variants: action divergence and truth terminal structure."""
from __future__ import annotations
import json, sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT/'repos'/'ataraxos'):
    if str(p) not in sys.path: sys.path.insert(0,p)
from study.arena import make_eval_env
from study.agents.search_v2 import decode_world_board_types
from study.agents.search_v2 import material_diff_from_world
from study.agents.heuristic import GENERAL, MARSHAL, DEFAULT_MATERIAL
import torch

RUNS={
 'baseline':'experiments/new/rule_v5_dev_base.jsonl',
 'top2_0.25':'experiments/new/rule_v5_dev_t2d025.jsonl',
 'top2_0.5':'experiments/new/rule_v5_dev_t2d05.jsonl',
 'top2_1.0':'experiments/new/rule_v5_dev_t2d1.jsonl',
 'def1.0':'experiments/new/rule_v5_dev_def1.jsonl',
 'search2': 'experiments/new/rule_search_s1d05_dev.jsonl',
 'ace05':'experiments/new/rule_v5_dev_ace05.jsonl',
 'tie05':'experiments/new/rule_v5_dev_tie05.jsonl',
 'ace_tie05':'experiments/new/rule_v5_dev_ace_tie05.jsonl',
}

def replay(rec, env):
    c=int(rec['challenger_color'])
    env.change_reset_behavior_to_random_initial_arrangement([[rec['p0_setup']],[rec['p1_setup']]])
    env.reset()
    top2min=2; matlast=None; toppllast=None; flagmat=None
    for a in rec['actions']:
        env.apply_actions(torch.tensor([int(a)],dtype=torch.int32,device=env.device))
        step=int(env.current_step)
        snap=env.snapshot_state(step)
        types,colors=decode_world_board_types(snap.boards)
        mycol=1 if c==0 else 2
        top2=int(((colors[0]==mycol)&np.isin(types[0],[GENERAL,MARSHAL])).sum())
        top2min=min(top2min,top2)
        mat=float(material_diff_from_world(types,colors,c,DEFAULT_MATERIAL)[0])
        matlast=mat
        if bool(env.current_is_terminal[0].item()):
            flagmat=mat
    return {'top2_min':top2min,'top2_lost':top2min<2,'material_last':matlast}

def main():
    env=make_eval_env(1)
    all_recs={}; out={}
    for name,path in RUNS.items():
        if not Path(path).exists():
            print('missing',path); continue
        rs=[json.loads(l) for l in open(path) if l.strip()]
        all_recs[name]=rs
        terms=Counter(r['termination'] for r in rs)
        stat=Counter(r['outcome'] for r in rs)
        stats=[]
        for r in rs:
            stats.append(replay(r,env))
        out[name]={
          'n':len(rs),'outcomes':dict(stat),'score':float(sum((r['outcome']+1)/2 for r in rs)/len(rs)),
          'terminations':dict(terms),
          'top2_lost_n':int(sum(x['top2_lost'] for x in stats)),
          'material_last_mean':float(np.mean([x['material_last'] for x in stats])),
          'material_last_median':float(np.median([x['material_last'] for x in stats])),
          'plies_median':float(np.median([r['plies'] for r in rs])),
          'flag_capture_loss_material_ge0':int(sum(1 for r,x in zip(rs,stats) if r['outcome']==-1 and r['termination']=='flag_capture' and x['material_last']>=0)),
        }
    # action divergence vs baseline, paired by game_id
    base={r['game_id']:r for r in all_recs.get('baseline',[])}
    for name,rs in all_recs.items():
        if name=='baseline': continue
        div=[]; anydiff=0; firstdiff=[]
        for r in rs:
            b=base.get(r['game_id'])
            if not b: continue
            n=min(len(r['actions']),len(b['actions']))
            diffs=[i for i in range(n) if r['actions'][i]!=b['actions'][i]]
            if diffs: anydiff+=1; firstdiff.append(diffs[0])
            div.append(len(diffs)/max(1,n))
        out[name]['games_with_action_diff']=anydiff
        out[name]['mean_action_diff_frac']=float(np.mean(div)) if div else None
        out[name]['first_diff_median']=float(np.median(firstdiff)) if firstdiff else None
    json.dump(out,open(ROOT/'phase11/analysis/rule_effects.json','w'),indent=2)
    for k,v in out.items():
        print(k, v)

if __name__=='__main__':
    main()
