import sys, json, statistics, collections
from pathlib import Path
ROOT=Path("/mnt/e/project/双陆棋研究"); sys.path[:0]=[str(ROOT),str(ROOT/"repos"/"ataraxos")]
import torch, numpy as np
from study.arena import make_eval_env
from study.agents.oracle import read_truth_board

def recs(agent):
    out=[]
    for f in (ROOT/"experiments/results/final").glob("*.jsonl"):
        for l in f.read_text().splitlines():
            r=json.loads(l)
            if r["agent"]==agent and r["opponent"]=="ataraxos_ema_policy": out.append(r)
    return out

def analyze(agent):
    rs=recs(agent); stats={"games":len(rs),"wins":0,"marshal_lost":0,"general_lost":0,"marshal_loss_turn":collections.Counter(),"general_loss_turn":collections.Counter(),"marshal_ply":[], "general_ply":[]}
    for r in rs:
        env=make_eval_env(1); env.change_reset_behavior_to_random_initial_arrangement([[r["p0_setup"]],[r["p1_setup"]]]); env.reset()
        mycol=1 if r["challenger_color"]==0 else 2
        state={"marshal":True,"general":True}
        for t,a in enumerate(r["actions"]):
            p_before=int(env.current_player)
            env.apply_actions(torch.tensor([a],dtype=torch.int32,device=env.device))
            tb=read_truth_board(env); pt=tb.piece_type[0]; col=tb.color[0]
            for key,typ in (("marshal",9),("general",8)):
                if state[key] and not np.any((pt==typ)&(col==mycol)):
                    state[key]=False
                    stats[key+"_lost"]+=1; stats[key+"_ply"].append(t+1)
                    ours = (p_before==r["challenger_color"])
                    stats[key+"_loss_turn"]["our_move" if ours else "opp_move"]+=1
            if bool(env.current_is_terminal[0].item()): break
        if r["outcome"]>0: stats["wins"]+=1
    print("=====",agent, {k:v for k,v in stats.items() if k not in ("marshal_ply","general_ply")})
    print(" marshal plies:",len(stats["marshal_ply"]),"median",statistics.median(stats["marshal_ply"]) if stats["marshal_ply"] else None)
    print(" general plies:",len(stats["general_ply"]),"median",statistics.median(stats["general_ply"]) if stats["general_ply"] else None)
for agent in ["llm_generic","llm_openbook","llm_heuristic_oracle"]: analyze(agent)