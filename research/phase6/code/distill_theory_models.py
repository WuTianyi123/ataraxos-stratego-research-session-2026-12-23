"""Fit interpretable theory-feature linear value programs (deployable, no value net)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts_new") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts_new"))

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import r2_score, roc_auc_score

from study.agents.value_features import FEATURE_NAMES, FEATURE_GROUPS, build_feature_meta


def auc_score(score, outcome):
    m = outcome != 0
    if m.sum() == 0:
        return None
    y = (outcome[m] == 1).astype(int)
    return float(roc_auc_score(y, score[m])) if y.min() != y.max() else None


def metrics(pred, y_value, y_outcome):
    m = y_outcome != 0
    yb = (y_outcome[m] == 1).astype(float)
    return {
        "n": int(pred.size),
        "mse_teacher": float(np.mean((pred - y_value) ** 2)),
        "mae_teacher": float(np.mean(np.abs(pred - y_value))),
        "r2_teacher": float(r2_score(y_value, pred)),
        "corr_teacher": float(np.corrcoef(pred, y_value)[0, 1]),
        "auc_outcome": auc_score(pred, y_outcome),
        "brier_outcome": float(np.mean((pred[m] - yb) ** 2)) if m.any() else None,
    }


def split_by_game(gi, mod=5, val_mod=4):
    return (gi % mod) != val_mod


def main():
    tr = np.load(ROOT / "experiments/new/distill_train.npz", allow_pickle=True)
    dv = np.load(ROOT / "experiments/new/distill_dev.npz", allow_pickle=True)
    X = tr["X"].astype(np.float32); y = tr["y_value"].astype(np.float32)
    yo = tr["y_outcome"].astype(np.int8); gi = tr["game_index"].astype(np.int64)
    Xd = dv["X"].astype(np.float32); yd = dv["y_value"].astype(np.float32); yod = dv["y_outcome"].astype(np.int8)
    names = list(FEATURE_NAMES) if FEATURE_NAMES else build_feature_meta()[0]
    groups = list(FEATURE_GROUPS) if FEATURE_GROUPS else build_feature_meta()[1]
    names = list(names); groups = list(groups)
    tr_mask = split_by_game(gi); va_mask = ~tr_mask
    Xtr, ytr = X[tr_mask], y[tr_mask]
    Xva, yva, yva_o = X[va_mask], y[va_mask], yo[va_mask]
    mu = Xtr.mean(axis=0, dtype=np.float64).astype(np.float32)
    sd = Xtr.std(axis=0, dtype=np.float64).astype(np.float32); sd[sd < 1e-6] = 1.0
    Xtr_s = (Xtr - mu) / sd
    Xva_s = (Xva - mu) / sd
    Xd_s = (Xd - mu) / sd
    name_to_i = {n: i for i, n in enumerate(names)}
    groups_arr = np.asarray(groups)
    spatial = {"spatial_own", "spatial_opp", "spatial_history", "row_counts"}
    masks = {}
    masks["theory_only"] = ~np.isin(groups_arr, list(spatial))
    core_names = [
        "mat_diff", "own_top2", "opp_top2_known", "opp_top2_unknown", "top2_diff",
        "own_high", "opp_high_known", "opp_high_unknown", "own_miners",
        "opp_known_miners", "opp_unknown_miners", "own_bombs", "opp_known_bombs",
        "opp_unknown_bombs", "own_flag_adj_bombs", "own_flag_adj_movable",
        "own_flag_adj_enemy_visible", "own_flag_adj_enemy_hidden",
        "own_flag_guard_2", "own_flag_enemy_hidden_within_2",
        "own_flag_visible_miners_within_4", "own_flag_visible_miner_min_dist",
        "own_flag_threat_total", "own_flag_col", "opp_back_hidden_unmoved",
        "opp_back_hidden_total", "own_high_min_dist_to_opp_back",
        "own_miner_min_dist_to_opp_back", "own_high_within_3_opp_back",
        "own_miners_within_4_opp_back", "own_threat_value", "own_high_threat_value",
        "own_top2_threat_value", "own_high_adjacent_hidden", "own_top2_adjacent_hidden",
        "n_legal", "n_legal_attacks", "best_attack_payoff", "best_visible_attack_payoff",
        "best_hidden_attack_payoff", "n_visible_winning_attacks", "n_positive_attack_moves",
        "sum_positive_attack_payoff", "n_legal_visible_attacks", "n_legal_hidden_attacks",
        "own_moved", "opp_moved", "opp_hidden_unmoved", "own_hidden_count",
        "own_revealed_count", "opp_revealed_count", "num_moves_norm", "moves_since_attack_norm",
    ]
    ultra_names = [
        "mat_diff", "top2_diff", "own_high", "opp_high_known", "opp_high_unknown",
        "own_miners", "opp_unknown_miners", "opp_unknown_bombs",
        "own_flag_guard_2", "own_flag_enemy_hidden_within_2", "own_flag_visible_miners_within_4",
        "own_flag_threat_total", "opp_back_hidden_unmoved",
        "own_high_min_dist_to_opp_back", "own_miner_min_dist_to_opp_back",
        "own_threat_value", "own_high_threat_value", "best_attack_payoff",
        "n_legal", "n_legal_attacks", "n_visible_winning_attacks",
        "opp_hidden_unmoved", "num_moves_norm", "moves_since_attack_norm",
    ]
    for key, ns in [("core_theory", core_names), ("ultra_theory", ultra_names)]:
        idx = np.array([name_to_i[n] for n in ns if n in name_to_i], dtype=np.int64)
        m = np.zeros(len(names), dtype=bool); m[idx] = True
        masks[key] = m
    masks["material_counts"] = np.isin(groups_arr, ["own_counts", "opp_visible_counts", "opp_unknown_counts",
                                                     "opp_total_counts", "dead_counts", "material", "top2",
                                                     "miner_bomb"])
    alphas = [0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0]
    results = {}
    outdir = ROOT / "experiments/new/distill"; outdir.mkdir(parents=True, exist_ok=True)
    for mname, mask in masks.items():
        Xi_tr = Xtr_s[:, mask]; Xi_va = Xva_s[:, mask]; Xi_dev = Xd_s[:, mask]
        best = None
        for a in alphas:
            model = Ridge(alpha=a, solver="cholesky")
            model.fit(Xi_tr, ytr)
            pva = np.clip(model.predict(Xi_va), 0.0, 1.0)
            mse = float(np.mean((pva - yva) ** 2))
            if best is None or mse < best[0]:
                best = (mse, a, model, pva)
        mse, alpha, model, pva = best
        pva = np.clip(model.predict(Xi_va), 0.0, 1.0)
        pdev = np.clip(model.predict(Xi_dev), 0.0, 1.0)
        coef_full = np.zeros(len(names), dtype=np.float32)
        coef_full[mask] = model.coef_.astype(np.float32)
        np.savez(outdir / f"distilled_{mname}_linear.npz",
                 coef=coef_full, intercept=np.array([model.intercept_], dtype=np.float32),
                 mean=mu, std=sd, feature_names=np.asarray(names, dtype=object),
                 groups=np.asarray(groups, dtype=object),
                 selected_features=np.asarray([n for i, n in enumerate(names) if mask[i]], dtype=object),
                 alpha=np.array([alpha]))
        vm = metrics(pva, yva, yva_o); vd = metrics(pdev, yd, yod)
        results[mname] = {"n_features": int(mask.sum()), "alpha": float(alpha),
                          "val": vm, "dev": vd}
        print(f"{mname:16s} n={mask.sum():4d} alpha={alpha:6g} val_auc={vm['auc_outcome']:.3f} "
              f"dev_auc={vd['auc_outcome']:.3f} val_r2={vm['r2_teacher']:.3f} dev_r2={vd['r2_teacher']:.3f}", flush=True)
        # top coefficients among selected features
        sel = [i for i in range(len(names)) if mask[i]]
        order = np.argsort(-np.abs(coef_full[sel]))
        results[mname]["top_coefficients"] = [
            {"feature": names[sel[j]], "coef": float(coef_full[sel[j]])} for j in order[:20]
        ]
    (outdir / "theory_models_metrics.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))
    print("wrote", outdir)


if __name__ == "__main__":
    main()
