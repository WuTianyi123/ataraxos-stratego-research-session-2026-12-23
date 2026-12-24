"""On-policy occupancy diagnostic: student / theory / fine-tuned variants."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
d = json.load(open(ROOT / "phase9/analysis/onpolicy_cv.json"))
t = json.load(open(ROOT / "phase9/analysis/onpolicy_theory_init_cv.json"))
names = ["student\n(behavior)", "theory on\nstudent states", "student-init\nfine-tuned", "theory-init\nfine-tuned"]
vals_top1 = [d["student_actual"]["top1"], d["theory"]["top1"],
             d["finetuned"]["top1"], t["theory_init_finetuned"]["top1"]]
vals_reg = [d["student_actual"]["mean_regret"], d["theory"]["mean_regret"],
            d["finetuned"]["mean_regret"], t["theory_init_finetuned"]["mean_regret"]]
colors = ["#5b8fd6", "#4fae8a", "#e0a35a", "#c98bb9"]
x = np.arange(4)
fig, axes = plt.subplots(1, 2, figsize=(12, 4.3))
axes[0].bar(x, vals_top1, color=colors, edgecolor="black")
axes[0].set_ylim(0, 0.35); axes[0].set_ylabel("top-1 agreement with teacher")
axes[0].set_title("On the student's own occupancy")
axes[1].bar(x, vals_reg, color=colors, edgecolor="black")
axes[1].set_ylim(0, 0.016); axes[1].set_ylabel("mean decision regret")
axes[1].set_title("Student occupancy (CV for fine-tuned)")
for ax in axes:
    ax.set_xticks(x); ax.set_xticklabels(names, fontsize=7); ax.grid(axis="y", alpha=0.2)
fig.tight_layout()
out = ROOT / "phase9/figures/onpolicy_models.png"
fig.savefig(out, dpi=160)
print("wrote", out)
