"""Decision metrics on the teacher candidate Q-dataset.

The Q-dataset contains, for each teacher decision, the top-K candidates, the
teacher's candidate values, the v1 base scores, and the candidate values
predicted by each distilled model.  We compute top-1 agreement, pairwise
ranking, Kendall tau, decision regret, margin-bucketed regret, and Q R^2
(overall and within-decision) for each model.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np

Q_PATH = ROOT / "experiments/new/q_dataset_dev.jsonl"
OUT_PATH = ROOT / "phase6/analysis/q_metrics.json"

BUCKETS = [(0.0, 1e-4), (1e-4, 1e-3), (1e-3, 1e-2), (1e-2, 5e-2), (5e-2, 1e-1), (1e-1, 1.0)]
MODELS = ["theory", "mlp", "all_linear", "core", "ultra", "material"]


def kendall(a, b):
    n = len(a); conc = disc = 0
    for i in range(n):
        ai = a[i]; bi = b[i]
        for j in range(i + 1, n):
            da = ai - a[j]; db = bi - b[j]
            if da == 0 or db == 0:
                continue
            if da * db > 0:
                conc += 1
            else:
                disc += 1
    return (conc - disc) / (conc + disc) if conc + disc else np.nan


def r2(y, p):
    y = np.asarray(y, dtype=float); p = np.asarray(p, dtype=float)
    ss_res = float(np.sum((y - p) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    return 1.0 - ss_res / ss_tot if ss_tot > 0 else np.nan


def main():
    rows = [json.loads(l) for l in open(Q_PATH, encoding="utf-8") if l.strip()]
    out = {
        "n_decisions": len(rows),
        "n_games": len({r["game_id"] for r in rows}),
        "n_candidates_mean": float(np.mean([len(r["teacher"]) for r in rows])),
        "models": {},
    }
    # teacher margin / changed stats
    tm = []
    changed = []
    bm = []
    for r in rows:
        t = np.asarray(r["teacher"], dtype=float)
        b = np.asarray(r.get("base", [0.0, 0.0]), dtype=float)
        j = int(r["chosen_idx"])
        t2 = np.max(np.delete(t, j)) if len(t) > 1 else np.nan
        tm.append(float(t[j] - t2))
        changed.append(bool(r["changed"]))
        if len(b) > 1:
            bm.append(float(b[0] - b[1]))
    tm = np.asarray(tm)
    out["teacher_margin"] = {
        "median": float(np.median(tm)), "mean": float(tm.mean()),
        "q10": float(np.percentile(tm, 10)), "q25": float(np.percentile(tm, 25)),
        "q75": float(np.percentile(tm, 75)), "q90": float(np.percentile(tm, 90)),
        "q95": float(np.percentile(tm, 95)), "q99": float(np.percentile(tm, 99)),
        "lt_0.01": float((tm < 0.01).mean()), "lt_0.05": float((tm < 0.05).mean()),
        "lt_0.14": float((tm < 0.14).mean()),
        "changed_from_v1_top1": float(np.mean(changed)),
        "base_margin_median": float(np.median(bm)) if bm else np.nan,
    }

    for model in MODELS:
        rows_m = [r for r in rows if model in r.get("distilled", {})]
        if not rows_m:
            continue
        top1_same = 0
        regrets = []
        flips = 0
        reg_cond_flip = []
        pair_con = pair_dis = 0
        pair_hits = {thr: [0, 0] for thr in (0.0, 0.01, 0.05)}
        taus = []
        y_all = []; p_all = []
        y_within = []; p_within = []
        selected_values = []
        base_values = []
        teacher_best_values = []
        model_top1_base = 0
        margin_records = []
        pair_no_tie_con = pair_no_tie_dis = 0
        top2_hits = []
        top1_ranks = []
        worse_than_v1 = 0
        tie_fracs = []
        top1_tie = 0
        for r in rows_m:
            t = np.asarray(r["teacher"], dtype=float)
            p = np.asarray(r["distilled"][model], dtype=float)
            b = np.asarray(r.get("base", np.zeros_like(t)), dtype=float)
            jt = int(r["chosen_idx"])
            jp = int(np.argmax(p + 1e-9 * b))
            same = (jp == jt)
            top1_same += int(same)
            max_t = float(np.max(t))
            chosen_t = float(t[jp])
            reg = max_t - chosen_t
            regrets.append(reg)
            if not same:
                flips += 1
                reg_cond_flip.append(reg)
            selected_values.append(chosen_t)
            base_values.append(float(t[0]))
            teacher_best_values.append(max_t)
            model_top1_base += int(jp == 0)
            worse_than_v1 += int(chosen_t < float(t[0]))
            # top-2 pair and rank of the teacher's top1
            if len(t) > 1:
                j2 = int(np.argmax(np.where(np.arange(len(t)) == jt, -np.inf, t)))
                resolved = p + 1e-9 * b
                top2_hits.append(int(resolved[jt] > resolved[j2]))
                top1_ranks.append(1 + int(np.sum(resolved > resolved[jt])))
            kk = len(t)
            if kk > 1:
                ties = 0
                for i in range(kk):
                    for j in range(i + 1, kk):
                        if p[i] == p[j]:
                            ties += 1
                tie_fracs.append(ties / (kk * (kk - 1) / 2.0))
            top1_tie += int(np.sum(p == p.max()) > 1)
            # pairwise
            n = len(t)
            for i in range(n):
                for j in range(i + 1, n):
                    dt = t[i] - t[j]
                    if dt == 0:
                        continue
                    hit = (p[i] - p[j]) * dt > 0
                    pair_con += int(hit); pair_dis += int(not hit)
                    if p[i] != p[j]:
                        pair_no_tie_con += int(hit); pair_no_tie_dis += int(not hit)
                    ad = abs(dt)
                    for thr in (0.0, 0.01, 0.05):
                        if ad > thr:
                            pair_hits[thr][1] += 1
                            pair_hits[thr][0] += int(hit)
            taus.append(kendall(t, p))
            y_all.extend(t.tolist()); p_all.extend(p.tolist())
            y_within.extend((t - t.mean()).tolist())
            p_within.extend((p - p.mean()).tolist())
            # margin record
            t2 = float(np.max(np.delete(t, jt))) if len(t) > 1 else np.nan
            margin = float(t[jt] - t2)
            margin_records.append((margin, same, reg))
        taus = np.asarray(taus, dtype=float)
        margin_arr = np.asarray([x[0] for x in margin_records])
        same_arr = np.asarray([x[1] for x in margin_records])
        reg_arr = np.asarray([x[2] for x in margin_records])
        buckets = {}
        for lo, hi in BUCKETS:
            m = (margin_arr >= lo) & (margin_arr < hi)
            if m.sum() == 0:
                buckets[f"[{lo:g},{hi:g})"] = {"n": 0}
                continue
            buckets[f"[{lo:g},{hi:g})"] = {
                "n": int(m.sum()),
                "top1_agreement": float(same_arr[m].mean()),
                "mean_regret": float(reg_arr[m].mean()),
            }
        pair_acc = pair_con / (pair_con + pair_dis) if (pair_con + pair_dis) else np.nan
        out["models"][model] = {
            "top1_agreement": top1_same / len(rows_m),
            "top1_agreement_count": f"{top1_same}/{len(rows_m)}",
            "flip_rate": flips / len(rows_m),
            "model_top1_equals_v1_top1": model_top1_base / len(rows_m),
            "mean_regret": float(np.mean(regrets)),
            "median_regret": float(np.median(regrets)),
            "mean_regret_conditional_on_flip": float(np.mean(reg_cond_flip)) if reg_cond_flip else 0.0,
            "regret_gt_0.01": float(np.mean(np.asarray(regrets) > 0.01)),
            "regret_gt_0.05": float(np.mean(np.asarray(regrets) > 0.05)),
            "mean_selected_value": float(np.mean(selected_values)),
            "mean_v1_top1_value": float(np.mean(base_values)),
            "mean_teacher_best_value": float(np.mean(teacher_best_values)),
            "pairwise_accuracy": float(pair_acc),
            "pairwise_accuracy_no_ties": (pair_no_tie_con / (pair_no_tie_con + pair_no_tie_dis)) if (pair_no_tie_con + pair_no_tie_dis) else np.nan,
            "pairwise_accuracy_margin_gt_0.01": (pair_hits[0.01][0] / pair_hits[0.01][1]) if pair_hits[0.01][1] else np.nan,
            "pairwise_accuracy_margin_gt_0.05": (pair_hits[0.05][0] / pair_hits[0.05][1]) if pair_hits[0.05][1] else np.nan,
            "top2_pair_accuracy": float(np.mean(top2_hits)) if top2_hits else np.nan,
            "mean_rank_of_teacher_top1": float(np.mean(top1_ranks)) if top1_ranks else np.nan,
            "median_rank_of_teacher_top1": float(np.median(top1_ranks)) if top1_ranks else np.nan,
            "worse_than_v1_top1_rate": worse_than_v1 / len(rows_m),
            "mean_pred_pair_tie_fraction": float(np.mean(tie_fracs)) if tie_fracs else np.nan,
            "top1_tie_rate": top1_tie / len(rows_m),
            "teacher_value_gain_over_v1": float(np.mean(teacher_best_values) - np.mean(base_values)),
            "captured_value_gain": float(np.mean(selected_values) - np.mean(base_values)),
            "captured_fraction_of_teacher_gain": (float(np.mean(selected_values) - np.mean(base_values)) / float(np.mean(teacher_best_values) - np.mean(base_values))) if (np.mean(teacher_best_values) - np.mean(base_values)) > 0 else np.nan,
            "kendall_mean": float(np.nanmean(taus)) if np.isfinite(taus).any() else np.nan,
            "kendall_median": float(np.nanmedian(taus)) if np.isfinite(taus).any() else np.nan,
            "q_r2_overall": r2(y_all, p_all),
            "q_rmse_overall": float(np.sqrt(np.mean((np.asarray(y_all) - np.asarray(p_all)) ** 2))),
            "q_r2_within_decision": r2(y_within, p_within),
            "q_rmse_within_decision": float(np.sqrt(np.mean((np.asarray(y_within) - np.asarray(p_within)) ** 2))),
            "margin_buckets": buckets,
        }
    # sort a compact summary
    out["ranking_by_top1"] = sorted(
        [{"model": k, "top1_agreement": v["top1_agreement"],
          "mean_regret": v["mean_regret"], "kendall": v["kendall_mean"],
          "q_r2_within": v["q_r2_within_decision"],
          "top2_pair_accuracy": v["top2_pair_accuracy"],
          "mean_rank_of_teacher_top1": v["mean_rank_of_teacher_top1"],
          "captured_fraction_of_teacher_gain": v["captured_fraction_of_teacher_gain"]}
         for k, v in out["models"].items()],
        key=lambda x: -x["top1_agreement"])
    OUT_PATH.write_text(json.dumps(out, indent=2))
    print(json.dumps(out["ranking_by_top1"], indent=2))
    print("wrote", OUT_PATH)


if __name__ == "__main__":
    main()
