"""Summaries for Phase 6: offline distillation + online dev/holdout."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
from study.stats import compare_paired_scores, cluster_bootstrap_score_ci, outcome_summary


def load(path):
    return [json.loads(l) for l in open(ROOT / path, encoding="utf-8") if l.strip()]


def pair_scores(recs):
    d = defaultdict(list)
    for r in recs:
        d[int(r["pair_id"])].append((r["outcome"] + 1) / 2)
    return {k: float(np.mean(v)) for k, v in d.items()}


def summarize(recs):
    out = [r["outcome"] for r in recs]
    s = outcome_summary(out)
    ci = cluster_bootstrap_score_ci(out, [r["pair_id"] for r in recs], seed=0)
    s.update({"boot_low": ci["ci_low"], "boot_high": ci["ci_high"],
              "n_pairs": len({r["pair_id"] for r in recs})})
    return s


def main():
    off = json.load(open(ROOT / "experiments/new/distill/offline_metrics.json"))
    th = json.load(open(ROOT / "experiments/new/distill/theory_models_metrics.json"))
    per = json.load(open(ROOT / "phase6/analysis/per_agent_auc.json"))
    out = {"offline": {}, "online": {}}

    # offline table: model -> dev metrics
    table = {
        "material_counts_linear": th["material_counts"]["dev"],
        "ultra_theory_linear": th["ultra_theory"]["dev"],
        "core_theory_linear": th["core_theory"]["dev"],
        "theory_only_linear": th["theory_only"]["dev"],
        "all_features_linear": off["ridge"]["dev"],
        "mlp_all_features": off["mlp"]["dev"],
    }
    out["offline"]["models"] = table
    out["offline"]["teacher_dev"] = off["teacher_metrics_dev"]
    out["offline"]["n_train_states"] = 65310
    out["offline"]["n_dev_states"] = 28292
    out["offline"]["model_features"] = {
        "material_counts_linear": 86, "ultra_theory_linear": 24, "core_theory_linear": 53,
        "theory_only_linear": 166, "all_features_linear": 1486, "mlp_all_features": 1486,
    }
    out["offline"]["group_ablations_dev_auc"] = {
        k: v["dev"]["auc_outcome"] for k, v in off["group_ablations"].items()
    }
    out["offline"]["per_agent_auc"] = per
    out["offline"]["top_theory_coefficients"] = th["theory_only"]["top_coefficients"]

    # online dev
    dev_files = {
        "llm_generic": "experiments/new/dev10_generic.jsonl",
        "llm_openbook": "experiments/new/dev10_openbook.jsonl",
        "value_openbook_teacher": "experiments/new/dev10_value_openbook.jsonl",
        "distilled_theory": "experiments/new/dev10_distilled_theory.jsonl",
        "distilled_mlp": "experiments/new/dev10_distilled_mlp.jsonl",
        "policy_mirror": "experiments/new/dev10_policy_mirror.jsonl",
    }
    dev = {k: load(v) for k, v in dev_files.items()}
    dev_res = {"conditions": {k: summarize(v) for k, v in dev.items()}, "comparisons": {}}
    base = pair_scores(dev["llm_openbook"])
    for k in ["distilled_theory", "distilled_mlp", "value_openbook_teacher", "policy_mirror"]:
        ps = pair_scores(dev[k]); common = set(ps) & set(base)
        c = compare_paired_scores({kk: ps[kk] for kk in common},
                                  {kk: base[kk] for kk in common}, n_perm=20000, seed=0)
        dev_res["comparisons"][k + "_minus_openbook"] = c
    out["online"]["dev10"] = dev_res

    # online holdout
    hold_files = {
        "llm_generic": "experiments/new/holdout_generic.jsonl",
        "llm_openbook": "experiments/new/holdout_openbook.jsonl",
        "value_openbook_teacher": "experiments/new/holdout_value_openbook.jsonl",
        "distilled_theory": "experiments/new/holdout_distilled_theory.jsonl",
        "policy_mirror": "experiments/new/holdout_ataraxos.jsonl",
    }
    hold = {}
    for k, v in hold_files.items():
        if (ROOT / v).exists():
            hold[k] = load(v)
    hold_res = {"conditions": {k: summarize(v) for k, v in hold.items()}, "comparisons": {}}
    if "llm_openbook" in hold:
        base = pair_scores(hold["llm_openbook"])
        for k in ["distilled_theory", "value_openbook_teacher", "policy_mirror", "llm_generic"]:
            if k not in hold:
                continue
            ps = pair_scores(hold[k]); common = set(ps) & set(base)
            c = compare_paired_scores({kk: ps[kk] for kk in common},
                                      {kk: base[kk] for kk in common}, n_perm=20000, seed=0)
            hold_res["comparisons"][k + "_minus_openbook"] = c
    out["online"]["holdout30"] = hold_res
    (ROOT / "phase6/analysis/summary.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps(out["offline"]["model_features"], indent=2))
    print("wrote phase6/analysis/summary.json")


if __name__ == "__main__":
    main()
