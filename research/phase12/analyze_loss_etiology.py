"""Root-cause analysis of rule-agent losses: material loss chains and timing."""
from __future__ import annotations
import json, sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT/'repos'/'ataraxos'):
    if str(p) not in sys.path: sys.path.insert(0,p)
from study.arena import make_eval_env
from study.agents.search_v2 import decode_world_board_types, material_diff_from_world
from study.agents.heuristic import PIECE_NAMES, decode_action, states_from_env, DEFAULT_MATERIAL
import torch

PATH='experiments/new/rule_v5_dev_base.jsonl'
env=make_eval_env(1)

def typname(t):
    return PIECE_NAMES[t] if 0 <= t < len(PIECE_NAMES) else str(t)

def phase(ply):
    if ply < 100: return '<100'
    if ply < 300: return '100-299'
    if ply < 600: return '300-599'
    return '>=600'

def replay(rec):
    c=int(rec['challenger_color'])
    env.change_reset_behavior_to_random_initial_arrangement([[rec['p0_setup']],[rec['p1_setup']]]); env.reset()
    last_us=None
    opp_events=[]; us_events=[]; all_neg=[]
    for t,a in enumerate(rec['actions']):
        snap=env.snapshot_state(int(env.current_step)); types,colors=decode_world_board_types(snap.boards)
        m0=float(material_diff_from_world(types,colors,c,DEFAULT_MATERIAL)[0])
        acting=int(env.current_player); states,_,_=states_from_env(env); st=states[0]
        src,dst=decode_action(int(a)); att=int(st.own[src]); th=bool(st.opp_hidden[dst]); tv=int(st.opp_vis[dst])
        if tv<0 and th: tv=int(types[0][dst])
        is_attack=bool(th or tv>=0)
        env.apply_actions(torch.tensor([int(a)],dtype=torch.int32,device=env.device))
        snap=env.snapshot_state(int(env.current_step)); types2,colors2=decode_world_board_types(snap.boards)
        m1=float(material_diff_from_world(types2,colors2,c,DEFAULT_MATERIAL)[0])
        d=m1-m0
        if d < -0.5:
            all_neg.append((t,'us' if acting==c else 'opp',d))
            if acting==c:
                us_events.append({'ply':t,'our_type':typname(att),'enemy_type':typname(tv),'hidden':th,'delta':d,
                                  'attack':is_attack,'phase':phase(t)})
            else:
                # opponent killed one of our pieces; decide whether it was our last moved piece.
                victim_type=typname(tv)
                if last_us is not None and int(last_us['dst'])==int(dst):
                    if last_us['attack'] and last_us['delta']>0.5:
                        cause='recapture_after_our_won_attack'
                    elif last_us['attack']:
                        cause='opponent_after_our_lost_attack'
                    else:
                        cause='we_moved_it_into_danger'
                    two=float(last_us['delta']+d)
                else:
                    cause='stationary_victim'
                    two=None
                opp_events.append({'ply':t,'victim_type':victim_type,'attacker_type':typname(att),
                                   'hidden':th,'delta':d,'cause':cause,'phase':phase(t),
                                   'two_ply_net':two,'victim_was_top2':victim_type in ('GENERAL','MARSHAL')})
        if acting==c:
            last_us={'ply':t,'dst':int(dst),'src':int(src),'attack':is_attack,'delta':d,
                     'attacker_type':typname(att),'target_type':typname(tv),'hidden':th}
    return {'outcome':int(rec['outcome']),'termination':rec['termination'],'plies':int(rec['plies']),
            'opp_events':opp_events,'us_events':us_events,'all_neg':all_neg}

def summarize(rows, label):
    print('\n###',label)
    print('games',len(rows),'outcomes',Counter(r['outcome'] for r in rows),'terminations',Counter(r['termination'] for r in rows))
    win_term=Counter(r['termination'] for r in rows if r['outcome']==1)
    loss_term=Counter(r['termination'] for r in rows if r['outcome']==-1)
    print('win_terminations',dict(win_term),'loss_terminations',dict(loss_term))
    opp=[]; us=[]
    for r in rows: opp+=r['opp_events']; us+=r['us_events']
    print('opponent one-sided material-loss events',len(opp),'gross',round(sum(e['delta'] for e in opp),1))
    print('  cause',Counter(e['cause'] for e in opp))
    print('  phase',Counter(e['phase'] for e in opp))
    print('  victim_type',Counter(e['victim_type'] for e in opp))
    print('  attacker_type',Counter(e['attacker_type'] for e in opp))
    print('  hidden',Counter(e['hidden'] for e in opp))
    both=[e for e in opp if e['two_ply_net'] is not None]
    print('  two-ply net mean on those',round(np.mean([e['two_ply_net'] for e in both]),2) if both else None,
          'n',len(both),'negative',sum(e['two_ply_net']<0 for e in both))
    print('our attack one-sided loss events',len(us),'gross',round(sum(e['delta'] for e in us),1))
    print('  phase',Counter(e['phase'] for e in us),'hidden',Counter(e['hidden'] for e in us))
    print('  our_type',Counter(e['our_type'] for e in us),'enemy_type',Counter(e['enemy_type'] for e in us))

def main():
    rs=[json.loads(l) for l in open(PATH) if l.strip()]
    rows=[replay(r) for r in rs]
    summarize(rows,'all')
    summarize([r for r in rows if r['outcome']==1],'wins')
    summarize([r for r in rows if r['outcome']==-1],'losses')
    out=[]
    for r in rows:
        out.append({k:v for k,v in r.items() if k not in ('all_neg',)})
    json.dump(out,open(ROOT/'phase12/analysis/loss_etiology.json','w'),indent=2,default=str)

if __name__=='__main__':
    main()
