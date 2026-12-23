"""Unit tests for study/agents/heuristic_v2.py (numpy-only; no torch/pystratego needed).

Run from the repo root:  python -m unittest study.tests.test_heuristic_v2 -v
"""

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from study.agents import heuristic as H  # noqa: E402
from study.agents import heuristic_v2 as V2  # noqa: E402
from study.tests.test_heuristic import (  # noqa: E402
    FakeEnv, fake_env_from_states, make_state, planes_from_state, _arr_state,
)


def legal_rook_actions(state, max_scout_range=8):
    """Generate all scorer-valid rook moves for a PublicState (adjacent + scout rays)."""
    acts = []
    for src in np.flatnonzero(state.own >= 0):
        src = int(src)
        r0, c0 = divmod(src, 10)
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            r, c = r0 + dr, c0 + dc
            steps = 0
            while 0 <= r < 10 and 0 <= c < 10 and steps < max_scout_range:
                x = 10 * r + c
                if state.own[x] >= 0:
                    break
                if state.lake[x]:
                    break
                acts.append(H.encode_action(src, x))
                # a non-scout could not pass through; but we only need scorer-valid moves.
                if state.opp_hidden[x] or state.opp_vis[x] >= 0:
                    break
                r += dr
                c += dc
                steps += 1
    return sorted(set(acts))


def _sample_states():
    """A handful of synthetic public states exercising beliefs/threats/flags."""
    return [
        make_state(own={72: H.SCOUT}, opp_vis={62: H.FLAG}),
        make_state(own={72: H.GENERAL}, opp_vis={74: H.MARSHAL}),
        make_state(own={72: H.SCOUT}, hidden=[62], unknown_counts=[1] * 12),
        make_state(own={54: H.CAPTAIN, 96: H.FLAG}, opp_vis={55: H.LIEUTENANT, 65: H.MAJOR},
                   hidden=[63, 64, 73, 83, 84],
                   unknown_counts=[1, 2, 1, 1, 1, 0, 0, 1, 0, 0, 1, 2]),
        make_state(own={45: H.MINER, 44: H.SERGEANT, 95: H.FLAG},
                   hidden=[63, 64, 72, 73, 82, 83, 84, 85],
                   moved_opp=[63, 82],
                   unknown_counts=[0, 2, 1, 0, 1, 1, 0, 1, 0, 1, 1, 1]),
    ]


# ---------------------------------------------------------------------------
# Presets, weights, frozen-v1 guarantees
# ---------------------------------------------------------------------------
class TestPresetsAndWeights(unittest.TestCase):
    def test_presets(self):
        self.assertTrue(all(v is False for v in V2.FEATURES_V1.values()))
        self.assertEqual(set(V2.FEATURES_V2), set(V2.FEATURE_NAMES))
        self.assertTrue(V2.FEATURES_V2["safety_prob"])
        self.assertTrue(V2.FEATURES_V2["advance_cap"])
        f = V2.resolve_features("v2", {"advance_cap": False})
        self.assertFalse(f["advance_cap"]); self.assertTrue(f["safety_prob"])
        with self.assertRaises(KeyError):
            V2.resolve_features("v2", {"bogus": True})
        with self.assertRaises(ValueError):
            V2.resolve_features("v3")

    def test_v1_default_weights_are_exactly_v1(self):
        self.assertEqual(V2._base_weights(V2.FEATURES_V1), dict(H.DEFAULT_WEIGHTS))
        a = V2.HeuristicV2Agent(mode="generic", feature_preset="v1")
        self.assertEqual(a.weights, dict(H.DEFAULT_WEIGHTS))
        # v2 preset must not mutate the frozen v1 globals
        V2.HeuristicV2Agent(mode="generic")
        self.assertEqual(H.DEFAULT_WEIGHTS["safety"], 0.5)
        self.assertNotIn("risk", H.DEFAULT_WEIGHTS)

    def test_weight_validation(self):
        with self.assertRaises(KeyError):
            V2.HeuristicV2Agent(mode="generic", weights={"not_a_weight": 1.0})
        with self.assertRaises(ValueError):
            V2.HeuristicV2Agent(mode="bogus")
        with self.assertRaises(ValueError):
            V2.HeuristicV2Agent(mode="generic", values=[1.0, 2.0])


# ---------------------------------------------------------------------------
# v1 equivalence: all features off + v1 weights must reproduce v1 bit-for-bit
# ---------------------------------------------------------------------------
class TestV1Equivalence(unittest.TestCase):
    def test_generic_belief_identical_with_v1_features(self):
        for st in _sample_states():
            b1 = H.estimate_generic_belief(st)
            b2 = V2.estimate_generic_belief_v2(st, V2.FEATURES_V1)
            self.assertTrue(np.allclose(b1, b2, atol=1e-12))

    def test_score_arrays_identical_with_v1_features(self):
        for st in _sample_states():
            b = H.estimate_generic_belief(st)
            acts = legal_rook_actions(st)
            self.assertGreater(len(acts), 0)
            s1 = H.score_legal_actions(st, b, acts)
            s2 = V2.score_legal_actions_v2(st, b, acts, features=V2.FEATURES_V1)
            self.assertEqual(s1.shape, s2.shape)
            self.assertTrue(np.allclose(s1, s2, atol=1e-9), float(np.abs(s1 - s2).max()))

    def test_agent_choices_identical_with_v1_preset(self):
        for st in _sample_states():
            acts = legal_rook_actions(st)
            env = fake_env_from_states([st], [acts])
            a1 = H.HeuristicAgent(mode="generic", seed=0)
            a2 = V2.HeuristicV2Agent(mode="generic", seed=0, feature_preset="v1")
            o1 = int(np.asarray(a1.act(env)).reshape(-1)[0])
            o2 = int(np.asarray(a2.act(env)).reshape(-1)[0])
            self.assertEqual(o1, o2)
            self.assertEqual(a2.last_diagnostics[0]["chosen"], o2)


# ---------------------------------------------------------------------------
# Patch 1: calibrated flag/bomb back-row prior
# ---------------------------------------------------------------------------
class TestFlagPriorStrong(unittest.TestCase):
    def _initial_state(self):
        hidden = list(range(60, 100))
        return make_state(own={90: H.FLAG}, hidden=hidden,
                          unknown_counts=H.CLASSIC_COUNTS.copy())

    def test_v2_flag_prior_concentrates_on_back_row(self):
        st = self._initial_state()
        b1 = H.estimate_generic_belief(st)
        b2 = V2.estimate_generic_belief_v2(st, V2.FEATURES_V2)
        rows = np.arange(100) // 10
        row9_1 = float(b1[60:100][rows[60:100] == 9, H.FLAG].sum())
        row9_2 = float(b2[60:100][rows[60:100] == 9, H.FLAG].sum())
        self.assertGreater(row9_2, 0.85)
        self.assertGreater(row9_2, row9_1)
        # row 6 (opponent front row) should get much less flag mass than v1
        row6_1 = float(b1[60:100][rows[60:100] == 6, H.FLAG].sum())
        row6_2 = float(b2[60:100][rows[60:100] == 6, H.FLAG].sum())
        self.assertLess(row6_2, row6_1)
        # still a valid posterior
        self.assertTrue(np.allclose(b2[60:100].sum(axis=1), 1.0))
        self.assertTrue(np.allclose(b2.sum(axis=0), H.CLASSIC_COUNTS, atol=2e-2))

    def test_bomb_prior_no_worse_than_v1_and_normalised(self):
        st = self._initial_state()
        b2 = V2.estimate_generic_belief_v2(st, V2.FEATURES_V2)
        self.assertTrue(np.allclose(b2[60:100].sum(axis=1), 1.0))
        row9 = float(b2[60:100][np.arange(60, 100) // 10 == 9, H.BOMB].sum())
        self.assertGreater(row9, 2.0)


# ---------------------------------------------------------------------------
# Patch 2: advance cap (scout long jumps count as one step)
# ---------------------------------------------------------------------------
class TestAdvanceCap(unittest.TestCase):
    def test_long_scout_jump_not_rewarded_more_than_one_step(self):
        st = make_state(own={80: H.SCOUT})
        b = np.zeros((100, 12)); b[99, H.FLAG] = 1.0
        long_a = H.encode_action(80, 86)   # 6 cells toward the flag
        short_a = H.encode_action(80, 81)  # 1 cell
        self.assertEqual(H.decode_action(long_a), (80, 86))
        s1, t1 = V2.score_legal_actions_v2(st, b, [long_a, short_a],
                                           features=V2.FEATURES_V1, return_terms=True)
        s2, t2 = V2.score_legal_actions_v2(st, b, [long_a, short_a], return_terms=True)
        self.assertAlmostEqual(float(t1["advance"][0]), 7.2, places=6)  # v1: 1.2 * 6
        self.assertAlmostEqual(float(t2["advance"][0]), 1.2, places=6)  # v2: capped
        self.assertAlmostEqual(float(t2["advance"][1]), 1.2, places=6)
        self.assertGreater(float(s1[0]), float(s2[0]))

    def test_cap_can_be_disabled_for_ablation(self):
        st = make_state(own={80: H.SCOUT})
        b = np.zeros((100, 12)); b[99, H.FLAG] = 1.0
        long_a = H.encode_action(80, 86)
        f = dict(V2.FEATURES_V2); f["advance_cap"] = False
        _, t = V2.score_legal_actions_v2(st, b, [long_a], features=f, return_terms=True)
        self.assertAlmostEqual(float(t["advance"][0]), 7.2, places=6)


# ---------------------------------------------------------------------------
# Patch 3: scout line-of-sight reach threat
# ---------------------------------------------------------------------------
class TestReachThreat(unittest.TestCase):
    def test_scout_los_threatens_spy_but_not_captain(self):
        st = make_state(own={85: H.SPY}, hidden=[87],
                        unknown_counts=[0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        b = np.zeros((100, 12)); b[87, H.SCOUT] = 1.0
        pk_on = V2.kill_probability_map(st, b, V2.FEATURES_V2)
        pk_off = V2.kill_probability_map(st, b, V2.FEATURES_V1)
        self.assertAlmostEqual(float(pk_on[85, H.SPY]), 1.0, places=6)
        self.assertEqual(float(pk_off[85, H.SPY]), 0.0)
        # a scout cannot kill a Captain (only SPY/SCOUT are reachable-kill types)
        st2 = make_state(own={85: H.CAPTAIN}, hidden=[87],
                         unknown_counts=[0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        pk2 = V2.kill_probability_map(st2, b, V2.FEATURES_V2)
        self.assertEqual(float(pk2[85, H.CAPTAIN]), 0.0)

    def test_los_is_blocked_by_a_piece(self):
        st = make_state(own={85: H.SPY, 86: H.SERGEANT}, hidden=[87],
                        unknown_counts=[0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        b = np.zeros((100, 12)); b[87, H.SCOUT] = 1.0
        mass = H._enemy_type_mass(st, b)
        los = V2.scout_los_probability(st, mass)
        self.assertEqual(float(los[85]), 0.0)
        self.assertGreater(float(los[86]), 0.0)

    def test_reach_threat_changes_escape_score(self):
        st = make_state(own={85: H.SPY}, hidden=[87],
                        unknown_counts=[0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        b = np.zeros((100, 12)); b[87, H.SCOUT] = 1.0
        a_out = H.encode_action(85, 84)   # leaves the row: no scout LOS to dst
        a_stayish = H.encode_action(85, 95)
        s_v1 = H.score_legal_actions(st, b, [a_out, a_stayish])
        s_v2 = V2.score_legal_actions_v2(st, b, [a_out, a_stayish])
        # both unsafe in v1 (no adjacency threat); v2 makes fleeing the LOS positive
        self.assertTrue(np.allclose(s_v1, 0.0))
        self.assertGreater(float(s_v2[0]), float(s_v1[0]))
        self.assertGreater(float(s_v2[1]), float(s_v1[1]))


# ---------------------------------------------------------------------------
# Patch 4: probabilistic safety -> recapture trap is avoided
# ---------------------------------------------------------------------------
class TestSafetyProb(unittest.TestCase):
    def test_recapture_trap(self):
        # Captain(54) can take an adjacent known Lieutenant(55) but a known enemy
        # Major(65) is adjacent to the destination: true material = +3.5 - 4.5 = -1.0.
        st = make_state(own={54: H.CAPTAIN}, opp_vis={55: H.LIEUTENANT, 65: H.MAJOR})
        b = np.zeros((100, 12))
        acts = legal_rook_actions(st)
        attack = H.encode_action(54, 55)
        i = acts.index(attack)
        s1 = H.score_legal_actions(st, b, acts)
        s2 = V2.score_legal_actions_v2(st, b, acts)
        self.assertTrue(np.isclose(s1[i], 1.07, atol=1e-6))
        self.assertEqual(int(acts[int(np.argmax(s1))]), attack)  # v1 takes the poison
        # v2: material 3.5 - safety 4.5 - reveal 0.10*4.5 = -1.45
        expect2 = 3.5 - 4.5 - float(V2.DEFAULT_WEIGHTS_V2["reveal"]) * 4.5
        self.assertTrue(np.isclose(s2[i], expect2, atol=1e-6), (s2[i], expect2))
        self.assertNotEqual(int(acts[int(np.argmax(s2))]), attack)

    def test_safety_prob_is_bounded_probability_scale(self):
        st = make_state(own={72: H.GENERAL}, opp_vis={74: H.MARSHAL})
        b = np.zeros((100, 12))
        acts = [H.encode_action(72, 73), H.encode_action(72, 82)]
        _, t = V2.score_legal_actions_v2(st, b, acts, return_terms=True)
        # dangerous move (73 is adjacent to Marshal) gets exactly -value(General)
        self.assertAlmostEqual(float(t["safety"][0]), -float(H.DEFAULT_MATERIAL[H.GENERAL]), places=6)
        self.assertAlmostEqual(float(t["safety"][1]), 0.0, places=6)


# ---------------------------------------------------------------------------
# Patch 5: BFS lake-aware flag distance
# ---------------------------------------------------------------------------
class TestBfsFlagDistance(unittest.TestCase):
    def test_bfs_detours_around_lakes(self):
        # (4,1) -> (4,4): Manhattan is 3 but row-4 cols 2,3 are lakes
        self.assertGreaterEqual(float(V2.BFS_DISTANCE[41, 44]), 5.0)
        self.assertEqual(float(V2.BFS_DISTANCE[0, 9]), 9.0)
        self.assertFalse(np.isfinite(V2.BFS_DISTANCE[42, 42]))  # lake -> no distance

    def test_bfs_advance_used_when_enabled(self):
        st = make_state(own={72: H.SCOUT})
        b = np.zeros((100, 12)); b[99, H.FLAG] = 1.0
        acts = [H.encode_action(72, 82), H.encode_action(72, 62)]
        _, t2 = V2.score_legal_actions_v2(st, b, acts, return_terms=True)
        self.assertGreater(float(t2["advance"][0]), 0.0)
        self.assertLess(float(t2["advance"][1]), 0.0)


# ---------------------------------------------------------------------------
# Patch 6: tie-breaking and diagnostics
# ---------------------------------------------------------------------------
class TestTieBreakAndDiagnostics(unittest.TestCase):
    def _tie_state(self):
        # no enemies -> all forward row moves have exactly equal v1 score
        st = make_state(own={84: H.SCOUT})
        b = np.zeros((100, 12))
        acts = [H.encode_action(84, 83), H.encode_action(84, 74), H.encode_action(84, 85),
                H.encode_action(84, 94)]
        return st, b, acts

    def test_tie_break_varies_with_seed_not_always_argmax(self):
        st, b, acts = self._tie_state()
        s = V2.score_legal_actions_v2(st, b, acts)
        # at least two exactly tied top actions exist
        self.assertGreaterEqual(int((s >= s.max() - 1e-9).sum()), 2)
        env = fake_env_from_states([st], [acts])
        v1_ag = H.HeuristicAgent(mode="generic", seed=0)
        base = V2.HeuristicV2Agent(mode="generic", seed=0, feature_preset="v1")
        self.assertEqual(int(np.asarray(v1_ag.act(env)).reshape(-1)[0]),
                         int(np.asarray(base.act(env)).reshape(-1)[0]))
        seen = set()
        for seed in range(8):
            ag = V2.HeuristicV2Agent(mode="generic", seed=seed)
            seen.add(int(np.asarray(ag.act(fake_env_from_states([st], [acts]))).reshape(-1)[0]))
            self.assertGreaterEqual(ag.last_diagnostics[0]["ties"], 2)
        self.assertGreater(len(seen), 1)

    def test_diagnostics_terms_and_top_margin(self):
        st = make_state(own={54: H.CAPTAIN}, opp_vis={55: H.LIEUTENANT, 65: H.MAJOR})
        acts = legal_rook_actions(st)
        ag = V2.HeuristicV2Agent(mode="generic", seed=0)
        out = ag.act(fake_env_from_states([st], [acts]))
        d = ag.last_diagnostics[0]
        self.assertEqual(d["belief"], "generic")
        self.assertIn(int(np.asarray(out).reshape(-1)[0]), acts)
        for k in ("material", "terminal", "info", "reveal", "advance", "safety",
                  "defense", "risk", "bomb_hunt"):
            self.assertIn(k, d["terms"])
        self.assertIn("ties", d); self.assertIn("top_margin", d)

    def test_risk_term_only_on_hidden_targets(self):
        st = make_state(own={72: H.MARSHAL}, hidden=[62],
                        unknown_counts=[1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0])
        b = np.zeros((100, 12)); b[62, H.BOMB] = 1.0
        acts = [H.encode_action(72, 62)]
        w = {"risk": 1.0}
        _, t = V2.score_legal_actions_v2(st, b, acts, weights=w, return_terms=True)
        self.assertAlmostEqual(float(t["risk"][0]), -float(H.DEFAULT_MATERIAL[H.MARSHAL]), places=6)
        st_v = make_state(own={72: H.MARSHAL}, opp_vis={62: H.BOMB})
        _, tv = V2.score_legal_actions_v2(st_v, np.zeros((100, 12)), acts, weights=w,
                                          return_terms=True)
        self.assertEqual(float(tv["risk"][0]), 0.0)


# ---------------------------------------------------------------------------
# Leak safety and interface (same FakeEnv contract as v1)
# ---------------------------------------------------------------------------
class TestLeakSafetyAndInterface(unittest.TestCase):
    def test_generic_agent_never_touches_forbidden_env_attributes(self):
        st = make_state(own={72: H.SCOUT}, opp_vis={62: H.FLAG})
        env = fake_env_from_states([st], [[672, 772]])
        ag = V2.HeuristicV2Agent(mode="generic", seed=0)
        out = ag.act(env)
        self.assertEqual(int(np.asarray(out).reshape(-1)[0]), 672)
        self.assertEqual(ag.last_diagnostics[0]["belief"], "generic")

    def test_openbook_path_also_leak_safe(self):
        if not Path(H.DEFAULT_EMA_ARRANGEMENTS).exists():
            self.skipTest("ema_arrangements42400.pkl not found")
        s0, _ = H.load_arrangement_strings(H.DEFAULT_EMA_ARRANGEMENTS)
        mat = H.arrangement_strings_to_matrix(s0)
        truth = mat[7].copy()
        st = _arr_state(truth, visible_cells=[65], moved_cells=[60], own={2: H.SCOUT})
        env = fake_env_from_states([st], [[2]])
        ag = V2.HeuristicV2Agent(mode="openbook", seed=0)
        out = ag.act(env)
        self.assertEqual(int(np.asarray(out).reshape(-1)[0]), 2)
        self.assertEqual(ag.last_diagnostics[0]["belief"], "openbook")
        self.assertGreater(ag.last_diagnostics[0]["n_kept"], 0)

    def test_generic_mode_never_opens_arrangements(self):
        orig = V2.load_arrangement_strings
        def boom(*a, **k):
            raise AssertionError("generic mode tried to load arrangement data!")
        V2.load_arrangement_strings = boom
        try:
            ag = V2.HeuristicV2Agent(mode="generic")
            st = make_state(own={72: H.SCOUT}, opp_vis={62: H.FLAG})
            out = ag.act(fake_env_from_states([st], [[672, 772]]))
            self.assertEqual(int(np.asarray(out).reshape(-1)[0]), 672)
        finally:
            V2.load_arrangement_strings = orig

    def test_batch_and_lifecycle(self):
        s1 = make_state(own={72: H.SCOUT}, opp_vis={62: H.FLAG})
        s2 = make_state(own={72: H.SERGEANT}, opp_vis={62: H.BOMB})
        env = fake_env_from_states([s1, s2], [[672, 772], [672, 772]])
        ag = V2.HeuristicV2Agent(mode="generic", seed=0)
        ag.reset(); ag.reset(None); ag.on_episode_start(None)
        out = np.asarray(ag.act(env)).reshape(-1)
        self.assertEqual(out.shape, (2,))
        self.assertEqual(out.tolist(), [672, 772])
        self.assertEqual(len(ag.last_diagnostics), 2)

    def test_values_validation_and_no_duplicate_keys(self):
        with self.assertRaises(ValueError):
            V2.HeuristicV2Agent(mode="generic", values=[1.0] * 11)
        # unknown weight keys are rejected in v2 preset as well
        with self.assertRaises(KeyError):
            V2.HeuristicV2Agent(mode="generic", weights={"defence": 1.0})


if __name__ == "__main__":
    unittest.main(verbosity=2)
