#!/usr/bin/env python
"""Small replay summary for DEV candidate records (truth used for measurement only).
For each jsonl: outcome, plies, final material diff (FLAG excluded), and material
delta split by our hidden attacks / our visible attacks / opponent attacks.
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "repos" / "ataraxos")):
    if p not in sys.path: sys.path.insert(0, p)
import numpy as np, torch
from study.arena import make_eval_env
from study.agents import heuristic as H
from study.agents.oracle import read_truth_board

VAL = H.DEFAULT_MATERIAL.copy(); VAL[H.FLAG] = 0.0


def summarize(path):
    recs = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    env = make_eval_env(1)
    out = []
    for i, r in enumerate(recs):
        env.change_reset_behavior_to_random_initial_arrangement([[r["p0_setup"]], [r["p1_setup"]]])
        env.reset()
        our = int(r["challenger_color"])
        cur_diff = None; diffs = []
        hd = 0.0; vu = 0.0; th = 0.0; nh = 0; nv = 0
        for a in r["actions"]:
            if bool(env.current_is_terminal[0].item()): break
            acting = int(env.current_player)
            # truth-based material before (measurement only)
            tb = read_truth_board(env)
            truth_abs = tb.piece_type[0]
            truth = truth_abs if acting == 0 else truth_abs[::-1]
            sts, legal, player = H.states_from_env(env)
            st = sts[0]
            # material diff from OUR perspective at this decision (our POV arrays)
            # our material: state.own; enemy: truth minus own cells
            if acting == our:
                mine = st.own >= 0
                en = (truth >= 0) & (truth < 12) & (~mine)
                cur_diff = float(VAL[st.own[mine]].sum() - VAL[truth[en]].sum())
                diffs.append(cur_diff)
            src, dst = H.decode_action(int(a))
            is_attack = acting == our and (st.opp_hidden[dst] or st.opp_vis[dst] >= 0)
            if is_attack:
                at = int(st.own[src]); dt = int(truth[dst])
                oc = H.combat_outcome(at, dt)
                delta = (float(VAL[dt]) if oc == "win" else
                         float(VAL[dt]) - float(VAL[at]) if oc == "tie" else -float(VAL[at]))
                if st.opp_hidden[dst]: hd += delta; nh += 1
                else: vu += delta; nv += 1
            elif acting != our and (st.opp_hidden[dst] or st.opp_vis[dst] >= 0):
                # opponent attacked one of our pieces: compute delta from our perspective
                at = int(truth[src]); dt = int(st.own[dst]) if st.own[dst] >= 0 else -1
                if dt >= 0:
                    oc = H.combat_outcome(at, dt)
                    delta = (-float(VAL[dt]) if oc == "win" else
                             -(float(VAL[dt]) - float(VAL[at])) if oc == "tie" else float(VAL[at]))
                    th += delta
            env.apply_actions(torch.tensor([int(a)], dtype=torch.int32, device=env.device))
        out.append(dict(game_id=r["game_id"], outcome=r["outcome"], plies=r["plies"],
                        termination=r["termination"], final_diff=cur_diff,
                        mean_diff=float(np.mean(diffs)) if diffs else None,
                        hidden_attack_delta=hd, hidden_attacks=nh,
                        visible_attack_delta=vu, visible_attacks=nv,
                        opponent_attack_delta=th))
        print("%-14s out=%+d plies=%4d term=%-12s final_diff=%7.1f mean_diff=%7.1f hid=%3d/%6.1f vis=%3d/%6.1f opp=%7.1f" % (
              r["game_id"], r["outcome"], r["plies"], r["termination"], cur_diff or 0,
              float(np.mean(diffs)) if diffs else 0, nh, hd, nv, vu, th), flush=True)
    agg = dict(n=len(out),
               w=sum(1 for x in out if x["outcome"] == 1), d=sum(1 for x in out if x["outcome"] == 0),
               l=sum(1 for x in out if x["outcome"] == -1),
               mean_plies=float(np.mean([x["plies"] for x in out])),
               mean_final_diff=float(np.mean([x["final_diff"] for x in out])),
               mean_mean_diff=float(np.mean([x["mean_diff"] for x in out])),
               sum_hidden_delta=float(sum(x["hidden_attack_delta"] for x in out)),
               sum_hidden_attacks=int(sum(x["hidden_attacks"] for x in out)),
               sum_visible_delta=float(sum(x["visible_attack_delta"] for x in out)),
               sum_visible_attacks=int(sum(x["visible_attacks"] for x in out)),
               sum_opponent_delta=float(sum(x["opponent_attack_delta"] for x in out)))
    print("AGG", r"", json.dumps(agg))
    return dict(agg=agg, games=out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    allg = {}
    for p in args.paths:
        print("========", p)
        allg[p] = summarize(p)
    if args.out:
        Path(args.out).write_text(json.dumps(allg, ensure_ascii=False, indent=1), encoding="utf-8")
