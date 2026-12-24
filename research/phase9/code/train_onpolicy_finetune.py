"""On-policy Q / DAgger fine-tune of the Phase 7 pairwise ranker.

The student (Phase 7 pairwise_all) collects its own occupancy Q data; we
fine-tune the same linear ranker on the student's own states with teacher Q
labels (pairwise ranking), initializing from the student model.  Game-level CV
(pair_id % 5) and a final model for holdout30.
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
from train_ranking_models import (build_pad, decision_rows, calibrate, save_deploy_model)

NPZ = ROOT / "experiments/new/q_onpolicy_dev.npz"
META = ROOT / "experiments/new/q_onpolicy_dev_meta.json"
STUDENT = ROOT / "phase7/models/ranking_pairwise_all_linear.npz"
THEORY = ROOT / "experiments/new/distill/distilled_theory_only_linear.npz"
MODELS = ROOT / "phase9/models"; ANALYSIS = ROOT / "phase9/analysis"
MODELS.mkdir(parents=True, exist_ok=True); ANALYSIS.mkdir(parents=True, exist_ok=True)
EPOCHS = 200
LR = 0.01
WD = 1e-4


def load_data():
    d = np.load(NPZ, allow_pickle=True)
    X = d["X"].astype(np.float64); T = d["teacher"].astype(np.float64)
    S = d["student"].astype(np.float64); base = d["base"].astype(np.float64)
    did = d["decision_id"].astype(np.int64)
    meta = json.load(open(META, encoding="utf-8"))
    decs = meta["decisions"]
    n = len(decs)
    counts = np.bincount(did, minlength=n); offsets = np.concatenate([[0], np.cumsum(counts)])
    kept = [i for i, m in enumerate(decs) if not m["has_terminal"]]
    return X, T, S, base, did, decs, offsets, kept, meta


def eval_actual(chosen, decs, kept, T, base, offsets):
    top1, reg, sel = [], [], []
    for i in kept:
        s, e = int(offsets[i]), int(offsets[i + 1])
        q = T[s:e]; jt = int(decs[i]["teacher_chosen_idx"]); jp = int(chosen[i])
        top1.append(int(jp == jt)); reg.append(float(q.max() - q[jp])); sel.append(float(q[jp]))
    return {"n": len(kept), "top1": float(np.mean(top1)), "mean_regret": float(np.mean(reg)),
            "median_regret": float(np.median(reg)), "regret_gt_0.01": float(np.mean(np.asarray(reg) > 0.01)),
            "mean_selected": float(np.mean(sel))}


def eval_pred(pred, decs, kept, T, base, offsets):
    top1, reg, sel = [], [], []
    for i in kept:
        s, e = int(offsets[i]), int(offsets[i + 1])
        q = T[s:e]; b = base[s:e]; jt = int(decs[i]["teacher_chosen_idx"])
        jp = int(np.argmax(pred[s:e] + 1e-9 * b))
        top1.append(int(jp == jt)); reg.append(float(q.max() - q[jp])); sel.append(float(q[jp]))
    return {"n": len(kept), "top1": float(np.mean(top1)), "mean_regret": float(np.mean(reg)),
            "median_regret": float(np.median(reg)), "regret_gt_0.01": float(np.mean(np.asarray(reg) > 0.01)),
            "mean_selected": float(np.mean(sel))}


def student_init():
    st = np.load(STUDENT, allow_pickle=True)
    npz = np.load(NPZ, allow_pickle=True)
    feat_idx = npz["feature_indices"].astype(np.int64)
    w0 = -st["coef"][feat_idx].astype(np.float64)
    b0 = 1.0 - float(np.asarray(st["intercept"]).reshape(-1)[0])
    mu = st["mean"][feat_idx].astype(np.float64)
    sd = np.where(st["std"][feat_idx] > 1e-8, st["std"][feat_idx], 1.0)
    return w0, b0, mu, sd, feat_idx, [str(x) for x in npz["feature_names"]]


def theory_scores(X, feat_names):
    th = np.load(THEORY, allow_pickle=True)
    full = [str(x) for x in th["feature_names"]]
    idx = np.asarray([full.index(n) for n in feat_names], dtype=np.int64)
    coef = th["coef"][idx].astype(np.float64); mean = th["mean"][idx].astype(np.float64)
    sd = np.where(th["std"][idx] > 1e-8, th["std"][idx], 1.0)
    intc = float(np.asarray(th["intercept"]).reshape(-1)[0])
    return 1.0 - np.clip((X - mean) / sd @ coef + intc, 0.0, 1.0)


def fit_finetune(Z, T, base, decs, offsets, train_idx, w0, b0, epochs=EPOCHS):
    torch.manual_seed(0)
    model = nn.Linear(Z.shape[1], 1)
    with torch.no_grad():
        model.weight.copy_(torch.tensor(w0.reshape(1, -1), dtype=torch.float32))
        model.bias.copy_(torch.tensor([b0], dtype=torch.float32))
    Zsafe = np.nan_to_num(Z, nan=0.0, posinf=0.0, neginf=0.0)
    Zt = torch.tensor(Zsafe, dtype=torch.float32)
    pad_rows, valid, qpad, bpad, chosen = build_pad(train_idx, offsets, T, base, decs)
    pad_rows_t = torch.tensor(pad_rows, dtype=torch.long)
    valid_t = torch.tensor(valid); qpad_t = torch.tensor(qpad, dtype=torch.float32)
    pair_mask = (qpad_t[:, :, None] > qpad_t[:, None, :]) & valid_t[:, :, None] & valid_t[:, None, :]
    opt = torch.optim.Adam(model.parameters(), lr=LR, weight_decay=WD)
    model.train()
    for _ in range(epochs):
        s = model(Zt).reshape(-1); s_pad = s[pad_rows_t]
        l = F.softplus(-(s_pad[:, :, None] - s_pad[:, None, :]))
        loss = (l * pair_mask.float()).sum() / pair_mask.float().sum().clamp_min(1.0)
        opt.zero_grad(); loss.backward(); opt.step()
    model.eval()
    with torch.no_grad():
        s_all = model(Zt).reshape(-1).detach().cpu().numpy().astype(np.float64)
    w = model.weight.detach().cpu().numpy().reshape(-1).astype(np.float64)
    b = float(model.bias.detach().cpu().item())
    return s_all, w, b


if __name__ == "__main__":
    X, T, S, base, did, decs, offsets, kept, meta = load_data()
    w0, b0, mu, sd, feat_idx, sel_names = student_init()
    Z = (X - mu) / sd
    pair_of = {i: int(decs[i]["pair_id"]) for i in range(len(decs))}
    decs_pad = [dict(m, chosen_idx=int(m["teacher_chosen_idx"])) for m in decs]
    student_chosen = [int(m["student_chosen_idx"]) for m in decs]
    theory_our = theory_scores(X, sel_names)
    print("decisions", len(decs), "kept", len(kept), "candidates", len(T))
    print("student actual", json.dumps(eval_actual(student_chosen, decs, kept, T, base, offsets), indent=2))
    print("theory on student occupancy", json.dumps(eval_pred(theory_our, decs, kept, T, base, offsets), indent=2))
    cv = {"student_actual": eval_actual(student_chosen, decs, kept, T, base, offsets),
          "student_scores_argmax": eval_pred(S, decs, kept, T, base, offsets),
          "theory": eval_pred(theory_our, decs, kept, T, base, offsets), "folds": []}
    pred_fold = np.full(len(T), np.nan)
    for f in range(5):
        val_idx = [i for i in kept if pair_of[i] % 5 == f]
        train_idx = [i for i in kept if pair_of[i] % 5 != f]
        s_all, w, b = fit_finetune(Z, T, base, decs_pad, offsets, train_idx, w0, b0)
        a, c = calibrate(s_all[decision_rows(offsets, train_idx)], T[decision_rows(offsets, train_idx)])
        s_cal = np.clip(a * s_all + c, 0.0, 1.0)
        for i in val_idx:
            s, e = int(offsets[i]), int(offsets[i + 1])
            pred_fold[s:e] = s_cal[s:e]
        fm = eval_pred(s_cal, decs, val_idx, T, base, offsets)
        cv["folds"].append(fm)
        print("fold", f, "n", len(val_idx), "top1", round(fm["top1"], 4), "regret", round(fm["mean_regret"], 5), flush=True)
    cv["finetuned"] = eval_pred(pred_fold, decs, kept, T, base, offsets)
    json.dump(cv, open(ANALYSIS / "onpolicy_cv.json", "w"), indent=2)
    print(json.dumps(cv, indent=2))
    # final model on all kept on-policy decisions
    rows = decision_rows(offsets, kept)
    s_all, w, b = fit_finetune(Z, T, base, decs_pad, offsets, kept, w0, b0)
    a, c = calibrate(s_all[rows], T[rows])
    out = MODELS / "ranking_onpolicy_finetune_linear.npz"
    save_deploy_model("onpolicy_finetune", mu, sd, w, b, a, c, feat_idx, sel_names, out)
    print("saved", out)
