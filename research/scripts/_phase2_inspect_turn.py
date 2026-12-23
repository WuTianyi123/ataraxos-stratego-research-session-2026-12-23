import sys, json
from pathlib import Path
ROOT=Path("/mnt/e/project/双陆棋研究"); sys.path[:0]=[str(ROOT),str(ROOT/"repos"/"ataraxos")]
import torch, numpy as np
from study.arena import make_eval_env
from study.agents.heuristic import states_from_env, estimate_generic_belief, effective_values, score_legal_actions, decode_action, DEFAULT_WEIGHTS, attack_ev, _enemy_type_mass, ADJACENCY, KILL_MATRIX, FLAG, MARSHAL, SPY, BOMB, N_TYPES
from study.agents.oracle import read_truth_board

def load(gid):
    out=[json.loads(l) for f in (ROOT/"experiments/results/final").glob("*.jsonl") for l in f.read_text().splitlines() if json.loads(l)["agent"]=="llm_generic" and json.loads(l)["game_id"]==gid and json.loads(l)["opponent"]=="ataraxos_ema_policy"]
    assert len(out)==1; return out[0]
r=load("p0005_A")
env=make_eval_env(1); env.change_reset_behavior_to_random_initial_arrangement([[r["p0_setup"]],[r["p1_setup"]]]); env.reset()
for t,a in enumerate(r["actions"]):
    if t in (6,12,14):
        states,legal,player=states_from_env(env); st=states[0]; belief=estimate_generic_belief(st); vals=effective_values(st)
        acts=np.flatnonzero(legal[0]); scores=score_legal_actions(st,belief,acts,vals)
        # chosen score and rank
        idx=int(np.where(acts==a)[0][0]); order=np.argsort(scores)[::-1]; rank=int(np.where(order==idx)[0][0])+1
        print("==",t,"player",player,"chosen",a,"rank",rank,"score",scores[idx],"bestscore",scores[order[0]])
        for k in order[:5]:
            aa=int(acts[k]); src,dst=decode_action(aa);
            print("   ",("CHOSEN" if aa==a else "      "),f"a={aa} src={src} dst={dst} score={scores[k]:.2f} own={st.own[src]} oppvis={st.opp_vis[dst]} hid={st.opp_hidden[dst]} belief={np.round(belief[dst],3).tolist()}")
        src,dst=decode_action(a); print("  chosen details: src/dst",src,dst,"own",st.own[src],"target_hidden",st.opp_hidden[dst],"target_vis",st.opp_vis[dst],"belief",np.round(belief[dst],3).tolist(),"adj threat dst", float((ADJACENCY[dst]@(_enemy_type_mass(st,belief)@KILL_MATRIX.T))[st.own[src]]))
    env.apply_actions(torch.tensor([a],dtype=torch.int32,device=env.device))