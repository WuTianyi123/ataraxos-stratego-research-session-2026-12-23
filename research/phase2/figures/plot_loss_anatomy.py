from pathlib import Path
import json, numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
d = json.loads((ROOT / "phase2/figures/loss_anatomy_data.json").read_text())
conds = d["conditions"]
names = {"generic": "generic", "openbook": "open-book", "oracle": "oracle (cheat)"}
colors = {"generic": "#4c72b0", "openbook": "#55a868", "oracle": "#c44e52"}
fig, axes = plt.subplots(1, 3, figsize=(16.2, 5.1))
ax = axes[0]
keys = ["own_attack_hidden", "opponent_attack", "own_attack_visible"]
labs = ["our attack → hidden", "opponent attack", "our attack → visible"]
cols = ["#d95f5f", "#8da0cb", "#fdae61"]
left = np.zeros(len(conds))
for k, lab, col in zip(keys, labs, cols):
    vals = np.array([c["high_causes"].get(k, 0) for c in conds])
    ax.barh(np.arange(len(conds)), vals, left=left, color=col, label=lab)
    left += vals
for i, c in enumerate(conds):
    ax.text(left[i] + 8, i, f"{int(left[i])} Major+ losses", va="center", fontsize=9)
ax.set_yticks(np.arange(len(conds))); ax.set_yticklabels([names[c["key"]] for c in conds])
ax.invert_yaxis(); ax.set_xlim(0, max(left) * 1.28)
ax.set_xlabel("count (180 games; 3 conditions of 60)")
ax.set_title("Where our Major+ pieces are lost")
ax.legend(fontsize=8, loc="lower right")
ax.grid(axis="x", alpha=0.25)

ax = axes[1]
for c in conds:
    tr = d["trajectories"][c["key"]]; tr = [x for x in tr if x["ply"] <= 500]
    ax.plot([x["ply"] for x in tr], [x["mean"] for x in tr], color=colors[c["key"]], lw=1.8, label=names[c["key"]])
ax.axhline(0, color="black", lw=1)
ax.set_xlabel("ply"); ax.set_ylabel("mean material diff (challenger − Ataraxos)")
ax.set_title("Material trajectory (FLAG excluded)")
ax.legend(fontsize=8); ax.grid(alpha=0.25)

ax = axes[2]
x = np.arange(len(conds))
leads = np.array([c["lead5"] for c in conds]); wins = np.array([c["win5"] for c in conds])
ax.bar(x, leads, color="#cfd8dc", label="games ever led by ≥5")
ax.bar(x, wins, color="#2e8b57", label="of those, wins")
for i in range(len(conds)):
    ax.text(i, leads[i] + 1.5, f"{wins[i]} / {leads[i]} won\n({100*wins[i]/leads[i]:.1f}%)", ha="center", fontsize=8)
ax.set_xticks(x); ax.set_xticklabels([names[c["key"]] for c in conds])
ax.set_ylim(0, max(leads) + 14)
ax.set_ylabel("games"); ax.set_title("Leading does not close (ever ≥ +5 material)")
ax.legend(fontsize=8, loc="upper left"); ax.grid(axis="y", alpha=0.25)

fig.suptitle("Phase-2 loss anatomy — 180 LLM-authored games vs Ataraxos-42400 EMA policy-only", fontsize=13, fontweight="bold")
fig.tight_layout(rect=[0, 0, 1, 0.95])
out = ROOT / "phase2/figures/loss_anatomy.png"
fig.savefig(out, dpi=200); plt.close(fig)
print("wrote", out)