"""CV decision metrics for candidate-Q ranking models."""
from __future__ import annotations
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
d = json.load(open(ROOT / "phase7/analysis/ranking_cv.json"))
order = ["theory", "mlp", "mse_q", "pairwise_all", "pairwise_margin", "pairwise_top", "listnet", "top1"]
labels = ["theory\nstate-value", "MLP\nstate-value", "Q-MSE", "pairwise\nall", "pairwise\nmargin", "pairwise\ntop", "listnet", "top1"]
colors = ["#4fae8a", "#d65f5f", "#9aa8b8", "#5b8fd6", "#7fa7d9", "#a8bfe0", "#e0a35a", "#d6b85b"]
fig, axes = plt.subplots(1, 2, figsize=(12, 4.3))
x = np.arange(len(order))
top1 = [d[m]["top1"] for m in order]
reg = [d[m]["mean_regret"] for m in order]
axes[0].bar(x, top1, color=colors, edgecolor="black")
axes[0].set_ylim(0, 0.4); axes[0].set_ylabel("top-1 agreement with teacher")
axes[0].set_title("Offline CV: top-1 decision agreement")
axes[1].bar(x, reg, color=colors, edgecolor="black")
axes[1].set_ylim(0, 0.016); axes[1].set_ylabel("mean decision regret")
axes[1].set_title("Offline CV: decision regret (lower is better)")
for ax in axes:
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=7)
    ax.grid(axis="y", alpha=0.2)
fig.tight_layout()
out = ROOT / "phase7/figures/ranking_cv_models.png"
fig.savefig(out, dpi=160)
print("wrote", out)
