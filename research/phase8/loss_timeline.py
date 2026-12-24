"""Value-head timeline for holdout losses: ranking vs theory."""
from __future__ import annotations
import json
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ANALYSIS = ROOT / "phase8/analysis"; ANALYSIS.mkdir(parents=True, exist_ok=True)
FIG = ROOT / "phase8/figures"; FIG.mkdir(parents=True, exist_ok=True)


def load(traj, results):
    games = defaultdict(list)
    for l in open(traj, encoding="utf-8"):
        if l.strip():
            r = json.loads(l); games[r["game_id"]].append(r)
    for g in games.values():
        g.sort(key=lambda x: int(x["ply"]))
    res = {r["game_id"]: r for r in (json.loads(l) for l in open(results, encoding="utf-8") if l.strip())}
    return games, res


def timeline(games, res, outcome=-1, target=(50, 100, 200, 300, 400, 600, 800)):
    out = {}
    for ply in target:
        vals = []
        for gid, r in res.items():
            if r["outcome"] != outcome:
                continue
            rows = games.get(gid, [])
            if not rows or rows[-1]["ply"] < ply - 10:
                continue
            row = min(rows, key=lambda x: abs(int(x["ply"]) - ply))
            vals.append(float(row["our_value"]))
        out[str(ply)] = {"n": len(vals), "mean": float(np.mean(vals)) if vals else None,
                         "median": float(np.median(vals)) if vals else None}
    return out


def main():
    r_games, r_res = load(ROOT / "experiments/new/traj_holdout_ranked.jsonl",
                          ROOT / "experiments/new/holdout_ranked_pairwise_all.jsonl")
    t_games, t_res = load(ROOT / "experiments/new/traj_holdout_theory.jsonl",
                          ROOT / "experiments/new/holdout_distilled_theory.jsonl")
    out = {}
    for label, games, res in [("ranking", r_games, r_res), ("theory", t_games, t_res)]:
        out[label] = {
            "loss_all": timeline(games, res, -1),
            "win_all": timeline(games, res, 1),
            "loss_wipeout": timeline(games, {k: v for k, v in res.items() if v.get("termination") == "wipe_out"}, -1),
            "loss_flag_capture": timeline(games, {k: v for k, v in res.items() if v.get("termination") == "flag_capture"}, -1),
        }
        # loss termination counts
        out[label]["loss_termination_counts"] = {
            "wipe_out": sum(1 for r in res.values() if r["outcome"] == -1 and r.get("termination") == "wipe_out"),
            "flag_capture": sum(1 for r in res.values() if r["outcome"] == -1 and r.get("termination") == "flag_capture"),
        }
    json.dump(out, open(ANALYSIS / "loss_timeline.json", "w"), indent=2)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.3))
    ax = axes[0]
    x = np.arange(7)
    labels = ["50", "100", "200", "300", "400", "600", "800"]
    for label, color in [("ranking", "#5b8fd6"), ("theory", "#4fae8a")]:
        y = [out[label]["loss_all"][k]["mean"] for k in ["50", "100", "200", "300", "400", "600", "800"]]
        ax.plot(x, y, marker="o", label=f"{label} losses", color=color)
    ax.set_xticks(x); ax.set_xticklabels(labels)
    ax.set_xlabel("ply"); ax.set_ylabel("mean teacher value at our decisions")
    ax.set_title("Loss value trajectory (teacher value head)")
    ax.axhline(0.5, color="black", ls=":", lw=1)
    ax.legend(fontsize=8); ax.grid(alpha=0.2)
    ax = axes[1]
    labels2 = ["wipe_out", "flag_capture"]
    r = [out["ranking"]["loss_termination_counts"][k] for k in labels2]
    t = [out["theory"]["loss_termination_counts"][k] for k in labels2]
    x2 = np.arange(2)
    ax.bar(x2 - 0.2, r, 0.4, label="ranking losses", color="#5b8fd6")
    ax.bar(x2 + 0.2, t, 0.4, label="theory losses", color="#4fae8a")
    for xi, (rv, tv) in enumerate(zip(r, t)):
        ax.text(xi - 0.2, rv + 0.5, str(rv), ha="center", fontsize=9)
        ax.text(xi + 0.2, tv + 0.5, str(tv), ha="center", fontsize=9)
    ax.set_xticks(x2); ax.set_xticklabels(["wipe out", "flag capture"])
    ax.set_ylabel("number of losses")
    ax.set_title("Loss termination types")
    ax.legend(fontsize=8); ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    fig.savefig(FIG / "loss_timeline.png", dpi=160)
    print("wrote", ANALYSIS / "loss_timeline.json", FIG / "loss_timeline.png")


if __name__ == "__main__":
    main()
