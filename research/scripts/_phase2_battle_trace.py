import sys, json
from pathlib import Path
ROOT=Path("/mnt/e/project/双陆棋研究"); sys.path[:0]=[str(ROOT), str(ROOT/"repos"/"ataraxos")]
import torch, numpy as np
from study.arena import make_eval_env
from study.agents.oracle import read_truth_board

def load(gid, agent="llm_generic"):
    out=[]
    for f in (ROOT/"experiments/results/final").glob("*.jsonl"):
        for l in f.read_text().splitlines():
            r=json.loads(l)
            if r["game_id"]==gid and r["agent"]==agent and r["opponent"]=="ataraxos_ema_policy": out.append(r)
    assert len(out)==1, len(out); return out[0]
names=["Spy","Scout","Miner","Sgt","Lt","Capt","Major","Col","Gen","Marshal","Flag","Bomb"]
def replay(gid, agent="llm_generic"):
    r=load(gid,agent); env=make_eval_env(1); env.change_reset_behavior_to_random_initial_arrangement([[r["p0_setup"]],[r["p1_setup"]]]); env.reset()
    print("====",agent,gid,r["outcome"],r["plies"],r["termination"],"color",r["challenger_color"])
    for t,a in enumerate(r["actions"]):
        p=env.current_player; tb=read_truth_board(env)
        coords=env.env.get_board_tensor(env.current_step) if False else None
        # use pystratego util for absolute
        import pyengine.utils as u
        src_abs,dst_abs=u.get_pystratego().util.actions_to_abs_coordinates(torch.tensor([a],dtype=torch.int32), p)[0]
        sf=int(tb.piece_type[0,src_abs]); df=int(tb.piece_type[0,dst_abs])
        if df<12: # battle
            print(f"t={t} P{p} {names[sf]}->{names[df]} at {dst_abs} ; before mymat? ");
        env.apply_actions(torch.tensor([a],dtype=torch.int32,device=env.device))
        tb2=read_truth_board(env); before=tb.piece_type[0]; after=tb2.piece_type[0]
        # own high value losses
        for ct in [9,8,7,2]:
            b=np.sum(before==ct); a2=np.sum(after==ct)
            if a2<b and ct in (9,8): print("   LOST",names[ct],"by t",t+1,"attacker move player",p)
        if df<12 and (sf==9 or df==9 or sf==8 or df==8 or sf==10 or df==10): pass
    print("END reward",env.current_reward_pl0.tolist())
for gid,ag in [("p0005_A","llm_generic"),("p0016_B","llm_generic"),("p0016_B","llm_openbook"),("p0014_A","llm_generic")]:
    replay(gid,ag)