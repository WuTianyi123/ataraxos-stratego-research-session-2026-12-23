"""Teacher candidate-value margin (Q-dataset) vs distilled within-decision Q error."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
rows = [json.loads(l) for l in open(ROOT / "experiments/new/q_dataset_dev.jsonl", encoding="utf-8") if l.strip()]
margins = []
for r in rows:
    t = np.asarray(r["teacher"], dtype=float)
    j = int(r["chosen_idx"])
    t2 = np.max(np.delete(t, j)) if len(t) > 1 else np.nan
    margins.append(float(t[j] - t2))
vm = np.maximum(np.asarray(margins, dtype=float), 1e-7)
qm = json.load(open(ROOT / "phase6/analysis/q_metrics.json"))
th_rmse = qm["models"]["theory"]["q_rmse_within_decision"]
mlp_rmse = qm["models"]["mlp"]["q_rmse_within_decision"]

fig, axes = plt.subplots(1, 2, figsize=(11, 4.3))
ax = axes[0]
bins = np.logspace(-7, 0, 50)
ax.hist(vm, bins=bins, color="#5b8fd6", edgecolor="white")
ax.axvline(np.median(vm), color="black", ls="-", lw=1.2, label=f"median margin={np.median(vm):.4g}")
ax.axvline(th_rmse, color="#d65f5f", ls="--", lw=1.3, label=f"theory within-Q RMSE={th_rmse:.4g}")
ax.axvline(mlp_rmse, color="#e0a35a", ls="--", lw=1.3, label=f"MLP within-Q RMSE={mlp_rmse:.4g}")
ax.set_xscale("log")
ax.set_xlabel("teacher top1-top2 candidate value margin (log scale)")
ax.set_ylabel("number of teacher decisions")
ax.set_title(f"Teacher candidate margins (Q-dataset, {len(vm)} decisions)")
ax.legend(fontsize=7)
ax.grid(alpha=0.2)
ax = axes[1]
qs = [10, 25, 50, 75, 90, 95, 99]
vals = np.percentile(vm, qs)
ax.plot(qs, vals, marker="o", color="#5b8fd6")
ax.axhline(th_rmse, color="#d65f5f", ls="--", lw=1.2, label="theory within-Q RMSE")
ax.axhline(mlp_rmse, color="#e0a35a", ls="--", lw=1.2, label="MLP within-Q RMSE")
ax.set_yscale("log")
ax.set_xticks(qs)
ax.set_xlabel("percentile of teacher value margin")
ax.set_ylabel("margin (log scale)")
ax.set_title("95% of margins are below 0.05")
ax.legend(fontsize=8)
ax.grid(alpha=0.2)
fig.tight_layout()
out = ROOT / "phase6/figures/decision_margins.png"
fig.savefig(out, dpi=160)
print("wrote", out)
