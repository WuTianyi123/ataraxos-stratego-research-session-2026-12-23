"""Analyze the value-head trajectories recorded by scripts_new/value_trajectory.py."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def auc(vals, labels):
    vals = np.asarray(vals, float)
    labels = np.asarray(labels, int)
    order = np.argsort(vals)
    ranks = np.empty(len(vals), float)
    ranks[order] = np.arange(1, len(vals) + 1)
    npos = int(labels.sum())
    nneg = len(labels) - npos
    if npos == 0 or nneg == 0:
        return None
    return float((ranks[labels == 1].sum() - npos * (npos + 1) / 2) / (npos * nneg))


def load_games(path):
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    games = defaultdict(list)
    for r in rows:
        games[r["game_id"]].append(r)
    return rows, games


def summarize(rows, games):
    out = {"games": len(games), "rows": len(rows)}
    by = {}
    for o, lab in [(1, "win"), (0, "draw"), (-1, "loss")]:
        gs = [g for g in games.values() if g[0]["outcome"] == o]
        if not gs:
            continue
        by[lab] = {
            "n_games": len(gs),
            "start_value": float(np.mean([g[0]["our_value"] for g in gs])),
            "mean_value": float(np.mean([r["our_value"] for g in gs for r in g])),
            "last_value": float(np.mean([g[-1]["our_value"] for g in gs])),
            "min_value": float(np.mean([min(r["our_value"] for r in g) for g in gs])),
        }
    out["by_outcome"] = by
    vals = [g[0]["our_value"] for g in games.values()]
    labels = [1 if g[0]["outcome"] == 1 else 0 for g in games.values()]
    out["auc_start"] = auc(vals, labels)
    # AUC at fixed plies (nearest challenger decision), plus mean/last value
    auc_by_ply = {}
    for ply in (10, 30, 50, 100, 150, 200):
        vv, ll = [], []
        for g in games.values():
            r = min(g, key=lambda x: abs(x["ply"] - ply))
            vv.append(r["our_value"])
            ll.append(1 if g[0]["outcome"] == 1 else 0)
        auc_by_ply[str(ply)] = auc(vv, ll)
    out["auc_by_ply"] = {k: float(v) for k, v in auc_by_ply.items() if v is not None}
    out["auc_mean_value"] = auc([float(np.mean([r["our_value"] for r in g])) for g in games.values()],
                                [1 if g[0]["outcome"] == 1 else 0 for g in games.values()])
    out["auc_last_value"] = auc([g[-1]["our_value"] for g in games.values()],
                                [1 if g[0]["outcome"] == 1 else 0 for g in games.values()])
    # value just before the first top-2 loss (previous challenger decision)
    before = {"loss": [], "draw": [], "win": []}
    before5 = {"loss": [], "draw": [], "win": []}
    for g in games.values():
        idx = next((i for i, r in enumerate(g) if r["our_top2"] < 2), None)
        if idx is None:
            continue
        lab = {1: "win", 0: "draw", -1: "loss"}[int(g[0]["outcome"])]
        if idx > 0:
            before[lab].append(g[idx - 1]["our_value"])
        before5[lab].append(g[max(0, idx - 5)]["our_value"])
    out["before_top2_loss"] = {
        lab: {
            "n": len(v),
            "prev_value_mean": float(np.mean(v)) if v else None,
            "prev_value_lt_0.25": int(sum(x < 0.25 for x in v)) if v else None,
            "prev_value_lt_0.5": int(sum(x < 0.5 for x in v)) if v else None,
            "five_before_mean": float(np.mean(before5[lab])) if before5[lab] else None,
        }
        for lab, v in before.items()
    }
    m = np.array([r["material_diff"] for r in rows])
    v = np.array([r["our_value"] for r in rows])
    out["material_value_corr"] = float(np.corrcoef(m, v)[0, 1])
    out["positive_material_low_value"] = int(((m > 0) & (v < 0.25)).sum())
    out["large_positive_material_low_value"] = int(((m > 5) & (v < 0.25)).sum())
    out["delta_ours_mean"] = float(np.mean([r["value_delta"] for r in rows]))
    out["delta_next_mean"] = float(np.mean([r["value_delta_next"] for r in rows]))
    out["worst_ours"] = sorted(
        [{"delta": r["value_delta"], "game": r["game_id"], "ply": r["ply"],
          "attacker": r["attacker_type"], "target": r["target_type"],
          "hidden": r["target_hidden"]} for r in rows],
        key=lambda x: x["delta"])[:10]
    out["worst_next"] = sorted(
        [{"delta": r["value_delta_next"], "game": r["game_id"], "ply": r["ply"],
          "attacker": r["attacker_type"], "target": r["target_type"],
          "hidden": r["target_hidden"]} for r in rows],
        key=lambda x: x["delta"])[:10]
    return out


def main():
    files = {
        "v1_openbook_dev10": "experiments/new/traj_dev10_v1openbook.jsonl",
        "value_openbook_dev10": "experiments/new/traj_dev10_valueopenbook.jsonl",
        "v1_openbook_holdout30": "experiments/new/traj_holdout_v1openbook.jsonl",
    }
    out = {}
    for label, rel in files.items():
        p = ROOT / rel
        if not p.exists():
            continue
        rows, games = load_games(p)
        out[label] = summarize(rows, games)
    outp = ROOT / "phase5/analysis/trajectory_summary.json"
    outp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
