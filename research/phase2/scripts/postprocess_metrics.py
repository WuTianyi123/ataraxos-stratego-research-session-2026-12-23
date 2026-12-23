#!/usr/bin/env python3
"""Post-process the phase-2 loss metrics after the 180-game replay.

The first full replay stored the env's raw termination labels.  The official
env's termination_reason classifies a flag capture by player 1 (blue,
flag_captured==2) as wipe_out because is_flag_capture is computed as
bool & uint8 (1 & 2 == 0).  This script derives the corrected termination from
the replay evidence (the last action captures a FLAG) and adds the derived
decision / high-loss cross tabs that were added to replay_analysis.py while the
duplicate re-run was stopped.  It is idempotent.

Run (no torch needed):  python phase2/scripts/postprocess_metrics.py
"""
from __future__ import annotations

import csv
import json
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "phase2" / "analysis"


def load_jsonl(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_jsonl(p, rows):
    with p.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + chr(10))


def term_stats(games):
    term = Counter(g["termination"] for g in games)
    to = {}
    for g in games:
        to.setdefault(g["termination"], {"w": 0, "d": 0, "l": 0})
        to[g["termination"]]["w" if g["outcome"] == 1 else ("d" if g["outcome"] == 0 else "l")] += 1
    rec = Counter(g.get("recorded_termination", g["termination"]) for g in games)
    return {"termination": dict(term), "term_outcome": to,
            "recorded_termination": dict(rec),
            "termination_corrected_games": sum(1 for g in games if g.get("termination_label_corrected"))}


def high_extra(games):
    ours = [e for g in games for e in g["high_losses_ours"]]
    theirs = [e for g in games for e in g["high_losses_theirs"]]
    tc = {}
    for e in ours:
        tc.setdefault(e["type"], Counter())[e["cause"]] += 1
    tc_t = {}
    for e in theirs:
        tc_t.setdefault(e["type"], Counter())[e["cause"]] += 1
    ht = {}
    for e in ours:
        if e["cause"] == "own_attack_hidden":
            ht.setdefault(e["type"], Counter())[e["defender"]] += 1
    co = {}
    for e in ours:
        co.setdefault(e["cause"], Counter())[e["outcome"]] += 1
    return {
        "high_type_cause_ours": {k: dict(v) for k, v in tc.items()},
        "high_type_cause_theirs": {k: dict(v) for k, v in tc_t.items()},
        "high_type_hidden_targets": {k: dict(v) for k, v in ht.items()},
        "high_cause_outcome_ours": {k: dict(v) for k, v in co.items()},
        "high_own_hidden_attacks": sum(1 for e in ours if e["cause"] == "own_attack_hidden"),
    }


def dec_extra(decs):
    bl = [d for d in decs if d["regret"] > 2.0]
    return {
        "missed_win_attack_gt2": sum(1 for d in decs if d["missed_win_attack"] and d["regret"] > 2.0),
        "missed_vis_win_attack_gt2": sum(1 for d in decs if d["missed_visible_win_attack"] and d["regret"] > 2.0),
        "chosen_is_winning_attack": sum(1 for d in decs if d.get("chosen_is_winning_attack")),
        "best_is_winning_attack": sum(1 for d in decs if d.get("best_is_winning_attack")),
        "chosen_outcome": dict(Counter((d.get("chosen_outcome") or "move") for d in decs)),
        "blunder_chosen_attack_loss": sum(1 for d in bl if d["chosen_is_attack"] and d["chosen_mat_delta"] < 0),
        "blunder_chosen_attack_tie": sum(1 for d in bl if d["chosen_is_attack"] and d["chosen_mat_delta"] == 0),
        "blunder_chosen_hidden_attack": sum(1 for d in bl if d["chosen_is_attack"] and d["chosen_target_hidden"]),
        "blunder_chosen_nonattack": sum(1 for d in bl if not d["chosen_is_attack"]),
        "blunder_walked_into_danger": sum(1 for d in bl if d["walked_into_danger"]),
    }


def boot_paired(diffs, n_boot=5000, seed=20261223):
    rng = random.Random(seed)
    m = len(diffs)
    means = []
    for _ in range(n_boot):
        means.append(sum(diffs[rng.randrange(m)] for _ in range(m)) / m)
    means.sort()
    return {"mean": float(sum(diffs) / m),
            "ci95": [float(means[int(0.025 * n_boot)]), float(means[int(0.975 * n_boot)])],
            "n": m}


def main():
    m = json.loads((OUT / "loss_metrics.json").read_text(encoding="utf-8"))
    decs = load_jsonl(OUT / "decision_events.jsonl")
    ce = load_jsonl(OUT / "combat_events.jsonl")
    cs = json.loads((OUT / "case_studies.json").read_text(encoding="utf-8"))
    games = m["per_game"]

    # --- 1. corrected termination from the final combat event ---
    flag_keys = set()
    for e in ce:
        if e.get("flag_capture") and e["ply"] == next(g["plies"] for g in games
                                                        if g["agent"] == e["agent"] and g["game_id"] == e["game_id"]) - 1:
            flag_keys.add((e["agent"], e["game_id"]))
    for g in games:
        rec = g.get("recorded_termination", g["termination"])
        corrected = "flag_capture" if (g["agent"], g["game_id"]) in flag_keys else rec
        g["recorded_termination"] = rec
        g["termination"] = corrected
        g["termination_label_corrected"] = bool(corrected != rec)
        g["flag_captured_by"] = ("challenger" if g["outcome"] == 1 else "opponent") if corrected == "flag_capture" and rec != "flag_capture" else g.get("flag_captured_by")
        if corrected == "flag_capture":
            g["flag_captured_by"] = "challenger" if g["outcome"] == 1 else "opponent"
        if g.get("mean_regret") is None:
            g["mean_regret"] = g["decisions"]["regret_mean"]
    print("corrected termination games:", sum(1 for g in games if g.get("termination_label_corrected")))

    # --- 2. decision derived fields ---
    for d in decs:
        if "chosen_outcome" not in d:
            if d["chosen_is_attack"]:
                d["chosen_outcome"] = "win" if d["chosen_mat_delta"] > 0 else ("tie" if d["chosen_mat_delta"] == 0 else "loss")
            else:
                d["chosen_outcome"] = None
            d["chosen_is_winning_attack"] = bool(d["chosen_is_attack"] and d["chosen_target_type"] != 10 and d["chosen_mat_delta"] > 0)
            d["best_is_winning_attack"] = bool(d["best_is_attack"] and d["best_target_type"] != 10 and d["best_mat_delta"] > 0)
    write_jsonl(OUT / "decision_events.jsonl", decs)

    # --- 3. aggregate objects share the same subset definitions ---
    targets = []  # (summary obj, game filter, decision filter)

    def add(obj, gpred, dpred):
        targets.append((obj, gpred, dpred))

    for cond in ("generic", "openbook", "oracle"):
        ag = {"generic": "llm_generic", "openbook": "llm_openbook", "oracle": "llm_heuristic_oracle"}[cond]
        add(m["conditions"][cond], lambda g, c=cond: g["condition"] == c, lambda d, a=ag: d["agent"] == a)
    add(m["comparisons"]["win_vs_loss"]["win"], lambda g: g["outcome"] == 1, lambda d: d["outcome"] == 1)
    add(m["comparisons"]["win_vs_loss"]["loss"], lambda g: g["outcome"] == -1, lambda d: d["outcome"] == -1)
    for cond in ("generic", "openbook", "oracle"):
        ag = {"generic": "llm_generic", "openbook": "llm_openbook", "oracle": "llm_heuristic_oracle"}[cond]
        for c in (0, 1):
            add(m["comparisons"]["color"][cond][str(c)],
                lambda g, cc=cond, col=c: g["condition"] == cc and g["color"] == col,
                lambda d, a=ag, col=c: d["agent"] == a and d["color"] == col)
    for c in (0, 1):
        add(m["comparisons"]["color"]["pooled"][str(c)], lambda g, col=c: g["color"] == col, lambda d, col=c: d["color"] == col)
    add(m["comparisons"]["pooled"], lambda g: True, lambda d: True)
    add(m["comparisons"]["openbook_vs_generic"]["generic"],
        lambda g: g["agent"] == "llm_generic", lambda d: d["agent"] == "llm_generic")
    add(m["comparisons"]["openbook_vs_generic"]["openbook"],
        lambda g: g["agent"] == "llm_openbook", lambda d: d["agent"] == "llm_openbook")

    for obj, gp, dp in targets:
        gg = [g for g in games if gp(g)]
        dd = [d for d in decs if dp(d)]
        obj.update(term_stats(gg))
        obj.update(high_extra(gg))
        if "decisions" in obj and obj["decisions"].get("n_decisions", 0) > 0:
            obj["decisions"].update(dec_extra(dd))
        # per-decision-slice summary: also patch per-game aggregates for condition summaries
    # per-game decisions dict: add the same extra keys so summaries derived from it stay consistent
    bykey = {}
    for d in decs:
        bykey.setdefault((d["agent"], d["game_id"]), []).append(d)
    for g in games:
        de = dec_extra(bykey.get((g["agent"], g["game_id"]), []))
        g["decisions"].update(de)

    # --- 4. paired mean_regret (was missing because of the None field) ---
    gm = {(g["agent"], g["game_id"]): g for g in games}
    keys = [g["game_id"] for g in games if g["agent"] == "llm_generic"]
    diffs = [gm[("llm_openbook", k)]["mean_regret"] - gm[("llm_generic", k)]["mean_regret"] for k in keys]
    m["comparisons"]["openbook_vs_generic"]["paired_differences_openbook_minus_generic"]["mean_regret"] = boot_paired(diffs)
    m["meta"]["definitions"]["termination_correction"] = (
        "Recorded JSONL termination comes from the env termination_reason; for flag_captured==2 (player 1/blue captured) "
        "the bitwise bool & uint8 gives 0 so it is labelled wipe_out. We mark true termination=flag_capture when the final "
        "replayed action targets a FLAG (recorded_termination preserved)."
    )
    m["meta"]["termination_correction"] = {
        "recorded_termination_counts": dict(Counter(g["recorded_termination"] for g in games)),
        "corrected_termination_counts": dict(Counter(g["termination"] for g in games)),
        "games_relabelled": sum(1 for g in games if g["termination_label_corrected"]),
        "explanation": "official env termination_reason: is_flag_capture = newly_terminal(bool) & flag_captured(uint8 1=red/0, 2=blue/1) & nonzero_reward; bool True (1) & 2 == 0, so blue flag captures are labelled wipe_out. 48/180 games affected.",
    }

    (OUT / "loss_metrics.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")

    # --- 5. patch case studies (summaries + trace defender_hidden) ---
    ev = {(e["agent"], e["game_id"], e["ply"]): e for e in ce}
    for k, c in cs.items():
        g = gm[(c["agent"], c["game_id"])]
        c["summary"]["recorded_termination"] = g["recorded_termination"]
        c["summary"]["termination"] = g["termination"]
        c["summary"]["termination_label_corrected"] = g["termination_label_corrected"]
        c["summary"]["flag_captured_by"] = g.get("flag_captured_by")
        for row in c["trace"]:
            if row.get("is_attack"):
                e = ev[(c["agent"], c["game_id"], row["ply"])]
                row["defender_hidden"] = e["defender_hidden"]
                row["attacker_hidden"] = e["attacker_hidden"]
    (OUT / "case_studies.json").write_text(json.dumps(cs, ensure_ascii=False, indent=1), encoding="utf-8")

    # --- 6. patch per_game_summary.csv termination columns ---
    p = OUT / "per_game_summary.csv"
    rows = list(csv.DictReader(p.open(encoding="utf-8")))
    for r in rows:
        g = gm[(r["agent"], r["game_id"])]
        r["termination"] = g["termination"]
        r["recorded_termination"] = g["recorded_termination"]
    cols = list(rows[0].keys())
    if "recorded_termination" not in cols:
        cols.append("recorded_termination")
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print("postprocess done")


if __name__ == "__main__":
    main()
