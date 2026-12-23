#!/usr/bin/env python3
"""Phase-4 structural replay: breakthrough chains on the 17 wins and the 81 flag captures against us.

Truth board is used for analysis only. Replays recorded phase-1 actions and tracks the
physical piece (piece_id in the truth board byte, persistent across moves) that captures the flag.
Outputs phase4/structures.json.
"""
from __future__ import annotations
import json, sys, time
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "repos" / "ataraxos")):
    if p not in sys.path:
        sys.path.insert(0, p)

import numpy as np
import torch
from study.arena import make_eval_env
from study.agents.heuristic import decode_action, PIECE_NAMES
from study.agents.oracle import read_truth_board_bytes, decode_truth_board_bytes

import multiprocessing as mp

HIGHTOP = {"GENERAL", "MARSHAL"}


def load_records():
    recs = {}
    for fp in sorted((ROOT / "experiments/results/final").glob("llm_*_vs_ataraxos_s*.jsonl")):
        for line in fp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            recs[(r["agent"], r["game_id"])] = r
    return recs


def state_from_bytes(env):
    raw = read_truth_board_bytes(env)[0]
    tb = decode_truth_board_bytes(raw[None, :])
    cells = raw[:1600].reshape(100, 16)
    return tb, cells[:, 1].astype(np.int16)


def analyze(env, rec, outcome, kind):
    a_list = [int(x) for x in rec["actions"]]
    color = int(rec["challenger_color"])
    our_side = 1 if color == 0 else 2
    enemy_side = 3 - our_side
    env.change_reset_behavior_to_random_initial_arrangement([[rec["p0_setup"]], [rec["p1_setup"]]])
    env.reset()
    tb, pid = state_from_bytes(env)
    pt = tb.piece_type[0].astype(np.int16)
    col = tb.color[0].astype(np.uint8)
    actions = []  # one per ply: mover pid/type/src/dst/is_attack/def/outcome
    for t, a in enumerate(a_list):
        actor = int(env.current_player)
        src_p, dst_p = decode_action(a)
        if actor == 0:
            src, dst = src_p, dst_p
        else:
            src, dst = 99 - src_p, 99 - dst_p
        atk = int(pt[src])
        target = (int(col[dst]) == (2 if actor == 0 else 1))
        def_t = int(pt[dst]) if target else None
        is_attack = bool(target)
        outcome_c = None
        if is_attack:
            ad = {"win": 1, "tie": 0, "loss": -1}
            # combat outcome from attacker's viewpoint
            from study.agents.heuristic import combat_outcome
            outcome_c = combat_outcome(atk, def_t)
        actions.append({
            "ply": t, "actor": actor, "is_us": actor == color,
            "pid": int(pid[src]), "piece": PIECE_NAMES[atk],
            "src": int(src), "dst": int(dst), "is_attack": is_attack,
            "defender": PIECE_NAMES[def_t] if is_attack else None,
            "outcome": outcome_c,
            "flag_capture": bool(is_attack and def_t == 10),
            "attacker_visible_before": bool(tb.visible[0, src]),
            "defender_visible_before": bool(tb.visible[0, dst]) if is_attack else None,
        })
        env.apply_actions(torch.as_tensor([a], dtype=torch.int32, device=env.device))
        tb, pid = state_from_bytes(env)
        pt = tb.piece_type[0].astype(np.int16)
        col = tb.color[0].astype(np.uint8)

    # final flag capture action
    fi = len(actions) - 1
    assert actions[fi]["flag_capture"], (rec["game_id"], actions[fi])
    cap = actions[fi]
    cap_pid = cap["pid"]; cap_actor = cap["actor"]; cap_color = 1 if cap_actor == 0 else 2
    # all actions by the same physical piece
    pacts = [i for i, x in enumerate(actions) if x["pid"] == cap_pid and x["actor"] == cap_actor]
    # trailing consecutive attack streak in this piece's own action sequence
    streak = []
    for i in reversed(pacts):
        if actions[i]["is_attack"]:
            streak.append(i)
        else:
            break
    streak.reverse()
    s0, s1 = streak[0], streak[-1]
    # LEAD FIX: use the actual consecutive own attacks, not the whole interleaved slice.
    streak_atk = [actions[i] for i in streak]
    kills = [x for x in streak_atk if not x["flag_capture"]]
    bombs = [x for x in kills if x["defender"] == "BOMB"]
    total_attacks_by_cap = sum(1 for i in pacts if actions[i]["is_attack"])
    total_kills_by_cap = sum(1 for i in pacts if actions[i]["is_attack"] and not actions[i]["flag_capture"])

    # material diff before streak start / before final capture (sum non-flag our_material_delta from combat replay)
    # derive from truth boards: material = sum DEFAULT_MATERIAL over non-FLAG using initial and each ply? easier:
    # use truth material at needed indices by re-running? We can compute by replaying material from recorded attacks:
    # We did not store material series in this replay; approximate from events. Instead record our_material_delta at action time.
    # We'll accumulate from truth by re-reading is impossible now; recompute from combat deltas captured below.
    # Build cumulative delta from attack events using default material.
    from study.agents.heuristic import DEFAULT_MATERIAL, combat_outcome
    diff = 0.0
    diffs = [0.0]
    for x in actions[:-1]:
        if x["is_attack"]:
            a = PIECE_NAMES.index(x["piece"]); d = PIECE_NAMES.index(x["defender"])
            oc = combat_outcome(a, d)
            if oc == "win":
                our_d = DEFAULT_MATERIAL[d]
            elif oc == "tie":
                our_d = DEFAULT_MATERIAL[d] - DEFAULT_MATERIAL[a]
            else:
                our_d = -DEFAULT_MATERIAL[a]
            if not x["is_us"]:
                our_d = -our_d
            diff += float(our_d)
            if x["actor"] == cap_actor and x["flag_capture"]:
                # flag capture: exclude the flag value from the material accounting
                if x["is_us"]:
                    diff -= 100.0
                else:
                    diff += 100.0
        diffs.append(diff)
    # diffs[t] = material diff before ply t (excluding flag value). actions[:-1] excludes final flag.
    # adjust: the loop above computes diffs for t, but we only iterated actions[:-1] adding at each x; diffs length mismatch
    diffs = [0.0]
    for x in actions:
        if x["is_attack"] and not x["flag_capture"]:
            a = PIECE_NAMES.index(x["piece"]); d = PIECE_NAMES.index(x["defender"])
            oc = combat_outcome(a, d)
            if oc == "win":
                our_d = DEFAULT_MATERIAL[d]
            elif oc == "tie":
                our_d = DEFAULT_MATERIAL[d] - DEFAULT_MATERIAL[a]
            else:
                our_d = -DEFAULT_MATERIAL[a]
            if not x["is_us"]:
                our_d = -our_d
            diff += float(our_d)
        diffs.append(diff)
    # diffs[t] = diff after t actions = before ply t (t=0 -> 0). before final = diffs[fi]

    out = {
        "agent": rec["agent"], "game_id": rec["game_id"], "color": color, "kind": kind,
        "outcome": int(rec["outcome"]), "plies": len(actions),
        "capturer": cap["piece"], "capturer_pid": cap_pid,
        "capture_ply": fi,
        "streak_len": len(streak), "streak_kills": len(kills), "streak_bombs": len(bombs),
        "streak_start_ply": s0, "streak_span_plies": fi - s0,
        "total_attacks_by_capturer": total_attacks_by_cap,
        "total_kills_by_capturer": total_kills_by_cap,
        "streak_defenders": [x["defender"] for x in kills],
        "streak_hidden_targets": [bool(x["defender_visible_before"] is False) for x in kills],
        "diff_before_streak": diffs[s0],
        "diff_before_capture": diffs[fi],
        "max_diff_in_streak": max(diffs[s0:fi + 1]) if fi >= s0 else None,
        "n_our_attacks_before_streak": sum(1 for x in actions[:s0] if x["is_us"] and x["is_attack"]),
        "n_our_attacks_total": sum(1 for x in actions if x["is_us"] and x["is_attack"]),
        "streak_actions": [{"ply": x["ply"], "piece": x["piece"], "src": x["src"], "dst": x["dst"],
                             "defender": x["defender"], "outcome": x["outcome"],
                             "defender_visible_before": x["defender_visible_before"],
                             "flag_capture": x["flag_capture"]} for x in streak_atk],
        # full attack list for reference
        "attacks": [{"ply": x["ply"], "is_us": x["is_us"], "piece": x["piece"], "pid": x["pid"],
                     "src": x["src"], "dst": x["dst"], "defender": x["defender"],
                     "outcome": x["outcome"], "flag_capture": x["flag_capture"]}
                    for x in actions if x["is_attack"]],
    }

    # ---- flag-capture-specific: defenders around flag before capture, guard state ----
    if kind == "flag_loss":
        # before final action, truth board at ply fi is not available here without re-read; we have
        # only action list + final dst. Instead record: the capturer's path is streak src->dst chain.
        # Flag cell = cap dst.
        out["flag_cell"] = cap["dst"]
        # What did we do on our very last move before capture? (ply fi-1, actor us normally)
        if fi >= 1:
            prev = actions[fi - 1]
            out["our_last_move"] = {"ply": prev["ply"], "piece": prev["piece"], "src": prev["src"], "dst": prev["dst"],
                                    "is_attack": prev["is_attack"], "defender": prev["defender"], "outcome": prev["outcome"]}
        # our attacks during the capturer's streak (opponent's attack plies interleaved): none by definition of streak.
        out["n_our_attacks_during_streak"] = sum(1 for x in actions[s0:fi] if x["is_us"] and x["is_attack"])
    return out


_ENV = None
def _init():
    global _ENV
    _ENV = make_eval_env(1)

def _run(job):
    rec, outcome, kind = job
    return analyze(_ENV, rec, outcome, kind)


def main():
    t0 = time.time()
    recs = load_records()
    met = json.loads((ROOT / "phase2/analysis/loss_metrics.json").read_text())
    wins = [g for g in met["per_game"] if g["outcome"] == 1]
    flagloss = [g for g in met["per_game"] if g["termination"] == "flag_capture" and g["outcome"] == -1]
    jobs = [(recs[(g["agent"], g["game_id"])], g["outcome"], "win") for g in wins]
    jobs += [(recs[(g["agent"], g["game_id"])], g["outcome"], "flag_loss") for g in flagloss]
    print("jobs", len(jobs), "wins", len(wins), "flagloss", len(flagloss), flush=True)
    ctx = mp.get_context("spawn")
    with ctx.Pool(processes=4, initializer=_init) as pool:
        res = pool.map(_run, jobs, chunksize=1)
    out = {"wins": [r for r in res if r["kind"] == "win"], "flag_loss": [r for r in res if r["kind"] == "flag_loss"]}
    (ROOT / "phase4" / "structures.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("done", round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()
