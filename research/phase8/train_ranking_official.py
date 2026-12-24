"""Train candidate-Q ranking models on the dev10 teacher Q dataset.

Data: experiments/new/q_features_dev.npz (candidate means of the 166 theory
features, teacher Q, base scores; teacher occupancy, 20 games).

Models are linear scorers on standardized candidate features, initialized from
a candidate-Q Ridge fit.  Losses compared:
  * mse_q          : Ridge on teacher Q (candidate-level MSE)
  * pairwise_all   : pairwise logistic ranking, all candidate pairs
  * pairwise_margin: pairwise ranking weighted by teacher Q margin
  * pairwise_top   : pairwise ranking, top-participating pairs up-weighted
  * listnet        : listwise softmax (ListNet) with teacher Q as soft target
  * top1           : top-1 cross-entropy (teacher's chosen candidate)

Evaluation is game-level 5-fold CV (pair_id % 5): top1, decision regret,
captured value gain, within-decision Q R^2.  Final models are retrained on all
non-terminal decisions and saved in the deployment format (opponent-value
linear model with full 1486 features, converted from our-score coefficients).
"""
from __future__ import annotations

import argparse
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
from sklearn.linear_model import Ridge

from study.agents.value_features import build_feature_meta, build_extended_feature_meta

FEATURES = ROOT / "experiments/new/q_features_official_dev.npz"
META = ROOT / "experiments/new/q_features_official_dev_meta.json"
QDATASET = ROOT / "experiments/new/q_dataset_dev.jsonl"
MODELS = ROOT / "phase8/models"
ANALYSIS = ROOT / "phase8/analysis"
ANALYSIS.mkdir(parents=True, exist_ok=True)
MODELS.mkdir(parents=True, exist_ok=True)

METHODS = ["mse_q", "pairwise_all", "pairwise_margin"]
TEMP = 0.01
EPOCHS = 200
LR = 0.01
WD = 1e-4


def load_all():
    d = np.load(FEATURES)
    X = d["X"].astype(np.float64)
    Q = d["teacher"].astype(np.float64)
    base = d["base"].astype(np.float64)
    did = d["decision_id"].astype(np.int64)
    meta = json.load(open(META, encoding="utf-8"))
    decs = meta["decisions"]
    n_dec = len(decs)
    counts = np.bincount(did, minlength=n_dec)
    assert counts.sum() == len(Q)
    offsets = np.concatenate([[0], np.cumsum(counts)])
    qrows = [json.loads(l) for l in open(QDATASET, encoding="utf-8") if l.strip()]
    qmap = {(r["game_id"], int(r["ply"])): r for r in qrows}
    assert len(qmap) == len(qrows), "duplicate (game_id, ply) in Q dataset"
    q_for = []
    for m in decs:
        r = qmap[(m["game_id"], int(m["ply"]))]
        d_ = int(m["decision_id"])
        s, e = int(offsets[d_]), int(offsets[d_ + 1])
        assert int(r["chosen_idx"]) == int(m["chosen_idx"]), (m["game_id"], m["ply"])
        assert len(r["teacher"]) == int(m["k"]) == e - s
        assert np.allclose(np.asarray(r["teacher"], float), Q[s:e])
        assert np.allclose(np.asarray(r["base"], float), base[s:e])
        q_for.append(r)
    for i, m in enumerate(decs):
        s, e = int(offsets[i]), int(offsets[i + 1])
        b = base[s:e]
        assert np.all(np.diff(b) <= 1e-7), f"base not descending in decision {i}"
        if not m["has_terminal"]:
            jt = int(m["chosen_idx"])
            assert Q[s + jt] >= Q[s:e].max() - 1e-9
    return X, Q, base, did, decs, offsets, qrows, q_for


def decision_rows(offsets, idxs):
    parts = [np.arange(int(offsets[d]), int(offsets[d + 1])) for d in idxs]
    return np.concatenate(parts) if parts else np.zeros(0, dtype=np.int64)


def build_pad(idxs, offsets, Q, base, decs):
    max_k = max(int(decs[d]["k"]) for d in idxs)
    n = len(idxs)
    rows = np.zeros((n, max_k), dtype=np.int64)
    valid = np.zeros((n, max_k), dtype=bool)
    qpad = np.zeros((n, max_k), dtype=np.float64)
    bpad = np.zeros((n, max_k), dtype=np.float64)
    chosen = np.zeros(n, dtype=np.int64)
    for i, d in enumerate(idxs):
        s, e = int(offsets[d]), int(offsets[d + 1])
        k = e - s
        rows[i, :k] = np.arange(s, e)
        valid[i, :k] = True
        qpad[i, :k] = Q[s:e]
        bpad[i, :k] = base[s:e]
        chosen[i] = int(decs[d]["chosen_idx"])
    return rows, valid, qpad, bpad, chosen


def standardize(X, rows):
    mu = X[rows].mean(axis=0)
    sd = X[rows].std(axis=0)
    sd = np.where(sd > 1e-8, sd, 1.0)
    return mu, sd


def r2_within(q_list, p_list):
    q = np.concatenate([x - x.mean() for x in q_list])
    p = np.concatenate([x - x.mean() for x in p_list])
    ss_tot = float(np.sum(q * q))
    if ss_tot <= 0:
        return float("nan")
    return 1.0 - float(np.sum((q - p) ** 2)) / ss_tot


def metrics(pred_all, idxs, offsets, Q, base, decs):
    """Decision metrics on the given decisions; pred_all is our-score in [0,1]."""
    top1 = []
    regs = []
    sel = []
    bv = []
    tv = []
    ranks = []
    q_all = []
    p_all = []
    for d in idxs:
        s, e = int(offsets[d]), int(offsets[d + 1])
        q = Q[s:e]
        b = base[s:e]
        p = np.clip(pred_all[s:e], 0.0, 1.0)
        jt = int(decs[d]["chosen_idx"])
        jp = int(np.argmax(p + 1e-9 * b))
        top1.append(int(jp == jt))
        regs.append(float(q.max() - q[jp]))
        sel.append(float(q[jp])); bv.append(float(q[np.argmax(b)])); tv.append(float(q.max()))
        ranks.append(1 + int(np.sum((p + 1e-9 * b) > (p[jt] + 1e-9 * b[jt]))))
        q_all.append(q); p_all.append(p)
    return {
        "n": len(idxs),
        "top1": float(np.mean(top1)),
        "mean_regret": float(np.mean(regs)),
        "median_regret": float(np.median(regs)),
        "regret_gt_0.01": float(np.mean(np.asarray(regs) > 0.01)),
        "captured": float((np.mean(sel) - np.mean(bv)) / (np.mean(tv) - np.mean(bv))) if (np.mean(tv) - np.mean(bv)) > 0 else float("nan"),
        "mean_rank": float(np.mean(ranks)),
        "mean_selected": float(np.mean(sel)),
        "mean_base": float(np.mean(bv)),
        "mean_teacher_best": float(np.mean(tv)),
        "within_q_r2": r2_within(q_all, p_all),
    }


def calibrate(s, q):
    a, b = np.polyfit(s, q, 1)
    if not np.isfinite(a) or a <= 0:
        return 1.0, 0.0
    return float(a), float(b)


def fit_model(method, Z, Q, base, decs, offsets, rows, train_idx, epochs=EPOCHS):
    Zt = Z[rows]
    qt = Q[rows]
    if method == "mse_q":
        ridge = Ridge(alpha=1.0, fit_intercept=True)
        ridge.fit(Zt, qt)
        w = ridge.coef_.astype(np.float64)
        b = float(ridge.intercept_)
        Zsafe = np.nan_to_num(Z, nan=0.0, posinf=0.0, neginf=0.0)
        s_all = Zsafe @ w + b
        a, c = calibrate(s_all[rows], Q[rows])
        return s_all, (a, c), (w, b)
    ridge = Ridge(alpha=1.0, fit_intercept=True)
    ridge.fit(Zt, qt)
    w0 = ridge.coef_.astype(np.float64)
    b0 = float(ridge.intercept_)
    torch.manual_seed(0)
    model = nn.Linear(Zt.shape[1], 1)
    with torch.no_grad():
        model.weight.copy_(torch.tensor(w0.reshape(1, -1), dtype=torch.float32))
        model.bias.copy_(torch.tensor([b0], dtype=torch.float32))
    Zsafe = np.nan_to_num(Z, nan=0.0, posinf=0.0, neginf=0.0)
    Ztorch = torch.tensor(Zsafe, dtype=torch.float32)
    pad_rows, valid, qpad, bpad, chosen = build_pad(train_idx, offsets, Q, base, decs)
    pad_rows_t = torch.tensor(pad_rows, dtype=torch.long)
    valid_t = torch.tensor(valid)
    qpad_t = torch.tensor(qpad, dtype=torch.float32)
    chosen_t = torch.tensor(chosen, dtype=torch.long)
    qpad_masked = qpad_t.masked_fill(~valid_t, -1e9)
    q_target = torch.softmax(qpad_masked / TEMP, dim=1)
    pair_mask = (qpad_t[:, :, None] > qpad_t[:, None, :]) & valid_t[:, :, None] & valid_t[:, None, :]
    margin = (qpad_t[:, :, None] - qpad_t[:, None, :]) * pair_mask.float()
    idx = torch.arange(pad_rows.shape[1])
    top_flag = (idx[None, :, None] == chosen_t[:, None, None]) | (idx[None, None, :] == chosen_t[:, None, None])
    top_w = 1.0 + 5.0 * top_flag.float()
    opt = torch.optim.Adam(model.parameters(), lr=LR, weight_decay=WD)
    model.train()
    for _ in range(epochs):
        s = model(Ztorch).reshape(-1)
        s_pad = s[pad_rows_t]
        if method == "pairwise_all":
            l = F.softplus(-(s_pad[:, :, None] - s_pad[:, None, :]))
            loss = (l * pair_mask.float()).sum() / pair_mask.float().sum().clamp_min(1.0)
        elif method == "pairwise_margin":
            l = F.softplus(-(s_pad[:, :, None] - s_pad[:, None, :]))
            loss = (l * margin).sum() / margin.sum().clamp_min(1e-9)
        elif method == "pairwise_top":
            l = F.softplus(-(s_pad[:, :, None] - s_pad[:, None, :]))
            w = top_w * pair_mask.float()
            loss = (l * w).sum() / w.sum().clamp_min(1.0)
        elif method == "listnet":
            logp = torch.log_softmax(s_pad / TEMP, dim=1)
            loss = -(q_target * logp).sum(dim=1).mean()
        elif method == "top1":
            logp = torch.log_softmax(s_pad / TEMP, dim=1)
            loss = -logp[torch.arange(logp.shape[0]), chosen_t].mean()
        else:
            raise ValueError(method)
        opt.zero_grad()
        loss.backward()
        opt.step()
    model.eval()
    with torch.no_grad():
        s_all = model(Ztorch).reshape(-1).detach().cpu().numpy().astype(np.float64)
    w = model.weight.detach().cpu().numpy().reshape(-1).astype(np.float64)
    b = float(model.bias.detach().cpu().item())
    a, c = calibrate(s_all[rows], Q[rows])
    return s_all, (a, c), (w, b)


def save_deploy_model(method, mu, sd, w, b, a, c, feat_idx, sel_names, out_path):
    full_names, full_groups = build_extended_feature_meta()
    n_full = len(full_names)
    coef = np.zeros(n_full, dtype=np.float64)
    mean = np.zeros(n_full, dtype=np.float64)
    std = np.ones(n_full, dtype=np.float64)
    coef[feat_idx] = -(a * w)
    mean[feat_idx] = mu
    std[feat_idx] = sd
    intercept = 1.0 - (a * b + c)
    np.savez_compressed(
        str(out_path),
        coef=coef, intercept=float(intercept),
        mean=mean, std=std,
        feature_names=np.asarray(full_names),
        groups=np.asarray(full_groups),
        selected_features=np.asarray(sel_names),
        feature_indices=np.asarray(feat_idx, dtype=np.int64),
        source="candidate_Q_ranking",
        method=method,
        alpha=1.0,
        temp=TEMP,
    )
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=EPOCHS)
    ap.add_argument("--cv", action="store_true")
    ap.add_argument("--final", action="store_true")
    args = ap.parse_args()
    X, Q, base, did, decs, offsets, qrows, q_for = load_all()
    n_dec = len(decs)
    kept = [d for d in range(n_dec) if not decs[d]["has_terminal"]]
    pair_of = {d: int(decs[d]["pair_id"]) for d in range(n_dec)}
    pred_baseline = {}
    for name in ["theory", "mlp", "all_linear", "core", "ultra", "material"]:
        p = np.full(len(Q), np.nan)
        for d in kept:
            s, e = int(offsets[d]), int(offsets[d + 1])
            p[s:e] = np.asarray(q_for[d]["distilled"][name], dtype=np.float64)
        pred_baseline[name] = p
    # Phase 7 166-feature pairwise_all CV predictions (external reference on the same decisions)
    p7file = ROOT / "phase7/analysis/ranking_cv_preds.npz"
    if p7file.exists():
        pred_baseline["phase7_pairwise"] = np.load(p7file)["pairwise_all"]
    feat_npz = np.load(FEATURES)
    feat_idx = np.asarray(feat_npz["feature_indices"], dtype=np.int64)
    sel_names = [str(x) for x in feat_npz["feature_names"]]
    cv_results = {}
    if args.cv:
        preds = {m: np.full(len(Q), np.nan) for m in METHODS}
        fold_metrics = {m: [] for m in METHODS}
        base_metrics = {name: metrics(pred_baseline[name], kept, offsets, Q, base, decs) for name in pred_baseline}
        for f in range(5):
            val_idx = [d for d in kept if pair_of[d] % 5 == f]
            train_idx = [d for d in kept if pair_of[d] % 5 != f]
            rows = decision_rows(offsets, train_idx)
            mu, sd = standardize(X, rows)
            Z = (X - mu) / sd
            for m in METHODS:
                s_all, (a, c), _params = fit_model(m, Z, Q, base, decs, offsets, rows, train_idx, args.epochs)
                s_cal = np.clip(a * s_all + c, 0.0, 1.0)
                for d in val_idx:
                    s, e = int(offsets[d]), int(offsets[d + 1])
                    preds[m][s:e] = s_cal[s:e]
                fold_metrics[m].append(metrics(s_cal, val_idx, offsets, Q, base, decs))
            print(f"fold {f} done: val={len(val_idx)} train={len(train_idx)}", flush=True)
        for m in METHODS:
            cv_results[m] = metrics(preds[m], kept, offsets, Q, base, decs)
            cv_results[m]["folds"] = fold_metrics[m]
        for name in base_metrics:
            cv_results[name] = base_metrics[name]
        json.dump(cv_results, open(ANALYSIS / "ranking_official_cv.json", "w"), indent=2)
        np.savez_compressed(ANALYSIS / "ranking_official_cv_preds.npz",
                            **{m: preds[m] for m in METHODS},
                            **{name: pred_baseline[name] for name in pred_baseline})
        print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk in ("top1", "mean_regret", "captured", "within_q_r2")} for k, v in cv_results.items()}, indent=2), flush=True)
    if args.final:
        rows = decision_rows(offsets, kept)
        mu, sd = standardize(X, rows)
        Z = (X - mu) / sd
        final_models = {}
        for m in METHODS:
            s_all, (a, c), (w, b) = fit_model(m, Z, Q, base, decs, offsets, rows, kept, args.epochs)
            out = MODELS / f"ranking_{m}_official_linear.npz"
            save_deploy_model(m, mu, sd, w, b, a, c, feat_idx, sel_names, out)
            final_models[m] = {"file": str(out.relative_to(ROOT)), "calibration": [a, c]}
            print("saved", out, flush=True)
        json.dump(final_models, open(ANALYSIS / "ranking_official_final_models.json", "w"), indent=2)


if __name__ == "__main__":
    main()
