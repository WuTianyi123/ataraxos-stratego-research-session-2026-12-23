import sys, json
from pathlib import Path
ROOT=Path("/mnt/e/project/双陆棋研究"); sys.path[:0]=[str(ROOT), str(ROOT/"repos"/"ataraxos")]
import torch, numpy as np
from study.arena import make_eval_env
from study.agents.oracle import decode_truth_board_bytes

def load(game_id, agent="llm_generic", opponent="ataraxos_ema_policy"):
    matches=[]
    for f in (ROOT/"experiments/results/final").glob("*.jsonl"):
        for l in f.read_text().splitlines():
            r=json.loads(l)
            if r["game_id"]==game_id and r["agent"]==agent and r["opponent"]==opponent:
                matches.append(r)
    if len(matches)!=1: raise KeyError((game_id,agent,len(matches)))
    return matches[0]

def replay(r):
    env=make_eval_env(1)
    env.change_reset_behavior_to_random_initial_arrangement([[r["p0_setup"]],[r["p1_setup"]]])
    env.reset()
    for t,a in enumerate(r["actions"]):
        raw=env.env.get_board_tensor(env.current_step)[0].detach().cpu().numpy()
        tb=decode_truth_board_bytes(raw[None,:])
        pt=tb.piece_type[0]; col=tb.color[0]
        # counts and values in POV of challenger
        weights=np.array([2,1.5,3.5,2.5,3.5,4.5,5.5,7,9,11,100,3,0,0],dtype=float)
        my=(col==(1 if r["challenger_color"]==0 else 2)); th=(col==(2 if r["challenger_color"]==0 else 1))
        if t%20==0 or t==len(r["actions"])-1:
            print(f"t={t:3d} player={env.current_player} my_mat={weights[pt[my & (pt<12)]].sum():.1f} their_mat={weights[pt[th & (pt<12)]].sum():.1f} my={np.bincount(pt[my & (pt<12)],minlength=12).tolist()} their={np.bincount(pt[th & (pt<12)],minlength=12).tolist()}")
        env.apply_actions(torch.tensor([a],dtype=torch.int32,device=env.device))
    print("end",r["game_id"],"reward",float(env.current_reward_pl0[0].item()),"term",env.current_termination_reason[0].item(), "plies",len(r["actions"]), "outcome", r["outcome"])

r=load("p0005_A","llm_generic"); replay(r)
print("==== p0016_B ====")
replay(load("p0016_B","llm_generic"))