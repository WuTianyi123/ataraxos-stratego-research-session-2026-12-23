from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT/'repos'/'ataraxos'):
    if str(p) not in sys.path: sys.path.insert(0,p)
from study.arena import AtaraxosPolicyAgent, make_eval_env, run_duplicate_pairs
from study.agents.heuristic_v5 import HeuristicV5Agent
from study.agents.heuristic import HeuristicAgent
ap=argparse.ArgumentParser(); ap.add_argument('--scenario',required=True); ap.add_argument('--out',required=True); ap.add_argument('--run-id',required=True)
ap.add_argument('--top2-delta',type=float,default=0.0); ap.add_argument('--top2-abs',type=float,default=0.0); ap.add_argument('--top2-ace',type=float,default=0.0); ap.add_argument('--top2-tie',type=float,default=0.0); ap.add_argument('--safety',type=float,default=1.0); ap.add_argument('--defense',type=float,default=0.5)
ap.add_argument('--opponent',default='ataraxos'); ap.add_argument('--start',type=int,default=0); ap.add_argument('--end',type=int,default=None); ap.add_argument('--no-resume',action='store_true')
a=ap.parse_args(); sc=json.load(open(a.scenario)); pairs=[p for p in sc['pairs'] if int(p['pair_id'])>=a.start and (a.end is None or int(p['pair_id'])<a.end)]
chal=HeuristicV5Agent(mode='openbook',seed=0,weights={'safety':a.safety,'defense':a.defense},v5_weights={'top2_extra_safety':a.top2_delta,'top2_abs_exposure':a.top2_abs,'top2_hidden_attack_risk':a.top2_ace,'top2_tie_aversion':a.top2_tie},name=a.run_id)
opp=(AtaraxosPolicyAgent() if a.opponent=='ataraxos' else HeuristicAgent(mode=a.opponent,seed=0,name='llm_'+a.opponent)); env=make_eval_env(1); t0=time.perf_counter()
recs=run_duplicate_pairs(env,chal,opp,pairs,a.out,run_id=a.run_id,seed_base=int(sc['seed']),resume=not a.no_resume,verbose=True)
print('done',len(recs),'elapsed',time.perf_counter()-t0)
