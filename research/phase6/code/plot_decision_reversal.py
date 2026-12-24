"""Scatter: state R^2 / Q overall R^2 vs top-1 decision agreement."""
from __future__ import annotations
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
off = json.load(open(ROOT / "experiments/new/distill/offline_metrics.json"))
th = json.load(open(ROOT / "experiments/new/distill/theory_models_metrics.json"))
q = json.load(open(ROOT / "phase6/analysis/q_metrics.json"))
models = ["theory", "core", "mlp", "all_linear", "ultra", "material"]
state_r2 = {
    "theory": th["theory_only"]["dev"]["r2_teacher"],
    "core": th["core_theory"]["dev"]["r2_teacher"],
    "mlp": off["mlp"]["dev"]["r2_teacher"],
    "all_linear": off["ridge"]["dev"]["r2_teacher"],
    "ultra": th["ultra_theory"]["dev"]["r2_teacher"],
    "material": th["material_counts"]["dev"]["r2_teacher"],
}
fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
for ax, xs, xlabel in [
    (axes[0], state_r2, "state-value R² vs value-head teacher (dev)"),
    (axes[1], {m: q["models"][m]["q_r2_overall"] for m in models}, "Q overall R² vs teacher Q (Q-dataset)"),
]:
    y = {m: q["models"][m]["top1_agreement"] for m in models}
    ax.scatter([xs[m] for m in models], [y[m] for m in models], s=50, color="#5b8fd6")
    for m in models:
        ax.annotate(m, (xs[m], y[m]), textcoords="offset points", xytext=(5, 4), fontsize=8)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("top-1 agreement with teacher")
    ax.grid(alpha=0.2)
axes[0].set_title("Higher state R² does not mean better decisions")
axes[1].set_title("Same for Q overall R²")
fig.tight_layout()
out = ROOT / "phase6/figures/decision_metric_reversal.png"
fig.savefig(out, dpi=160)
print("wrote", out)
