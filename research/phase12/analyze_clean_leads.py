from __future__ import annotations
import json, sys
from collections import Counter
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT/'repos'/'ataraxos'):
    if str(p) not in sys.path: sys.path.insert(0,p)
from phase12.analyze_clean_material import replay_clean, FILES
for name,path in FILES.items():
    rs=[json.loads(l) for l in open(path) if l.strip()]
    rows=[replay_clean(r) for r in rs]
    losses=[r for r in rows if r['outcome']==-1 and r['maxd']>=10]
    print('\n###',name,'lead>=10 losses',len(losses))
    for r in losses:
        op=[e for e in r['opp'] if e['ply']>r['maxt']]
        ue=[e for e in r['us'] if e['ply']>r['maxt']]
        print(' max',round(r['maxd'],1),'at',r['maxt'],'final',round(r['final'],1),'term',r['term'],
              'opp_after',len(op),round(sum(e['delta'] for e in op),1),
              'us_after',len(ue),round(sum(e['delta'] for e in ue),1))
