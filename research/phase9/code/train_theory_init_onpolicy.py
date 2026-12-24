"""Fine-tune a theory-initialized ranker on the on-policy Q data."""
from __future__ import annotations
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path:
    sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))

import numpy as np
sys.path.insert(0, str(ROOT / "phase9"))
from train_onpolicy_finetune import (load_data, eval_actual, eval_pred, fit_finetune,
                                     calibrate, decision_rows, save_deploy_model,
                                     NPZ, META, THEORY, MODELS, ANALYSIS)

if __name__ == "__main__":
    X, T, S, base, did, decs, offsets, kept, meta = load_data()
    decs_pad = [dict(m, chosen_idx=int(m["teacher_chosen_idx"])) for m in decs]
    pair_of = {i: int(decs[i]["pair_id"]) for i in range(len(decs))}
    student_chosen = [int(m["student_chosen_idx"]) for m in decs]
    th = np.load(THEORY, allow_pickle=True)
    names = [str(x) for x in meta["feature_names"]]
    full = [str(x) for x in th["feature_names"]]
    idx = np.asarray([full.index(n) for n in names], dtype=np.int64)
    w0 = -th["coef"][idx].astype(np.float64)
    b0 = 1.0 - float(np.asarray(th["intercept"]).reshape(-1)[0])
    mu = th["mean"][idx].astype(np.float64)
    sd = np.where(th["std"][idx] > 1e-8, th["std"][idx], 1.0)
    feat_idx = np.load(NPZ, allow_pickle=True)["feature_indices"].astype(np.int64)
    Z = (X - mu) / sd
    cv = {"student_actual": eval_actual(student_chosen, decs, kept, T, base, offsets), "folds": []}
    pred_fold = np.full(len(T), np.nan)
    for f in range(5):
        val_idx = [i for i in kept if pair_of[i] % 5 == f]
        train_idx = [i for i in kept if pair_of[i] % 5 != f]
        s_all, w, b = fit_finetune(Z, T, base, decs_pad, offsets, train_idx, w0, b0)
        a, c = calibrate(s_all[decision_rows(offsets, train_idx)], T[decision_rows(offsets, train_idx)])
        s_cal = np.clip(a * s_all + c, 0.0, 1.0)
        for i in val_idx:
            s, e = int(offsets[i]), int(offsets[i + 1]); pred_fold[s:e] = s_cal[s:e]
        fm = eval_pred(s_cal, decs, val_idx, T, base, offsets)
        cv["folds"].append(fm)
        print("fold", f, "n", len(val_idx), "top1", round(fm["top1"], 4), "regret", round(fm["mean_regret"], 5), flush=True)
    cv["theory_init_finetuned"] = eval_pred(pred_fold, decs, kept, T, base, offsets)
    json.dump(cv, open(ANALYSIS / "onpolicy_theory_init_cv.json", "w"), indent=2)
    print(json.dumps(cv, indent=2))
    rows = decision_rows(offsets, kept)
    s_all, w, b = fit_finetune(Z, T, base, decs_pad, offsets, kept, w0, b0)
    a, c = calibrate(s_all[rows], T[rows])
    out = MODELS / "ranking_onpolicy_theory_init_linear.npz"
    save_deploy_model("onpolicy_theory_init", mu, sd, w, b, a, c, feat_idx, names, out)
    print("saved", out)
