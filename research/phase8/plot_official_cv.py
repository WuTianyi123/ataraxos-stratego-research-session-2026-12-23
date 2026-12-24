"""CV comparison: theory / official features / Phase 7 pairwise."""
from __future__ import annotations
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
d = json.load(open(ROOT / "phase8/analysis/ranking_official_cv.json"))
order = ["theory", "mlp", "mse_q", "pairwise_all", "pairwise_margin", "phase7_pairwise"]
labels = ["theory\nstate-value", "MLP\nstate-value", "official\nQ-MSE", "official\npairwise all", "official\npairwise margin", "Phase 7\npairwise all"]
colors = ["#4fae8a", "#d65f5f", "#9aa8b8", "#5b8fd6", "#7fa7d9", "#e0a35a"]
x = np.arange(len(order))
fig, axes = plt.subplots(1, 2, figsize=(12, 4.3))
axes[0].bar(x, [d[m]["top1"] for m in order], color=colors, edgecolor="black")
axes[0].set_ylim(0, 0.4); axes[0].set_ylabel("top-1 agreement")
axes[0].set_title("CV: top-1 (higher better)")
axes[1].bar(x, [d[m]["mean_regret"] for m in order], color=colors, edgecolor="black")
axes[1].set_ylim(0, 0.016); axes[1].set_ylabel("mean decision regret")
axes[1].set_title("CV: regret (lower better)")
for ax in axes:
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=7); ax.grid(axis="y", alpha=0.2)
fig.tight_layout()
out = ROOT / "phase8/figures/official_cv.png"
fig.savefig(out, dpi=160)
print("wrote", out)
