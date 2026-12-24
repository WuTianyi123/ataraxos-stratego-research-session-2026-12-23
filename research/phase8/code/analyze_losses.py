"""Per-game loss analysis from teacher value-head trajectories.

Outputs aggregate loss signatures and a per-loss table for the ranking and
theory holdout runs.  The value trajectory is the official value head at each
challenger decision (the same diagnostic used in Phase 5); it tells us when
the teacher thought the position was lost, and which of our actions / the
opponent's responses caused the largest value drops.
"""
from __future__ import annotations
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path:
    sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))

import numpy as np
from study.agents.heuristic import PIECE_NAMES

ANALYSIS = ROOT / "phase7/analysis"
ANALYSIS.mkdir(parents=True, exist_ok=True)


def piece_name(t):
    try:
        return PIECE_NAMES[int(t)]
    except Exception:
        return str(t)


def load_traj(path):
    games = defaultdict(list)
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        games[r["game_id"]].append(r)
    for g in games.values():
        g.sort(key=lambda r: int(r["ply"]))
    return games


def load_results(path):
    return {r["game_id"]: r for r in (json.loads(l) for l in open(path, encoding="utf-8") if l.strip())}


def first_below(rows, thr):
    for r in rows:
        if float(r["our_value"]) < thr:
            return int(r["ply"])
    return None


def worst(rows, key):
    return min(rows, key=lambda r: float(r[key])) if rows else None


def per_game(rec, rows):
    rows = sorted(rows, key=lambda r: int(r["ply"]))
    if not rows:
        return None
    vals = [float(r["our_value"]) for r in rows]
    mats = [float(r["material_diff"]) for r in rows]
    top2 = [int(r["our_top2"]) for r in rows]
    w_ours = worst(rows, "value_delta")
    w_next = worst(rows, "value_delta_next")
    jt = first_below(rows, 0.5)
    j25 = first_below(rows, 0.25)
    t2loss = None
    t2start = top2[0]
    for r in rows:
        if int(r["our_top2"]) < 2:
            t2loss = int(r["ply"])
            break
    def blunder(r, key):
        if r is None:
            return None
        return {
            "ply": int(r["ply"]),
            "attacker": piece_name(r.get("attacker_type")),
            "target": piece_name(r.get("target_type")),
            "target_hidden": bool(r.get("target_hidden")),
            "delta": float(r.get(key, 0.0)),
            "our_value_before": float(r["our_value"]),
            "our_value_after": float(r.get("our_value_after", float("nan"))),
            "material_diff": float(r.get("material_diff", float("nan"))),
        }
    loss_sig = None
    if int(rec["outcome"]) == -1:
        m = mats[-1]
        mpart = "mat+" if m >= 0 else "mat-"
        tpart = "top2_lost" if t2loss is not None else "top2_kept"
        if j25 is None:
            cpart = "never_lt.25"
        elif j25 <= 100:
            cpart = "lt.25_by100"
        elif j25 <= 300:
            cpart = "lt.25_100_300"
        elif j25 <= 600:
            cpart = "lt.25_300_600"
        else:
            cpart = "lt.25_after600"
        loss_sig = f"{rec.get('termination')}|{mpart}|{tpart}|{cpart}"
    return {
        "game_id": rec["game_id"], "pair_id": int(rec["pair_id"]), "color": int(rec["challenger_color"]),
        "outcome": int(rec["outcome"]), "termination": rec.get("termination"),
        "plies": int(rec["plies"]), "n_decisions": len(rows),
        "value_start": vals[0], "value_mean": float(np.mean(vals)),
        "value_min": float(np.min(vals)), "value_last": vals[-1],
        "first_below_0.5": jt, "first_below_0.25": j25,
        "top2_start": t2start, "top2_min": int(np.min(top2)), "first_top2_loss": t2loss,
        "material_start": mats[0], "material_min": float(np.min(mats)), "material_last": mats[-1],
        "loss_signature": loss_sig,
        "worst_our_move": blunder(w_ours, "value_delta"),
        "worst_opponent_response": blunder(w_next, "value_delta_next"),
        "value_delta_min": float(w_ours["value_delta"]) if w_ours else None,
        "value_delta_next_min": float(w_next["value_delta_next"]) if w_next else None,
    }


def summarize(games):
    by_outcome = {}
    for o, lab in [(1, "win"), (0, "draw"), (-1, "loss")]:
        gs = [g for g in games if g["outcome"] == o]
        if not gs:
            continue
        by_outcome[lab] = {
            "n": len(gs), "termination": dict(Counter(g["termination"] for g in gs)),
            "plies_median": float(np.median([g["plies"] for g in gs])),
            "plies_mean": float(np.mean([g["plies"] for g in gs])),
            "value_start_mean": float(np.mean([g["value_start"] for g in gs])),
            "value_mean_mean": float(np.mean([g["value_mean"] for g in gs])),
            "value_last_mean": float(np.mean([g["value_last"] for g in gs])),
            "value_min_mean": float(np.mean([g["value_min"] for g in gs])),
            "first_below_0.5_median": float(np.median([g["first_below_0.5"] for g in gs if g["first_below_0.5"] is not None])) if any(g["first_below_0.5"] is not None for g in gs) else None,
            "top2_lost_n": sum(1 for g in gs if g["first_top2_loss"] is not None),
            "top2_loss_median_ply": float(np.median([g["first_top2_loss"] for g in gs if g["first_top2_loss"] is not None])) if any(g["first_top2_loss"] is not None for g in gs) else None,
            "material_last_mean": float(np.mean([g["material_last"] for g in gs])),
            "material_last_median": float(np.median([g["material_last"] for g in gs])),
        }
    losses = [g for g in games if g["outcome"] == -1]
    by_term = {}
    for term in sorted(set(g["termination"] for g in losses)):
        gs = [g for g in losses if g["termination"] == term]
        by_term[term] = {
            "n": len(gs), "plies_median": float(np.median([g["plies"] for g in gs])),
            "value_start_mean": float(np.mean([g["value_start"] for g in gs])),
            "value_min_mean": float(np.mean([g["value_min"] for g in gs])),
            "value_last_mean": float(np.mean([g["value_last"] for g in gs])),
            "first_below_0.5_median": float(np.median([g["first_below_0.5"] for g in gs if g["first_below_0.5"] is not None])) if any(g["first_below_0.5"] is not None for g in gs) else None,
            "top2_lost_n": sum(1 for g in gs if g["first_top2_loss"] is not None),
            "material_last_mean": float(np.mean([g["material_last"] for g in gs])),
        }
    # failure signatures
    sig = Counter()
    for g in losses:
        mat = g["material_last"]
        if g["termination"] == "flag_capture":
            matlab = "mat_ge0" if mat >= 0 else "mat_lt0"
            sig[f"flag_capture|{matlab}"] += 1
        elif g["termination"] == "wipe_out":
            matlab = "mat_lt-10" if mat < -10 else ("mat_m10_0" if mat < 0 else "mat_ge0")
            sig[f"wipe_out|{matlab}"] += 1
        else:
            sig[f"{g['termination']}|other"] += 1
        # collapse timing
        jt = g["first_below_0.5"]
        if jt is None:
            tlab = "never_below05"
        elif jt <= 100:
            tlab = "below05_by100"
        elif jt <= 300:
            tlab = "below05_100_300"
        elif jt <= 600:
            tlab = "below05_300_600"
        else:
            tlab = "below05_after600"
        sig[f"collapse|{tlab}"] += 1
        sig[f"top2|{'lost' if g['first_top2_loss'] is not None else 'kept'}"] += 1
    # worst moves
    def worst_rows(key):
        out = []
        for g in games:
            b = g[key]
            if b is None:
                continue
            out.append({"game_id": g["game_id"], "outcome": g["outcome"], **b})
        return out
    worst_ours = sorted(worst_rows("worst_our_move"), key=lambda x: x["delta"])[:25]
    worst_next = sorted(worst_rows("worst_opponent_response"), key=lambda x: x["delta"])[:25]
    attacker_counts = Counter()
    target_counts = Counter()
    hidden_attacks = 0
    n_worst = 0
    for x in worst_ours:
        attacker_counts[x["attacker"]] += 1
        target_counts[x["target"]] += 1
        hidden_attacks += int(x["target_hidden"])
        n_worst += 1
    return {
        "n_games": len(games),
        "by_outcome": by_outcome,
        "loss_by_termination": by_term,
        "failure_signatures": dict(sig),
        "worst_our_moves": worst_ours,
        "worst_opponent_responses": worst_next,
        "worst_ours_attacker_counts": dict(attacker_counts),
        "worst_ours_target_counts": dict(target_counts),
        "worst_ours_hidden_fraction": hidden_attacks / n_worst if n_worst else None,
    }


def markdown_table(games, label):
    lines = []
    lines.append(f"### {label}：逐局失败表（{len(games)} 局）\n")
    lines.append("| game | pair | c | 终局 | plies | v_start | v_min | v_last | 首次<0.5 | 首次<0.25 | top2_loss | mat_last | 失败签名 | 我方最大失分 | 对方回应最大失分 |")
    lines.append("|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|")
    for g in sorted(games, key=lambda x: (x["pair_id"], x["color"])):
        wo = g["worst_our_move"]
        wn = g["worst_opponent_response"]
        def fmt(b):
            if b is None:
                return "-"
            return f"p{b['ply']} {b['attacker']}→{b['target']}{'(h)' if b['target_hidden'] else ''} {b['delta']:+.3f}"
        lines.append(
            f"| {g['game_id']} | {g['pair_id']} | {g['color']} | {g['termination']} | {g['plies']} | "
            f"{g['value_start']:.2f} | {g['value_min']:.2f} | {g['value_last']:.2f} | "
            f"{g['first_below_0.5'] if g['first_below_0.5'] is not None else '-'} | "
            f"{g['first_below_0.25'] if g['first_below_0.25'] is not None else '-'} | "
            f"{g['first_top2_loss'] if g['first_top2_loss'] is not None else '-'} | "
            f"{g['material_last']:+.0f} | {g['loss_signature'].replace('|', ' / ')} | {fmt(wo)} | {fmt(wn)} |"
        )
    lines.append("")
    return "\n".join(lines)


def run(label, results_path, traj_path, out_prefix):
    results = load_results(results_path)
    traj = load_traj(traj_path)
    games = []
    for gid, rec in results.items():
        rows = traj.get(gid, [])
        if not rows:
            continue
        pg = per_game(rec, rows)
        if pg is not None:
            games.append(pg)
    summary = summarize(games)
    summary["loss_signature_counts"] = dict(Counter(g["loss_signature"] for g in games if g["loss_signature"] is not None))
    summary["missing_games"] = sorted(set(results) - set(traj))
    json.dump(games, open(ANALYSIS / f"{out_prefix}_per_game.json", "w"), indent=2, ensure_ascii=False)
    json.dump(summary, open(ANALYSIS / f"{out_prefix}_summary.json", "w"), indent=2, ensure_ascii=False)
    losses = [g for g in games if g["outcome"] == -1]
    md = markdown_table(losses, label)
    (ANALYSIS / f"{out_prefix}_loss_table.md").write_text(md, encoding="utf-8")
    # top-level compact summary
    compact = {k: summary[k] for k in ("n_games", "by_outcome", "loss_by_termination", "failure_signatures", "loss_signature_counts")}
    print(label, json.dumps(compact, indent=2, ensure_ascii=False))
    print("wrote", ANALYSIS / f"{out_prefix}_summary.json", ANALYSIS / f"{out_prefix}_loss_table.md")


if __name__ == "__main__":
    run("ranking pairwise_all", ROOT / "experiments/new/holdout_ranked_pairwise_all.jsonl",
        ROOT / "experiments/new/traj_holdout_ranked.jsonl", "losses_ranking")
    run("theory (Phase 6 pure program)", ROOT / "experiments/new/holdout_distilled_theory.jsonl",
        ROOT / "experiments/new/traj_holdout_theory.jsonl", "losses_theory")
