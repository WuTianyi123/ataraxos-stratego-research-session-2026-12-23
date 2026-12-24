"""Fine-tune the state-value theory linear model with the pairwise ranking loss.

Same 166 features, same linear capacity, but initialized from the existing
state-value theory model (rather than from candidate-Q Ridge) and then trained
with the pairwise-all ranking loss on the dev10 teacher candidate Q data.
Game-level 5-fold CV; final model saved in deployment format.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path:
    sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, str(ROOT / "phase7"))
from train_ranking_models import (load_all, decision_rows, build_pad, metrics, calibrate,
                                  save_deploy_model, standardize, ANALYSIS, MODELS, FEATURES)

THEORY = ROOT / "experiments/new/distill/distilled_theory_only_linear.npz"
METHOD = "pairwise_all_theory_init"
OUT_CV = ANALYSIS / "ranking_theory_init_cv.json"
OUT_MODEL = MODELS / "ranking_pairwise_all_theory_init_linear.npz"
TEMP = None
EPOCHS = 200
LR = 0.01
WD = 1e-4


def theory_params(sel_names):
    th = np.load(THEORY, allow_pickle=True)
    full = [str(x) for x in th["feature_names"]]
    idx = np.asarray([full.index(n) for n in sel_names], dtype=np.int64)
    return {
        "coef_v": th["coef"][idx].astype(np.float64),
        "mean": th["mean"][idx].astype(np.float64),
        "std": th["std"][idx].astype(np.float64),
        "intercept_v": float(np.asarray(th["intercept"]).reshape(-1)[0]),
    }


def fit_pairwise_theory_init(Z, Q, base, decs, offsets, rows, train_idx, epochs=EPOCHS):
    tp = theory_params(sel_names)
    # g = our score = 1 - v = z @ (-coef_v) + (1 - intercept_v)
    w0 = -tp["coef_v"]
    b0 = 1.0 - tp["intercept_v"]
    torch.manual_seed(0)
    model = nn.Linear(Z.shape[1], 1)
    with torch.no_grad():
        model.weight.copy_(torch.tensor(w0.reshape(1, -1), dtype=torch.float32))
        model.bias.copy_(torch.tensor([b0], dtype=torch.float32))
    Zsafe = np.nan_to_num(Z, nan=0.0, posinf=0.0, neginf=0.0)
    Ztorch = torch.tensor(Zsafe, dtype=torch.float32)
    pad_rows, valid, qpad, bpad, chosen = build_pad(train_idx, offsets, Q, base, decs)
    pad_rows_t = torch.tensor(pad_rows, dtype=torch.long)
    valid_t = torch.tensor(valid)
    qpad_t = torch.tensor(qpad, dtype=torch.float32)
    pair_mask = (qpad_t[:, :, None] > qpad_t[:, None, :]) & valid_t[:, :, None] & valid_t[:, None, :]
    opt = torch.optim.Adam(model.parameters(), lr=LR, weight_decay=WD)
    model.train()
    for _ in range(epochs):
        s = model(Ztorch).reshape(-1)
        s_pad = s[pad_rows_t]
        l = F.softplus(-(s_pad[:, :, None] - s_pad[:, None, :]))
        loss = (l * pair_mask.float()).sum() / pair_mask.float().sum().clamp_min(1.0)
        opt.zero_grad()
        loss.backward()
        opt.step()
    model.eval()
    with torch.no_grad():
        s_all = model(Ztorch).reshape(-1).detach().cpu().numpy().astype(np.float64)
    w = model.weight.detach().cpu().numpy().reshape(-1).astype(np.float64)
    b = float(model.bias.detach().cpu().item())
    return s_all, w, b


if __name__ == "__main__":
    X, Q, base, did, decs, offsets, qrows, q_for = load_all()
    kept = [d for d in range(len(decs)) if not decs[d]["has_terminal"]]
    pair_of = {d: int(decs[d]["pair_id"]) for d in range(len(decs))}
    feat_npz = np.load(FEATURES)
    feat_idx = np.asarray(feat_npz["feature_indices"], dtype=np.int64)
    sel_names = [str(x) for x in feat_npz["feature_names"]]
    tp = theory_params(sel_names)
    mu, sd = tp["mean"], tp["std"]
    sd = np.where(sd > 1e-8, sd, 1.0)
    Z = (X - mu) / sd
    # baseline theory predictions on Q decisions
    pred_theory = {}
    p = np.full(len(Q), np.nan)
    for d in kept:
        s, e = int(offsets[d]), int(offsets[d + 1])
        p[s:e] = np.asarray(q_for[d]["distilled"]["theory"], dtype=np.float64)
    pred_theory["theory"] = p
    cv = {}
    # per-fold and pooled predictions
    pred_fold = np.full(len(Q), np.nan)
    fold_metrics = []
    for f in range(5):
        val_idx = [d for d in kept if pair_of[d] % 5 == f]
        train_idx = [d for d in kept if pair_of[d] % 5 != f]
        rows = decision_rows(offsets, train_idx)
        s_all, w, b = fit_pairwise_theory_init(Z, Q, base, decs, offsets, rows, train_idx)
        a, c = calibrate(s_all[rows], Q[rows])
        s_cal = np.clip(a * s_all + c, 0.0, 1.0)
        for d in val_idx:
            s, e = int(offsets[d]), int(offsets[d + 1])
            pred_fold[s:e] = s_cal[s:e]
        fm = metrics(s_cal, val_idx, offsets, Q, base, decs)
        fold_metrics.append(fm)
        print("fold", f, "top1", round(fm["top1"], 4), "regret", round(fm["mean_regret"], 5), "captured", round(fm["captured"], 4), flush=True)
    cv[METHOD] = metrics(pred_fold, kept, offsets, Q, base, decs)
    cv[METHOD]["folds"] = fold_metrics
    cv["theory"] = metrics(pred_theory["theory"], kept, offsets, Q, base, decs)
    json.dump(cv, open(OUT_CV, "w"), indent=2)
    np.savez_compressed(ANALYSIS / "ranking_theory_init_preds.npz",
                        theory_init=pred_fold, theory=pred_theory["theory"])
    rows = decision_rows(offsets, kept)
    s_all, w, b = fit_pairwise_theory_init(Z, Q, base, decs, offsets, rows, kept)
    a, c = calibrate(s_all[rows], Q[rows])
    save_deploy_model(METHOD, mu, sd, w, b, a, c, feat_idx, sel_names, OUT_MODEL)
    print("saved", OUT_MODEL)
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk in ("top1", "mean_regret", "captured", "within_q_r2")} for k, v in cv.items()}, indent=2))
