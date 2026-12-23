from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
summary = json.loads((ROOT / "experiments/analysis/final_summary.json").read_text(encoding="utf-8"))
rep = json.loads((ROOT / "experiments/analysis/final_report.json").read_text(encoding="utf-8"))
bycond = {r["condition"]: r for r in summary}

vs_at = [
    ("random vs ataraxos_ema_policy", "random", "random", "#9e9e9e"),
    ("greedy vs ataraxos_ema_policy", "greedy", "greedy", "#bdbdbd"),
    ("llm_generic vs ataraxos_ema_policy", "llm_generic", "LLM heuristic (generic)", "#4c72b0"),
    ("llm_openbook vs ataraxos_ema_policy", "llm_openbook", "LLM heuristic + open-book belief", "#55a868"),
    ("llm_heuristic_oracle vs ataraxos_ema_policy", "llm_oracle", "LLM heuristic + oracle truth", "#c44e52"),
]
labels = [r[2] for r in vs_at]
scores = np.array([bycond[r[0]]["score"] for r in vs_at])
lo = np.array([bycond[r[0]]["score"] - bycond[r[0]]["boot_lo"] for r in vs_at])
hi = np.array([bycond[r[0]]["boot_hi"] - bycond[r[0]]["score"] for r in vs_at])
colors = [r[3] for r in vs_at]
wdl = [(bycond[r[0]]["w"], bycond[r[0]]["d"], bycond[r[0]]["l"]) for r in vs_at]

fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.8), gridspec_kw={"width_ratios": [1.25, 1.0]})
ax = axes[0]
y = np.arange(len(vs_at))
ax.barh(y, scores, color=colors, alpha=0.9, edgecolor="black", linewidth=0.5)
ax.errorbar(scores, y, xerr=[lo, hi], fmt="none", ecolor="black", elinewidth=1.5, capsize=4)
ax.axvline(0.5, color="#c0392b", linestyle="--", linewidth=1.5)
ax.text(0.505, 4.35, "parity = 0.5", color="#c0392b", fontsize=9, va="top")
ax.set_yticks(y)
ax.set_yticklabels([f"{lab}\n(score {s:.1%}; W-D-L {w}-{d}-{l})" for lab, s, (w,d,l) in zip(labels, scores, wdl)], fontsize=9)
ax.set_xlim(0, 0.62)
ax.set_xlabel("score = (W + 0.5D) / N  (95% pair-cluster bootstrap CI)")
ax.set_title("Against Ataraxos-42400 EMA policy-only: 60 games each (30 paired setups)", fontsize=11)
ax.grid(axis="x", alpha=0.25)
ax.invert_yaxis()
for i, s in enumerate(scores):
    ax.text(max(s + hi[i] + 0.008, 0.012), i, f"{s:.1%}", va="center", fontsize=9, fontweight="bold")

ax = axes[1]
wins = np.array([x[0] for x in wdl]); draws = np.array([x[1] for x in wdl]); losses = np.array([x[2] for x in wdl])
n = wins + draws + losses
ax.barh(y, wins / n, color="#2e8b57", label="win")
ax.barh(y, draws / n, left=wins / n, color="#9e9e9e", label="draw")
ax.barh(y, losses / n, left=(wins + draws) / n, color="#d95f5f", label="loss")
ax.set_yticks(y)
ax.set_yticklabels(["random", "greedy", "generic", "open-book", "oracle"], fontsize=9)
ax.set_xlim(0, 1)
ax.set_xlabel("share of games")
ax.set_title("Outcome shares (same games)", fontsize=11)
ax.legend(loc="lower right", fontsize=8, framealpha=0.9)
ax.invert_yaxis()
for i in range(len(vs_at)):
    ax.text(1.01, i, f"{wins[i]} / {draws[i]} / {losses[i]}", va="center", fontsize=8)

fig.suptitle("LLM-authored training-free heuristic vs Ataraxos EMA policy-only — final pilot, 2026-12-23", fontsize=13, fontweight="bold")
fig.tight_layout(rect=[0, 0, 1, 0.97])
out = ROOT / "figures" / "final_score_summary.png"
out.parent.mkdir(exist_ok=True)
fig.savefig(out, dpi=200)
plt.close(fig)
print("wrote", out)

# --- paired comparisons figure ---
comps = rep.get("comparisons", [])
fig, ax = plt.subplots(figsize=(8.4, 3.0))
names = []
vals = []; lows = []; highs = []
for c in comps:
    if c["agent_a"] == "llm_generic" and c["agent_b"] in ("llm_openbook", "llm_heuristic_oracle"):
        names.append(("open-book - generic" if c["agent_b"] == "llm_openbook" else "oracle - generic") + f"  (p={c['p_two_sided']:.3f})")
        vals.append(-c["delta"]); lows.append(-c["ci_low"]); highs.append(-c["ci_high"])
    elif c["agent_a"] == "llm_openbook" and c["agent_b"] == "llm_heuristic_oracle":
        names.append(f"oracle - open-book  (p={c['p_two_sided']:.3f})")
        vals.append(-c["delta"]); lows.append(-c["ci_low"]); highs.append(-c["ci_high"])
if names:
    y = np.arange(len(names))
    ax.axvline(0, color="black", linewidth=1)
    ax.errorbar(vals, y, xerr=[np.array(vals)-np.array(highs), np.array(lows)-np.array(vals)], fmt="o", color="#4c72b0", capsize=4)
    ax.set_yticks(y); ax.set_yticklabels(names, fontsize=9)
    ax.set_xlabel("paired change in score (95% pair bootstrap CI)")
    ax.set_title("Exploratory paired improvements over generic LLM heuristic (same 30 pairs)")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    out2 = ROOT / "figures" / "paired_improvements.png"
    fig.savefig(out2, dpi=200); plt.close(fig); print("wrote", out2)
else:
    print("no comparisons to plot")