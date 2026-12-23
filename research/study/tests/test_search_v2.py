"""Unit tests for study/agents/search_v2.py (phase-2 shallow search prototype).

Run from the repo root (WSL + CUDA for the integration part):
    python -m unittest study.tests.test_search_v2 -v
The pure-numpy tests always run; the env integration tests skip when the
official Stratego env / CUDA is unavailable.
"""

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from study.agents import heuristic as H  # noqa: E402
from study.agents import search_v2 as S  # noqa: E402


# ---------------------------------------------------------------------------
# Small synthetic helpers (numpy only)
# ---------------------------------------------------------------------------
def make_state(hidden_cells=(), moved_cells=(), unknown_counts=None,
               own=None, opp_vis=None, player=0):
    """Build a small PublicState with the given hidden cells."""
    own = own or {}
    opp_vis = opp_vis or {}
    own_arr = np.full(100, -1, dtype=np.int16)
    for c, t in own.items():
        own_arr[int(c)] = int(t)
    vis_arr = np.full(100, -1, dtype=np.int16)
    for c, t in opp_vis.items():
        vis_arr[int(c)] = int(t)
    hid = np.zeros(100, dtype=bool)
    hid[list(hidden_cells)] = True
    moved = np.zeros(100, dtype=bool)
    moved[list(moved_cells)] = True
    empty = ~((own_arr >= 0) | (vis_arr >= 0) | hid | H.LAKE_MASK)
    counts = (np.zeros(12, dtype=np.int64) if unknown_counts is None
              else np.asarray(unknown_counts, dtype=np.int64).reshape(12).copy())
    return H.PublicState(
        player=int(player), own=own_arr, opp_vis=vis_arr, opp_hidden=hid,
        empty=empty, lake=H.LAKE_MASK.copy(), moved_own=np.zeros(100, dtype=bool),
        moved_opp=moved, own_hidden=np.zeros(100, dtype=bool),
        unknown_counts=counts, piece_ids=np.full(100, -1, dtype=np.int16),
        dead_enemy_type=np.full(100, -1, dtype=np.int16),
    )


def board_bytes_from_types(types, colors):
    """Encode [E,100] types + colors into the official 1920-byte board layout."""
    t = np.asarray(types, dtype=np.uint8)
    c = np.asarray(colors, dtype=np.uint8)
    if t.ndim == 1:
        t = t[None, :]
        c = c[None, :]
    e = t.shape[0]
    out = np.zeros((e, 1920), dtype=np.uint8)
    for i in range(e):
        first = (t[i] & 0x0F) | ((c[i] & 0x03) << 4)
        out[i, 0:1600:16] = first
    return out


# ---------------------------------------------------------------------------
# Pure-numpy unit tests: decode / material / reply / sampling
# ---------------------------------------------------------------------------
class TestWorldDecode(unittest.TestCase):
    def test_decode_roundtrip(self):
        types = np.full((2, 100), 13, dtype=np.int16)
        colors = np.zeros((2, 100), dtype=np.uint8)
        types[0, 0], colors[0, 0] = 9, 1      # red marshal
        types[0, 99], colors[0, 99] = 10, 2   # blue flag
        types[1, 42], colors[1, 42] = 12, 3   # lake
        raw = board_bytes_from_types(types, colors)
        got_t, got_c = S.decode_world_board_types(raw)
        np.testing.assert_array_equal(got_t, types)
        np.testing.assert_array_equal(got_c, colors)

    def test_decode_accepts_torch_tensor(self):
        try:
            import torch
        except Exception:
            self.skipTest("torch not installed")
        types = np.full((1, 100), 13, dtype=np.int16)
        colors = np.zeros((1, 100), dtype=np.uint8)
        types[0, 5], colors[0, 5] = 1, 2
        raw = board_bytes_from_types(types, colors)
        got_t, got_c = S.decode_world_board_types(torch.from_numpy(raw))
        np.testing.assert_array_equal(got_t, types)
        np.testing.assert_array_equal(got_c, colors)

    def test_material_diff_from_world(self):
        types = np.full((1, 100), 13, dtype=np.int16)
        colors = np.zeros((1, 100), dtype=np.uint8)
        types[0, 0], colors[0, 0] = H.MARSHAL, 1     # ours (player 0) 11
        types[0, 1], colors[0, 1] = H.SPY, 1         # ours 2
        types[0, 2], colors[0, 2] = H.GENERAL, 2     # theirs 9
        types[0, 3], colors[0, 3] = H.BOMB, 2        # theirs 3
        md = S.material_diff_from_world(types, colors, 0)
        self.assertAlmostEqual(float(md[0]), 11.0 + 2.0 - 9.0 - 3.0)
        md1 = S.material_diff_from_world(types, colors, 1)
        self.assertAlmostEqual(float(md1[0]), -(11.0 + 2.0 - 9.0 - 3.0))


class TestChooseMaterialReply(unittest.TestCase):
    def _types(self):
        t = np.full((1, 100), 13, dtype=np.int64)   # empty
        return t

    def _mask(self, actions):
        m = np.zeros((1, 1800), dtype=bool)
        m[0, list(actions)] = True
        return m

    def test_flag_capture_scores_terminal_value(self):
        t = self._types()
        t[0, 20] = H.MINER      # opponent to move, attacker
        t[0, 30] = H.FLAG       # ours (flag)
        a = H.encode_action(20, 30)
        reply, pay = S.choose_material_reply(t, self._mask([a]), terminal_value=100.0)
        self.assertEqual(int(reply[0]), a)
        self.assertAlmostEqual(float(pay[0]), 100.0)

    def test_picks_best_profitable_attack(self):
        t = self._types()
        t[0, 20] = H.COLONEL   # atk 7
        t[0, 30] = H.SPY       # our spy -> win +2
        t[0, 21] = H.GENERAL   # our general -> loss -7
        t[0, 19] = H.EMPTY_PIECE_TYPE if hasattr(H, "EMPTY_PIECE_TYPE") else 13
        a_spy = H.encode_action(20, 30)
        a_gen = H.encode_action(20, 21)
        # also a non-attack move to empty cell has payoff 0 (worse than +2)
        reply, pay = S.choose_material_reply(
            t, self._mask([a_spy, a_gen]), terminal_value=100.0)
        self.assertEqual(int(reply[0]), a_spy)
        self.assertAlmostEqual(float(pay[0]), 2.0)

    def test_falls_back_to_nonattack_when_attacks_lose(self):
        t = self._types()
        t[0, 20] = H.SPY      # spy attacking our miner (2) loses -2
        t[0, 30] = H.MINER
        a_bad = H.encode_action(20, 30)
        # non-attacking move: spy 20 -> 21 (empty)
        a_move = H.encode_action(20, 21)
        reply, pay = S.choose_material_reply(t, self._mask([a_bad, a_move]))
        self.assertEqual(int(reply[0]), a_move)
        self.assertEqual(float(pay[0]), 0.0)

    def test_illegal_actions_are_never_chosen(self):
        t = self._types()
        t[0, 20] = H.COLONEL
        t[0, 30] = H.SPY
        a_bad = H.encode_action(20, 30)
        # mask says only action 0 is legal -> reply must be 0
        m = np.zeros((1, 1800), dtype=bool)
        m[0, 0] = True
        reply, pay = S.choose_material_reply(t, m)
        self.assertEqual(int(reply[0]), 0)
        self.assertEqual(float(pay[0]), 0.0)
        # with the real mask the flag-free attack is picked
        reply2, pay2 = S.choose_material_reply(t, self._mask([a_bad]))
        self.assertEqual(int(reply2[0]), a_bad)
        self.assertAlmostEqual(float(pay2[0]), 2.0)

    def test_tie_and_loss_payoffs(self):
        t = self._types()
        t[0, 20] = H.MAJOR    # 6
        t[0, 30] = H.MAJOR    # tie -> 0 (value(def) - value(atk))
        a = H.encode_action(20, 30)
        _, pay = S.choose_material_reply(t, self._mask([a]))
        self.assertAlmostEqual(float(pay[0]), 0.0)
        t[0, 30] = H.GENERAL  # 8 -> loss -value(MAJOR) = -5.5
        _, pay = S.choose_material_reply(t, self._mask([a]))
        self.assertAlmostEqual(float(pay[0]), -5.5)

    def test_all_empty_mask_is_safe(self):
        t = self._types()
        m = np.zeros((1, 1800), dtype=bool)
        reply, pay = S.choose_material_reply(t, m)
        self.assertEqual(int(reply[0]), 0)
        self.assertEqual(float(pay[0]), 0.0)


class TestWorldSampling(unittest.TestCase):
    def _state(self):
        hidden = [0, 9, 45, 80, 99]
        # unknown_counts: 1 spy, 1 general, 1 marshal, 1 flag, 1 bomb
        counts = np.zeros(12, dtype=np.int64)
        counts[H.SPY] = 1
        counts[H.GENERAL] = 1
        counts[H.MARSHAL] = 1
        counts[H.FLAG] = 1
        counts[H.BOMB] = 1
        st = make_state(hidden_cells=hidden, moved_cells=[45, 80, 99],
                        unknown_counts=counts)
        belief = H.estimate_generic_belief(st)
        return st, belief

    def test_counts_and_moved_constraint(self):
        st, belief = self._state()
        rng = np.random.default_rng(0)
        ts = S.sample_belief_worlds(belief, st, 30, rng)
        self.assertEqual(ts.shape, (30, 5))
        for i in range(30):
            cnt = np.bincount(ts[i], minlength=12)
            np.testing.assert_array_equal(cnt, st.unknown_counts)
            for j, cell in enumerate(st.hidden_cells):
                if st.moved_opp[cell]:
                    self.assertNotIn(int(ts[i, j]), (H.FLAG, H.BOMB))

    def test_sampling_from_onehot_belief_is_deterministic(self):
        st = make_state(hidden_cells=[1, 2], unknown_counts=np.array(
            [0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 0], dtype=np.int64))
        belief = np.zeros((100, 12), dtype=np.float64)
        belief[1, H.MARSHAL] = 1.0
        belief[2, H.FLAG] = 1.0
        ts = S.sample_belief_worlds(belief, st, 5, np.random.default_rng(1))
        self.assertTrue(np.all(ts[:, 0] == H.MARSHAL))
        self.assertTrue(np.all(ts[:, 1] == H.FLAG))

    def test_zero_hidden_returns_empty(self):
        st = make_state(hidden_cells=[], unknown_counts=np.zeros(12, dtype=np.int64))
        ts = S.sample_belief_worlds(np.zeros((100, 12)), st, 4, np.random.default_rng(0))
        self.assertEqual(ts.shape, (4, 0))

    def test_build_onehot_assignments(self):
        ts = np.array([[1, 2], [10, 11]], dtype=np.int64)
        oh = S.build_onehot_assignments(ts, 40)
        self.assertEqual(oh.shape, (2, 40, 14))
        self.assertEqual(int(oh[0, 0, 1]), 1)
        self.assertEqual(int(oh[0, 1, 2]), 1)
        self.assertEqual(int(oh[1, 0, 10]), 1)
        self.assertEqual(int(oh[1, 1, 11]), 1)
        self.assertEqual(int(oh.sum(axis=2).sum()), 4)
        self.assertEqual(int(oh[:, 2:, :].sum()), 0)


class TestSearchAgentConstruction(unittest.TestCase):
    def test_defaults_and_validation(self):
        a = S.SearchAgent(mode="generic", seed=0)
        self.assertEqual(a.name, "llm_search_generic")
        self.assertEqual(a.n_worlds, 16)
        self.assertEqual(a.top_k, 8)
        self.assertEqual(a.search_weight, 1.0)
        self.assertEqual(a.terminal_value, 100.0)
        self.assertEqual(a.mode, "generic")
        self.assertTrue(a.search_enabled)
        with self.assertRaises(ValueError):
            S.SearchAgent(mode="bogus")
        with self.assertRaises(ValueError):
            S.SearchAgent(mode="generic", n_worlds=0)
        with self.assertRaises(ValueError):
            S.SearchAgent(mode="generic", top_k=0)

    def test_is_heuristic_agent_subclass(self):
        a = S.SearchAgent(mode="generic")
        self.assertIsInstance(a, H.HeuristicAgent)

    def test_search_off_equals_v1_type(self):
        a = S.SearchAgent(mode="generic", search=False)
        self.assertFalse(a.search_enabled)


# ---------------------------------------------------------------------------
# Env integration tests (skipped if the official env / CUDA is absent)
# ---------------------------------------------------------------------------
class TestSearchAgentEnv(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import torch  # noqa: F401
            from study.arena import make_eval_env, arr_pool
            cls.torch = torch
            cls.env = make_eval_env(1)
            cls.pool = arr_pool()
            cls.make_eval_env = staticmethod(make_eval_env)
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"official env unavailable: {type(exc).__name__}: {exc}")

    def setUp(self):
        env = self.env
        env.change_reset_behavior_to_random_initial_arrangement(
            [[self.pool[0]], [self.pool[1]]])
        env.reset()
        h = H.HeuristicAgent(mode="generic")
        for _ in range(12):
            before = env.current_legal_action_mask.clone()
            a = h.act(env)
            self.assertTrue(bool(before[0, int(a[0])].item()))
            env.apply_actions(a)

    def test_act_is_legal_and_reports_diagnostics(self):
        env = self.env
        agent = S.SearchAgent(mode="generic", n_worlds=8, top_k=4, seed=0)
        legal = env.current_legal_action_mask[0].clone()
        a = agent.act(env)
        self.assertEqual(tuple(a.shape), (1,))
        ai = int(a[0])
        self.assertTrue(bool(legal[ai].item()), "SearchAgent returned an illegal action")
        d = agent.last_diagnostics[0]
        self.assertIn("search", d)
        info = d["search"]
        self.assertTrue(info["enabled"])
        self.assertEqual(info["n_worlds"], 8)
        self.assertEqual(len(info["candidates"]), 4)
        self.assertEqual(d["chosen"], ai)
        self.assertEqual(info["chosen"], ai)
        self.assertIn("final", info)
        self.assertIn("search_delta", info)
        self.assertNotIn("error", info)
        # candidates are legal and distinct
        cand = info["candidates"]
        self.assertEqual(len(set(cand)), len(cand))
        for c in cand:
            self.assertTrue(bool(legal[c].item()))

    def test_search_weight_zero_reproduces_v1(self):
        env = self.env
        h = H.HeuristicAgent(mode="generic")
        a_v1 = int(h.act(env)[0])
        s = S.SearchAgent(mode="generic", n_worlds=8, top_k=4,
                          search_weight=0.0, seed=0)
        a_s = int(s.act(env)[0])
        self.assertEqual(a_v1, a_s, "search_weight=0 must equal the v1 argmax")

    def test_reproducible_with_same_seed(self):
        env = self.env
        s1 = S.SearchAgent(mode="generic", n_worlds=8, top_k=4, seed=7)
        s2 = S.SearchAgent(mode="generic", n_worlds=8, top_k=4, seed=7)
        a1 = int(s1.act(env)[0])
        a2 = int(s2.act(env)[0])
        self.assertEqual(a1, a2)

    def test_short_search_rollout_stays_legal(self):
        env = self.env
        s = S.SearchAgent(mode="generic", n_worlds=8, top_k=4, seed=0)
        h = H.HeuristicAgent(mode="generic")
        for step in range(6):
            if bool(env.current_is_terminal[0].item()):
                break
            legal = env.current_legal_action_mask[0].clone()
            a = s.act(env)
            self.assertTrue(bool(legal[int(a[0])].item()))
            self.assertNotIn("error", s.last_diagnostics[0]["search"])
            env.apply_actions(a)
            if bool(env.current_is_terminal[0].item()):
                break
            legal = env.current_legal_action_mask[0].clone()
            b = h.act(env)
            self.assertTrue(bool(legal[int(b[0])].item()))
            env.apply_actions(b)

    def test_openbook_search_runs(self):
        env = self.env
        from study.agents.heuristic import arrangement_strings_to_matrix
        arrs = arrangement_strings_to_matrix([self.pool[0], self.pool[1]])
        s = S.SearchAgent(mode="openbook", n_worlds=8, top_k=4, seed=0,
                          arrangement_lists=([self.pool[0]], [self.pool[1]]))
        legal = env.current_legal_action_mask[0].clone()
        a = s.act(env)
        self.assertTrue(bool(legal[int(a[0])].item()))
        self.assertNotIn("error", s.last_diagnostics[0]["search"])

    def test_snapshot_restore_infostate_equality(self):
        env = self.env
        st = env.snapshot_state(int(env.current_step))
        info0 = env.current_infostate_tensor.clone()
        mask0 = env.current_legal_action_mask.clone()
        env.change_reset_behavior_to_env_state(st.clone())
        env.reset()
        self.assertTrue(bool(self.torch.equal(env.current_infostate_tensor, info0)))
        self.assertTrue(bool(self.torch.equal(env.current_legal_action_mask, mask0)))


if __name__ == "__main__":
    unittest.main()
