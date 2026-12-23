"""Replay final2 (160 games) to compare mechanism metrics across conditions.
Truth is used for analysis only; no agent inference here."""
from __future__ import annotations
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/"repos"/"ataraxos")]
import numpy as np, torch
from study.arena import make_eval_env
from study.agents.oracle import read_truth_board
from study.agents.heuristic import DEFAULT_MATERIAL

OUT = ROOT / "phase3" / "final2_metrics"
OUT.mkdir(parents=True, exist_ok=True)
WEIGHTS = DEFAULT_MATERIAL.astype(float).copy(); WEIGHTS[10] = 0.0
HIGH = {6,7,8,9}

def decode_abs(a, player):
    src = a % 100; nc = a // 100
    if nc < 9: dst = 10 * (nc + (1 if nc >= src // 10 else 0)) + src % 10
    else:
        q = nc - 9; dst = 10 * (src // 10) + q + (1 if q >= src % 10 else 0)
    if player == 1: src, dst = 99 - src, 99 - dst
    return src, dst

def one(r):
    env = make_eval_env(1)
    env.change_reset_behavior_to_random_initial_arrangement([[r["p0_setup"]],[r["p1_setup"]]]); env.reset()
    mycol = 1 if r["challenger_color"] == 0 else 2; oppcol = 3 - mycol
    def mat(tb):
        pt = tb.piece_type[0]; col = tb.color[0]
        return float(WEIGHTS[pt[(col == mycol) & (pt < 12)]].sum()), float(WEIGHTS[pt[(col == oppcol) & (pt < 12)]].sum())
    tb = read_truth_board(env); my0, op0 = mat(tb)
    my_best = 0.0; my_best_ply = 0; my_worst = 0.0
    counts = {"own_attack_hidden":0,"own_attack_visible":0,"opponent_attack":0}
    attack_ours = {"n":0,"win":0,"tie":0,"loss":0}; attack_theirs = {"n":0,"win":0,"tie":0,"loss":0}
    high_before = int(np.isin(tb.piece_type[0][(tb.color[0]==mycol)], list(HIGH)).sum())
    high_loss = {"own_attack_hidden":0,"own_attack_visible":0,"opponent_attack":0}; other_high_loss=0
    my_high_total = high_before; opp_high_total = int(np.isin(tb.piece_type[0][(tb.color[0]==oppcol)], list(HIGH)).sum())
    last_attack = None
    for t, a in enumerate(r["actions"]):
        actor = int(env.current_player); src, dst = decode_abs(int(a), actor)
        pt = tb.piece_type[0]; col = tb.color[0]; vis = tb.visible[0]
        dest = int(pt[dst]); is_attack = dest < 12
        ours = (actor == r["challenger_color"])
        if is_attack:
            atk = int(pt[src]); dfn = dest; hid = not bool(vis[dst])
            ev = {"ply":t,"actor":"us" if ours else "them","attacker":atk,"defender":dfn,"hidden":hid}
            # outcome per official rules
            if dfn == 10: outcome = 1
            elif dfn == 11: outcome = 1 if atk == 2 else -1
            elif atk == 0 and dfn == 9: outcome = 1
            elif atk == dfn: outcome = 0
            else: outcome = 1 if atk > dfn else -1
            dct = attack_ours if ours else attack_theirs
            dct["n"] += 1; dct["win" if outcome>0 else "tie" if outcome==0 else "loss"] += 1
            last_attack = ev
        env.apply_actions(torch.tensor([a], dtype=torch.int32, device=env.device))
        tb2 = read_truth_board(env); my1, op1 = mat(tb2)
        high_after_my = int(np.isin(tb2.piece_type[0][(tb2.color[0]==mycol)], list(HIGH)).sum())
        if high_after_my < high_before:
            lost = high_before - high_after_my
            if is_attack and ours:
                key = "own_attack_hidden" if (not bool(vis[dst])) else "own_attack_visible"
            elif is_attack and not ours: key = "opponent_attack"
            else: key = None
            if key: counts[key] += lost; high_loss[key] += lost
            else: other_high_loss += lost
        high_before = high_after_my; tb = tb2
        diff = my1 - op1
        if diff > my_best: my_best = diff; my_best_ply = t+1
        if diff < my_worst: my_worst = diff
        if bool(env.current_is_terminal[0].item()): break
    pp = tb.piece_type[0]; cc = tb.color[0]
    res = {"agent": r["agent"], "game_id": r["game_id"], "pair_id": r["pair_id"], "color": r["challenger_color"], "outcome": r["outcome"], "plies": len(r["actions"]),
           "start_my": my0, "final_my": my1, "final_opp": op1, "final_diff": my1 - op1, "best_diff": my_best, "best_ply": my_best_ply, "worst_diff": my_worst,
           "high_loss_causes": high_loss, "other_high_loss": other_high_loss, "attack_ours": attack_ours, "attack_theirs": attack_theirs,
           "flag_capture": (last_attack is not None and last_attack["defender"] == 10),
           "last_attacker": last_attack["attacker"] if last_attack else None, "last_attack_hidden": last_attack["hidden"] if last_attack else None}
    return res

def main():
    recs=[]
    for f in sorted((ROOT/"phase2"/"final2"/"results").glob("*.jsonl")):
        for line in f.read_text().splitlines():
            q=json.loads(line); recs.append(q)
    print("replaying",len(recs),"games ...", flush=True)
    t0=time.time(); out=[]
    for i,r in enumerate(recs):
        out.append(one(r))
        if (i+1)%10==0: print(f"{i+1}/{len(recs)} elapsed {time.time()-t0:.0f}s", flush=True)
    (OUT/"games.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    # aggregate
    agg={}
    for a in sorted(set(x["agent"] for x in out)):
        qs=[x for x in out if x["agent"]==a]; n=len(qs)
        def avg(f): return sum(f(x) for x in qs)/n
        ag={ "n":n,"w":sum(x["outcome"]>0 for x in qs),"d":sum(x["outcome"]==0 for x in qs),"l":sum(x["outcome"]<0 for x in qs),
             "score":(sum(x["outcome"]>0 for x in qs)+.5*sum(x["outcome"]==0 for x in qs))/n,
             "mean_final_diff":avg(lambda x:x["final_diff"]),"mean_best_diff":avg(lambda x:x["best_diff"]),
             "led5":sum(x["best_diff"]>=5 for x in qs),"win5":sum(x["best_diff"]>=5 and x["outcome"]>0 for x in qs),
             "led10":sum(x["best_diff"]>=10 for x in qs),"win10":sum(x["best_diff"]>=10 and x["outcome"]>0 for x in qs),
             "high_loss_total":sum(sum(x["high_loss_causes"].values())+x["other_high_loss"] for x in qs),
             "high_loss_causes":{k:sum(x["high_loss_causes"].get(k,0) for x in qs) for k in ["own_attack_hidden","own_attack_visible","opponent_attack"]},
             "attack_ours":{k:sum(x["attack_ours"][k] for x in qs) for k in ["n","win","tie","loss"]},
             "attack_theirs":{k:sum(x["attack_theirs"][k] for x in qs) for k in ["n","win","tie","loss"]},
             "flag_captures_win":sum(x["flag_capture"] and x["outcome"]>0 for x in qs),
             "flag_captures_loss":sum(x["flag_capture"] and x["outcome"]<0 for x in qs) }
        agg[a]=ag
    (OUT/"summary.json").write_text(json.dumps(agg, ensure_ascii=False, indent=2))
    print(json.dumps(agg, ensure_ascii=False, indent=2))

if __name__=="__main__": main()