"""Analyze opponent moves in Phase 9 losses (both-sides teacher value trajectory)."""
from __future__ import annotations
import json, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "repos" / "ataraxos"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import numpy as np
from study.agents.heuristic import PIECE_NAMES, FLAG, BOMB, GENERAL, MARSHAL

ANALYSIS = ROOT / "phase10/analysis"
RESULTS = ROOT / "experiments/new/holdout_ranking_onpolicy_finetune.jsonl"
TRAJ = ROOT / "experiments/new/duel_traj_onpolicy_finetune.jsonl"


def pname(t):
    try:
        t = int(t)
        if t < 0 or t >= len(PIECE_NAMES):
            return "-"
        return PIECE_NAMES[t]
    except Exception: return str(t)


def move(r):
    return {
        "ply": int(r["ply"]), "actor": r["actor"],
        "attacker": pname(r.get("attacker_type")),
        "target": pname(r.get("target_type")),
        "target_hidden": bool(r.get("target_hidden")),
        "is_attack": bool(r.get("is_attack")),
        "delta": float(r.get("value_delta", 0.0)),
        "our_value_before": float(r["our_value_before"]),
        "our_value_after": float(r["our_value_after"]),
        "material_diff": float(r.get("material_diff", float("nan"))),
        "our_top2": int(r.get("our_top2", 0)),
        "their_top2": int(r.get("their_top2", 0)),
    }


def main():
    games = defaultdict(list)
    for line in open(TRAJ, encoding="utf-8"):
        if line.strip():
            r = json.loads(line); games[r["game_id"]].append(r)
    for g in games.values(): g.sort(key=lambda r: int(r["ply"]))
    results = {r["game_id"]: r for r in (json.loads(l) for l in open(RESULTS, encoding="utf-8") if l.strip())}
    out = {"n_games": len(results), "losses": []}
    loss_rows = []
    for gid, rec in results.items():
        if int(rec["outcome"]) != -1 or gid not in games:
            continue
        rows = games[gid]
        us = [move(r) for r in rows if r["actor"] == "us"]
        opp = [move(r) for r in rows if r["actor"] == "opp"]
        if not us or not opp:
            continue
        wu = min(us, key=lambda x: x["delta"])
        wo = min(opp, key=lambda x: x["delta"])
        last = move(rows[-1])
        out["losses"].append({
            "game_id": gid, "pair_id": int(rec["pair_id"]), "color": int(rec["challenger_color"]),
            "termination": rec.get("termination"), "plies": int(rec["plies"]),
            "our_worst": wu, "opp_worst": wo, "last_move": last,
            "sum_us_delta": float(sum(x["delta"] for x in us)),
            "sum_opp_delta": float(sum(x["delta"] for x in opp)),
            "n_us": len(us), "n_opp": len(opp),
        })
        loss_rows.extend(opp)
    # sorted opponent worst moves
    opp_all = []
    for gid, rec in results.items():
        if int(rec["outcome"]) == -1 and gid in games:
            for r in games[gid]:
                if r["actor"] == "opp":
                    opp_all.append({"game_id": gid, **move(r)})
    opp_all.sort(key=lambda x: x["delta"])
    top_opp = opp_all[:25]
    attacker_counts = Counter(x["attacker"] for x in top_opp)
    target_counts = Counter(x["target"] for x in top_opp)
    hidden_frac = np.mean([x["target_hidden"] for x in top_opp]) if top_opp else None
    # longest/largest; final moves in losses
    last_actor_counts = Counter(l["last_move"]["actor"] for l in out["losses"])
    last_target_counts = Counter(l["last_move"]["target"] for l in out["losses"])
    last_term_counts = Counter(l["termination"] for l in out["losses"])
    # compare worst magnitudes
    our_worst_abs = [abs(l["our_worst"]["delta"]) for l in out["losses"]]
    opp_worst_abs = [abs(l["opp_worst"]["delta"]) for l in out["losses"]]
    # opponent's best/worst target share in all opponent moves
    all_target_counts = Counter(x["target"] for x in opp_all)
    out.update({
        "top_opponent_moves": top_opp,
        "top_opponent_attacker_counts": dict(attacker_counts),
        "top_opponent_target_counts": dict(target_counts),
        "top_opponent_hidden_fraction": float(hidden_frac) if hidden_frac is not None else None,
        "loss_last_actor_counts": dict(last_actor_counts),
        "loss_last_target_counts": dict(last_target_counts),
        "loss_last_termination_counts": dict(last_term_counts),
        "median_abs_our_worst": float(np.median(our_worst_abs)),
        "median_abs_opp_worst": float(np.median(opp_worst_abs)),
        "mean_abs_our_worst": float(np.mean(our_worst_abs)),
        "mean_abs_opp_worst": float(np.mean(opp_worst_abs)),
        "opp_all_target_counts": dict(all_target_counts.most_common(20)),
        "n_opponent_moves": len(opp_all),
    })
    json.dump(out, open(ANALYSIS / "duel_onpolicy_summary.json", "w"), indent=2, ensure_ascii=False)
    print(json.dumps(out, indent=2, ensure_ascii=False)[:12000])


if __name__ == "__main__":
    main()
