"""Make the Phase-5 figures."""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from study.stats import cluster_bootstrap_score_ci
FIG = ROOT / "phase5/figures"
FIG.mkdir(parents=True, exist_ok=True)


def load(f):
    return [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]


def score_ci(recs):
    outcomes = [r["outcome"] for r in recs]
    ci = cluster_bootstrap_score_ci(outcomes, [r["pair_id"] for r in recs], seed=0)
    return ci["point"], ci["ci_low"], ci["ci_high"]


def main():
    conds = {
        "generic\n1-ply heuristic": "holdout_generic.jsonl",
        "generic\nvalue search": "holdout_value_generic.jsonl",
        "openbook\n1-ply heuristic": "holdout_openbook.jsonl",
        "openbook\nvalue search": "holdout_value_openbook.jsonl",
    }
    vals, los, his = [], [], []
    for label, f in conds.items():
        recs = [r for r in load(ROOT / "experiments/new" / f) if r["pair_id"] < 20]
        p, lo, hi = score_ci(recs)
        vals.append(p); los.append(p - lo); his.append(hi - p)
    fig, ax = plt.subplots(figsize=(8, 4.6))
    colors = ["#9aa8b8", "#5b8fd6", "#e0a35a", "#d65f5f"]
    x = np.arange(len(vals))
    ax.bar(x, vals, yerr=[los, his], capsize=4, color=colors, edgecolor="black")
    ax.axhline(0.5, color="black", linestyle=":", linewidth=1, label="50% score")
    ax.axhline(0.517, color="green", linestyle="--", linewidth=1,
               label="Ataraxos policy mirror (holdout)")
    for xi, v in zip(x, vals):
        ax.text(xi, v + 0.02, f"{v:.3f}", ha="center", fontsize=10)
    ax.set_xticks(x); ax.set_xticklabels(list(conds.keys()))
    ax.set_ylim(0, 1.0); ax.set_ylabel("score (W + 0.5 D) / N")
    ax.set_title("Holdout pairs 0-19 (40 games each): belief x evaluator")
    ax.legend(loc="upper left", fontsize=8)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG / "score_2x2.png", dpi=160)
    plt.close(fig)

    # Trajectory diagnostics from the 60-game v1-openbook holdout replay
    rows = load(ROOT / "experiments/new/traj_holdout_v1openbook.jsonl")
    games = defaultdict(list)
    for r in rows:
        games[r["game_id"]].append(r)
    # scatter material vs value (downsample for readability)
    rng = np.random.default_rng(0)
    idx = rng.choice(len(rows), size=min(4000, len(rows)), replace=False)
    mx = np.array([rows[i]["material_diff"] for i in idx])
    vy = np.array([rows[i]["our_value"] for i in idx])
    outc = np.array([rows[i]["outcome"] for i in idx])
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    ax = axes[0]
    ax.scatter(mx[outc == 1], vy[outc == 1], s=5, alpha=0.35, color="tab:green", label="won")
    ax.scatter(mx[outc == -1], vy[outc == -1], s=5, alpha=0.25, color="tab:red", label="lost")
    ax.axvline(0, color="black", lw=0.8)
    ax.axhline(0.25, color="black", lw=0.8, ls="--")
    ax.set_xlabel("material difference (our - theirs, truth for diagnosis)")
    ax.set_ylabel("Ataraxos value head: our expected score")
    ax.set_title("Material is not value\n(456/10384 decisions: material>0, value<0.25)")
    ax.legend(markerscale=3, fontsize=8)
    ax.grid(alpha=0.2)
    # value just before first top-2 loss
    loss_prev, win_prev = [], []
    for g in games.values():
        k = next((i for i, r in enumerate(g) if r["our_top2"] < 2), None)
        if k is None or k == 0:
            continue
        if g[0]["outcome"] == 1:
            win_prev.append(g[k - 1]["our_value"])
        elif g[0]["outcome"] == -1:
            loss_prev.append(g[k - 1]["our_value"])
    ax = axes[1]
    parts = [win_prev, loss_prev]
    bp = ax.boxplot(parts, vert=True, patch_artist=True, widths=0.55)
    for patch, color in zip(bp["boxes"], ["#7fbf7f", "#e08a8a"]):
        patch.set_facecolor(color)
    for i, vals2 in enumerate(parts, start=1):
        ax.scatter(np.full(len(vals2), i) + rng.normal(0, 0.04, size=len(vals2)),
                   vals2, s=10, alpha=0.5, color="black")
    ax.axhline(0.5, color="black", lw=0.8, ls=":")
    ax.set_xticks([1, 2]); ax.set_xticklabels([f"won\n(n={len(win_prev)})", f"lost\n(n={len(loss_prev)})"])
    ax.set_ylabel("value head before first top-2 loss")
    ax.set_title("Top-2 loss is a marker, not the cause")
    ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    fig.savefig(FIG / "diagnosis_value.png", dpi=160)
    plt.close(fig)
    print("wrote figures to", FIG)


if __name__ == "__main__":
    main()
