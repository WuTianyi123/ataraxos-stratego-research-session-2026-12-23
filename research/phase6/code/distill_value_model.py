"""Train small value programs to imitate the public Ataraxos value head.

Deployable artifacts:
  - a ridge-linear program over the theory features
  - an optional small MLP over the same features
The teacher labels are `y_value` in the collected dataset.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import r2_score, roc_auc_score

from study.agents.value_features import FEATURE_NAMES, FEATURE_GROUPS, build_feature_meta

try:
    import torch
    import torch.nn as nn
except Exception:  # pragma: no cover
    torch = None
    nn = None


def auc_score(score, outcome):
    mask = outcome != 0
    if mask.sum() == 0:
        return None
    y = (outcome[mask] == 1).astype(int)
    if y.min() == y.max():
        return None
    return float(roc_auc_score(y, score[mask]))


def brier(score, outcome):
    mask = outcome != 0
    if mask.sum() == 0:
        return None
    y = (outcome[mask] == 1).astype(float)
    return float(np.mean((score[mask] - y) ** 2))


def metrics(pred, y_value, y_outcome):
    return {
        "n": int(pred.size),
        "mse_teacher": float(np.mean((pred - y_value) ** 2)),
        "mae_teacher": float(np.mean(np.abs(pred - y_value))),
        "r2_teacher": float(r2_score(y_value, pred)),
        "corr_teacher": float(np.corrcoef(pred, y_value)[0, 1]),
        "auc_outcome": auc_score(pred, y_outcome),
        "brier_outcome": brier(pred, y_outcome),
    }


def split_by_game(game_index, mod=5, val_mod=4):
    tr = (game_index % mod) != val_mod
    va = ~tr
    return tr, va


def group_masks(groups):
    groups = np.asarray(groups)
    spatial = {"spatial_own", "spatial_opp", "spatial_history", "row_counts"}
    all_theory = ~np.isin(groups, list(spatial))
    return {
        "material_counts": np.isin(groups, ["own_counts", "opp_visible_counts", "opp_unknown_counts",
                                            "opp_total_counts", "dead_counts", "material", "top2",
                                            "miner_bomb"]),
        "flag": np.isin(groups, ["flag_defense", "flag_offense"]),
        "threat": np.isin(groups, ["threat"]),
        "mobility_attack": np.isin(groups, ["mobility_attack"]),
        "history": np.isin(groups, ["history"]),
        "spatial": np.isin(groups, list(spatial)),
        "theory_only": all_theory,
        "all": np.ones(len(groups), dtype=bool),
    }


def fit_linear(Xtr, ytr, Xva, yva, Xdev, ydev, yva_out, ydev_out, alpha):
    t0 = time.time()
    model = Ridge(alpha=alpha, solver="cholesky")
    model.fit(Xtr, ytr)
    pva = np.clip(model.predict(Xva), 0.0, 1.0)
    pdev = np.clip(model.predict(Xdev), 0.0, 1.0)
    return model, metrics(pva, yva, yva_out), metrics(pdev, ydev, ydev_out), time.time() - t0


def fit_mlp(Xtr, ytr, Xva, yva, yva_out, Xdev, ydev, ydev_out, hidden=(256, 128), epochs=40, lr=1e-3, seed=0, device="cuda"):
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    d = Xtr.shape[1]
    layers = []
    last = d
    for h in hidden:
        layers += [nn.Linear(last, h), nn.ReLU(), nn.Dropout(0.1)]
        last = h
    layers.append(nn.Linear(last, 1))
    model = nn.Sequential(*layers).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)
    loss_fn = nn.MSELoss()
    Xtr_t = torch.from_numpy(Xtr).float().to(device)
    ytr_t = torch.from_numpy(ytr).float().to(device).view(-1, 1)
    Xva_t = torch.from_numpy(Xva).float().to(device)
    Xdev_t = torch.from_numpy(Xdev).float().to(device)
    n = Xtr_t.shape[0]
    bs = 1024
    best = (1e9, None, 0)
    for ep in range(epochs):
        model.train()
        perm = torch.randperm(n, device=device)
        for s in range(0, n, bs):
            idx = perm[s:s+bs]
            opt.zero_grad()
            out = torch.sigmoid(model(Xtr_t[idx]))
            loss = loss_fn(out, ytr_t[idx])
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            pva = torch.sigmoid(model(Xva_t)).cpu().numpy().reshape(-1)
        mse = float(np.mean((pva - yva) ** 2))
        if mse < best[0]:
            best = (mse, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}, ep + 1)
        if best[2] and (ep + 1) - best[2] > 6:
            break
    model.load_state_dict(best[1])
    model.eval()
    with torch.no_grad():
        pva = torch.sigmoid(model(Xva_t)).cpu().numpy().reshape(-1)
        pdev = torch.sigmoid(model(Xdev_t)).cpu().numpy().reshape(-1)
    return model, metrics(pva, yva, yva_out), metrics(pdev, ydev, ydev_out), best[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", default=str(ROOT / "experiments/new/distill_train.npz"))
    ap.add_argument("--dev", default=str(ROOT / "experiments/new/distill_dev.npz"))
    ap.add_argument("--out-dir", default=str(ROOT / "experiments/new/distill"))
    ap.add_argument("--skip-mlp", action="store_true")
    ap.add_argument("--max-states", type=int, default=0)
    args = ap.parse_args()
    outdir = Path(args.out_dir); outdir.mkdir(parents=True, exist_ok=True)

    tr = np.load(args.train, allow_pickle=True)
    dv = np.load(args.dev, allow_pickle=True)
    X = tr["X"].astype(np.float32)
    y = tr["y_value"].astype(np.float32)
    yo = tr["y_outcome"].astype(np.int8)
    gi = tr["game_index"].astype(np.int64)
    Xd = dv["X"].astype(np.float32)
    yd = dv["y_value"].astype(np.float32)
    yod = dv["y_outcome"].astype(np.int8)
    if args.max_states:
        sel = np.arange(min(args.max_states, len(X)))
        X, y, yo, gi = X[sel], y[sel], yo[sel], gi[sel]
    names = list(FEATURE_NAMES) if FEATURE_NAMES else build_feature_meta()[0]
    groups = list(FEATURE_GROUPS) if FEATURE_GROUPS else build_feature_meta()[1]
    if len(names) != X.shape[1]:
        raise SystemExit(f"feature count mismatch: {len(names)} vs {X.shape[1]}")
    tr_mask, va_mask = split_by_game(gi)
    Xtr, ytr = X[tr_mask], y[tr_mask]
    Xva, yva, yva_o = X[va_mask], y[va_mask], yo[va_mask]
    mu = Xtr.mean(axis=0, dtype=np.float64).astype(np.float32)
    sd = Xtr.std(axis=0, dtype=np.float64).astype(np.float32)
    sd[sd < 1e-6] = 1.0
    Xtr_s = (Xtr - mu) / sd
    Xva_s = (Xva - mu) / sd
    Xd_s = (Xd - mu) / sd
    print(f"train={Xtr.shape} val={Xva.shape} dev={Xd.shape}", flush=True)

    # linear alpha grid (small, selected on the phase-1 validation split)
    best = None
    alphas = [0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0]
    for alpha in alphas:
        m, v, d, dt = fit_linear(Xtr_s, ytr, Xva_s, yva, Xd_s, yd, yva_o, yod, alpha)
        print(f"ridge alpha={alpha} val_mse={v['mse_teacher']:.4f} val_auc={v['auc_outcome']} dev_auc={d['auc_outcome']} {dt:.1f}s", flush=True)
        if best is None or v["mse_teacher"] < best[0]:
            best = (v["mse_teacher"], alpha, m, v, d)
    _, alpha, lin, vlin, dlin = best
    print("selected ridge alpha", alpha, "val", vlin, "dev", dlin, flush=True)
    np.savez(outdir / "distilled_linear.npz",
             coef=lin.coef_.astype(np.float32), intercept=np.array([lin.intercept_], dtype=np.float32),
             mean=mu, std=sd, feature_names=np.asarray(names, dtype=object),
             groups=np.asarray(groups, dtype=object), alpha=np.array([alpha]))
    offline = {"ridge": {"alpha": alpha, "val": vlin, "dev": dlin}}

    # group ablations (same alpha)
    masks = group_masks(groups)
    abl = {}
    for gname, mask in masks.items():
        if not mask.any():
            continue
        m, v, d, dt = fit_linear(Xtr_s[:, mask], ytr, Xva_s[:, mask], yva, Xd_s[:, mask], yd, yva_o, yod, alpha)
        abl[gname] = {"n_features": int(mask.sum()), "val": v, "dev": d}
        print(f"ablation {gname:15s} n={mask.sum():4d} val_auc={v['auc_outcome']} dev_auc={d['auc_outcome']} r2={v['r2_teacher']:.3f}", flush=True)
    offline["group_ablations"] = abl

    if not args.skip_mlp:
        torch.manual_seed(0)
        model, vmlp, dmlp, best_ep = fit_mlp(
            Xtr_s, ytr, Xva_s, yva, yva_o, Xd_s, yd, yod,
        )
        print("mlp val", vmlp, "dev", dmlp, "epoch", best_ep, flush=True)
        torch.save({"state_dict": model.state_dict(), "hidden": [256, 128], "mean": mu, "std": sd,
                    "feature_names": np.asarray(names, dtype=object), "val": vmlp, "dev": dmlp,
                    "epoch": best_ep}, outdir / "distilled_mlp.pt")
        offline["mlp"] = {"val": vmlp, "dev": dmlp, "epoch": best_ep}

    # save top coefficients for interpretation
    coef = lin.coef_.astype(np.float64)
    order = np.argsort(-np.abs(coef))
    top = [{"feature": names[i], "group": groups[i], "coef": float(coef[i])} for i in order[:50]]
    offline["top_coefficients"] = top
    offline["teacher_metrics_dev"] = {"auc_outcome": auc_score(yd, yod),
                                      "brier_outcome": brier(yd, yod),
                                      "mean": float(yd.mean())}
    (outdir / "offline_metrics.json").write_text(json.dumps(offline, indent=2, ensure_ascii=False))
    print("wrote", outdir, flush=True)


if __name__ == "__main__":
    main()
