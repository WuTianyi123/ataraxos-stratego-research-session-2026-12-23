"""Figures for Phase 6: value-head distillation experiments."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from study.stats import cluster_bootstrap_score_ci

FIG = ROOT / "phase6/figures"
FIG.mkdir(parents=True, exist_ok=True)


def score_ci(path):
    recs = [json.loads(l) for l in open(ROOT / path, encoding="utf-8") if l.strip()]
    out = [r["outcome"] for r in recs]
    ci = cluster_bootstrap_score_ci(out, [r["pair_id"] for r in recs], seed=0)
    return ci["point"], ci["ci_low"], ci["ci_high"], len(recs)


def main():
    off = json.load(open(ROOT / "experiments/new/distill/offline_metrics.json"))
    th = json.load(open(ROOT / "experiments/new/distill/theory_models_metrics.json"))
    per = json.load(open(ROOT / "phase6/analysis/per_agent_auc.json"))

    # 1) offline AUC/R2 -----------------------------------------------------
    models = [("material\n(86)", "material_counts"), ("ultra\n(24)", "ultra_theory"),
              ("core\n(53)", "core_theory"), ("theory\n(166)", "theory_only"),
              ("all-linear\n(1486)", "all"), ("MLP\n(1486)", "mlp")]
    aucs = [th[k]["dev"]["auc_outcome"] for _, k in models[:4]] + [
        off["ridge"]["dev"]["auc_outcome"], off["mlp"]["dev"]["auc_outcome"]]
    r2s = [th[k]["dev"]["r2_teacher"] for _, k in models[:4]] + [
        off["ridge"]["dev"]["r2_teacher"], off["mlp"]["dev"]["r2_teacher"]]
    labels = [m[0] for m in models]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    x = np.arange(len(labels))
    axes[0].bar(x, aucs, color="#5b8fd6", edgecolor="black")
    axes[0].axhline(off["teacher_metrics_dev"]["auc_outcome"], color="black", ls="--",
                    label="teacher AUC")
    axes[0].set_ylim(0.85, 1.0); axes[0].set_ylabel("AUC vs actual outcome (dev)")
    axes[0].set_title("Offline distillation quality")
    axes[0].legend(fontsize=8)
    axes[1].bar(x, r2s, color="#e0a35a", edgecolor="black")
    axes[1].set_ylim(0.0, 1.0); axes[1].set_ylabel("R² vs value-head teacher (dev)")
    axes[1].set_title("How much of the teacher value is explained")
    for ax in axes:
        ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=8)
        ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    fig.savefig(FIG / "offline_models.png", dpi=160)
    plt.close(fig)

    # 2) group ablations ----------------------------------------------------
    abl = off["group_ablations"]
    order = ["material_counts", "history", "spatial", "flag", "mobility_attack",
             "threat", "theory_only", "all"]
    vals = [abl[k]["dev"]["auc_outcome"] for k in order]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    y = np.arange(len(order))
    ax.barh(y, vals, color=["#5b8fd6", "#7fbf7f", "#9a8fc7", "#e0a35a", "#d6b85b", "#d67d5b", "#4fae8a", "#888888"],
            edgecolor="black")
    ax.set_yticks(y); ax.set_yticklabels(order)
    ax.set_xlim(0.5, 1.0); ax.set_xlabel("AUC vs actual outcome (dev)")
    ax.set_title("Theory-feature group ablations (ridge, dev 80 games)")
    for yi, v in zip(y, vals):
        ax.text(v + 0.005, yi, f"{v:.3f}", va="center", fontsize=8)
    ax.grid(axis="x", alpha=0.2)
    fig.tight_layout()
    fig.savefig(FIG / "group_ablations.png", dpi=160)
    plt.close(fig)

    # 3) per-agent AUC ------------------------------------------------------
    agents = ["llm_generic", "llm_openbook", "llm_value_search_generic", "llm_value_search_openbook"]
    names = ["generic", "openbook", "value-\ngeneric", "value-\nopenbook"]
    width = 0.25
    fig, ax = plt.subplots(figsize=(9, 4.2))
    x = np.arange(len(agents))
    for j, (key, color) in enumerate([("teacher", "black"), ("theory", "#5b8fd6"), ("mlp", "#e0a35a")]):
        vals = [per[a][key] for a in agents]
        ax.bar(x + (j - 1) * width, vals, width, label=key, color=color, alpha=0.8)
    ax.set_xticks(x); ax.set_xticklabels(names)
    ax.set_ylim(0.85, 1.0); ax.set_ylabel("AUC vs actual outcome (dev)")
    ax.set_title("Teacher/student AUC by state distribution")
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    fig.savefig(FIG / "per_agent_auc.png", dpi=160)
    plt.close(fig)

    # 4) online dev ---------------------------------------------------------
    online = [
        ("llm_generic v1", "experiments/new/dev10_generic.jsonl", "#9aa8b8"),
        ("llm_openbook v1", "experiments/new/dev10_openbook.jsonl", "#5b8fd6"),
        ("value head (teacher)", "experiments/new/dev10_value_openbook.jsonl", "#d65f5f"),
        ("theory linear\n(166 feats)", "experiments/new/dev10_distilled_theory.jsonl", "#4fae8a"),
        ("MLP\n(1486 feats)", "experiments/new/dev10_distilled_mlp.jsonl", "#e0a35a"),
        ("policy mirror", "experiments/new/dev10_policy_mirror.jsonl", "#888888"),
    ]
    vals, lo, hi, labels2 = [], [], [], []
    for label, path, color in online:
        p, l, h, n = score_ci(path)
        vals.append(p); lo.append(p - l); hi.append(h - p); labels2.append(label)
    fig, ax = plt.subplots(figsize=(10, 4.4))
    x = np.arange(len(vals))
    ax.bar(x, vals, yerr=[lo, hi], capsize=4, color=[o[2] for o in online], edgecolor="black")
    ax.axhline(0.5, color="black", ls=":", lw=1)
    for xi, v in zip(x, vals):
        ax.text(xi, v + 0.02, f"{v:.3f}", ha="center", fontsize=9)
    ax.set_xticks(x); ax.set_xticklabels(labels2, fontsize=8)
    ax.set_ylim(0, 1.0); ax.set_ylabel("score (W + 0.5 D) / N")
    ax.set_title("Dev10 (10 pairs): online search with distilled value programs")
    ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    fig.savefig(FIG / "online_dev.png", dpi=160)
    plt.close(fig)
    # 5) online holdout (if available) --------------------------------------
    hold_paths = [
        ("llm_generic v1", "experiments/new/holdout_generic.jsonl", "#9aa8b8"),
        ("llm_openbook v1", "experiments/new/holdout_openbook.jsonl", "#5b8fd6"),
        ("value head (teacher)", "experiments/new/holdout_value_openbook.jsonl", "#d65f5f"),
        ("theory linear\n(166 feats)", "experiments/new/holdout_distilled_theory.jsonl", "#4fae8a"),
    ]
    if all((ROOT / p).exists() for _, p, _ in hold_paths):
        vals, lo, hi, labels3, colors = [], [], [], [], []
        for label, path, color in hold_paths:
            p, l, h, n = score_ci(path)
            vals.append(p); lo.append(p - l); hi.append(h - p); labels3.append(label); colors.append(color)
        fig, ax = plt.subplots(figsize=(9, 4.4))
        x = np.arange(len(vals))
        ax.bar(x, vals, yerr=[lo, hi], capsize=4, color=colors, edgecolor="black")
        ax.axhline(0.5, color="black", ls=":", lw=1)
        for xi, v in zip(x, vals):
            ax.text(xi, v + 0.02, f"{v:.3f}", ha="center", fontsize=9)
        ax.set_xticks(x); ax.set_xticklabels(labels3, fontsize=8)
        ax.set_ylim(0, 1.0); ax.set_ylabel("score (W + 0.5 D) / N")
        ax.set_title("Holdout30 (30 pairs): online search with distilled value programs")
        ax.grid(axis="y", alpha=0.2)
        fig.tight_layout()
        fig.savefig(FIG / "online_holdout.png", dpi=160)
        plt.close(fig)
    print("wrote", FIG)


if __name__ == "__main__":
    main()
