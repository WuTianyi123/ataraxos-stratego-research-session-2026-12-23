"""Compare rule / Phase-9 / value-teacher material-loss etiology."""
from __future__ import annotations
import json, sys
from collections import Counter
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT/'repos'/'ataraxos'):
    if str(p) not in sys.path: sys.path.insert(0,p)
from phase12.analyze_loss_etiology import replay
from study.arena import make_eval_env
import phase12.analyze_loss_etiology as E

FILES={
 'rule_v1_safety1_dev10':'experiments/new/rule_v5_dev_base.jsonl',
 'phase9_linear_holdout':'phase9/results/holdout_ranking_onpolicy_finetune.jsonl',
 'teacher_value_holdout':'experiments/new/holdout_value_openbook.jsonl',
}
E.env=make_eval_env(1)
for name,path in FILES.items():
    rs=[json.loads(l) for l in open(path) if l.strip()]
    rows=[replay(r) for r in rs]
    print('\n###',name,'games',len(rows))
    print('outcomes',Counter(r['outcome'] for r in rows),'terminations',Counter(r['termination'] for r in rows))
    for out in (1,0,-1):
        print(' outcome',out,Counter(r['termination'] for r in rows if r['outcome']==out))
    opp=[]; us=[]
    for r in rows: opp+=r['opp_events']; us+=r['us_events']
    print('opponent one-sided material events',len(opp),'gross',round(sum(e['delta'] for e in opp),1),
          'per_game',round(sum(e['delta'] for e in opp)/len(rows),1))
    print('  stationary_share',round(sum(e['cause']=='stationary_victim' for e in opp)/max(1,len(opp)),3),
          'causes',Counter(e['cause'] for e in opp))
    print('  phases',Counter(e['phase'] for e in opp))
    print('  attackers',Counter(e['attacker_type'] for e in opp))
    print('our attack one-sided events',len(us),'gross',round(sum(e['delta'] for e in us),1),
          'per_game',round(sum(e['delta'] for e in us)/len(rows),1))
    print('  phases',Counter(e['phase'] for e in us))
