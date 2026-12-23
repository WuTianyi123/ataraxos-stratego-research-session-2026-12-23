"""Statistics for the paired Stratego evaluation.

Conventions
-----------
outcome : int in {-1, 0, +1}, from the challenger's point of view
    +1 = challenger win, 0 = draw, -1 = challenger loss.
score   : (W + 0.5*D) / N = (1 + mean(outcome)) / 2, in [0, 1].
Wilson CI is for the *binary* proportion W/N ("win" vs "not a win"),
not for the 3-way score including draws.

The main inferential unit is the duplicate *pair* (same two set-ups,
colors swapped): see study/PROTOCOL.md.  The pair-cluster bootstrap
resamples whole pair clusters, never individual games.

All randomised routines take an integer seed and use numpy.random.Generator,
so identical inputs and seeds produce identical results.
"""
from __future__ import annotations

import math
from statistics import NormalDist
from typing import Any, Hashable, Mapping, Sequence

import numpy as np

__all__ = [
    "outcome_score",
    "outcome_summary",
    "wilson_ci",
    "wilson_interval",
    "clopper_pearson_upper",
    "cluster_bootstrap_score_ci",
    "sign_flip_permutation_test",
    "paired_permutation_test",
    "paired_bootstrap_diff_ci",
    "compare_paired_scores",
    "holm_bonferroni",
]


# ---------------------------------------------------------------------------
# small validation helpers
# ---------------------------------------------------------------------------

def _outcome_array(outcomes: Sequence[int]) -> np.ndarray:
    """Return a 1-D int64 array and check that all entries are in {-1, 0, 1}."""
    arr = np.asarray(list(outcomes), dtype=np.int64).reshape(-1)
    if arr.size and not np.isin(arr, (-1, 0, 1)).all():
        bad = sorted(set(arr.tolist()) - {-1, 0, 1})
        raise ValueError(f"outcomes must be in {{-1, 0, 1}}; got {bad}")
    return arr


def _check_level(level: float) -> None:
    if not (isinstance(level, (int, float)) and 0.0 < float(level) < 1.0):
        raise ValueError(f"level must be strictly between 0 and 1; got {level!r}")


def _check_wins_n(wins: int, n: int) -> None:
    if n < 0:
        raise ValueError(f"n must be >= 0; got {n}")
    if wins < 0 or wins > n:
        raise ValueError(f"wins must satisfy 0 <= wins <= n; got wins={wins}, n={n}")


def _z_two_sided(level: float) -> float:
    _check_level(level)
    return float(NormalDist().inv_cdf(0.5 + float(level) / 2.0))


def _canonical_alternative(alternative: str) -> str:
    token = str(alternative).strip().lower().replace("_", "-")
    mapping = {
        "two-sided": "two-sided",
        "twosided": "two-sided",
        "two-tail": "two-sided",
        "greater": "greater",
        "gt": "greater",
        "greater-or-equal": "greater",
        "less": "less",
        "lt": "less",
        "less-or-equal": "less",
    }
    if token not in mapping:
        raise ValueError(
            "alternative must be 'two-sided', 'greater' or 'less'; got %r" % (alternative,)
        )
    return mapping[token]


# ---------------------------------------------------------------------------
# basic outcome summaries
# ---------------------------------------------------------------------------

def outcome_score(outcomes: Sequence[int]) -> float:
    """Return (W + 0.5*D) / N for outcomes in {-1, 0, 1}."""
    arr = _outcome_array(outcomes)
    if arr.size == 0:
        raise ValueError("cannot compute score of an empty outcome sequence")
    w = int(np.count_nonzero(arr == 1))
    d = int(np.count_nonzero(arr == 0))
    return (w + 0.5 * d) / float(arr.size)


def wilson_ci(wins: int, n: int, level: float = 0.95) -> tuple[float, float]:
    """Wilson score interval for the binary proportion wins / n.

    Draws count as "non-win" for this interval.  This is intentionally a
    binomial CI for W/N, not a CI for the 3-way score (W + 0.5 D)/N.
    With n == 0 the uninformative interval (0.0, 1.0) is returned.
    """
    _check_level(level)
    _check_wins_n(wins, n)
    if n == 0:
        return (0.0, 1.0)
    z = _z_two_sided(level)
    p = float(wins) / float(n)
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


# Common alias; both names are documented.
wilson_interval = wilson_ci


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the regularized incomplete beta (NR style)."""
    maxit = 300
    eps = 3.0e-14
    fpmin = 1.0e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, maxit + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log1p(-x)
    )
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _beta_ppf_bisect(a: float, b: float, q: float) -> float:
    """Inverse of the regularized incomplete beta by bisection (fallback)."""
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if _regularized_incomplete_beta(a, b, mid) < q:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-14:
            break
    return (lo + hi) / 2.0


def clopper_pearson_upper(wins: int, n: int, level: float = 0.95) -> float:
    """One-sided Clopper-Pearson upper confidence bound for wins/n.

    Solves P(X <= wins | p) = 1 - level for p (X ~ Binomial(n, p)).
    The zero-win special case is exactly 1 - (1 - level)**(1/n).
    For wins == n the bound is 1.0; for n == 0 it is trivially 1.0.
    """
    _check_level(level)
    _check_wins_n(wins, n)
    if n == 0:
        return 1.0
    if wins >= n:
        return 1.0
    if wins == 0:
        return 1.0 - (1.0 - float(level)) ** (1.0 / float(n))

    # General case: Beta(level; wins + 1, n - wins) quantile.
    try:
        from scipy.stats import beta as _scipy_beta  # type: ignore

        return float(_scipy_beta.ppf(level, wins + 1, n - wins))
    except Exception:
        return _beta_ppf_bisect(wins + 1.0, n - wins, float(level))


def outcome_summary(outcomes: Sequence[int], level: float = 0.95) -> dict[str, Any]:
    """Return W/D/L, score, win rate, Wilson CI and Clopper-Pearson upper bound.

    Keys: n, wins, draws, losses, score, win_rate, mean_outcome,
    wilson_low, wilson_high, cp_upper, zero_win_cp_upper, level.
    zero_win_cp_upper is None unless wins == 0 (the prespecified 0-win report).
    """
    arr = _outcome_array(outcomes)
    n = int(arr.size)
    if n == 0:
        raise ValueError("outcome_summary requires at least one outcome")
    wins = int(np.count_nonzero(arr == 1))
    draws = int(np.count_nonzero(arr == 0))
    losses = int(np.count_nonzero(arr == -1))
    lo, hi = wilson_ci(wins, n, level=level)
    cp = clopper_pearson_upper(wins, n, level=level)
    return {
        "n": n,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "score": outcome_score(arr),
        "win_rate": float(wins) / float(n),
        "mean_outcome": float(arr.mean()),
        "wilson_low": float(lo),
        "wilson_high": float(hi),
        "cp_upper": float(cp),
        "zero_win_cp_upper": float(cp) if wins == 0 else None,
        "level": float(level),
    }


# ---------------------------------------------------------------------------
# pair-cluster bootstrap
# ---------------------------------------------------------------------------

def _factorize_clusters(clusters: Sequence[Hashable]) -> tuple[np.ndarray, int]:
    codes: dict[Hashable, int] = {}
    out = np.empty(len(clusters), dtype=np.int64)
    for i, c in enumerate(clusters):
        if c not in codes:
            codes[c] = len(codes)
        out[i] = codes[c]
    return out, len(codes)


def cluster_bootstrap_score_ci(
    outcomes: Sequence[int],
    clusters: Sequence[Hashable] | None = None,
    *,
    level: float = 0.95,
    n_boot: int = 10_000,
    seed: int | None = 0,
) -> dict[str, Any]:
    """Percentile pair-cluster bootstrap CI for the score.

    Whole clusters (normally pair_id clusters) are resampled with replacement;
    all games in a sampled cluster are included.  The statistic is the pooled
    score across the resampled games.  If clusters is None, each game is its
    own cluster (i.i.d. percentile bootstrap -- not the primary analysis).

    Returns: point, ci_low, ci_high, level, n, n_clusters, n_boot, seed,
    bootstrap_mean, bootstrap_sd.
    """
    _check_level(level)
    arr = _outcome_array(outcomes)
    n = int(arr.size)
    if n == 0:
        raise ValueError("cluster_bootstrap_score_ci requires at least one outcome")
    if n_boot < 1:
        raise ValueError("n_boot must be >= 1")
    if clusters is None:
        clusters = list(range(n))
    if len(clusters) != n:
        raise ValueError("outcomes and clusters must have the same length")

    codes, n_clusters = _factorize_clusters(clusters)
    sums = np.bincount(codes, weights=arr.astype(np.float64), minlength=n_clusters).astype(np.float64)
    counts = np.bincount(codes, minlength=n_clusters).astype(np.float64)

    rng = np.random.default_rng(seed)
    boot_parts: list[np.ndarray] = []
    remaining = int(n_boot)
    batch = 2000
    while remaining > 0:
        b = min(batch, remaining)
        # multinomial counts == sampling n_clusters clusters with replacement
        mult = rng.multinomial(
            n_clusters, np.full(n_clusters, 1.0 / n_clusters, dtype=np.float64), size=b
        ).astype(np.float64)
        # mean outcome in each bootstrap sample; score = (1 + mean)/2
        boot_parts.append(0.5 + 0.5 * ((mult @ sums) / (mult @ counts)))
        remaining -= b
    boot = np.concatenate(boot_parts)
    alpha = 1.0 - float(level)
    lo, hi = np.quantile(boot, [alpha / 2.0, 1.0 - alpha / 2.0])
    return {
        "point": outcome_score(arr),
        "ci_low": float(lo),
        "ci_high": float(hi),
        "level": float(level),
        "n": n,
        "n_clusters": int(n_clusters),
        "n_boot": int(n_boot),
        "seed": seed,
        "bootstrap_mean": float(boot.mean()),
        "bootstrap_sd": float(boot.std(ddof=1)) if boot.size > 1 else 0.0,
    }


# ---------------------------------------------------------------------------
# paired sign-flip permutation test
# ---------------------------------------------------------------------------

def _validate_differences(differences: Sequence[float]) -> np.ndarray:
    arr = np.asarray(list(differences), dtype=np.float64).reshape(-1)
    if arr.size == 0:
        raise ValueError("differences must be a non-empty sequence")
    if not np.isfinite(arr).all():
        raise ValueError("differences must all be finite")
    return arr


def sign_flip_permutation_test(
    differences: Sequence[float],
    *,
    null: float = 0.0,
    alternative: str = "two-sided",
    n_perm: int = 20_000,
    seed: int | None = 0,
    exact_max_n: int = 18,
) -> dict[str, Any]:
    """Paired sign-flip permutation test on difference scores.

    Tests H0: mean(differences) == null (usually null=0), using the sign-flip
    null distribution.  For a one-sample paired design with pair scores
    s_i, pass differences s_i - null.  Exact enumeration is used when the
    number of non-zero differences is <= exact_max_n; otherwise Monte Carlo.

    The statistic is sum_i sign_i * (d_i - null) (equivalently, the mean).
    p_value is chosen according to alternative; p_two_sided, p_greater and
    p_less are always returned.  Monte Carlo p-values use the standard
    add-one correction: (1 + #extreme) / (n_perm + 1).
    """
    alt = _canonical_alternative(alternative)
    if n_perm < 1:
        raise ValueError("n_perm must be >= 1")
    if exact_max_n < 0:
        raise ValueError("exact_max_n must be >= 0")
    arr = _validate_differences(differences)
    centered = arr - float(null)
    n = int(arr.size)
    nz = centered[centered != 0.0]
    nz_count = int(nz.size)

    mean_value = float(arr.mean())
    mean_diff = float(centered.mean())

    if nz_count == 0:
        return {
            "n": n,
            "n_nonzero": 0,
            "null": float(null),
            "mean_value": mean_value,
            "mean_diff": mean_diff,
            "alternative": alt,
            "p_value": 1.0,
            "p_two_sided": 1.0,
            "p_greater": 1.0,
            "p_less": 1.0,
            "exact": True,
            "n_resamples": 1,
            "seed": seed,
        }

    obs = float(centered.sum())
    eps = 1e-12 * max(1.0, float(np.sum(np.abs(centered))))

    if nz_count <= exact_max_n:
        sums = np.array([0.0], dtype=np.float64)
        for value in nz:
            sums = np.concatenate([sums + value, sums - value])
        cnt_two = int(np.count_nonzero(np.abs(sums) >= abs(obs) - eps))
        cnt_ge = int(np.count_nonzero(sums >= obs - eps))
        cnt_le = int(np.count_nonzero(sums <= obs + eps))
        total = int(sums.size)
        p_two = cnt_two / total
        p_greater = cnt_ge / total
        p_less = cnt_le / total
        exact = True
        n_resamples = total
    else:
        rng = np.random.default_rng(seed)
        cnt_two = cnt_ge = cnt_le = 0
        remaining = int(n_perm)
        batch = 5000
        while remaining > 0:
            b = min(batch, remaining)
            signs = rng.integers(0, 2, size=(b, nz_count), dtype=np.int8)
            signs = signs.astype(np.float64) * 2.0 - 1.0
            vals = signs @ nz
            cnt_two += int(np.count_nonzero(np.abs(vals) >= abs(obs) - eps))
            cnt_ge += int(np.count_nonzero(vals >= obs - eps))
            cnt_le += int(np.count_nonzero(vals <= obs + eps))
            remaining -= b
        denom = int(n_perm) + 1
        p_two = (1 + cnt_two) / denom
        p_greater = (1 + cnt_ge) / denom
        p_less = (1 + cnt_le) / denom
        exact = False
        n_resamples = int(n_perm)

    p_value = {"two-sided": p_two, "greater": p_greater, "less": p_less}[alt]
    return {
        "n": n,
        "n_nonzero": nz_count,
        "null": float(null),
        "mean_value": mean_value,
        "mean_diff": mean_diff,
        "alternative": alt,
        "p_value": float(p_value),
        "p_two_sided": float(p_two),
        "p_greater": float(p_greater),
        "p_less": float(p_less),
        "exact": exact,
        "n_resamples": int(n_resamples),
        "seed": seed,
    }


def paired_permutation_test(
    pair_scores: Sequence[float],
    *,
    null: float = 0.5,
    alternative: str = "two-sided",
    n_perm: int = 20_000,
    seed: int | None = 0,
    exact_max_n: int = 18,
) -> dict[str, Any]:
    """Sign-flip test of mean *pair-level score* against a null (default 0.5).

    pair_scores should contain one mean score per independent duplicate pair
    (e.g. (s_{i,0} + s_{i,1}) / 2).  This is the paired test for H0:
    E[pair score] = 0.5.  It is a wrapper around sign_flip_permutation_test
    with null = 0.5.
    """
    return sign_flip_permutation_test(
        pair_scores,
        null=null,
        alternative=alternative,
        n_perm=n_perm,
        seed=seed,
        exact_max_n=exact_max_n,
    )


# ---------------------------------------------------------------------------
# paired bootstrap for differences (e.g. agent A - agent B on shared pairs)
# ---------------------------------------------------------------------------

def paired_bootstrap_diff_ci(
    differences: Sequence[float],
    *,
    level: float = 0.95,
    n_boot: int = 10_000,
    seed: int | None = 0,
) -> dict[str, Any]:
    """Percentile paired bootstrap CI for the mean of paired differences.

    Resamples the n paired differences with replacement (same indices for both
    sides), which is the appropriate unit for comparing two agents on shared
    pair_ids.
    """
    _check_level(level)
    arr = _validate_differences(differences)
    n = int(arr.size)
    if n_boot < 1:
        raise ValueError("n_boot must be >= 1")
    rng = np.random.default_rng(seed)
    boot_parts: list[np.ndarray] = []
    remaining = int(n_boot)
    batch = 2000
    while remaining > 0:
        b = min(batch, remaining)
        idx = rng.integers(0, n, size=(b, n))
        boot_parts.append(arr[idx].mean(axis=1))
        remaining -= b
    boot = np.concatenate(boot_parts)
    alpha = 1.0 - float(level)
    lo, hi = np.quantile(boot, [alpha / 2.0, 1.0 - alpha / 2.0])
    return {
        "mean_diff": float(arr.mean()),
        "ci_low": float(lo),
        "ci_high": float(hi),
        "level": float(level),
        "n_pairs": n,
        "n_boot": int(n_boot),
        "seed": seed,
        "bootstrap_mean": float(boot.mean()),
        "bootstrap_sd": float(boot.std(ddof=1)) if boot.size > 1 else 0.0,
    }


def compare_paired_scores(
    a_scores: Mapping[Hashable, float],
    b_scores: Mapping[Hashable, float],
    *,
    level: float = 0.95,
    n_boot: int = 10_000,
    n_perm: int = 20_000,
    seed: int | None = 0,
    alternative: str = "two-sided",
    exact_max_n: int = 18,
) -> dict[str, Any]:
    """Compare two agents by pair-level score on shared pair keys.

    a_scores and b_scores map a shared pair key (usually pair_id) to that
    agent's mean score for the pair.  Only shared keys are used; unmatched
    keys are counted and reported.  Result includes a paired bootstrap 95% CI
    for mean(a - b) and a sign-flip permutation p-value (default two-sided).
    """
    a_keys = set(a_scores.keys())
    b_keys = set(b_scores.keys())
    common = [k for k in a_scores.keys() if k in b_keys]
    n = len(common)
    if n == 0:
        raise ValueError("compare_paired_scores: no shared pair keys")
    av = np.asarray([float(a_scores[k]) for k in common], dtype=np.float64)
    bv = np.asarray([float(b_scores[k]) for k in common], dtype=np.float64)
    diffs = av - bv

    boot = paired_bootstrap_diff_ci(
        diffs, level=level, n_boot=n_boot, seed=seed
    )
    perm = sign_flip_permutation_test(
        diffs,
        null=0.0,
        alternative=alternative,
        n_perm=n_perm,
        seed=seed,
        exact_max_n=exact_max_n,
    )
    return {
        "n_pairs": n,
        "n_only_a": len(a_keys - b_keys),
        "n_only_b": len(b_keys - a_keys),
        "mean_a": float(av.mean()),
        "mean_b": float(bv.mean()),
        "delta": float(diffs.mean()),
        "bootstrap": boot,
        "permutation": perm,
    }


def holm_bonferroni(pvalues: Sequence[float]) -> list[float]:
    """Holm-Bonferroni adjusted p-values (FWER control), order preserved."""
    p = np.asarray(list(pvalues), dtype=np.float64).reshape(-1)
    if p.size == 0:
        return []
    if ((p < 0.0) | (p > 1.0)).any():
        raise ValueError("pvalues must be in [0, 1]")
    order = np.argsort(p, kind="stable")
    m = int(p.size)
    adj = np.empty(m, dtype=np.float64)
    running = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, float(p[idx]) * (m - rank))
        running = max(running, val)
        adj[idx] = running
    return [float(x) for x in adj]
