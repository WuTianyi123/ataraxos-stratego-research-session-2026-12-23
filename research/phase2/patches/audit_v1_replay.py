"""Phase-2 tactical audit replay for heuristic v1 (truth used ONLY for measurement).

Read-only diagnostics: replays a sample of phase-1 llm_generic games, reconstructs
the v1 decision at every challenger turn from PUBLIC state, and reports which score
terms dominated the chosen action, how attacks turned out, and how the material
balance moved.  Truth is read only after the decision to classify outcomes.

Run (WSL):  python phase2/patches/audit_v1_replay.py --games 8 --out phase2/patches/audit_v1_replay.json
"""
from __future__ import annotations

import argparse, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path:
    sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))

import numpy as np
import torch

from study.arena import make_eval_env
from study.agents import heuristic as H
from study.agents.oracle import read_truth_board


def _decompose(state, belief, act, values, weights):
    """Faithful copy of the v1 score_legal_actions terms for one action (POV)."""
    w = dict(H.DEFAULT_WEIGHTS); w.update(weights or {})
    vals = np.asarray(values, dtype=np.float64)
    src, dst = H.decode_action(int(act))
    at = int(state.own[src])
    vis = int(state.opp_vis[dst]); hid = bool(state.opp_hidden[dst])
    p = np.zeros(12)
    if hid: p = np.asarray(belief[dst], dtype=np.float64).copy()
    elif vis >= 0: p[vis] = 1.0
    out = dict(ev_material=0.0, info=0.0, reveal=0.0, advance=0.0, safety=0.0, defense=0.0, terminal=0.0)
    if p.sum() > 0:
        oc = H.COMBAT_OUTCOME[at]
        pay = np.where(oc == 1, vals, np.where(oc == 0, vals[None, :] - vals[at], -vals[at]))
        out["ev_material"] = float((p * pay).sum())
    if hid:
        ent = float(-(p[p > 0] * np.log2(p[p > 0])).sum())
        out["info"] = w["info"] * ent
    tgt = hid or vis >= 0
    out["p_win"] = 0.0; out["p_tie"] = 0.0; out["p_loss"] = 0.0; out["p_flag"] = 0.0
    if tgt and float(p.sum()) > 0:
        oc0 = H.COMBAT_OUTCOME[at]
        out["p_win"] = float(p[oc0 == 1].sum()); out["p_tie"] = float(p[oc0 == 0].sum())
        out["p_loss"] = float(p[oc0 == -1].sum()); out["p_flag"] = float(p[H.FLAG])
    out["reveal"] = -w["reveal"] * float(vals[at]) if (state.own_hidden[src] and tgt) else 0.0
    if vis == H.FLAG: out["terminal"] = w["terminal"]
    pflag = np.asarray(belief[:, H.FLAG], dtype=np.float64).copy()
    pflag[state.opp_vis == H.FLAG] = 1.0
    pot = H.FLAG_POTENTIAL @ pflag
    out["advance"] = w["advance"] * float(pot[dst] - pot[src])
    mass = H._enemy_type_mass(state, belief)
    threat = H.ADJACENCY.astype(np.float64) @ (mass @ H.KILL_MATRIX.T)
    out["safety"] = w["safety"] * float(vals[at]) * float(threat[dst, at] - threat[src, at])
    fc = np.flatnonzero(state.own == H.FLAG)
    if fc.size:
        f = int(fc[0]); adj = H.ADJACENCY_BOOL[f]
        out["defense"] = w["defense"] * float(vals[at]) * (float(adj[dst]) - float(adj[src]))
    out["threat_dst"] = float(threat[dst, at]); out["threat_src"] = float(threat[src, at])
    out["own_flag"] = int(fc[0]) if fc.size else -1
    out["flag_adj_enemy_prob"] = float(threat[int(fc[0]), H.FLAG]) if fc.size else 0.0
    out["attacker_type"] = at; out["defender_type"] = vis; out["is_hidden_target"] = hid
    out["is_attack"] = bool(tgt)
    return out


def _material(state, truth_pov):
    """Our / enemy material sum (exact, from truth; measurement only)."""
    mine = state.own >= 0
    # truth_pov covers BOTH colours -> exclude our own cells to get the enemy only
    enemy = (truth_pov >= 0) & (truth_pov < 12) & (state.own < 0)
    mv = float(H.DEFAULT_MATERIAL[state.own[mine]].sum()) if mine.any() else 0.0
    ev = float(H.DEFAULT_MATERIAL[truth_pov[enemy]].sum()) if enemy.any() else 0.0
    return mv, ev


def run(games, out_path=None, verbose=True):
    env = make_eval_env(1)
    recs = []
    for f in sorted((ROOT / "experiments/results/final").glob("llm_generic_vs_ataraxos_s*.jsonl")):
        for line in f.read_text().splitlines():
            if line.strip(): recs.append(json.loads(line))
    if games is not None:
        step = max(1, len(recs) // games)
        recs = recs[::step][:games]
    all_rows = []
    for gi, r in enumerate(recs):
        t0 = time.perf_counter()
        env.change_reset_behavior_to_random_initial_arrangement([[r["p0_setup"]], [r["p1_setup"]]])
        env.reset()
        our = int(r["challenger_color"])
        rows = []
        for i, a in enumerate(r["actions"]):
            if int(env.current_player) == our and not bool(env.current_is_terminal[0].item()):
                states, legal, player = H.states_from_env(env)
                st = states[0]
                tb = read_truth_board(env)
                truth = tb.piece_type[0].copy() if int(player) == 0 else tb.piece_type[0][::-1].copy()
                belief = H.estimate_generic_belief(st)
                vals = H.effective_values(st, H.DEFAULT_MATERIAL)
                acts = np.flatnonzero(legal[0])
                scores = H.score_legal_actions(st, belief, acts, vals, H.DEFAULT_WEIGHTS)
                j = int(np.argmax(scores))
                chosen = int(acts[j])
                mx = float(scores[j]); ties = int((scores >= mx - 1e-9).sum())
                d = _decompose(st, belief, chosen, vals, H.DEFAULT_WEIGHTS)
                mv, ev = _material(st, truth)
                src, dst = H.decode_action(chosen)
                # realized battle outcome from truth
                out = None
                if st.opp_hidden[dst] or st.opp_vis[dst] >= 0:
                    dt = int(truth[dst]); at = int(st.own[src])
                    out = H.combat_outcome(at, dt)
                    d["truth_defender"] = dt
                    if st.opp_hidden[dst]:
                        d["p_true"] = float(belief[dst, dt])
                        d["pred_mode"] = int(np.argmax(belief[dst]))
                d.update(game=gi, ply=i, material_ours=mv, material_enemy=ev,
                         ties=ties, n_legal=int(acts.size), chosen=chosen, chosen_is_argmax=(chosen == int(acts[j])),
                         result=out, own_flag_adjacent=int(d["own_flag"] >= 0 and d["flag_adj_enemy_prob"] > 0.0))
                rows.append(d)
            env.apply_actions(torch.tensor([int(a)], dtype=torch.int32, device=env.device))
        # end material from last truth read + final board: use truth from env snapshot
        tb = read_truth_board(env)
        truth = tb.piece_type[0].copy() if our == 0 else tb.piece_type[0][::-1].copy()
        # our own rows do not include terminal call; use own from last state is fine
        rows_out = dict(game=gi, game_id=r["game_id"], color=our, outcome=r["outcome"],
                        plies=r["plies"], termination=r["termination"], rows=rows)
        all_rows.append(rows_out)
        if verbose:
            print("[%d] %s color=%d out=%+d term=%s plies=%d our_moves=%d sec=%.1f" % (
                gi, r["game_id"], our, r["outcome"], r["termination"], r["plies"], len(rows),
                time.perf_counter() - t0), flush=True)
    agg = aggregate(all_rows)
    payload = dict(aggregate=agg, games=all_rows)
    if out_path:
        Path(out_path).write_text(json.dumps(payload, ensure_ascii=False, indent=1))
        print("wrote", out_path)
    print(json.dumps(agg, ensure_ascii=False, indent=1))
    return payload


def aggregate(all_rows):
    from collections import Counter
    rows = [x for g in all_rows for x in g["rows"]]
    n = len(rows)
    attacks = [x for x in rows if x["is_attack"]]
    hidden_att = [x for x in attacks if x["is_hidden_target"]]
    nonatt = [x for x in rows if not x["is_attack"]]
    keys = ["ev_material", "info", "reveal", "advance", "safety", "defense", "terminal"]
    agg = {"n_decisions": n, "n_attacks": len(attacks), "n_hidden_attacks": len(hidden_att), "n_nonattack": len(nonatt),
           "ties_gt1_frac": float(np.mean([x["ties"] > 1 for x in rows])),
           "mean_ties": float(np.mean([x["ties"] for x in rows])),
           "attack_result": dict(Counter(str(x["result"]) for x in attacks)),
           "hidden_attack_result": dict(Counter(str(x["result"]) for x in hidden_att)),
           "mean_term_by_category": {k: float(np.mean([x[k] for x in rows])) for k in keys},
           "mean_abs_by_category": {k: float(np.mean([abs(x[k]) for x in rows])) for k in keys},
           "mean_ev_material_attacks": float(np.mean([x["ev_material"] for x in attacks])) if attacks else 0,
           "mean_advance_nonatt": float(np.mean([x["advance"] for x in nonatt])) if nonatt else 0,
           "nonatt_with_neg_advance_frac": float(np.mean([x["advance"] < 0 for x in nonatt])) if nonatt else 0,
           "attacks_with_threat_dst_gt0_frac": float(np.mean([x["threat_dst"] > 0 for x in attacks])) if attacks else 0,
           "attacks_ev_negative_frac": float(np.mean([x["ev_material"] < 0 for x in attacks])) if attacks else 0,
           "own_flag_adjacent_decisions": int(sum(int(x["own_flag_adjacent"]) for x in rows)),
           }
    # attacks grouped by attacker value
    for low, high, label in [(0, 2, "low"), (2, 6, "mid"), (6, 12, "high")]:
        sub = [x for x in attacks if low <= float(H.DEFAULT_MATERIAL[x["attacker_type"]]) < high]
        agg[f"attacks_by_attacker_{label}"] = dict(Counter(str(x["result"]) for x in sub))
    # material difference over game quarters
    qs = []
    for g in all_rows:
        rr = g["rows"]
        if not rr: continue
        for q in range(4):
            lo = q * len(rr) // 4; hi = (q + 1) * len(rr) // 4
            if hi > lo: qs.append(float(np.mean([x["material_ours"] - x["material_enemy"] for x in rr[lo:hi]])))
    agg["material_diff_by_quarter"] = [float(np.mean(qs[q*len(all_rows):(q+1)*len(all_rows)])) for q in range(4)] if qs else []
    agg["end_outcomes"] = dict(Counter("%+d/%s" % (g["outcome"], g["termination"]) for g in all_rows))
    return agg


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=8)
    ap.add_argument("--out", type=str, default=str(ROOT / "phase2/patches/audit_v1_replay.json"))
    args = ap.parse_args()
    run(args.games, args.out)
