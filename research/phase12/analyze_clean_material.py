"""Clean material analysis: exclude FLAG value (terminal wipeout cleanup artifact)."""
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
from study.agents.heuristic import PIECE_NAMES, decode_action, states_from_env, DEFAULT_MATERIAL, FLAG
import torch
import phase12.analyze_etiology_comp as C

FILES={
 'rule':'experiments/new/rule_v5_dev_base.jsonl',
 'phase9':'phase9/results/holdout_ranking_onpolicy_finetune.jsonl',
 'teacher':'experiments/new/holdout_value_openbook.jsonl',
}
VAL=DEFAULT_MATERIAL.copy(); VAL[FLAG]=0.0
env=make_eval_env(1)

def replay_clean(rec):
    c=int(rec['challenger_color']); env.change_reset_behavior_to_random_initial_arrangement([[rec['p0_setup']],[rec['p1_setup']]]); env.reset()
    last_us=None; opp=[]; us=[]; diffs=[]
    for t,a in enumerate(rec['actions']):
        snap=env.snapshot_state(int(env.current_step)); types,colors=decode_world_board_types(snap.boards)
        m0=float(material_diff_from_world(types,colors,c,VAL)[0])
        acting=int(env.current_player); states,_,_=states_from_env(env); st=states[0]
        src,dst=decode_action(int(a)); att=int(st.own[src]); th=bool(st.opp_hidden[dst]); tv=int(st.opp_vis[dst])
        if tv<0 and th: tv=int(types[0][dst])
        env.apply_actions(torch.tensor([int(a)],dtype=torch.int32,device=env.device))
        snap=env.snapshot_state(int(env.current_step)); types2,colors2=decode_world_board_types(snap.boards)
        m1=float(material_diff_from_world(types2,colors2,c,VAL)[0]); d=m1-m0; diffs.append(m1)
        if d < -0.5:
            if acting==c:
                us.append({'ply':t,'delta':d,'phase':'<100' if t<100 else '100-299' if t<300 else '300-599' if t<600 else '>=600','type':PIECE_NAMES[att] if 0<=att<12 else str(att)})
            else:
                if last_us is not None and int(last_us['dst'])==int(dst):
                    cause='recapture_after_our_won_attack' if (last_us['attack'] and last_us['delta']>0.5) else 'opponent_after_our_lost_attack' if last_us['attack'] else 'we_moved_it_into_danger'
                else: cause='stationary_victim'
                opp.append({'ply':t,'delta':d,'cause':cause,'phase':'<100' if t<100 else '100-299' if t<300 else '300-599' if t<600 else '>=600','attack':bool(th or tv>=0)})
        if acting==c:
            last_us={'ply':t,'dst':int(dst),'attack':bool(th or tv>=0),'delta':d}
    maxd=max(diffs) if diffs else 0; maxt=int(np.argmax(diffs)) if diffs else 0
    return {'outcome':int(rec['outcome']),'term':rec['termination'],'opp':opp,'us':us,'maxd':maxd,'maxt':maxt,'final':diffs[-1] if diffs else 0}

for name,path in FILES.items():
    rs=[json.loads(l) for l in open(path) if l.strip()]
    rows=[replay_clean(r) for r in rs]
    print('\n###',name,'n',len(rows),'outcomes',Counter(r['outcome'] for r in rows))
    opp=[]; us=[]
    for r in rows: opp+=r['opp']; us+=r['us']
    val=sum(e['delta'] for e in opp)
    print('opp piece-material events',len(opp),'gross',round(val,1),'per_game',round(val/len(rows),1),
          'per_event',round(val/max(1,len(opp)),2))
    print('  stationary_share',round(sum(e['cause']=='stationary_victim' for e in opp)/max(1,len(opp)),3),'causes',Counter(e['cause'] for e in opp))
    print('  phases',Counter(e['phase'] for e in opp))
    print('our attack piece-material',len(us),'gross',round(sum(e['delta'] for e in us),1),'per_game',round(sum(e['delta'] for e in us)/len(rows),1))
    # lead conversion on non-flag material
    for th in (10,18):
        win=loss=draw=0
        for r in rows:
            if r['maxd']>=th:
                if r['outcome']==1: win+=1
                elif r['outcome']==-1: loss+=1
                else: draw+=1
        print(f' lead>={th}: win {win} loss {loss} draw {draw} winrate',round(win/max(1,win+loss+draw),3))
    print(' final mean',round(float(np.mean([r['final'] for r in rows])),1),'final median',round(float(np.median([r['final'] for r in rows])),1))
