"""Result-analysis CLI and markdown renderer for local Stratego evaluations.

Typical usage
-------------
    python -m study.analyze experiments/results/*.jsonl
    python -m study.analyze --input experiments/results --out report.md
    python -m study.analyze --input experiments/results --compare A B

Input is JSONL, one game per line.  Required: outcome (in {-1, 0, +1} from the
challenger's point of view).  Expected/optional: run_id, agent, opponent,
pair_id, challenger_color (0/1), plies, termination, duration_sec, setup_*,
error, game_id, seed.  Records with a non-empty error field (or
termination == "error") are excluded from the main analysis by default and
reported separately; use --include-errors to count their recorded outcome.
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from study import stats
else:
    from . import stats

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT_DIR = ROOT / "experiments" / "results"


# ---------------------------------------------------------------------------
# Input loading and normalisation
# ---------------------------------------------------------------------------

_OUTCOME_WORDS = {
    "1": 1,
    "+1": 1,
    "win": 1,
    "w": 1,
    "0": 0,
    "draw": 0,
    "d": 0,
    "tie": 0,
    "-1": -1,
    "loss": -1,
    "lose": -1,
    "l": -1,
}
_COLOR_WORDS = {
    "0": 0,
    "red": 0,
    "p0": 0,
    "player0": 0,
    "1": 1,
    "blue": 1,
    "p1": 1,
    "player1": 1,
}


def coerce_outcome(value: Any) -> int:
    """Coerce an outcome to -1 / 0 / +1 (also accepts W/D/L words)."""
    if isinstance(value, bool):
        raise ValueError("boolean is not a valid outcome")
    if isinstance(value, (int, np.integer)):
        iv = int(value)
        if iv in (-1, 0, 1):
            return iv
        raise ValueError(f"outcome must be -1, 0 or +1; got {value!r}")
    if isinstance(value, (float, np.floating)):
        fv = float(value)
        if math.isfinite(fv) and fv.is_integer() and int(fv) in (-1, 0, 1):
            return int(fv)
        raise ValueError(f"outcome must be -1, 0 or +1; got {value!r}")
    if isinstance(value, str) and value.strip().lower() in _OUTCOME_WORDS:
        return _OUTCOME_WORDS[value.strip().lower()]
    raise ValueError(f"cannot coerce outcome from {value!r}")


def coerce_color(value: Any) -> int | None:
    """Coerce challenger_color to 0/1.  None/empty -> None."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("boolean is not a valid challenger_color")
    if isinstance(value, (int, np.integer)):
        if int(value) in (0, 1):
            return int(value)
        raise ValueError(f"challenger_color must be 0 or 1; got {value!r}")
    if isinstance(value, (float, np.floating)):
        fv = float(value)
        if fv.is_integer() and int(fv) in (0, 1):
            return int(fv)
        raise ValueError(f"challenger_color must be 0 or 1; got {value!r}")
    if isinstance(value, str):
        s = value.strip().lower()
        if s == "":
            return None
        if s in _COLOR_WORDS:
            return _COLOR_WORDS[s]
    raise ValueError(f"cannot coerce challenger_color from {value!r}")


def _text(value: Any, default: str) -> str:
    if value is None:
        return default
    s = str(value).strip()
    return s if s else default


def _float_or_none(value: Any) -> float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _int_or_none(value: Any) -> int | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return int(round(f)) if math.isfinite(f) else None


def resolve_input_paths(specs: Sequence[str] | None) -> list[Path]:
    """Expand files, directories and globs into a de-duplicated list of .jsonl paths."""
    if not specs:
        specs = [str(DEFAULT_INPUT_DIR)]
    paths: list[Path] = []
    seen: set[str] = set()

    def _add(p: Path) -> None:
        key = str(p.resolve())
        if key not in seen and p.is_file():
            seen.add(key)
            paths.append(p)

    for spec in specs:
        s = str(spec)
        p = Path(s)
        if p.is_dir():
            matches = sorted(p.glob("*.jsonl"))
            if not matches:
                matches = sorted(p.rglob("*.jsonl"))
            for m in matches:
                _add(m)
        elif glob.has_magic(s):
            for m in sorted(glob.glob(s, recursive=True)):
                _add(Path(m))
        elif p.is_file():
            _add(p)
        else:
            raise FileNotFoundError(f"input path not found: {s}")

    if not paths:
        raise FileNotFoundError(
            "no .jsonl result files found (looked in: %s)" % ", ".join(map(str, specs))
        )
    return paths


def load_jsonl(paths: Sequence[Path | str]) -> list[dict[str, Any]]:
    """Read JSONL files (a JSON array file is also accepted for convenience)."""
    records: list[dict[str, Any]] = []
    for p in paths:
        path = Path(p)
        text = path.read_text(encoding="utf-8-sig")
        if not text.strip():
            continue
        stripped = text.lstrip()
        if stripped.startswith("["):
            try:
                rows = json.loads(text)
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}: invalid JSON array: {e}") from e
            if not isinstance(rows, list):
                raise ValueError(f"{path}: expected a JSON array")
            for r in rows:
                if not isinstance(r, dict):
                    raise ValueError(f"{path}: expected objects in JSON array")
                records.append(r)
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{lineno}: invalid JSON: {e}") from e
            if not isinstance(obj, dict):
                raise ValueError(f"{path}:{lineno}: expected a JSON object")
            records.append(obj)
    return records


def normalize_records(raw_records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Validate fields and add derived keys used by the analysis.

    Adds: is_error, has_pair_id, pair_key, _cluster, setup_signature.
    If pair_id is missing, each record becomes its own cluster (with a warning
    recorded in report metadata by the caller).  The original record is not
    modified.
    """
    out: list[dict[str, Any]] = []
    for i, rec in enumerate(raw_records):
        if not isinstance(rec, Mapping):
            raise ValueError(f"record #{i}: expected a JSON object")
        if "outcome" not in rec:
            raise ValueError(f"record #{i}: missing required field 'outcome'")
        try:
            outcome = coerce_outcome(rec.get("outcome"))
        except ValueError as e:
            raise ValueError(f"record #{i}: {e}") from e

        run_id = _text(rec.get("run_id"), "default")
        agent = _text(rec.get("agent"), "unknown")
        opponent = _text(rec.get("opponent"), "unknown")

        raw_pair = rec.get("pair_id")
        has_pair = raw_pair is not None and str(raw_pair).strip() != ""
        pair_key = str(raw_pair) if has_pair else f"__row_{i}"

        raw_color = rec.get("challenger_color")
        try:
            color = coerce_color(raw_color)
        except ValueError as e:
            raise ValueError(f"record #{i}: {e}") from e

        termination = _text(rec.get("termination"), "unknown")
        is_error = bool(rec.get("error")) or termination.lower() == "error" or bool(
            rec.get("_is_error")
        )
        cluster: tuple[Any, ...]
        if has_pair:
            # Include agent/opponent so that pooling multiple conditions never
            # merges two different matches that happen to share (run_id, pair_id).
            cluster = ("run", run_id, "agent", agent, "opp", opponent, "pair", pair_key)
        else:
            cluster = ("run", run_id, "agent", agent, "opp", opponent, "row", i)

        setup_ch = rec.get("setup_challenger")
        setup_op = rec.get("setup_opponent")
        if setup_ch is None:
            setup_ch = rec.get("setup_id")
        setup_ch = None if setup_ch is None else str(setup_ch)
        setup_op = None if setup_op is None else str(setup_op)

        out.append(
            {
                "record_index": i,
                "run_id": run_id,
                "agent": agent,
                "opponent": opponent,
                "pair_id": pair_key,
                "has_pair_id": has_pair,
                "challenger_color": color,
                "outcome": outcome,
                "plies": _int_or_none(rec.get("plies")),
                "termination": termination,
                "duration_sec": _float_or_none(rec.get("duration_sec")),
                "think_sec": _float_or_none(rec.get("think_sec")),
                "setup_challenger": setup_ch,
                "setup_opponent": setup_op,
                "game_id": rec.get("game_id"),
                "seed": rec.get("seed"),
                "is_error": bool(is_error),
                "error": rec.get("error"),
                "cluster": cluster,
            }
        )
    return out


def _group_key(rec: Mapping[str, Any], group_by: str) -> str:
    if group_by == "matchup":
        return f"{rec['agent']} vs {rec['opponent']}"
    if group_by == "agent":
        return f"agent={rec['agent']}"
    if group_by == "opponent":
        return f"opponent={rec['opponent']}"
    if group_by == "run":
        return f"run={rec['run_id']}"
    if group_by == "none":
        return "All"
    raise ValueError(f"unknown group_by: {group_by!r}")


def group_records(records: Sequence[Mapping[str, Any]], group_by: str = "matchup") -> list[tuple[str, list[dict[str, Any]]]]:
    """Return [(label, records)] sorted by label."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        groups[_group_key(r, group_by)].append(dict(r))
    return [(k, groups[k]) for k in sorted(groups)]


def pair_level_scores(records: Sequence[Mapping[str, Any]]) -> dict[Any, float]:
    """Map cluster -> mean score (0.5 + 0.5*mean outcome) across its games."""
    by: dict[Any, list[int]] = defaultdict(list)
    for r in records:
        by[r["cluster"]].append(int(r["outcome"]))
    return {k: 0.5 + 0.5 * float(np.mean(v)) for k, v in by.items()}


def summarize_records(
    records: Sequence[Mapping[str, Any]],
    *,
    level: float = 0.95,
    n_boot: int = 10_000,
    n_perm: int = 20_000,
    seed: int | None = 0,
) -> dict[str, Any]:
    """Full summary for one non-empty set of normalised valid records."""
    n = len(records)
    if n == 0:
        raise ValueError("summarize_records requires at least one record")
    outcomes = [int(r["outcome"]) for r in records]
    s = stats.outcome_summary(outcomes, level=level)

    clusters = [r["cluster"] for r in records]
    boot = stats.cluster_bootstrap_score_ci(
        outcomes, clusters, level=level, n_boot=n_boot, seed=seed
    )

    pm = pair_level_scores(records)
    pair_scores = np.asarray(list(pm.values()), dtype=np.float64)
    if pair_scores.size > 0:
        perm = stats.paired_permutation_test(
            pair_scores, null=0.5, alternative="two-sided", n_perm=n_perm, seed=seed
        )
    else:  # pragma: no cover - impossible for non-empty records
        perm = None

    s["n_pairs"] = int(pair_scores.size)
    s["pair_mean_score"] = float(pair_scores.mean()) if pair_scores.size else None
    s["bootstrap"] = boot
    s["permutation"] = perm
    return s


# ---------------------------------------------------------------------------
# Agent-vs-agent paired comparisons on shared pair keys
# ---------------------------------------------------------------------------

def _pair_scores_by_pair_id(records: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    """Map pair_id -> mean score for one (agent, opponent) condition."""
    by: dict[str, list[int]] = defaultdict(list)
    for r in records:
        if not r.get("has_pair_id"):
            continue
        by[str(r["pair_id"])].append(int(r["outcome"]))
    return {k: 0.5 + 0.5 * float(np.mean(v)) for k, v in by.items()}


def _setup_sigs(records: Sequence[Mapping[str, Any]]) -> dict[str, set]:
    by: dict[str, set] = defaultdict(set)
    for r in records:
        if not r.get("has_pair_id"):
            continue
        ch = r.get("setup_challenger")
        op = r.get("setup_opponent")
        if ch is not None or op is not None:
            by[str(r["pair_id"])].add((ch, op))
    return by


def build_comparisons(
    records: Sequence[Mapping[str, Any]],
    compare_specs: Sequence[Sequence[str]],
    *,
    level: float = 0.95,
    n_boot: int = 10_000,
    n_perm: int = 20_000,
    seed: int | None = 0,
) -> list[dict[str, Any]]:
    """Build paired A-vs-B comparisons for each specified agent pair.

    Matching is per opponent and uses the pair_id key, so both agents must
    have been evaluated on the same pair scenario set.  Only shared pair_ids
    enter the paired test.  setup_challenger/setup_opponent are compared when
    present as an additional sanity check.
    """
    out: list[dict[str, Any]] = []
    for spec in compare_specs:
        if len(spec) != 2:
            raise ValueError(f"--compare expects two agent names; got {spec!r}")
        a, b = str(spec[0]), str(spec[1])
        a_recs = [r for r in records if r["agent"] == a]
        b_recs = [r for r in records if r["agent"] == b]
        common_opps = sorted({r["opponent"] for r in a_recs} & {r["opponent"] for r in b_recs})
        if not common_opps:
            out.append(
                {
                    "agent_a": a,
                    "agent_b": b,
                    "opponent": None,
                    "error": "no common opponent between the two selected agents",
                }
            )
            continue

        for opp in common_opps:
            ar = [r for r in a_recs if r["opponent"] == opp]
            br = [r for r in b_recs if r["opponent"] == opp]
            sa = _pair_scores_by_pair_id(ar)
            sb = _pair_scores_by_pair_id(br)
            if not sa or not sb:
                out.append(
                    {
                        "agent_a": a,
                        "agent_b": b,
                        "opponent": opp,
                        "error": "one side has no records with pair_id",
                    }
                )
                continue
            common = [k for k in sa if k in sb]
            if not common:
                out.append(
                    {
                        "agent_a": a,
                        "agent_b": b,
                        "opponent": opp,
                        "error": "no shared pair_id (were the same scenarios/seeds used?)",
                    }
                )
                continue

            comp = stats.compare_paired_scores(
                sa, sb, level=level, n_boot=n_boot, n_perm=n_perm, seed=seed
            )

            siga = _setup_sigs(ar)
            sigb = _setup_sigs(br)
            checked = matched = 0
            for k in common:
                if k in siga and k in sigb and siga[k] and sigb[k]:
                    checked += 1
                    if siga[k] == sigb[k]:
                        matched += 1

            out.append(
                {
                    "agent_a": a,
                    "agent_b": b,
                    "opponent": opp,
                    "n_pairs": int(comp["n_pairs"]),
                    "n_only_a": int(comp["n_only_a"]),
                    "n_only_b": int(comp["n_only_b"]),
                    "mean_a": float(comp["mean_a"]),
                    "mean_b": float(comp["mean_b"]),
                    "delta": float(comp["delta"]),
                    "ci_low": float(comp["bootstrap"]["ci_low"]),
                    "ci_high": float(comp["bootstrap"]["ci_high"]),
                    "p_two_sided": float(comp["permutation"]["p_two_sided"]),
                    "p_greater": float(comp["permutation"]["p_greater"]),
                    "p_less": float(comp["permutation"]["p_less"]),
                    "permutation_exact": bool(comp["permutation"]["exact"]),
                    "setup_checked": checked,
                    "setup_matched": matched,
                }
            )
    return out


# ---------------------------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------------------------

def _num_summary(values: Iterable[float]) -> dict[str, Any] | None:
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not vals:
        return None
    a = np.asarray(vals, dtype=np.float64)
    return {
        "n": int(a.size),
        "mean": float(a.mean()),
        "median": float(np.median(a)),
        "min": float(a.min()),
        "max": float(a.max()),
    }


def build_diagnostics(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Termination reasons, plies/duration summaries, pair completeness."""
    total = len(records)
    term = Counter(str(r.get("termination", "unknown")) for r in records)
    term_list = [
        {"termination": t, "count": int(c), "share": float(c) / total if total else 0.0}
        for t, c in term.most_common()
    ]

    colors_by_cluster: dict[Any, set] = defaultdict(set)
    for r in records:
        colors_by_cluster[r["cluster"]].add(r.get("challenger_color"))
    complete = sum(1 for s in colors_by_cluster.values() if s == {0, 1})
    n_clusters = len(colors_by_cluster)

    setup_ch = {r.get("setup_challenger") for r in records if r.get("setup_challenger") is not None}
    setup_op = {r.get("setup_opponent") for r in records if r.get("setup_opponent") is not None}
    setup_pairs = {
        (r.get("setup_challenger"), r.get("setup_opponent"))
        for r in records
        if r.get("setup_challenger") is not None or r.get("setup_opponent") is not None
    }

    return {
        "terminations": term_list,
        "plies": _num_summary(r.get("plies") for r in records),
        "duration_sec": _num_summary(r.get("duration_sec") for r in records),
        "think_sec": _num_summary(r.get("think_sec") for r in records),
        "pairs": {
            "n_clusters": int(n_clusters),
            "n_complete_color_pairs": int(complete),
            "n_partial_pairs": int(n_clusters - complete),
        },
        "setups": {
            "n_unique_challenger": len(setup_ch),
            "n_unique_opponent": len(setup_op),
            "n_unique_challenger_opponent_pairs": len(setup_pairs),
        },
    }


# ---------------------------------------------------------------------------
# Build a complete report dict
# ---------------------------------------------------------------------------

def analyze_records(
    raw_records: Sequence[Mapping[str, Any]],
    *,
    inputs: Sequence[str] = (),
    group_by: str = "matchup",
    include_errors: bool = False,
    level: float = 0.95,
    n_boot: int = 10_000,
    n_perm: int = 20_000,
    seed: int | None = 0,
    comparisons: Sequence[Sequence[str]] | None = None,
    generated_at: str | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """Normalise records and compute the full report dictionary.

    The returned dict is JSON-serialisable and is what render_markdown()
    consumes.  See study/tests/test_stats.py for a worked example.
    """
    norm = normalize_records(raw_records)
    errors = [r for r in norm if r["is_error"]]
    valid = list(norm) if include_errors else [r for r in norm if not r["is_error"]]
    if not valid:
        raise ValueError(
            "no analysable records (all records were excluded as errors); "
            "use --include-errors to analyse them anyway"
        )

    warnings: list[str] = []
    n_missing_pair = sum(1 for r in valid if not r["has_pair_id"])
    if n_missing_pair:
        warnings.append(
            f"{n_missing_pair} record(s) have no pair_id; treated as singleton clusters"
        )
    n_missing_color = sum(1 for r in valid if r["challenger_color"] is None)
    if n_missing_color:
        warnings.append(
            f"{n_missing_color} record(s) have no challenger_color; excluded from color strata"
        )
    if errors and not include_errors:
        warnings.append(
            f"{len(errors)} error record(s) excluded from the main analysis "
            "(use --include-errors to count them with their recorded outcome)"
        )

    overall = summarize_records(valid, level=level, n_boot=n_boot, n_perm=n_perm, seed=seed)
    groups_raw = group_records(valid, group_by=group_by)
    groups = [
        {
            "label": label,
            "summary": summarize_records(recs, level=level, n_boot=n_boot, n_perm=n_perm, seed=seed),
        }
        for label, recs in groups_raw
    ]

    # ---- color strata (overall + per group) --------------------------------
    color_strata: list[dict[str, Any]] = []
    colors_all = sorted({r["challenger_color"] for r in valid if r["challenger_color"] is not None})
    for c in colors_all:
        sub = [r for r in valid if r["challenger_color"] == c]
        color_strata.append(
            {
                "group": "Overall (all valid games)",
                "is_overall": True,
                "color": int(c),
                "summary": summarize_records(
                    sub, level=level, n_boot=n_boot, n_perm=n_perm, seed=seed
                ),
            }
        )
    for (label, recs), _g in zip(groups_raw, groups):
        if label == "All":  # already covered by the overall color strata above
            continue
        for c in sorted({r["challenger_color"] for r in recs if r["challenger_color"] is not None}):
            sub = [r for r in recs if r["challenger_color"] == c]
            color_strata.append(
                {
                    "group": label,
                    "is_overall": False,
                    "color": int(c),
                    "summary": summarize_records(
                        sub, level=level, n_boot=n_boot, n_perm=n_perm, seed=seed
                    ),
                }
            )

    # ---- optional paired agent comparisons --------------------------------
    comps = build_comparisons(
        valid,
        comparisons or [],
        level=level,
        n_boot=n_boot,
        n_perm=n_perm,
        seed=seed,
    )
    for c in comps:
        if c.get("setup_checked", 0) and c.get("setup_matched", 0) < c["setup_checked"]:
            warnings.append(
                "pair setup mismatch for %s vs %s on %s: %d/%d pairs matched"
                % (
                    c.get("agent_a"),
                    c.get("agent_b"),
                    c.get("opponent"),
                    c.get("setup_matched", 0),
                    c.get("setup_checked", 0),
                )
            )

    diagnostics = build_diagnostics(valid)

    pairs = diagnostics["pairs"]
    if pairs["n_partial_pairs"]:
        warnings.append(
            "%d/%d clusters are not complete two-color pairs"
            % (pairs["n_partial_pairs"], pairs["n_clusters"])
        )

    if generated_at is None:
        generated_at = datetime.now().astimezone().isoformat(timespec="seconds")

    meta: dict[str, Any] = {
        "title": title or "Stratego 本地实验 — 统计结果",
        "generated_at": generated_at,
        "inputs": [str(p) for p in inputs],
        "group_by": group_by,
        "level": float(level),
        "n_boot": int(n_boot),
        "n_perm": int(n_perm),
        "seed": seed,
        "records_loaded": len(norm),
        "records_analyzed": len(valid),
        "records_error_total": len(errors),
        "records_error_excluded": 0 if include_errors else len(errors),
        "records_error_included": len(errors) if include_errors else 0,
        "include_errors": bool(include_errors),
        "agents": sorted({r["agent"] for r in valid}),
        "opponents": sorted({r["opponent"] for r in valid}),
        "run_ids": sorted({r["run_id"] for r in valid}),
        "n_clusters": int(pairs["n_clusters"]),
        "n_records_missing_pair_id": int(n_missing_pair),
        "n_records_missing_color": int(n_missing_color),
    }
    return {
        "meta": meta,
        "overall": overall,
        "groups": groups,
        "color_strata": color_strata,
        "comparisons": comps,
        "diagnostics": diagnostics,
        "warnings": warnings,
    }


def analyze_files(
    specs: Sequence[str] | None = None,
    *,
    group_by: str = "matchup",
    include_errors: bool = False,
    level: float = 0.95,
    n_boot: int = 10_000,
    n_perm: int = 20_000,
    seed: int | None = 0,
    comparisons: Sequence[Sequence[str]] | None = None,
    generated_at: str | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """Resolve paths, load JSONL, and build the report dict."""
    paths = resolve_input_paths(specs)
    raw = load_jsonl(paths)
    return analyze_records(
        raw,
        inputs=[str(p) for p in paths],
        group_by=group_by,
        include_errors=include_errors,
        level=level,
        n_boot=n_boot,
        n_perm=n_perm,
        seed=seed,
        comparisons=comparisons,
        generated_at=generated_at,
        title=title,
    )


# ---------------------------------------------------------------------------
# Markdown rendering
# ---------------------------------------------------------------------------

def _fmt_p(p: float | None) -> str:
    if p is None:
        return "—"
    p = float(p)
    if p < 0.001:
        return f"{p:.2e}"
    return f"{p:.4f}"


def _esc_cell(s: Any) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _summary_table(rows: Sequence[Mapping[str, Any]], *, with_color: bool = False) -> str:
    """Render a list of {label, summary[, color]} rows as a markdown table."""
    cols = ["Group"]
    if with_color:
        cols.append("color")
    cols += [
        "N",
        "pairs",
        "W",
        "D",
        "L",
        "score",
        "Wilson 95% CI (W vs non-W)",
        "0-win CP 95% upper",
        "pair-bootstrap 95% CI",
        "sign-flip p (2-sided)",
        "sign-flip p (1-sided, >0.5)",
    ]
    lines = ["| " + " | ".join(cols) + " |"]
    sep = ["---"] + ["---:" if c not in ("Group",) else "---" for c in cols[1:]]
    # make the CI-ish text columns left aligned
    for i, c in enumerate(cols):
        if "CI" in c or c == "0-win CP 95% upper":
            sep[i] = "---"
    lines.append("|" + "|".join(sep) + "|")

    for row in rows:
        s = row["summary"]
        b = s.get("bootstrap") or {}
        p = s.get("permutation") or {}
        cp = s.get("zero_win_cp_upper")
        label = row.get("label")
        if label is None:
            label = row.get("group", "")
        cells = [_esc_cell(label)]
        if with_color:
            cells.append(str(row.get("color", "")))
        cells += [
            str(s["n"]),
            str(s["n_pairs"]),
            str(s["wins"]),
            str(s["draws"]),
            str(s["losses"]),
            f"{s['score']:.3f}",
            f"[{s['wilson_low']:.3f}, {s['wilson_high']:.3f}]",
            (f"{float(cp):.3f}" if cp is not None else "—"),
            f"[{b['ci_low']:.3f}, {b['ci_high']:.3f}]" if b else "—",
            _fmt_p(p.get("p_two_sided")),
            _fmt_p(p.get("p_greater")),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _comparison_table(comps: Sequence[Mapping[str, Any]]) -> str:
    lines = [
        "| A | B | opponent | matched pairs | score A | score B | Δ (A−B) | paired bootstrap 95% CI | sign-flip p (2-sided) | p (1-sided A>B) | unmatched A/B | setup match |",
        "|---|---|---|---:|---:|---:|---:|---|---:|---:|---|---|",
    ]
    for c in comps:
        if c.get("error"):
            continue
        lines.append(
            "| "
            + " | ".join(
                [
                    _esc_cell(c["agent_a"]),
                    _esc_cell(c["agent_b"]),
                    _esc_cell(c.get("opponent", "")),
                    str(c["n_pairs"]),
                    f"{c['mean_a']:.3f}",
                    f"{c['mean_b']:.3f}",
                    f"{c['delta']:+.3f}",
                    f"[{c['ci_low']:.3f}, {c['ci_high']:.3f}]",
                    _fmt_p(c.get("p_two_sided")),
                    _fmt_p(c.get("p_greater")),
                    f"{c['n_only_a']}/{c['n_only_b']}",
                    f"{c['setup_matched']}/{c['setup_checked']}",
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def render_markdown(report: Mapping[str, Any], *, title: str | None = None) -> str:
    """Render the report dict as a self-contained markdown report."""
    meta = report["meta"]
    out: list[str] = []
    out.append("# " + (title or meta.get("title") or "Stratego 本地实验 — 统计结果"))
    out.append("")
    out.append(f"- 生成时间：{meta.get('generated_at') or '（未记录）'}")
    inputs = meta.get("inputs") or []
    out.append("- 输入： " + ("; ".join(f"`{x}`" for x in inputs) if inputs else "（内存中的 records）"))
    out.append(
        "- 记录： loaded **{loaded}**； analyzed **{analyzed}**； error excluded **{excl}**； error included **{incl}**".format(
            loaded=meta.get("records_loaded"),
            analyzed=meta.get("records_analyzed"),
            excl=meta.get("records_error_excluded"),
            incl=meta.get("records_error_included"),
        )
    )
    out.append(
        "- 设置： group_by={g}; level={level}; n_boot={nb}; n_perm={np}; seed={seed}".format(
            g=meta.get("group_by"), level=meta.get("level"), nb=meta.get("n_boot"),
            np=meta.get("n_perm"), seed=meta.get("seed")
        )
    )
    out.append(
        "- 数据： agents={a}; opponents={o}; clusters={c}".format(
            a=", ".join(meta.get("agents", [])), o=", ".join(meta.get("opponents", [])),
            c=meta.get("n_clusters")
        )
    )
    out.append("")

    warnings = report.get("warnings") or []
    if warnings:
        out.append("**警告 / 说明**：")
        for w in warnings:
            out.append(f"- {w}")
        out.append("")

    out.append("## 1. 主结果")
    out.append("")
    out.append("score = (W + 0.5·D) / N；Wilson CI 是「赢 vs 非赢」的 95% 二项比例区间（和局算非赢，**不是** score 的 CI）。0-win CP upper 仅在 W=0 时给出。")
    out.append("")
    main_rows = [{"label": "Overall (all valid games, pooled)", "summary": report["overall"]}]
    for g in report.get("groups", []):
        if g["label"] == "All":
            continue
        main_rows.append({"label": g["label"], "summary": g["summary"]})
    out.append(_summary_table(main_rows))
    out.append("")
    out.append("说明：Overall 行把所有有效对局混在一起，仅作描述；跨不同对手/条件时不要把它当主估计。配对推断以各组为准。")
    out.append("")

    out.append("## 2. 按 challenger_color 分层")
    out.append("")
    cs = report.get("color_strata") or []
    if not cs:
        out.append("（数据中没有可用的 challenger_color 字段，未做颜色分层。）")
    else:
        out.append("challenger_color 为挑战者本局执色编号（0/1，按 JSONL 原值；本分析不假设哪一个是先手）。")
        out.append("")
        out.append(_summary_table(cs, with_color=True))
        out.append("")
        out.append("注：颜色分层是描述性；每层做了同样的 score/pair 推断，但未做多重比较校正。")
    out.append("")

    comps = report.get("comparisons") or []
    if comps:
        out.append("## 3. 配对比较（agent A − agent B，同 opponent、同 pair_id）")
        out.append("")
        out.append("只使用双方共有的 pair_id；pair 分数 = 该 pair 两局 outcome 的均值映射到 [0,1]（0.5 + 0.5×mean outcome）。Δ = mean(pair score A − pair score B)。paired bootstrap 重采样 pair；sign-flip 对 pair 差值做符号翻转。")
        out.append("")
        bad = [c for c in comps if c.get("error")]
        good = [c for c in comps if not c.get("error")]
        if good:
            out.append(_comparison_table(good))
            out.append("")
        for c in bad:
            out.append(f"- {c.get('agent_a')} vs {c.get('agent_b')}: {c.get('error')}")
        out.append("")

    out.append("## 4. 诊断")
    out.append("")
    diag = report.get("diagnostics") or {}
    terms = diag.get("terminations") or []
    if terms:
        out.append("### 4.1 终局原因")
        out.append("")
        out.append("| termination | count | share |")
        out.append("|---|---:|---:|")
        for t in terms:
            out.append(f"| {_esc_cell(t['termination'])} | {t['count']} | {100.0 * t['share']:.1f}% |")
        out.append("")

    out.append("### 4.2 手数 / 时长")
    out.append("")
    out.append("| metric | n | mean | median | min | max |")
    out.append("|---|---:|---:|---:|---:|---:|")
    for key in ("plies", "duration_sec", "think_sec"):
        v = diag.get(key)
        if v:
            out.append(
                f"| {key} | {v['n']} | {v['mean']:.2f} | {v['median']:.2f} | {v['min']:.2f} | {v['max']:.2f} |"
            )
    out.append("")
    pairs = diag.get("pairs") or {}
    if pairs:
        out.append(
            f"- 配对完整性：clusters={pairs.get('n_clusters')}，both-color complete={pairs.get('n_complete_color_pairs')}，partial={pairs.get('n_partial_pairs')}"
        )
    su = diag.get("setups") or {}
    if su:
        out.append(
            "- setup 数：challenger unique={}；opponent unique={}；challenger×opponent unique={}".format(
                su.get("n_unique_challenger"), su.get("n_unique_opponent"),
                su.get("n_unique_challenger_opponent_pairs")
            )
        )
    out.append("- 无 15+3 时钟：本协议只记录 wall-clock / think time，不能把结果外推到线上时控条件。")
    out.append("")

    out.append("## 5. 方法与读表说明")
    out.append("")
    out.append("- outcome：+1 挑战者胜，0 和，−1 挑战者负；score = (W + 0.5·D)/N = (1 + mean outcome)/2。")
    out.append("- Wilson 95% CI：二项比例 W/N 的 Wilson score interval（赢 vs 非赢；和棋计非赢）。它不是 3 元 score 的 CI；不要直接套在含平局的 score 上。")
    out.append("- 0-win CP 95% upper：当 W=0 时给出单侧精确 Clopper–Pearson 上界 1 − 0.05^(1/n)；表里 W>0 的行显示 —（JSON 中总有 cp_upper 数值）。")
    out.append("- pair-cluster bootstrap：以 pair 为 cluster，有放回重抽整个 cluster；percentile 95% CI；n_boot 与 seed 见上。")
    out.append("- sign-flip permutation：H0: E[pair-level score] = 0.5。对每对的 (pair score − 0.5) 做符号翻转；统计量是 ∑ sign_i · d_i。非零对数 ≤18 时精确枚举 2^k，否则 Monte Carlo（加一修正 (1+#extreme)/(n_perm+1)）。p(2-sided) 与 p(1-sided, >0.5) 同时给出。")
    out.append("- 配对比较：Δ = mean(pair score A − pair score B)；paired bootstrap 重采样 pair；sign-flip 检验 H0: E[Δ]=0。")
    out.append("- 这是探索性 pilot（内部事前计划，非第三方预注册）；p 值是探索性的；多重比较请用 Holm 或当作假设生成。")
    out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m study.analyze",
        description="Analyse Stratego match-result JSONL: W/D/L, score, Wilson CI, "
        "pair-cluster bootstrap, sign-flip permutation, color strata, markdown table.",
    )
    p.add_argument("inputs", nargs="*", help="JSONL files, directories or globs (default: experiments/results)")
    p.add_argument("-i", "--input", dest="input_opts", action="append", default=[], metavar="PATH",
                   help="additional input file/dir/glob (repeatable)")
    p.add_argument("-o", "--out", default=None, metavar="PATH", help="write markdown report to this file")
    p.add_argument("--json-out", "--json", dest="json_out", default=None, metavar="PATH", help="also write the full report dict as JSON")
    p.add_argument("--group-by", choices=["matchup", "agent", "opponent", "run", "none"], default="matchup",
                   help="grouping for the by-group table (default: matchup = agent vs opponent)")
    p.add_argument("--compare", nargs=2, action="append", default=[], metavar=("AGENT_A", "AGENT_B"),
                   help="optional paired agent comparison; can be repeated")
    p.add_argument("--level", type=float, default=0.95, help="confidence level (default 0.95)")
    p.add_argument("--bootstrap", "--n-boot", dest="n_boot", type=int, default=10_000,
                   help="number of pair-cluster bootstrap resamples (default 10000)")
    p.add_argument("--permutations", "--n-perm", dest="n_perm", type=int, default=20_000,
                   help="number of sign-flip Monte Carlo permutations (default 20000)")
    p.add_argument("--seed", type=int, default=0, help="random seed for bootstrap/permutation (default 0)")
    p.add_argument("--include-errors", action="store_true",
                   help="include error records in the main analysis (default: report and exclude)")
    p.add_argument("--no-timestamp", action="store_true", help="omit wall-clock generated_at from the report")
    p.add_argument("--title", default=None, help="report title")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        report = analyze_files(
            list(args.inputs) + list(args.input_opts),
            group_by=args.group_by,
            include_errors=args.include_errors,
            level=args.level,
            n_boot=args.n_boot,
            n_perm=args.n_perm,
            seed=args.seed,
            comparisons=args.compare,
            generated_at="" if args.no_timestamp else None,
            title=args.title,
        )
        md = render_markdown(report)
    except (FileNotFoundError, ValueError, OSError) as e:
        print(f"analyze: error: {e}", file=sys.stderr)
        return 2

    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    if args.out:
        outp = Path(args.out)
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(md + "\n", encoding="utf-8")
        print(f"wrote {outp}", file=sys.stderr)
    else:
        print(md)

    if args.json_out:
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {jp}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
