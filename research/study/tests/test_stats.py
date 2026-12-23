"""Unit tests for study.stats and study.analyze (stdlib unittest only)."""
from __future__ import annotations

import contextlib
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from itertools import product
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# The workspace lives on E: with ample free space; system temp on this box can be full.
TEST_TMP_ROOT = Path(__file__).resolve().parent

from study import analyze, stats  # noqa: E402


def _rec(
    outcome,
    *,
    agent="challenger",
    opponent="opponent",
    pair_id=0,
    color=0,
    run_id="run",
    **extra,
):
    d = {
        "run_id": run_id,
        "agent": agent,
        "opponent": opponent,
        "pair_id": pair_id,
        "challenger_color": color,
        "outcome": outcome,
        "plies": 100,
        "termination": "flag_capture",
        "duration_sec": 30.0,
        "think_sec": 5.0,
        "setup_challenger": "setupA",
        "setup_opponent": "setupB",
    }
    d.update(extra)
    return d


class TestOutcomeScore(unittest.TestCase):
    def test_score_formula(self):
        # 2 wins, 1 draw, 1 loss -> (2 + 0.5)/4 = 0.625
        self.assertAlmostEqual(stats.outcome_score([1, 0, -1, 1]), 0.625)
        self.assertAlmostEqual(stats.outcome_score([0, 0, 0]), 0.5)
        self.assertAlmostEqual(stats.outcome_score([1, 1]), 1.0)
        self.assertAlmostEqual(stats.outcome_score([-1, -1]), 0.0)

    def test_errors(self):
        with self.assertRaises(ValueError):
            stats.outcome_score([])
        with self.assertRaises(ValueError):
            stats.outcome_score([1, 2])

    def test_summary_counts(self):
        s = stats.outcome_summary([1, 0, -1, 1, 1])
        self.assertEqual((s["n"], s["wins"], s["draws"], s["losses"]), (5, 3, 1, 1))
        self.assertAlmostEqual(s["score"], 0.7)
        self.assertAlmostEqual(s["win_rate"], 0.6)
        self.assertIsNone(s["zero_win_cp_upper"])


class TestWilson(unittest.TestCase):
    def test_known_values_from_protocol(self):
        lo, hi = stats.wilson_ci(10, 20)
        self.assertAlmostEqual(lo, 0.299298, places=5)
        self.assertAlmostEqual(hi, 0.700702, places=5)
        lo, hi = stats.wilson_ci(60, 100)
        self.assertAlmostEqual(lo, 0.502003, places=5)
        self.assertAlmostEqual(hi, 0.690599, places=5)

    def test_edges(self):
        self.assertEqual(stats.wilson_ci(0, 0), (0.0, 1.0))
        lo, hi = stats.wilson_ci(0, 20)
        self.assertAlmostEqual(lo, 0.0, places=12)
        self.assertGreater(hi, 0.0)
        self.assertLess(hi, 0.25)
        lo, hi = stats.wilson_ci(20, 20)
        self.assertEqual(hi, 1.0)
        self.assertLess(lo, 1.0)

    def test_level_narrower(self):
        lo90, hi90 = stats.wilson_ci(10, 20, level=0.90)
        lo95, hi95 = stats.wilson_ci(10, 20, level=0.95)
        self.assertGreater(lo90, lo95)
        self.assertLess(hi90, hi95)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            stats.wilson_ci(11, 10)
        with self.assertRaises(ValueError):
            stats.wilson_ci(-1, 10)
        with self.assertRaises(ValueError):
            stats.wilson_ci(1, 2, level=1.0)


class TestClopperPearson(unittest.TestCase):
    def test_zero_win_closed_form(self):
        for n in (10, 30, 50, 100, 200):
            expected = 1.0 - 0.05 ** (1.0 / n)
            self.assertAlmostEqual(stats.clopper_pearson_upper(0, n), expected, places=12)
        self.assertAlmostEqual(stats.clopper_pearson_upper(0, 30), 0.0950338529, places=9)
        self.assertAlmostEqual(stats.clopper_pearson_upper(0, 100), 0.0295130496, places=9)

    def test_edges(self):
        self.assertEqual(stats.clopper_pearson_upper(0, 0), 1.0)
        self.assertEqual(stats.clopper_pearson_upper(5, 5), 1.0)
        self.assertGreater(stats.clopper_pearson_upper(1, 50), stats.clopper_pearson_upper(0, 50))

    def test_matches_scipy_for_general_k(self):
        try:
            from scipy.stats import beta
        except Exception:
            self.skipTest("scipy not installed")
        for k, n in ((3, 20), (10, 30), (29, 30)):
            self.assertAlmostEqual(
                stats.clopper_pearson_upper(k, n), float(beta.ppf(0.95, k + 1, n - k)), places=10
            )

    def test_invalid(self):
        with self.assertRaises(ValueError):
            stats.clopper_pearson_upper(2, 1)


class TestClusterBootstrap(unittest.TestCase):
    def test_basic_and_reproducible(self):
        outcomes = [1, -1, 1, 1]
        clusters = [0, 0, 1, 1]
        a = stats.cluster_bootstrap_score_ci(outcomes, clusters, n_boot=1000, seed=7)
        b = stats.cluster_bootstrap_score_ci(outcomes, clusters, n_boot=1000, seed=7)
        self.assertEqual(a, b)
        self.assertAlmostEqual(a["point"], 0.75)
        self.assertEqual(a["n_clusters"], 2)
        self.assertEqual(a["n"], 4)
        self.assertLessEqual(a["ci_low"], a["point"])
        self.assertGreaterEqual(a["ci_high"], a["point"])
        self.assertTrue(0.0 <= a["ci_low"] <= a["ci_high"] <= 1.0)

    def test_single_cluster_degenerate(self):
        a = stats.cluster_bootstrap_score_ci([1, -1, 0], [0, 0, 0], n_boot=300, seed=0)
        self.assertEqual(a["n_clusters"], 1)
        self.assertEqual(a["ci_low"], a["point"])
        self.assertEqual(a["ci_high"], a["point"])

    def test_all_wins(self):
        a = stats.cluster_bootstrap_score_ci([1, 1, 1, 1], [0, 0, 1, 1], n_boot=500, seed=0)
        self.assertEqual((a["ci_low"], a["ci_high"]), (1.0, 1.0))

    def test_cluster_unit_is_used(self):
        # cluster A: two wins; cluster B: one win, one loss -> pooled mean 0.5
        a = stats.cluster_bootstrap_score_ci([1, 1, 1, -1], [0, 0, 1, 1], n_boot=5000, seed=0)
        self.assertEqual(a["n_clusters"], 2)
        self.assertAlmostEqual(a["point"], 0.75)
        # bootstrap over 2 clusters: AA -> 1.0, BB -> 0.5, AB -> 0.75
        self.assertGreaterEqual(a["ci_low"], 0.5)
        self.assertLessEqual(a["ci_high"], 1.0)
        self.assertLess(a["bootstrap_sd"], 0.3)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            stats.cluster_bootstrap_score_ci([], [])
        with self.assertRaises(ValueError):
            stats.cluster_bootstrap_score_ci([1, 0], [0])
        with self.assertRaises(ValueError):
            stats.cluster_bootstrap_score_ci([1], [0], n_boot=0)


class TestSignFlip(unittest.TestCase):
    def test_exact_simple(self):
        out = stats.sign_flip_permutation_test([1, 1, 1])
        self.assertTrue(out["exact"])
        self.assertEqual(out["n_resamples"], 8)
        self.assertEqual(out["p_two_sided"], 0.25)
        self.assertEqual(out["p_greater"], 0.125)
        self.assertEqual(out["p_less"], 1.0)
        self.assertEqual(out["p_value"], 0.25)

    def test_negative_direction(self):
        out = stats.sign_flip_permutation_test([-1, -1, -1], alternative="greater")
        self.assertEqual(out["p_greater"], 1.0)
        self.assertEqual(out["p_less"], 0.125)
        self.assertEqual(out["p_value"], 1.0)

    def test_null_offset_all_zero(self):
        out = stats.sign_flip_permutation_test([0.5, 0.5, 0.5], null=0.5)
        self.assertEqual(out["n_nonzero"], 0)
        self.assertEqual(out["p_value"], 1.0)
        self.assertEqual(out["p_two_sided"], 1.0)

    def test_brute_force_matches_exact_enumeration(self):
        diffs = [0.1, 0.2, -0.3, 0.4]
        out = stats.sign_flip_permutation_test(diffs)
        sums = []
        for signs in product([-1, 1], repeat=len(diffs)):
            sums.append(sum(s * x for s, x in zip(signs, diffs)))
        obs = sum(diffs)
        self.assertAlmostEqual(out["p_two_sided"], sum(abs(s) >= abs(obs) - 1e-12 for s in sums) / len(sums))
        self.assertAlmostEqual(out["p_greater"], sum(s >= obs - 1e-12 for s in sums) / len(sums))

    def test_monte_carlo_reproducible_and_not_exact(self):
        diffs = [0.2] * 20 + [-0.1] * 10
        out = stats.sign_flip_permutation_test(diffs, n_perm=2000, seed=3)
        self.assertFalse(out["exact"])
        self.assertEqual(out["n_resamples"], 2000)
        self.assertEqual(out["n_nonzero"], 30)
        out2 = stats.sign_flip_permutation_test(diffs, n_perm=2000, seed=3)
        self.assertEqual(out, out2)
        self.assertTrue(0.0 <= out["p_two_sided"] <= 1.0)

    def test_zeros_are_ignored(self):
        a = stats.sign_flip_permutation_test([1, 1, 0, 0])
        b = stats.sign_flip_permutation_test([1, 1])
        self.assertEqual(a["p_two_sided"], b["p_two_sided"])
        self.assertEqual(a["n_nonzero"], 2)

    def test_alternative_alias(self):
        out = stats.sign_flip_permutation_test([1, 1, 1], alternative="greater")
        self.assertEqual(out["p_value"], out["p_greater"])
        with self.assertRaises(ValueError):
            stats.sign_flip_permutation_test([1], alternative="nonsense")

    def test_empty_raises(self):
        with self.assertRaises(ValueError):
            stats.sign_flip_permutation_test([])


class TestPairedBootstrapAndComparison(unittest.TestCase):
    def test_paired_bootstrap_diff(self):
        d = [0.5, 0.25, -0.25, 0.5]
        out = stats.paired_bootstrap_diff_ci(d, n_boot=1000, seed=0)
        self.assertAlmostEqual(out["mean_diff"], 0.25)
        self.assertEqual(out["n_pairs"], 4)
        self.assertTrue(out["ci_low"] <= out["mean_diff"] <= out["ci_high"])
        out2 = stats.paired_bootstrap_diff_ci(d, n_boot=1000, seed=0)
        self.assertEqual(out, out2)

    def test_compare_paired_scores(self):
        a = {"p0": 1.0, "p1": 1.0, "p2": 0.5, "p3": 0.5}
        b = {"p0": 0.0, "p1": 1.0, "p2": 0.5, "p4": 0.0}
        out = stats.compare_paired_scores(a, b, n_boot=500, n_perm=500, seed=1)
        self.assertEqual(out["n_pairs"], 3)
        self.assertEqual(out["n_only_a"], 1)
        self.assertEqual(out["n_only_b"], 1)
        self.assertAlmostEqual(out["delta"], (1.0 + 0.0 + 0.0) / 3.0)
        self.assertAlmostEqual(out["mean_a"], (1.0 + 1.0 + 0.5) / 3.0)
        self.assertAlmostEqual(out["mean_b"], (0.0 + 1.0 + 0.5) / 3.0)
        self.assertEqual(out["bootstrap"]["n_pairs"], 3)

    def test_compare_no_shared(self):
        with self.assertRaises(ValueError):
            stats.compare_paired_scores({"a": 1.0}, {"b": 1.0})

    def test_holm_bonferroni(self):
        adj = stats.holm_bonferroni([0.01, 0.04, 0.03])
        self.assertEqual(len(adj), 3)
        self.assertAlmostEqual(adj[0], 0.03)
        self.assertAlmostEqual(adj[1], 0.06)
        self.assertAlmostEqual(adj[2], 0.06)
        self.assertEqual(stats.holm_bonferroni([]), [])


class TestNormalizeAndAnalyze(unittest.TestCase):
    def _raw(self):
        return [
            _rec(1, pair_id=0, color=0, setup_challenger="A0", setup_opponent="B0"),
            _rec(-1, pair_id=0, color=1, setup_challenger="A0", setup_opponent="B0"),
            _rec(1, pair_id=1, color=0, setup_challenger="A1", setup_opponent="B1"),
            _rec(1, pair_id=1, color=1, setup_challenger="A1", setup_opponent="B1"),
        ]

    def test_normalize(self):
        n = analyze.normalize_records(self._raw())
        self.assertEqual(len(n), 4)
        self.assertTrue(all(r["has_pair_id"] for r in n))
        self.assertEqual(len({r["cluster"] for r in n}), 2)
        self.assertEqual([r["outcome"] for r in n], [1, -1, 1, 1])
        # flexible outcome strings
        self.assertEqual(analyze.coerce_outcome("win"), 1)
        self.assertEqual(analyze.coerce_outcome("D"), 0)
        self.assertEqual(analyze.coerce_outcome("-1"), -1)
        self.assertEqual(analyze.coerce_color("red"), 0)
        self.assertEqual(analyze.coerce_color("blue"), 1)
        with self.assertRaises(ValueError):
            analyze.normalize_records([{"agent": "x", "outcome": 1}, {"outcome": 9}])

    def test_analyze_basic(self):
        rep = analyze.analyze_records(
            self._raw(), group_by="matchup", n_boot=200, n_perm=300, seed=0,
            generated_at="2026-12-23T00:00:00+08:00",
        )
        ov = rep["overall"]
        self.assertEqual(ov["n"], 4)
        self.assertEqual((ov["wins"], ov["draws"], ov["losses"]), (3, 0, 1))
        self.assertAlmostEqual(ov["score"], 0.75)
        self.assertEqual(ov["n_pairs"], 2)
        self.assertIn("bootstrap", ov)
        self.assertIn("permutation", ov)
        self.assertEqual(len(rep["groups"]), 1)
        self.assertEqual(rep["groups"][0]["label"], "challenger vs opponent")
        self.assertEqual(rep["meta"]["records_analyzed"], 4)
        self.assertEqual(rep["meta"]["records_error_excluded"], 0)
        # exact p for pair scores [0.5, 1.0]: no nontrivial sign test
        self.assertEqual(ov["permutation"]["p_two_sided"], 1.0)

    def test_error_record_excluded_by_default_and_includable(self):
        raw = self._raw() + [
            _rec(-1, pair_id=2, color=0, termination="error", error="boom"),
        ]
        rep = analyze.analyze_records(raw, n_boot=100, n_perm=200, seed=0)
        self.assertEqual(rep["meta"]["records_loaded"], 5)
        self.assertEqual(rep["meta"]["records_analyzed"], 4)
        self.assertEqual(rep["meta"]["records_error_excluded"], 1)
        self.assertTrue(any("error record" in w for w in rep["warnings"]))
        rep2 = analyze.analyze_records(raw, include_errors=True, n_boot=100, n_perm=200, seed=0)
        self.assertEqual(rep2["meta"]["records_analyzed"], 5)
        self.assertEqual(rep2["meta"]["records_error_included"], 1)
        self.assertEqual(rep2["meta"]["records_error_excluded"], 0)

    def test_missing_pair_id_warning(self):
        raw = [dict(_rec(o), pair_id=None) for o in (1, 0, -1)]
        # all pair_ids missing -> singleton clusters
        rep = analyze.analyze_records(raw, n_boot=100, n_perm=200, seed=0)
        self.assertEqual(rep["overall"]["n_pairs"], 3)
        self.assertEqual(rep["meta"]["n_records_missing_pair_id"], 3)
        self.assertTrue(any("no pair_id" in w for w in rep["warnings"]))

    def test_missing_color_warning(self):
        raw = [dict(_rec(o, pair_id=i), challenger_color=None) for i, o in enumerate((1, 0))]
        rep = analyze.analyze_records(raw, n_boot=50, n_perm=100, seed=0)
        self.assertEqual(rep["color_strata"], [])
        self.assertEqual(rep["meta"]["n_records_missing_color"], 2)
        self.assertTrue(any("challenger_color" in w for w in rep["warnings"]))

    def test_color_strata_structure(self):
        rep = analyze.analyze_records(self._raw(), n_boot=100, n_perm=200, seed=0)
        cs = rep["color_strata"]
        # overall x 2 colors + group x 2 colors
        self.assertEqual(len(cs), 4)
        self.assertTrue(all("group" in c and "color" in c and "summary" in c for c in cs))
        self.assertTrue(any(c["is_overall"] for c in cs))
        md = analyze.render_markdown(rep)
        self.assertIn("challenger vs opponent", md)
        self.assertIn("color", md)

    def test_render_includes_required_statistics(self):
        raw = self._raw() + [
            _rec(-1, pair_id=2, color=0, agent="weak", opponent="opponent"),
            _rec(-1, pair_id=2, color=1, agent="weak", opponent="opponent"),
        ]
        rep = analyze.analyze_records(raw, n_boot=200, n_perm=200, seed=0)
        md = analyze.render_markdown(rep)
        for needle in (
            "Wilson 95% CI",
            "0-win CP 95% upper",
            "pair-bootstrap 95% CI",
            "sign-flip p (2-sided)",
            "weak vs opponent",
            "challenger_color",
            "终局原因",
            "plies",
        ):
            self.assertIn(needle, md)

    def test_comparison_and_setup_check(self):
        raw = self._raw()
        # second agent on the same pair ids/setups: all wins
        for i in (0, 1):
            raw.append(
                _rec(1, agent="rival", pair_id=i, color=0,
                     setup_challenger=f"A{i}", setup_opponent=f"B{i}")
            )
            raw.append(
                _rec(1, agent="rival", pair_id=i, color=1,
                     setup_challenger=f"A{i}", setup_opponent=f"B{i}")
            )
        rep = analyze.analyze_records(
            raw, n_boot=200, n_perm=300, seed=0, comparisons=[["challenger", "rival"]]
        )
        comps = [c for c in rep["comparisons"] if not c.get("error")]
        self.assertEqual(len(comps), 1)
        c = comps[0]
        self.assertEqual(c["n_pairs"], 2)
        self.assertEqual((c["n_only_a"], c["n_only_b"]), (0, 0))
        self.assertAlmostEqual(c["mean_a"], 0.75)
        self.assertAlmostEqual(c["mean_b"], 1.0)
        self.assertAlmostEqual(c["delta"], -0.25)
        self.assertEqual((c["setup_checked"], c["setup_matched"]), (2, 2))
        md = analyze.render_markdown(rep)
        self.assertIn("配对比较", md)

    def test_setup_mismatch_warning(self):
        raw = self._raw()
        for i in (0, 1):
            raw.append(
                _rec(1, agent="rival", pair_id=i, color=0,
                     setup_challenger=f"X{i}", setup_opponent=f"B{i}")
            )
            raw.append(
                _rec(1, agent="rival", pair_id=i, color=1,
                     setup_challenger=f"X{i}", setup_opponent=f"B{i}")
            )
        rep = analyze.analyze_records(
            raw, n_boot=100, n_perm=100, seed=0, comparisons=[["challenger", "rival"]]
        )
        self.assertTrue(any("setup mismatch" in w for w in rep["warnings"]))

    def test_group_by_agent(self):
        raw = self._raw()
        rep = analyze.analyze_records(raw, group_by="agent", n_boot=100, n_perm=100, seed=0)
        self.assertEqual([g["label"] for g in rep["groups"]], ["agent=challenger"])


class TestCLI(unittest.TestCase):
    def test_load_and_resolve(self):
        with tempfile.TemporaryDirectory(dir=str(TEST_TMP_ROOT)) as td:
            p = Path(td) / "a.jsonl"
            p.write_text(
                json.dumps(_rec(1, pair_id=0, color=0)) + "\n"
                + json.dumps(_rec(-1, pair_id=0, color=1)) + "\n",
                encoding="utf-8",
            )
            paths = analyze.resolve_input_paths([td])
            self.assertEqual(paths, [p])
            rows = analyze.load_jsonl(paths)
            self.assertEqual(len(rows), 2)

    def test_main_writes_markdown_and_json(self):
        with tempfile.TemporaryDirectory(dir=str(TEST_TMP_ROOT)) as td:
            d = Path(td)
            p = d / "results.jsonl"
            lines = [json.dumps(r) for r in TestNormalizeAndAnalyze()._raw()]
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            out = d / "report.md"
            js = d / "report.json"
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = analyze.main(
                    [str(p), "--no-timestamp", "--bootstrap", "100", "--permutations", "200",
                     "--out", str(out), "--json-out", str(js)]
                )
            self.assertEqual(rc, 0)
            self.assertTrue(out.exists())
            self.assertTrue(js.exists())
            md = out.read_text(encoding="utf-8")
            self.assertIn("# Stratego", md)
            self.assertIn("challenger vs opponent", md)
            rep = json.loads(js.read_text(encoding="utf-8"))
            self.assertEqual(rep["overall"]["n"], 4)
            self.assertEqual(rep["meta"]["n_boot"], 100)

    def test_module_cli_produces_stdout(self):
        with tempfile.TemporaryDirectory(dir=str(TEST_TMP_ROOT)) as td:
            d = Path(td)
            p = d / "results.jsonl"
            lines = [json.dumps(r) for r in TestNormalizeAndAnalyze()._raw()]
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-m", "study.analyze", str(p), "--no-timestamp",
                 "--bootstrap", "100", "--permutations", "200"],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr[-1000:])
            self.assertIn("主结果", proc.stdout)
            self.assertIn("challenger vs opponent", proc.stdout)

    def test_missing_input_returns_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = analyze.main(["/definitely/not/here.jsonl"])
        self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
