#!/usr/bin/env python3
"""Phase-2 replay diagnostics for the 180 LLM-authored Stratego games.

This script replays the *recorded* phase-1 actions for the three LLM conditions
(llm_generic, llm_openbook, llm_heuristic_oracle) through the official Ataraxos
engine.  Ground-truth board bytes are used for ANALYSIS ONLY (never fed to an
agent): they let us reconstruct material trajectories, combat outcomes, the true
type of hidden targets, and the immediate oracle-score of every recorded
decision.

Outputs (written to --out-dir, default phase2/analysis):
  loss_metrics.json          aggregate tables + per-game summaries + definitions
  per_game_summary.csv       one flat row per game
  decision_events.jsonl      one row per challenger (LLM) decision
  combat_events.jsonl        one row per attack in all 180 games
  material_trajectories.csv  per-ply material for all games (ply=0..final)
  case_studies.json          detailed timelines for the five named case games

NOTE: loss_metrics.json delivered on disk was produced by the 17:22 full replay and then
patched by postprocess_metrics.py (corrected termination label + derived cross tabs).
This script contains the same logic, so a fresh rerun reproduces the same fields.

Replay is deterministic given the recorded actions: we re-create the exact
p0/p1 setup, apply the recorded POV action ids, and check num_moves, reward,
termination and outcome against the JSONL record.  No RNG is consumed by the
recorded action sequence itself.

Definitions (also embedded in loss_metrics.json["meta"]["definitions"]):
  * material      = sum of study.agents.heuristic.DEFAULT_MATERIAL over a side's
                    non-FLAG pieces (SPY..BOMB; BOMB included; FLAG excluded).
                    Both sides start at 53.0.  diff = challenger - opponent.
  * high-value    = MAJOR, COLONEL, GENERAL, MARSHAL (Major or above).
  * top-2         = GENERAL, MARSHAL.
  * oracle score  = score_legal_actions(state, oracle_belief, legal_actions,
                    effective_values(state), DEFAULT_WEIGHTS), where oracle_belief
                    is one-hot true enemy types for the hidden cells.  This is
                    exactly HeuristicAgent(mode="oracle")'s scoring structure.
  * oracle regret = max_a oracle_score(a) - oracle_score(chosen).  It is an
                    immediate, one-ply hindsight gap (not a search value).
  * blunder       = oracle regret > 2.0 score units (severe: > 5.0).
  * mat regret    = max_a immediate material delta(a) - immediate material
                    delta(chosen) under truth (FLAG=100).  mat blunder > 3.0.
  * missed flag capture = a legal action capturing the true FLAG existed and the
                    recorded choice was not one of them (visible version: only
                    when the flag was publicly revealed).
  * winning attack = a legal attack whose true combat outcome is a win for the
                    attacker (defender dies, attacker survives; flag excluded).
                    "missed winning attack" = such an action existed, chosen is
                    not one of them.
  * walked into danger = chosen action leaves the moved piece orthogonally
                    adjacent to an enemy that could kill or tie it next turn by
                    truth; _high restricts to the moved piece being Major+.
  * exposed_high_after = number of our Major+ pieces that are orthogonally
                    adjacent to an enemy which could kill/tie them, measured on
                    the true board immediately after our move.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import random
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / "repos" / "ataraxos")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import numpy as np
import torch

from study.agents.heuristic import (
    BOMB,
    COMBAT_OUTCOME,
    COLONEL,
    DEFAULT_MATERIAL,
    DEFAULT_WEIGHTS,
    FLAG,
    GENERAL,
    KILL_MATRIX,
    MAJOR,
    MARSHAL,
    N_TYPES,
    PIECE_NAMES,
    SPY,
    decode_action,
    decode_actions,
    effective_values,
    score_legal_actions,
    states_from_env,
)
from study.agents.oracle import read_truth_board
from study.arena import _termination_name, make_eval_env

AGENTS = ("llm_generic", "llm_openbook", "llm_heuristic_oracle")
LABEL = {"llm_generic": "generic", "llm_openbook": "openbook", "llm_heuristic_oracle": "oracle"}
HIGH_TYPES = (MAJOR, COLONEL, GENERAL, MARSHAL)
TOP_TYPES = (GENERAL, MARSHAL)
ALL_HIGH_NAMES = tuple(PIECE_NAMES[t] for t in HIGH_TYPES)
TOP_NAMES = tuple(PIECE_NAMES[t] for t in TOP_TYPES)

BLUNDER_THRESHOLD = 2.0
SEVERE_THRESHOLD = 5.0
MAT_BLUNDER_THRESHOLD = 3.0

# named case games: (agent, game_id)
CASE_GAMES = [
    ("llm_generic", "p0005_A"),
    ("llm_generic", "p0016_B"),
    ("llm_openbook", "p0016_B"),
    ("llm_generic", "p0007_B"),
    ("llm_generic", "p0014_A"),
]


# ---------------------------------------------------------------------------
# small numeric helpers
# ---------------------------------------------------------------------------
def _mean(xs):
    return float(sum(xs) / len(xs)) if xs else None


def _sd(xs):
    if len(xs) < 2:
        return None
    m = sum(xs) / len(xs)
    return float((sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5)


def _quantile(xs, q):
    if not xs:
        return None
    a = sorted(xs)
    idx = min(len(a) - 1, max(0, int(round(q * (len(a) - 1)))))
    return float(a[idx])


def _pct(x, n):
    return round(100.0 * x / n, 2) if n else None


def _name(t):
    return PIECE_NAMES[int(t)]


def _material(pt, col, side):
    m = (col == side) & (pt < 12) & (pt != FLAG)
    return float(DEFAULT_MATERIAL[pt[m]].sum())


def _counts_by_type(pt, col, side):
    m = (col == side) & (pt < 12)
    c = np.bincount(pt[m].astype(np.int64), minlength=N_TYPES)
    return {PIECE_NAMES[i]: int(c[i]) for i in range(N_TYPES) if c[i]}


# ---------------------------------------------------------------------------
# attack accumulator
# ---------------------------------------------------------------------------
def _new_acc():
    z = {"total": 0, "flag_capture": 0, "win": 0, "tie": 0, "loss": 0, "long_range": 0}
    z["hidden"] = {"total": 0, "flag_capture": 0, "win": 0, "tie": 0, "loss": 0}
    z["visible"] = {"total": 0, "flag_capture": 0, "win": 0, "tie": 0, "loss": 0}
    z["by_target_true_type"] = {}
    z["by_attacker_type"] = {}
    z["hidden_by_target_true_type"] = {}
    return z


def _acc_add(acc, attacker, defender, outcome, hidden, long_range):
    cat = "flag_capture" if defender == FLAG else outcome
    acc["total"] += 1
    acc[cat] += 1
    sub = acc["hidden"] if hidden else acc["visible"]
    sub["total"] += 1
    sub[cat] += 1
    if long_range:
        acc["long_range"] += 1
    for key, typ in (("by_target_true_type", defender), ("by_attacker_type", attacker)):
        nm = _name(typ)
        cell = acc[key].setdefault(nm, {"total": 0, "flag_capture": 0, "win": 0, "tie": 0, "loss": 0})
        cell["total"] += 1
        cell[cat] += 1
    if hidden:
        nm = _name(defender)
        cell = acc["hidden_by_target_true_type"].setdefault(nm, {"total": 0, "flag_capture": 0, "win": 0, "tie": 0, "loss": 0})
        cell["total"] += 1
        cell[cat] += 1


def _merge_acc(dst, src):
    for k in ("total", "flag_capture", "win", "tie", "loss", "long_range"):
        dst[k] += src[k]
    for sub in ("hidden", "visible"):
        for k in ("total", "flag_capture", "win", "tie", "loss"):
            dst[sub][k] += src[sub][k]
    for key in ("by_target_true_type", "by_attacker_type", "hidden_by_target_true_type"):
        for nm, cell in src[key].items():
            d = dst[key].setdefault(nm, {"total": 0, "flag_capture": 0, "win": 0, "tie": 0, "loss": 0})
            for k, v in cell.items():
                d[k] += v


def _new_dec_agg():
    return {
        "n_decisions": 0, "n_games": 0,
        "regret_sum": 0.0, "regret_max": 0.0,
        "blunder_gt_2": 0, "blunder_gt_5": 0, "any_regret": 0,
        "mat_regret_sum": 0.0, "mat_blunder_gt_3": 0,
        "flag_available": 0, "missed_flag": 0, "games_missed_flag": 0,
        "vis_flag_available": 0, "missed_vis_flag": 0,
        "win_attack_available": 0, "missed_win_attack": 0, "games_missed_win_attack": 0,
        "vis_win_attack_available": 0, "missed_vis_win_attack": 0,
        "walked_into_danger": 0, "walked_into_danger_high": 0,
        "exposed_high_after_sum": 0, "exposed_any_after_sum": 0,
    }


# ---------------------------------------------------------------------------
# one-game replay
# ---------------------------------------------------------------------------
def replay_game(env, rec, *, trace: bool = False):
    agent = rec["agent"]
    color = int(rec["challenger_color"])
    our_side = 1 if color == 0 else 2
    enemy_side = 3 - our_side
    actions = [int(x) for x in rec["actions"]]
    n = len(actions)

    env.change_reset_behavior_to_random_initial_arrangement([[rec["p0_setup"]], [rec["p1_setup"]]])
    env.reset()

    tb = read_truth_board(env)
    pt = tb.piece_type[0].astype(np.int16)
    col = tb.color[0].astype(np.uint8)

    our_mat0 = _material(pt, col, our_side)
    opp_mat0 = _material(pt, col, enemy_side)
    diff0 = our_mat0 - opp_mat0

    material_series = [diff0]  # index = ply (before action); final appended after loop
    our_series = [our_mat0]
    opp_series = [opp_mat0]
    checkpoints = {"0": diff0}
    min_diff = diff0
    min_diff_ply = 0
    max_diff = diff0
    max_diff_ply = 0

    acc_ours = _new_acc()
    acc_theirs = _new_acc()
    high_losses_ours = []
    high_losses_theirs = []
    loss_counts_ours = Counter()
    loss_counts_theirs = Counter()
    loss_events_count = 0

    global_first_blood = None  # ("us"|"them"|"same", ply)
    first_high_us = None
    first_high_them = None
    first_top_us = None
    first_top_them = None
    tier_loss_plies = {nm: {"us": None, "them": None} for nm in ALL_HIGH_NAMES}

    combat_events = []
    decisions = []
    trace_rows = []

    vis_mismatch = 0
    vis_checked = 0

    first_attack_us = None
    first_attack_them = None

    for t in range(n):
        actor = int(env.current_player)
        actor_is_us = (actor == color)
        a = actions[t]

        src_pov, dst_pov = decode_action(a)
        if actor == 0:
            src_abs, dst_abs = src_pov, dst_pov
        else:
            src_abs, dst_abs = 99 - src_pov, 99 - dst_pov

        atk = int(pt[src_abs])
        target_is_enemy = (int(col[dst_abs]) == (2 if actor == 0 else 1))
        is_attack = bool(target_is_enemy)
        def_t = int(pt[dst_abs]) if is_attack else None
        if is_attack:
            if not (0 <= atk < 12 and 0 <= def_t < 12):
                raise AssertionError(f"bad combat types {atk},{def_t} at ply {t} of {rec['game_id']}")

        outcome = None
        hidden_target = None
        long_range = False
        if is_attack:
            oc = int(COMBAT_OUTCOME[atk, def_t])
            outcome = "win" if oc == 1 else ("tie" if oc == 0 else "loss")
            long_range = (abs(src_abs // 10 - dst_abs // 10) + abs(src_abs % 10 - dst_abs % 10)) > 1

        state = None
        decision_pre = None
        if actor_is_us:
            states, legal, player = states_from_env(env)
            state = states[0]
            if int(player) != color:
                raise AssertionError(f"player mismatch {player} != {color}")
            legal_acts = np.flatnonzero(legal[0]).astype(np.int64)
            if a not in legal_acts:
                raise AssertionError(f"recorded action {a} illegal at ply {t} of {rec['game_id']}")

            # ---- public-state visibility sanity check (truth visible bit vs infostate)
            vis_abs = tb.visible[0].astype(bool)
            vis_pov = vis_abs if color == 0 else vis_abs[::-1]
            enemy_mask_abs = (col == enemy_side) & (pt < 12)
            enemy_mask_pov = enemy_mask_abs if color == 0 else enemy_mask_abs[::-1]
            vis_checked += int(enemy_mask_pov.sum())
            vis_mismatch += int((vis_pov[enemy_mask_pov] != (~state.opp_hidden[enemy_mask_pov])).sum())

            # ---- hidden flag of the chosen target (public observation of the acting agent)
            if is_attack:
                hidden_target = bool(state.opp_hidden[dst_pov])
            else:
                hidden_target = False

            # ---- oracle belief from ground truth (ANALYSIS ONLY)
            truth_pov = pt if color == 0 else pt[::-1]
            ob = np.zeros((100, N_TYPES), dtype=np.float64)
            for cell in state.hidden_cells:
                tt = int(truth_pov[cell])
                if 0 <= tt < 12:
                    ob[cell, tt] = 1.0

            vals = effective_values(state)
            scores = score_legal_actions(state, ob, legal_acts, vals, DEFAULT_WEIGHTS)
            pos = int(np.flatnonzero(legal_acts == a)[0])
            chosen_score = float(scores[pos])
            best_pos = int(np.argmax(scores))
            best_score = float(scores[best_pos])
            regret = float(best_score - chosen_score)

            # ---- per-action immediate material delta under truth (FLAG=100)
            src_p, dst_p = decode_actions(legal_acts)
            abs_dst_all = dst_p if color == 0 else 99 - dst_p
            tg_col = col[abs_dst_all]
            tg_pt = pt[abs_dst_all]
            is_enemy_all = (tg_col == enemy_side)
            atk_types = state.own[src_p].astype(np.int64)
            mat_gain = np.zeros(len(legal_acts), dtype=np.float64)
            if is_enemy_all.any():
                ai = atk_types[is_enemy_all].astype(np.int64)
                di = tg_pt[is_enemy_all].astype(np.int64)
                ocv = COMBAT_OUTCOME[ai, di]
                vd = vals[di]
                va = vals[ai]
                pay = np.where(ocv == 1, vd, np.where(ocv == 0, vd - va, -va))
                mat_gain[is_enemy_all] = pay
            best_mat = float(mat_gain.max())
            chosen_mat = float(mat_gain[pos])
            mat_regret = float(best_mat - chosen_mat)

            flag_mask = is_enemy_all & (tg_pt == FLAG)
            flag_available = bool(flag_mask.any())
            missed_flag = bool(flag_available and not flag_mask[pos])
            vis_flag_mask = flag_mask & (state.opp_vis[dst_p] == FLAG)
            vis_flag_available = bool(vis_flag_mask.any())
            missed_vis_flag = bool(vis_flag_available and not vis_flag_mask[pos])

            win_cond = np.zeros(len(legal_acts), dtype=bool)
            if is_enemy_all.any():
                win_cond[is_enemy_all] = COMBAT_OUTCOME[atk_types[is_enemy_all], tg_pt[is_enemy_all]] == 1
            win_mask = win_cond & (tg_pt != FLAG)
            win_available = bool(win_mask.any())
            missed_win = bool(win_available and not win_mask[pos])
            vis_win_mask = win_mask & (state.opp_vis[dst_p] >= 0)
            vis_win_available = bool(vis_win_mask.any())
            missed_vis_win = bool(vis_win_available and not vis_win_mask[pos])

            best_is_attack = bool(is_enemy_all[best_pos])
            best_target_type = int(tg_pt[best_pos]) if best_is_attack else -1
            best_target_hidden = bool(state.opp_hidden[dst_p[best_pos]]) if best_is_attack else False
            best_is_winning_attack = bool(win_mask[best_pos])
            chosen_is_winning_attack = bool(win_mask[pos])
            chosen_outcome = outcome if is_attack else None

            decision_pre = {
                "agent": agent, "game_id": rec["game_id"], "ply": t, "color": color,
                "outcome": int(rec["outcome"]),
                "chosen": int(a), "chosen_score": chosen_score, "best_score": best_score,
                "regret": regret, "best_action": int(legal_acts[best_pos]),
                "chosen_is_attack": is_attack,
                "chosen_target_type": int(def_t) if is_attack else -1,
                "chosen_target_hidden": bool(hidden_target) if is_attack else False,
                "chosen_mat_delta": chosen_mat, "best_mat_delta": best_mat,
                "mat_regret": mat_regret,
                "best_is_attack": best_is_attack,
                "best_target_type": best_target_type,
                "best_target_hidden": best_target_hidden,
                "best_is_winning_attack": best_is_winning_attack,
                "chosen_is_winning_attack": chosen_is_winning_attack,
                "chosen_outcome": chosen_outcome,
                "flag_capture_available": flag_available,
                "missed_flag_capture": missed_flag,
                "visible_flag_capture_available": vis_flag_available,
                "missed_visible_flag_capture": missed_vis_flag,
                "win_attack_available": win_available,
                "missed_win_attack": missed_win,
                "visible_win_attack_available": vis_win_available,
                "missed_visible_win_attack": missed_vis_win,
                "n_legal": int(len(legal_acts)),
            }

        # ---------------- combat accounting / death bookkeeping ----------------
        if is_attack:
            hidden_for_acc = hidden_target if actor_is_us else (not bool(tb.visible[0, dst_abs]))
            _acc_add(acc_ours if actor_is_us else acc_theirs, atk, def_t, outcome, hidden_for_acc, long_range)
            if actor_is_us and first_attack_us is None:
                first_attack_us = t
            if (not actor_is_us) and first_attack_them is None:
                first_attack_them = t

            oc = int(COMBAT_OUTCOME[atk, def_t])
            our_delta = None
            if actor_is_us:
                our_delta = float(mat_gain[pos]) if actor_is_us else None
            else:
                if oc == 1:
                    our_delta = -float(DEFAULT_MATERIAL[def_t])
                elif oc == 0:
                    our_delta = float(DEFAULT_MATERIAL[def_t]) - float(DEFAULT_MATERIAL[atk])
                else:
                    our_delta = float(DEFAULT_MATERIAL[atk])
            ev = {
                "agent": agent, "game_id": rec["game_id"], "ply": t,
                "actor": "us" if actor_is_us else "them",
                "attacker": _name(atk), "defender": _name(def_t),
                "outcome": outcome, "defender_hidden": bool(hidden_for_acc),
                "attacker_hidden": (not bool(tb.visible[0, src_abs])),
                "long_range": bool(long_range),
                "our_material_delta": round(float(our_delta), 3),
                "flag_capture": bool(def_t == FLAG),
            }
            combat_events.append(ev)

            died = []
            if outcome == "win":
                died.append((("them" if actor_is_us else "us"), def_t))
            elif outcome == "tie":
                died.append(("us" if actor_is_us else "them", atk))
                died.append(("them" if actor_is_us else "us", def_t))
            else:  # attacker lost
                died.append(("us" if actor_is_us else "them", atk))

            for side_died, typ in died:
                loss_events_count += 1
                if side_died == "us":
                    loss_counts_ours[_name(typ)] += 1
                else:
                    loss_counts_theirs[_name(typ)] += 1
                is_high = int(typ) in HIGH_TYPES
                is_top = int(typ) in TOP_TYPES
                if global_first_blood is None:
                    global_first_blood = (side_died, t)
                if is_high:
                    if side_died == "us":
                        if first_high_us is None:
                            first_high_us = t
                    else:
                        if first_high_them is None:
                            first_high_them = t
                    # detail / cause labels
                    initiator = "us" if actor_is_us else "them"
                    if initiator == "us":
                        cause = "own_attack_hidden" if hidden_for_acc else "own_attack_visible"
                        if outcome == "tie":
                            detail = "tie"
                        elif def_t == BOMB:
                            detail = "attacked_bomb"
                        else:
                            detail = "attacked_stronger"
                    else:
                        cause = "opponent_attack"
                        if outcome == "tie":
                            detail = "tie"
                        elif atk == SPY and typ == MARSHAL:
                            detail = "killed_by_spy"
                        else:
                            detail = "killed"
                    hlev = {
                        "ply": t, "type": _name(typ),
                        "initiator": initiator, "cause": cause, "detail": detail,
                        "outcome": outcome,
                        "attacker": _name(atk), "defender": _name(def_t),
                        "target_hidden": bool(hidden_for_acc),
                        "attacker_was_hidden": (not bool(tb.visible[0, src_abs])),
                    }
                    (high_losses_ours if side_died == "us" else high_losses_theirs).append(hlev)
                    tp = tier_loss_plies.get(_name(typ))
                    if tp is not None and tp[side_died] is None:
                        tp[side_died] = t
                if is_top:
                    if side_died == "us":
                        if first_top_us is None:
                            first_top_us = t
                    else:
                        if first_top_them is None:
                            first_top_them = t

        # ---------------- apply and afterwards ----------------
        env.apply_actions(torch.as_tensor([a], dtype=torch.int32, device=env.device))
        tb = read_truth_board(env)
        pt = tb.piece_type[0].astype(np.int16)
        col = tb.color[0].astype(np.uint8)

        after_our = _material(pt, col, our_side)
        after_opp = _material(pt, col, enemy_side)
        after_diff = after_our - after_opp
        if t + 1 < n:
            material_series.append(after_diff)
            our_series.append(after_our)
            opp_series.append(after_opp)
            if (t + 1) % 10 == 0:
                checkpoints[str(t + 1)] = after_diff
        if after_diff < min_diff:
            min_diff, min_diff_ply = after_diff, t + 1
        if after_diff > max_diff:
            max_diff, max_diff_ply = after_diff, t + 1

        walked_danger = False
        walked_danger_high = False
        exposed_high_after = None
        exposed_any_after = None
        if actor_is_us:
            # did the moved piece end adjacent to a true killer?
            if int(col[dst_abs]) == our_side:
                moved_type = int(pt[dst_abs])
                adjs = ((dst_abs // 10 - 1, dst_abs % 10), (dst_abs // 10 + 1, dst_abs % 10),
                        (dst_abs // 10, dst_abs % 10 - 1), (dst_abs // 10, dst_abs % 10 + 1))
                for rr, cc in adjs:
                    if rr < 0 or rr > 9 or cc < 0 or cc > 9:
                        continue
                    j = rr * 10 + cc
                    et = int(pt[j])
                    if int(col[j]) == enemy_side and et < 12 and et not in (FLAG, BOMB):
                        if KILL_MATRIX[moved_type, et] > 0:
                            walked_danger = True
                            break
                walked_danger_high = bool(walked_danger and moved_type in HIGH_TYPES)

            # count of our high / any pieces left en prise after our move (orthogonal truth threat)
            eh = 0
            ea = 0
            for i in range(100):
                if int(col[i]) != our_side or int(pt[i]) >= 12:
                    continue
                tti = int(pt[i])
                adj = []
                if i >= 10: adj.append(i - 10)
                if i < 90: adj.append(i + 10)
                if i % 10 > 0: adj.append(i - 1)
                if i % 10 < 9: adj.append(i + 1)
                threatened = False
                for j in adj:
                    et = int(pt[j])
                    if int(col[j]) == enemy_side and et < 12 and et not in (FLAG, BOMB):
                        if KILL_MATRIX[tti, et] > 0:
                            threatened = True
                            break
                if threatened:
                    ea += 1
                    if tti in HIGH_TYPES:
                        eh += 1
            exposed_high_after = eh
            exposed_any_after = ea

            decision_pre["walked_into_danger"] = walked_danger
            decision_pre["walked_into_danger_high"] = walked_danger_high
            decision_pre["exposed_high_after"] = exposed_high_after
            decision_pre["exposed_any_after"] = exposed_any_after
            decisions.append(decision_pre)

        trace_rows.append({
            "ply": t, "actor": "us" if actor_is_us else "them",
            "action": int(a), "piece": _name(atk),
            "src_abs": int(src_abs), "dst_abs": int(dst_abs),
            "is_attack": bool(is_attack),
            "defender": _name(def_t) if is_attack else None,
            "defender_hidden": bool(hidden_for_acc) if is_attack else None,
            "combat_outcome": outcome,
            "our_material_delta": round(float(our_delta), 2) if is_attack else 0.0,
            "material_diff_after": round(float(after_diff), 2),
            "decision": ({k: decision_pre.get(k) for k in (
                "regret", "chosen_score", "best_score", "chosen_is_attack",
                "chosen_target_type", "chosen_target_hidden", "best_action",
                "best_is_attack", "best_target_type", "best_target_hidden",
                "missed_flag_capture", "missed_win_attack", "walked_into_danger")}
                if actor_is_us else None),
        })

    # ---------------- terminal verification ----------------
    final_pt = tb.piece_type[0].astype(np.int16)
    final_col = tb.color[0].astype(np.uint8)
    our_mat_final = _material(final_pt, final_col, our_side)
    opp_mat_final = _material(final_pt, final_col, enemy_side)
    final_diff = our_mat_final - opp_mat_final
    material_series.append(final_diff)
    our_series.append(our_mat_final)
    opp_series.append(opp_mat_final)
    checkpoints[str(n)] = final_diff

    actual_flag_capture = any(ev["flag_capture"] for ev in combat_events)
    true_termination = "flag_capture" if actual_flag_capture else rec["termination"]

    reward = float(env.current_reward_pl0[0].item())
    replay_outcome = int(round(reward * (1 if color == 0 else -1)))
    replay_plies = int(env.current_num_moves[0].item())
    replay_term = _termination_name(env)
    replay_terminal = bool(env.current_is_terminal[0].item())
    replay_ok = (replay_outcome == int(rec["outcome"]) and replay_plies == int(rec["plies"])
                 and replay_term == rec["termination"] and replay_terminal)
    if not replay_ok:
        raise AssertionError(
            f"replay mismatch {rec['agent']} {rec['game_id']}: outcome {replay_outcome} vs {rec['outcome']}, "
            f"plies {replay_plies} vs {rec['plies']}, term {replay_term} vs {rec['termination']}, terminal {replay_terminal}")

    def _side_first(a, b):
        if a is None and b is None:
            return None
        if b is None or (a is not None and a < b):
            return "us"
        if a is None or b < a:
            return "them"
        return "same"

    first_blood_side = None if global_first_blood is None else global_first_blood[0]
    first_blood_ply = None if global_first_blood is None else global_first_blood[1]

    summary = {
        "agent": agent, "condition": LABEL[agent],
        "game_id": rec["game_id"], "pair_id": int(rec["pair_id"]),
        "color": color, "outcome": int(rec["outcome"]),
        "termination": true_termination,
        "recorded_termination": rec["termination"],
        "termination_label_corrected": bool(true_termination != rec["termination"]),
        "flag_captured_by": ("challenger" if int(rec["outcome"]) == 1 else "opponent") if actual_flag_capture else None,
        "plies": int(rec["plies"]),
        "seed": int(rec["seed"]),
        "our_material_start": our_mat0, "opp_material_start": opp_mat0,
        "our_material_final": our_mat_final, "opp_material_final": opp_mat_final,
        "final_material_diff": final_diff,
        "mean_material_diff": float(sum(material_series) / len(material_series)),
        "material_checkpoints": {str(k): round(float(v), 3) for k, v in checkpoints.items()},
        "min_material_diff": float(min_diff), "min_material_diff_ply": int(min_diff_ply),
        "max_material_diff": float(max_diff), "max_material_diff_ply": int(max_diff_ply),
        "our_losses_by_type": dict(loss_counts_ours),
        "their_losses_by_type": dict(loss_counts_theirs),
        "loss_events_count": loss_events_count,
        "first_blood_side": first_blood_side, "first_blood_ply": first_blood_ply,
        "first_high_loss_side": _side_first(first_high_us, first_high_them),
        "first_high_loss_ply": min([x for x in (first_high_us, first_high_them) if x is not None], default=None),
        "first_high_loss_ply_us": first_high_us, "first_high_loss_ply_them": first_high_them,
        "first_top_loss_side": _side_first(first_top_us, first_top_them),
        "first_top_loss_ply": min([x for x in (first_top_us, first_top_them) if x is not None], default=None),
        "first_top_loss_ply_us": first_top_us, "first_top_loss_ply_them": first_top_them,
        "tier_loss_plies": tier_loss_plies,
        "high_losses_ours": high_losses_ours,
        "high_losses_theirs": high_losses_theirs,
        "first_attack_ply_us": first_attack_us,
        "first_attack_ply_them": first_attack_them,
        "attacks_ours": acc_ours, "attacks_theirs": acc_theirs,
        "vis_checked": vis_checked, "vis_mismatch": vis_mismatch,
        "replay_ok": True,
    }
    series = {"ply": list(range(len(material_series))), "diff": [round(float(x), 3) for x in material_series],
              "our": [round(float(x), 3) for x in our_series], "opp": [round(float(x), 3) for x in opp_series]}
    if trace:
        return summary, decisions, combat_events, trace_rows, series
    return summary, decisions, combat_events, None, series

# ---------------------------------------------------------------------------
# aggregates
# ---------------------------------------------------------------------------
def _pkey(d):
    return (d["agent"], d["game_id"])


def decision_metrics(decisions, n_games):
    """Aggregate decision-quality rows (subset of all challenger decisions)."""
    n = len(decisions)
    if n == 0:
        return {"n_decisions": 0}
    reg = [d["regret"] for d in decisions]
    mreg = [d["mat_regret"] for d in decisions]
    out = {
        "n_decisions": n,
        "regret_sum": float(sum(reg)),
        "regret_mean": _mean(reg),
        "regret_median": _quantile(reg, 0.5),
        "regret_p90": _quantile(reg, 0.9),
        "regret_p99": _quantile(reg, 0.99),
        "regret_max": float(max(reg)),
        "regret_sum_per_game": float(sum(reg) / n_games) if n_games else None,
        "any_regret": int(sum(1 for x in reg if x > 1e-6)),
        "any_regret_rate": _pct(sum(1 for x in reg if x > 1e-6), n),
        "blunder_gt_2": int(sum(1 for x in reg if x > BLUNDER_THRESHOLD)),
        "blunder_gt_2_rate": _pct(sum(1 for x in reg if x > BLUNDER_THRESHOLD), n),
        "blunder_gt_5": int(sum(1 for x in reg if x > SEVERE_THRESHOLD)),
        "blunder_gt_5_rate": _pct(sum(1 for x in reg if x > SEVERE_THRESHOLD), n),
        "mat_regret_mean": _mean(mreg),
        "mat_regret_median": _quantile(mreg, 0.5),
        "mat_regret_sum_per_game": float(sum(mreg) / n_games) if n_games else None,
        "mat_blunder_gt_3": int(sum(1 for x in mreg if x > MAT_BLUNDER_THRESHOLD)),
        "mat_blunder_gt_3_rate": _pct(sum(1 for x in mreg if x > MAT_BLUNDER_THRESHOLD), n),
        "chosen_mat_delta_mean": _mean([d["chosen_mat_delta"] for d in decisions]),
        "best_mat_delta_mean": _mean([d["best_mat_delta"] for d in decisions]),
        "best_was_attack_rate": _pct(sum(1 for d in decisions if d["best_is_attack"]), n),
        "flag_available": int(sum(1 for d in decisions if d["flag_capture_available"])),
        "missed_flag": int(sum(1 for d in decisions if d["missed_flag_capture"])),
        "games_missed_flag": len({_pkey(d) for d in decisions if d["missed_flag_capture"]}),
        "vis_flag_available": int(sum(1 for d in decisions if d["visible_flag_capture_available"])),
        "missed_vis_flag": int(sum(1 for d in decisions if d["missed_visible_flag_capture"])),
        "win_attack_available": int(sum(1 for d in decisions if d["win_attack_available"])),
        "missed_win_attack": int(sum(1 for d in decisions if d["missed_win_attack"])),
        "missed_win_attack_rate": _pct(sum(1 for d in decisions if d["missed_win_attack"]), n),
        "games_missed_win_attack": len({_pkey(d) for d in decisions if d["missed_win_attack"]}),
        "vis_win_attack_available": int(sum(1 for d in decisions if d["visible_win_attack_available"])),
        "missed_vis_win_attack": int(sum(1 for d in decisions if d["missed_visible_win_attack"])),
        "walked_into_danger": int(sum(1 for d in decisions if d["walked_into_danger"])),
        "walked_into_danger_rate": _pct(sum(1 for d in decisions if d["walked_into_danger"]), n),
        "walked_into_danger_high": int(sum(1 for d in decisions if d["walked_into_danger_high"])),
        "walked_into_danger_high_rate": _pct(sum(1 for d in decisions if d["walked_into_danger_high"]), n),
        "exposed_high_after_mean": _mean([d["exposed_high_after"] for d in decisions]),
        "exposed_any_after_mean": _mean([d["exposed_any_after"] for d in decisions]),
    }
    out["missed_win_attack_gt2"] = int(sum(1 for d in decisions if d["missed_win_attack"] and d["regret"] > BLUNDER_THRESHOLD))
    out["missed_vis_win_attack_gt2"] = int(sum(1 for d in decisions if d["missed_visible_win_attack"] and d["regret"] > BLUNDER_THRESHOLD))
    out["chosen_is_winning_attack"] = int(sum(1 for d in decisions if d.get("chosen_is_winning_attack")))
    out["best_is_winning_attack"] = int(sum(1 for d in decisions if d.get("best_is_winning_attack")))
    out["chosen_outcome"] = dict(Counter(d.get("chosen_outcome") or "move" for d in decisions))
    bl = [d for d in decisions if d["regret"] > BLUNDER_THRESHOLD]
    out["blunder_best_attack"] = int(sum(1 for d in bl if d["best_is_attack"]))
    out["blunder_best_hidden_attack"] = int(sum(1 for d in bl if d["best_is_attack"] and d["best_target_hidden"]))
    out["blunder_chosen_attack"] = int(sum(1 for d in bl if d["chosen_is_attack"]))
    out["blunder_chosen_attack_loss"] = int(sum(1 for d in bl if d["chosen_is_attack"] and d["chosen_mat_delta"] < 0))
    out["blunder_chosen_attack_tie"] = int(sum(1 for d in bl if d["chosen_is_attack"] and d["chosen_mat_delta"] == 0))
    out["blunder_chosen_hidden_attack"] = int(sum(1 for d in bl if d["chosen_is_attack"] and d["chosen_target_hidden"]))
    out["blunder_chosen_nonattack"] = int(sum(1 for d in bl if not d["chosen_is_attack"]))
    out["blunder_walked_into_danger"] = int(sum(1 for d in bl if d["walked_into_danger"]))
    return out


def _merge_attack_accs(games, key):
    acc = _new_acc()
    for g in games:
        _merge_acc(acc, g[key])
    return acc


def summarize(games, decisions):
    """Return a rich aggregate dict for a subset of games/decisions."""
    n = len(games)
    if n == 0:
        return {"n_games": 0}
    out = {"n_games": n}
    w = sum(1 for g in games if g["outcome"] == 1)
    d = sum(1 for g in games if g["outcome"] == 0)
    l = sum(1 for g in games if g["outcome"] == -1)
    out.update({"w": w, "d": d, "l": l, "score": (w + 0.5 * d) / n})

    term = Counter(g["termination"] for g in games)
    out["termination"] = dict(term)
    to = {}
    for g in games:
        to.setdefault(g["termination"], {"w": 0, "d": 0, "l": 0})
        to[g["termination"]]["w" if g["outcome"] == 1 else ("d" if g["outcome"] == 0 else "l")] += 1
    out["term_outcome"] = to

    pl = [g["plies"] for g in games]
    out["plies_mean"] = _mean(pl)
    out["plies_median"] = _quantile(pl, 0.5)
    out["plies_max"] = max(pl)

    fd = [g["final_material_diff"] for g in games]
    out["final_diff_mean"] = _mean(fd)
    out["final_diff_sd"] = _sd(fd)
    out["final_diff_median"] = _quantile(fd, 0.5)
    out["final_diff_min"] = float(min(fd))
    out["final_diff_max"] = float(max(fd))
    out["timeavg_diff_mean"] = _mean([g["mean_material_diff"] for g in games])
    out["max_diff_mean"] = _mean([g["max_material_diff"] for g in games])
    out["min_diff_mean"] = _mean([g["min_material_diff"] for g in games])

    ho = [len(g["high_losses_ours"]) for g in games]
    ht = [len(g["high_losses_theirs"]) for g in games]
    out["high_ours_total"] = int(sum(ho))
    out["high_theirs_total"] = int(sum(ht))
    out["high_ours_mean"] = _mean(ho)
    out["high_theirs_mean"] = _mean(ht)
    out["high_ours_per_game"] = out["high_ours_mean"]

    out["first_high_side"] = dict(Counter(g["first_high_loss_side"] or "none" for g in games))
    out["first_top_side"] = dict(Counter(g["first_top_loss_side"] or "none" for g in games))
    fh = [g["first_high_loss_ply"] for g in games if g["first_high_loss_ply"] is not None]
    ft = [g["first_top_loss_ply"] for g in games if g["first_top_loss_ply"] is not None]
    out["first_high_ply_mean"] = _mean(fh)
    out["first_high_ply_median"] = _quantile(fh, 0.5)
    out["first_top_ply_mean"] = _mean(ft)
    out["first_top_ply_median"] = _quantile(ft, 0.5)

    tiers = {}
    for nm in ALL_HIGH_NAMES:
        tiers[nm] = {"us": sum(1 for g in games if g["tier_loss_plies"][nm]["us"] is not None),
                     "them": sum(1 for g in games if g["tier_loss_plies"][nm]["them"] is not None)}
    out["tier_lost_games"] = tiers

    ours = [e for g in games for e in g["high_losses_ours"]]
    theirs = [e for g in games for e in g["high_losses_theirs"]]
    out["high_causes_ours"] = dict(Counter(e["cause"] for e in ours))
    out["high_details_ours"] = dict(Counter(e["detail"] for e in ours))
    out["high_own_hidden_types"] = dict(Counter(e["defender"] for e in ours if e["cause"] == "own_attack_hidden"))
    out["high_enemy_attacker_types"] = dict(Counter(e["attacker"] for e in ours if e["cause"] == "opponent_attack"))
    out["high_enemy_hidden_attacker"] = sum(1 for e in ours if e["cause"] == "opponent_attack" and e["attacker_was_hidden"])
    out["high_causes_theirs"] = dict(Counter(e["cause"] for e in theirs))
    out["high_details_theirs"] = dict(Counter(e["detail"] for e in theirs))

    ao = _merge_attack_accs(games, "attacks_ours")
    at = _merge_attack_accs(games, "attacks_theirs")
    out["attack_ours"] = ao
    out["attack_theirs"] = at
    out["attacks_ours_per_game"] = float(ao["total"] / n)
    out["attacks_theirs_per_game"] = float(at["total"] / n)

    dd = decision_metrics(decisions, n)
    out["decisions"] = dd

    out["first_attack_ply_us_mean"] = _mean([g["first_attack_ply_us"] for g in games if g["first_attack_ply_us"] is not None])
    out["first_attack_ply_them_mean"] = _mean([g["first_attack_ply_them"] for g in games if g["first_attack_ply_them"] is not None])

    # corrected vs recorded termination
    out["recorded_termination"] = dict(Counter(g.get("recorded_termination", g["termination"]) for g in games))
    out["termination_corrected_games"] = int(sum(1 for g in games if g.get("termination_label_corrected")))

    # high-value loss type x cause
    tc = {}
    for e in ours:
        tc.setdefault(e["type"], Counter())[e["cause"]] += 1
    out["high_type_cause_ours"] = {k: dict(v) for k, v in tc.items()}
    tc_t = {}
    for e in theirs:
        tc_t.setdefault(e["type"], Counter())[e["cause"]] += 1
    out["high_type_cause_theirs"] = {k: dict(v) for k, v in tc_t.items()}
    ht = {}
    for e in ours:
        if e["cause"] == "own_attack_hidden":
            ht.setdefault(e["type"], Counter())[e["defender"]] += 1
    out["high_type_hidden_targets"] = {k: dict(v) for k, v in ht.items()}
    co = {}
    for e in ours:
        co.setdefault(e["cause"], Counter())[e["outcome"]] += 1
    out["high_cause_outcome_ours"] = {k: dict(v) for k, v in co.items()}
    out["high_own_hidden_attacks"] = int(sum(1 for e in ours if e["cause"] == "own_attack_hidden"))
    return out


def _subset(games, decisions, pred):
    g = [x for x in games if pred(x)]
    keys = {_pkey(x) for x in g}
    d = [x for x in decisions if _pkey(x) in keys]
    return g, d


def _bootstrap_paired(diffs, n_boot=5000, seed=20261223):
    rng = random.Random(seed)
    m = len(diffs)
    if m == 0:
        return None
    means = []
    for _ in range(n_boot):
        s = 0.0
        for _ in range(m):
            s += diffs[rng.randrange(m)]
        means.append(s / m)
    means.sort()
    lo = means[int(0.025 * n_boot)]
    hi = means[int(0.975 * n_boot)]
    return {"mean": float(sum(diffs) / m), "ci95": [float(lo), float(hi)], "n": m}


def build_comparisons(games, decisions):
    comp = {}

    # ---- win vs loss (pooled over the three LLM conditions; draws excluded) ----
    gw, dw = _subset(games, decisions, lambda g: g["outcome"] == 1)
    gl, dl = _subset(games, decisions, lambda g: g["outcome"] == -1)
    comp["win_vs_loss"] = {"win": summarize(gw, dw), "loss": summarize(gl, dl)}

    # ---- openbook vs generic (matched on pair/colour/game_id) ----
    gmap = {(g["agent"], g["game_id"]): g for g in games}
    ob = [g for g in games if g["agent"] == "llm_openbook"]
    ge = [g for g in games if g["agent"] == "llm_generic"]
    keys = [g["game_id"] for g in ge]
    paired = {}
    metric_getters = {
        "final_material_diff": lambda g: g["final_material_diff"],
        "plies": lambda g: g["plies"],
        "mean_regret": lambda g: g.get("mean_regret"),
        "regret_sum": lambda g: g.get("regret_sum"),
        "blunder_gt_2_rate": lambda g: g.get("blunder_gt_2_rate"),
        "high_losses_ours": lambda g: len(g["high_losses_ours"]),
        "high_losses_theirs": lambda g: len(g["high_losses_theirs"]),
        "hidden_attack_losses_ours": lambda g: g["attacks_ours"]["hidden"].get("loss", 0),
        "win_attack_missed": lambda g: g.get("missed_win_attack", 0),
    }
    for name, fn in metric_getters.items():
        a = [fn(gmap[("llm_openbook", k)]) for k in keys]
        b = [fn(gmap[("llm_generic", k)]) for k in keys]
        pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
        if pairs:
            diffs = [x - y for x, y in pairs]
            paired[name] = _bootstrap_paired(diffs)
    trans = Counter()
    for k in keys:
        o = gmap[("llm_openbook", k)]["outcome"]
        e = gmap[("llm_generic", k)]["outcome"]
        trans[(e, o)] += 1
    comp["openbook_vs_generic"] = {
        "generic": next(s for s in [summarize(ge, [d for d in decisions if d["agent"] == "llm_generic"])] ),
        "openbook": next(s for s in [summarize(ob, [d for d in decisions if d["agent"] == "llm_openbook"])] ),
        "paired_differences_openbook_minus_generic": paired,
        "outcome_transition_generic_to_openbook": {f"{e}->{o}": c for (e, o), c in sorted(trans.items())},
    }

    # ---- colour split ----
    col_out = {}
    for cond in ("generic", "openbook", "oracle"):
        col_out[cond] = {}
        for c in (0, 1):
            g, d = _subset(games, decisions, lambda x, c=c: x["condition"] == cond and x["color"] == c)
            col_out[cond][str(c)] = summarize(g, d)
    for c in (0, 1):
        g, d = _subset(games, decisions, lambda x, c=c: x["color"] == c)
        col_out.setdefault("pooled", {})[str(c)] = summarize(g, d)
    comp["color"] = col_out

    # ---- pool over all three conditions ----
    comp["pooled"] = summarize(games, decisions)
    return comp


def win_summary_by_pair(games):
    by = {}
    for g in games:
        by.setdefault(g["pair_id"], {}).setdefault(g["condition"], {})[str(g["color"])] = g["outcome"]
    return {str(k): v for k, v in sorted(by.items())}

# ---------------------------------------------------------------------------
# loading, per-game attach, writers, main
# ---------------------------------------------------------------------------
def load_llm_records(results_dir):
    """Load the 180 LLM-vs-Ataraxos records (3 conditions x 60)."""
    results_dir = Path(results_dir)
    recs = []
    for fp in sorted(results_dir.glob("*.jsonl")):
        for line in fp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("opponent") == "ataraxos_ema_policy" and r.get("agent") in AGENTS:
                recs.append(r)
    order = {a: i for i, a in enumerate(AGENTS)}
    recs.sort(key=lambda r: (order[r["agent"]], int(r["pair_id"]), int(r["game_id"].rsplit("_", 1)[1] == "B")))
    keys = [(r["agent"], r["game_id"]) for r in recs]
    if len(keys) != len(set(keys)):
        raise SystemExit("duplicate (agent, game_id) records found")
    return recs


def attach_per_game_dec(games, decisions):
    by = {}
    for d in decisions:
        by.setdefault(_pkey(d), []).append(d)
    for g in games:
        dm = decision_metrics(by.get(_pkey(g), []), 1)
        g["decisions"] = dm
        g["mean_regret"] = dm.get("regret_mean")
        for k in ("mean_regret", "regret_sum", "blunder_gt_2", "blunder_gt_2_rate",
                  "blunder_gt_5", "blunder_gt_5_rate", "mat_regret_mean",
                  "missed_flag_capture", "missed_win_attack", "missed_visible_win_attack",
                  "walked_into_danger", "walked_into_danger_high", "exposed_high_after_mean",
                  "win_attack_available", "flag_capture_available"):
            g[k] = dm.get(k)
        # convenience fields used by comparisons / CSV
        g["our_high_losses"] = len(g["high_losses_ours"])
        g["their_high_losses"] = len(g["high_losses_theirs"])
        g["missed_flag_capture"] = dm.get("missed_flag", 0)
        g["missed_win_attack"] = dm.get("missed_win_attack", 0)
        g["walked_into_danger"] = dm.get("walked_into_danger", 0)
        g["walked_into_danger_high"] = dm.get("walked_into_danger_high", 0)
    return games


def _flat_game_row(g):
    return {
        "agent": g["agent"], "condition": g["condition"], "game_id": g["game_id"],
        "pair_id": g["pair_id"], "color": g["color"], "outcome": g["outcome"],
        "termination": g["termination"], "recorded_termination": g.get("recorded_termination", g["termination"]),
        "plies": g["plies"], "seed": g["seed"],
        "our_material_final": g["our_material_final"], "opp_material_final": g["opp_material_final"],
        "final_material_diff": g["final_material_diff"], "mean_material_diff": g["mean_material_diff"],
        "min_material_diff": g["min_material_diff"], "min_material_diff_ply": g["min_material_diff_ply"],
        "max_material_diff": g["max_material_diff"], "max_material_diff_ply": g["max_material_diff_ply"],
        "our_high_losses": g["our_high_losses"], "their_high_losses": g["their_high_losses"],
        "first_high_loss_side": g["first_high_loss_side"], "first_high_loss_ply": g["first_high_loss_ply"],
        "first_top_loss_side": g["first_top_loss_side"], "first_top_loss_ply": g["first_top_loss_ply"],
        "first_blood_side": g["first_blood_side"], "first_blood_ply": g["first_blood_ply"],
        "marshal_loss_ply_us": g["tier_loss_plies"]["MARSHAL"]["us"],
        "marshal_loss_ply_them": g["tier_loss_plies"]["MARSHAL"]["them"],
        "general_loss_ply_us": g["tier_loss_plies"]["GENERAL"]["us"],
        "general_loss_ply_them": g["tier_loss_plies"]["GENERAL"]["them"],
        "n_decisions": g["decisions"].get("n_decisions"),
        "mean_regret": g["decisions"].get("regret_mean"),
        "regret_sum": g["decisions"].get("regret_sum"),
        "blunder_gt_2": g["decisions"].get("blunder_gt_2"),
        "blunder_gt_2_rate": g["decisions"].get("blunder_gt_2_rate"),
        "blunder_gt_5": g["decisions"].get("blunder_gt_5"),
        "mat_blunder_gt_3": g["decisions"].get("mat_blunder_gt_3"),
        "missed_flag_capture": g["decisions"].get("missed_flag"),
        "missed_visible_flag_capture": g["decisions"].get("missed_vis_flag"),
        "missed_win_attack": g["decisions"].get("missed_win_attack"),
        "missed_visible_win_attack": g["decisions"].get("missed_vis_win_attack"),
        "walked_into_danger": g["decisions"].get("walked_into_danger"),
        "walked_into_danger_high": g["decisions"].get("walked_into_danger_high"),
        "exposed_high_after_mean": g["decisions"].get("exposed_high_after_mean"),
        "attacks_ours_total": g["attacks_ours"]["total"],
        "attacks_ours_hidden": g["attacks_ours"]["hidden"]["total"],
        "attacks_ours_hidden_loss": g["attacks_ours"]["hidden"]["loss"],
        "attacks_ours_win": g["attacks_ours"]["win"],
        "attacks_ours_tie": g["attacks_ours"]["tie"],
        "attacks_ours_loss": g["attacks_ours"]["loss"],
        "attacks_theirs_total": g["attacks_theirs"]["total"],
        "attacks_theirs_hidden": g["attacks_theirs"]["hidden"]["total"],
    }


def _write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def _write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + chr(10))


def _write_material_csv(path, games, series_by_key):
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = ["agent", "game_id", "color", "outcome", "ply", "our_material", "opp_material", "diff"]
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(",".join(cols) + chr(10))
        for g in games:
            ser = series_by_key[_pkey(g)]
            for i in range(len(ser["ply"])):
                f.write(",".join(str(x) for x in [
                    g["agent"], g["game_id"], g["color"], g["outcome"], ser["ply"][i],
                    ser["our"][i], ser["opp"][i], ser["diff"][i],
                ]) + chr(10))


def _write_per_game_csv(path, games):
    rows = [_flat_game_row(g) for g in games]
    cols = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(",".join(cols) + chr(10))
        for r in rows:
            f.write(",".join("" if r.get(c) is None else str(r.get(c)) for c in cols) + chr(10))


_WORKER_ENV = None


def _init_worker():
    global _WORKER_ENV
    _WORKER_ENV = make_eval_env(1)


def _run_one(payload):
    rec, want_trace = payload
    return replay_game(_WORKER_ENV, rec, trace=want_trace)


def _make_meta(games, decisions, args, elapsed):
    from collections import Counter as _C
    conds = _C(g["condition"] for g in games)
    return {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "script": "phase2/scripts/replay_analysis.py",
        "results_dir": str(args.results_dir),
        "n_games": len(games),
        "games_per_condition": dict(conds),
        "n_decisions": len(decisions),
        "elapsed_sec": round(elapsed, 2),
        "replay_validation": {
            "games_replayed": len(games),
            "outcome_plies_termination_match": int(sum(1 for g in games if g["replay_ok"])),
            "visibility_fields_checked": int(sum(g["vis_checked"] for g in games)),
            "visibility_field_mismatches": int(sum(g["vis_mismatch"] for g in games)),
        },
        "material_weights": {PIECE_NAMES[i]: float(DEFAULT_MATERIAL[i]) for i in range(N_TYPES)},
        "material_note": "material = sum DEFAULT_MATERIAL over non-FLAG pieces; FLAG excluded (it is scored as the terminal objective). Both sides start at 53.0.",
        "thresholds": {"blunder": BLUNDER_THRESHOLD, "severe_blunder": SEVERE_THRESHOLD,
                        "material_blunder": MAT_BLUNDER_THRESHOLD},
        "definitions": {
            "oracle_score": "score_legal_actions(state, oracle_belief, legal_actions, effective_values(state), DEFAULT_WEIGHTS); oracle_belief is one-hot truth for hidden enemy cells (same scoring as HeuristicAgent(mode='oracle')).",
            "oracle_regret": "max_a oracle_score(a) - oracle_score(recorded chosen action); immediate one-ply hindsight gap.",
            "blunder": "oracle_regret > 2.0; severe if > 5.0. A score unit is roughly a piece material unit (MAJOR=5.5).",
            "material_regret": "max_a immediate material delta(a) - immediate material delta(chosen) under truth; FLAG=100; >3.0 counted as material blunder.",
            "high_value": "MAJOR, COLONEL, GENERAL, MARSHAL (Major or above). top2 = GENERAL, MARSHAL.",
            "first_high_loss_side": "who first lost a Major+ piece (us/them/same/none).",
            "missed_flag_capture": "a legal action capturing the true FLAG existed and chosen was not one (visible_* requires the flag publicly revealed).",
            "winning_attack": "a legal non-flag attack whose true outcome is a win for the attacker; 'missed' means chosen was not any winning attack.",
            "walked_into_danger": "after the chosen move the moved piece is orthogonally adjacent to an enemy that could kill/tie it next turn (truth); _high = moved piece is Major+.",
            "exposed_high_after": "number of our Major+ pieces orthogonally adjacent to a true killer/tier immediately after our move (mean per our decision).",
            "exposure_scope": "orthogonal adjacency only (same static threat definition as the heuristic's safety term); it does not include scout long-range attacks.",
            "termination_correction": "The recorded JSONL termination field is the official env's termination_reason classification. Its is_flag_capture = is_newly_terminal(bool) & flag_captured(uint8: 1=red/pl0 captured, 2=blue/pl1 captured) & is_non_zero_reward; for flag_captured==2 (bit 1) the bitwise AND with bool True (1) gives 0, so every flag capture by player 1 is labelled wipe_out. This script ALSO reads the last action's true target: if it is a FLAG, true termination is flag_capture (summary['termination']); the raw field is kept as recorded_termination.",
        },
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Phase-2 replay diagnostics for 180 LLM-vs-Ataraxos games")
    ap.add_argument("--results-dir", default=str(ROOT / "experiments" / "results" / "final"))
    ap.add_argument("--out-dir", default=str(ROOT / "phase2" / "analysis"))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only-games", default="", help="comma-separated game_id filter (debug)")
    ap.add_argument("--limit", type=int, default=0, help="debug: take first N records")
    args = ap.parse_args(argv)

    t0 = time.perf_counter()
    recs = load_llm_records(args.results_dir)
    if args.only_games:
        want = set(x.strip() for x in args.only_games.split(",") if x.strip())
        recs = [r for r in recs if r["game_id"] in want]
    if args.limit:
        recs = recs[: args.limit]
    if not recs:
        raise SystemExit("no records selected")

    case_set = set(CASE_GAMES)
    jobs = [(r, (r["agent"], r["game_id"]) in case_set) for r in recs]
    print(f"[replay] {len(recs)} records, workers={args.workers}", flush=True)

    if args.workers <= 1:
        _init_worker()
        results = [_run_one(p) for p in jobs]
    else:
        ctx = mp.get_context("spawn")
        with ctx.Pool(processes=args.workers, initializer=_init_worker) as pool:
            results = pool.map(_run_one, jobs, chunksize=1)

    games, decisions, combat = [], [], []
    traces, series_by_key = {}, {}
    for (rec, want_trace), res in zip(jobs, results):
        summary, decs, evs, trace_rows, ser = res
        games.append(summary)
        decisions.extend(decs)
        combat.extend(evs)
        k = _pkey(summary)
        series_by_key[k] = ser
        if want_trace and trace_rows is not None:
            traces[k] = trace_rows

    attach_per_game_dec(games, decisions)

    conditions = {}
    for cond in ("generic", "openbook", "oracle"):
        gg, dd = _subset(games, decisions, lambda x, cond=cond: x["condition"] == cond)
        conditions[cond] = summarize(gg, dd)

    comparisons = build_comparisons(games, decisions)

    top_n = 40
    top_dec = sorted(decisions, key=lambda d: d["regret"], reverse=True)[:top_n]

    meta = _make_meta(games, decisions, args, time.perf_counter() - t0)
    out = {
        "meta": meta,
        "conditions": conditions,
        "comparisons": comparisons,
        "by_pair": win_summary_by_pair(games),
        "per_game": games,
        "top_regret_decisions": top_dec,
    }

    outdir = Path(args.out_dir)
    outdir.mkdir(parents=True, exist_ok=True)
    _write_json(outdir / "loss_metrics.json", out)
    _write_jsonl(outdir / "decision_events.jsonl", decisions)
    _write_jsonl(outdir / "combat_events.jsonl", combat)
    _write_material_csv(outdir / "material_trajectories.csv", games, series_by_key)
    _write_per_game_csv(outdir / "per_game_summary.csv", games)

    # case studies
    cased = {}
    for agent, gid in CASE_GAMES:
        k = (agent, gid)
        if k not in traces:
            continue
        g = next(x for x in games if _pkey(x) == k)
        cased[f"{LABEL[agent]}:{gid}"] = {
            "agent": agent, "condition": LABEL[agent], "game_id": gid,
            "summary": g,
            "trace": traces[k],
            "material_series": series_by_key[k],
        }
    if cased:
        _write_json(outdir / "case_studies.json", cased)

    print(f"[replay] wrote {outdir} in {time.perf_counter() - t0:.1f}s", flush=True)
    for cond in ("generic", "openbook", "oracle"):
        c = conditions[cond]
        print(f"[{cond}] n={c['n_games']} W-D-L={c['w']}-{c['d']}-{c['l']} "
              f"score={c['score']:.3f} | plies={c['plies_mean']:.0f} | finaldiff={c['final_diff_mean']:+.1f} "
              f"| regret={c['decisions'].get('regret_mean', 0):.2f} "
              f"blunder2={c['decisions'].get('blunder_gt_2_rate', 0):.1f}% "
              f"blunder5={c['decisions'].get('blunder_gt_5_rate', 0):.1f}%", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
