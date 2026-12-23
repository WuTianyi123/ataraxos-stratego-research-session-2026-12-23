"""Unit tests for study/agents/heuristic.py (numpy-only; no pystratego needed).

Run from the repo root:  python -m unittest study.tests.test_heuristic -v
or:                     python study/tests/test_heuristic.py -v
"""

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from study.agents import heuristic as H  # noqa: E402


# ---------------------------------------------------------------------------
# Synthetic public-state helpers (fake env: only legal public fields exist!)
# ---------------------------------------------------------------------------
def make_state(*, player=0, own=None, opp_vis=None, hidden=None, moved_own=None,
               moved_opp=None, own_hidden=None, unknown_counts=None,
               piece_ids=None, dead_enemy=None):
    """Build a PublicState from simple dicts/lists (POV coordinates)."""
    own = own or {}
    opp_vis = opp_vis or {}
    hidden = list(hidden or [])
    own_arr = np.full(100, -1, dtype=np.int16)
    for c, t in own.items():
        own_arr[int(c)] = int(t)
    vis_arr = np.full(100, -1, dtype=np.int16)
    for c, t in opp_vis.items():
        vis_arr[int(c)] = int(t)
    hid = np.zeros(100, dtype=bool)
    for c in hidden:
        hid[int(c)] = True
    assert not np.any(hid & (vis_arr >= 0)), "cell both hidden and visible"
    mo = np.zeros(100, dtype=bool)
    for c in (moved_own or []):
        mo[int(c)] = True
    me = np.zeros(100, dtype=bool)
    for c in (moved_opp or []):
        me[int(c)] = True
    oh = np.zeros(100, dtype=bool)
    if own_hidden is None:
        oh = own_arr >= 0
    else:
        for c in own_hidden:
            oh[int(c)] = True
    empty = ~((own_arr >= 0) | (vis_arr >= 0) | hid | H.LAKE_MASK)
    counts = (np.zeros(12, dtype=np.int64) if unknown_counts is None
              else np.asarray(unknown_counts, dtype=np.int64).reshape(12).copy())
    pids = np.full(100, -1, dtype=np.int16)
    if piece_ids is not None:
        if isinstance(piece_ids, dict):
            for c, v in piece_ids.items():
                pids[int(c)] = int(v)
        else:
            pids = np.asarray(piece_ids, dtype=np.int16).reshape(100).copy()
    dead = np.full(100, -1, dtype=np.int16)
    if dead_enemy:
        for c, t in dead_enemy.items():
            dead[int(c)] = int(t)
    return H.PublicState(player=int(player), own=own_arr, opp_vis=vis_arr,
                         opp_hidden=hid, empty=empty, lake=H.LAKE_MASK.copy(),
                         moved_own=mo, moved_opp=me, own_hidden=oh,
                         unknown_counts=counts, piece_ids=pids,
                         dead_enemy_type=dead)


def planes_from_state(state):
    """[54,10,10] public infostate planes: channels 0..42 + dead planes 43..53."""
    p = np.zeros((54, 100), dtype=np.float32)
    p[0:12] = 0.0
    for c in range(100):
        t = int(state.own[c])
        if t >= 0:
            p[t, c] = 1.0
        v = int(state.opp_vis[c])
        if v >= 0:
            p[12 + v, c] = 1.0
    p[36] = state.own_hidden.astype(np.float32)
    p[37] = state.opp_hidden.astype(np.float32)
    p[38] = state.empty.astype(np.float32)
    p[39] = state.moved_own.astype(np.float32)
    p[40] = state.moved_opp.astype(np.float32)
    for c in np.flatnonzero(state.dead_enemy_type >= 0):
        t = int(state.dead_enemy_type[c])
        i = 10 if t == H.BOMB else t
        p[43 + i, c] = 1.0
    return p.reshape(54, 10, 10)


class FakeEnv:
    """Duck-typed official-env stand-in exposing ONLY legal public fields.

    Any access to another attribute (current_board_strs, piece_type_onehot,
    current_unknown_piece_type_onehot, snapshot_state, ...) raises
    AssertionError, so a passing act() call also proves no hidden field leak.
    """

    def __init__(self, infostates, legal, player, piece_ids, unknown_counts):
        self.current_infostate_tensor = np.asarray(infostates, dtype=np.float32)
        self.current_legal_action_mask = np.asarray(legal, dtype=bool)
        self.current_player = int(player)
        self.current_piece_ids = np.asarray(piece_ids).reshape(-1, 10, 10)
        self.current_unknown_piece_counts = np.asarray(unknown_counts).reshape(-1, 12)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        raise AssertionError(f"agent touched a non-whitelisted env attribute: {name!r}")


def fake_env_from_states(states, legal_actions, player=0):
    """Build a FakeEnv from PublicState objects + per-env legal action lists."""
    b = len(states)
    planes = np.stack([planes_from_state(s) for s in states]) if b else np.zeros((0, 54, 10, 10))
    masks = np.zeros((b, H.N_ACTIONS), dtype=bool)
    for i, acts in enumerate(legal_actions):
        for a in acts:
            masks[i, int(a)] = True
    pids = np.stack([s.piece_ids.reshape(10, 10) for s in states]) if b else np.zeros((0, 10, 10))
    counts = np.stack([s.unknown_counts for s in states]) if b else np.zeros((0, 12))
    return FakeEnv(planes, masks, player, pids, counts)


def one_state_agent(state, legal_actions, mode="generic", **kw):
    "Run agent.act on a single synthetic state and return the chosen action id."
    env = fake_env_from_states([state], [legal_actions])
    agent = H.HeuristicAgent(mode=mode, seed=0, **kw)
    out = agent.act(env)
    return int(np.asarray(out).reshape(-1)[0]), agent


# ---------------------------------------------------------------------------
# Combat rules and attack EV
# ---------------------------------------------------------------------------
class TestCombatRules(unittest.TestCase):
    def test_spy_special_rule_is_attacker_only(self):
        self.assertEqual(H.combat_outcome(H.SPY, H.MARSHAL), "win")
        self.assertEqual(H.combat_outcome(H.MARSHAL, H.SPY), "win")
        self.assertEqual(H.combat_outcome(H.SPY, H.SCOUT), "loss")
        self.assertEqual(H.combat_outcome(H.SPY, H.SPY), "tie")
        self.assertEqual(H.combat_outcome(H.MARSHAL, H.MARSHAL), "tie")

    def test_bomb_and_flag(self):
        self.assertEqual(H.combat_outcome(H.MINER, H.BOMB), "win")
        for t in range(10):
            if t == H.MINER:
                continue
            self.assertEqual(H.combat_outcome(t, H.BOMB), "loss", H.PIECE_NAMES[t])
        for t in range(10):
            self.assertEqual(H.combat_outcome(t, H.FLAG), "win", H.PIECE_NAMES[t])

    def test_rank_comparison(self):
        for a in range(10):
            for d in range(10):
                if a == d:
                    self.assertEqual(H.combat_outcome(a, d), "tie")
                elif a == H.SPY and d == H.MARSHAL:
                    self.assertEqual(H.combat_outcome(a, d), "win")
                else:
                    want = "win" if a > d else "loss"
                    self.assertEqual(H.combat_outcome(a, d), want)

    def test_immobile_attackers_raise(self):
        for a in (H.FLAG, H.BOMB):
            with self.assertRaises(ValueError):
                H.combat_outcome(a, H.SCOUT)


class TestAttackEV(unittest.TestCase):
    def onehot(self, t):
        p = np.zeros(12)
        p[t] = 1.0
        return p

    def test_deterministic_payoffs(self):
        V = H.DEFAULT_MATERIAL
        self.assertAlmostEqual(H.attack_ev(H.MINER, self.onehot(H.BOMB)), float(V[H.BOMB]))
        self.assertAlmostEqual(H.attack_ev(H.SPY, self.onehot(H.MARSHAL)), float(V[H.MARSHAL]))
        self.assertAlmostEqual(H.attack_ev(H.MARSHAL, self.onehot(H.SPY)), float(V[H.SPY]))
        self.assertAlmostEqual(H.attack_ev(H.SERGEANT, self.onehot(H.SERGEANT)), 0.0)
        self.assertAlmostEqual(H.attack_ev(H.SPY, self.onehot(H.SCOUT)), -float(V[H.SPY]))
        self.assertAlmostEqual(H.attack_ev(H.SCOUT, self.onehot(H.FLAG)), float(V[H.FLAG]))

    def test_mixture_matches_sum(self):
        p = np.zeros(12)
        p[H.BOMB] = 0.5
        p[H.SCOUT] = 0.5
        # Miner beats both a bomb and a scout: 0.5*V(BOMB) + 0.5*V(SCOUT)
        want = 0.5 * float(H.DEFAULT_MATERIAL[H.BOMB]) + 0.5 * float(H.DEFAULT_MATERIAL[H.SCOUT])
        self.assertAlmostEqual(H.attack_ev(H.MINER, p), want)
        # scout: win vs spy, loss vs bomb
        q = np.zeros(12)
        q[H.SPY] = 0.5
        q[H.BOMB] = 0.5
        self.assertAlmostEqual(
            H.attack_ev(H.SCOUT, q),
            0.5 * float(H.DEFAULT_MATERIAL[H.SPY]) - 0.5 * float(H.DEFAULT_MATERIAL[H.SCOUT]),
        )

    def test_renormalises_and_components(self):
        p = np.zeros(12)
        p[H.MARSHAL] = 2.0
        self.assertAlmostEqual(H.attack_ev(H.SPY, p), float(H.DEFAULT_MATERIAL[H.MARSHAL]))
        c = H.expected_attack_components(H.MINER, self.onehot(H.BOMB))
        self.assertAlmostEqual(c["p_win"], 1.0)
        self.assertAlmostEqual(c["p_loss"], 0.0)
        self.assertAlmostEqual(c["p_tie"], 0.0)
        self.assertAlmostEqual(c["ev"], float(H.DEFAULT_MATERIAL[H.BOMB]))

    def test_zero_distribution(self):
        self.assertEqual(H.attack_ev(H.MINER, np.zeros(12)), 0.0)


# ---------------------------------------------------------------------------
# Action decode/encode and POV coordinate transforms
# ---------------------------------------------------------------------------
class TestActions(unittest.TestCase):
    def test_all_1800_roundtrip_and_geometry(self):
        for a in range(H.N_ACTIONS):
            src, dst = H.decode_action(a)
            self.assertTrue(0 <= src < 100 and 0 <= dst < 100, a)
            self.assertTrue((src // 10 == dst // 10) ^ (src % 10 == dst % 10), a)
            self.assertNotEqual(src, dst)
            self.assertEqual(H.encode_action(src, dst), a)
        srcs, dsts = H.decode_actions(np.arange(H.N_ACTIONS))
        for a in (0, 1, 123, 672, 772, 999, 1799):
            self.assertEqual((int(srcs[a]), int(dsts[a])), H.decode_action(a))
        self.assertTrue(np.array_equal(H.encode_actions(srcs, dsts), np.arange(H.N_ACTIONS)))

    def test_known_encodings(self):
        self.assertEqual(H.decode_action(672), (72, 62))   # vertical, row 7 -> 6
        self.assertEqual(H.decode_action(772), (72, 82))   # vertical, row 7 -> 8
        self.assertEqual(H.decode_action(123), (23, 13))   # up one row
        self.assertEqual(H.decode_action(1223), (23, 24))  # right one col
        self.assertEqual(H.encode_action(72, 62), 672)
        self.assertEqual(H.encode_action(23, 13), 123)
        self.assertEqual(H.encode_action(23, 24), 1223)
        with self.assertRaises(ValueError):
            H.encode_action(0, 0)
        with self.assertRaises(ValueError):
            H.encode_action(0, 11)
        with self.assertRaises(ValueError):
            H.decode_action(-1)
        with self.assertRaises(ValueError):
            H.decode_action(1800)

    def test_abs_coordinate_transforms(self):
        self.assertEqual(H.actions_to_abs_coords([672], 0), [(72, 62)])
        self.assertEqual(H.actions_to_abs_coords([672], 1), [(27, 37)])
        self.assertEqual(H.abs_coords_to_actions([(27, 37)], 1), [672])
        self.assertEqual(H.abs_coords_to_actions([(72, 62)], 0), [672])
        acts = [0, 99, 500, 672, 1000, 1223, 1799]
        for p in (0, 1):
            abs_coords = H.actions_to_abs_coords(acts, p)
            self.assertEqual(H.abs_coords_to_actions(abs_coords, p), acts)
            # flipping twice is the identity; POV <-> abs is a 99 - cell map
            for (s, d) in abs_coords:
                self.assertEqual(H.pov_to_abs_cell(H.abs_to_pov_cell(s, p), p), s)
                self.assertEqual(H.pov_to_abs_cell(H.abs_to_pov_cell(d, p), p), d)

    def test_decode_matches_pystratego_when_available(self):
        try:
            import torch  # noqa: F401
            repo = str(ROOT / "repos" / "ataraxos")
            if repo not in sys.path:
                sys.path.insert(0, repo)
            from pyengine.utils import get_pystratego
            pystratego = get_pystratego()
        except Exception as exc:
            self.skipTest(f"pystratego / torch not available: {type(exc).__name__}: {exc}")
        for player in (0, 1):
            acts = np.arange(0, 1800, 7, dtype=np.int32)
            ours = H.actions_to_abs_coords(acts.tolist(), player)
            theirs = pystratego.util.actions_to_abs_coordinates(
                __import__("torch").tensor(acts, dtype=__import__("torch").int32), player)
            self.assertEqual([tuple(map(int, x)) for x in theirs],
                             [tuple(map(int, x)) for x in ours])
            back = pystratego.util.abs_coordinates_to_actions(
                [tuple(map(int, x)) for x in theirs], player)
            self.assertEqual([int(x) for x in back], acts.tolist())


# ---------------------------------------------------------------------------
# Generic (closed-book) belief: hard constraints + counts via IPF
# ---------------------------------------------------------------------------
class TestGenericBelief(unittest.TestCase):
    def test_moved_excludes_flag_bomb_and_counts_match(self):
        # 4 hidden: 2 moved, 2 unmoved.  counts: spy1, scout1, flag1, bomb1.
        st = make_state(hidden=[60, 61, 70, 80], moved_opp=[60, 61],
                        unknown_counts=[1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1])
        b = H.estimate_generic_belief(st)
        self.assertEqual(b.shape, (100, 12))
        self.assertTrue(np.allclose(b.sum(axis=1)[st.opp_hidden], 1.0))
        self.assertTrue(np.allclose(b.sum(axis=1)[~st.opp_hidden], 0.0))
        # IPF converges slowly on this degenerate 4-cell constraint (max-entropy
        # solution lies on a face): row sums are exact, column sums ~0.5% off.
        self.assertTrue(np.allclose(b.sum(axis=0), st.unknown_counts, atol=1e-2))
        # moved hidden cells can never be flag/bomb
        self.assertAlmostEqual(float(b[[60, 61], H.FLAG].sum()), 0.0, places=9)
        self.assertAlmostEqual(float(b[[60, 61], H.BOMB].sum()), 0.0, places=9)
        # all 4 remaining mass must be on the unmoved cells
        self.assertAlmostEqual(float(b[[70, 80], H.FLAG].sum()), 1.0, places=2)
        self.assertAlmostEqual(float(b[[70, 80], H.BOMB].sum()), 1.0, places=2)
        # only spy/scout are possible on moved cells here
        self.assertAlmostEqual(float(b[[60, 61], H.SPY].sum() + b[[60, 61], H.SCOUT].sum()), 2.0, places=2)
        for t in (0, 1):
            self.assertTrue(np.all(b[[60, 61], t] <= 1.0 + 1e-9))

    def test_back_row_flag_prior(self):
        # same counts, no moved constraint: flag/bomb should prefer the back row (POV row 9)
        st = make_state(hidden=[60, 61, 90, 91],
                        unknown_counts=[1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1])
        b = H.estimate_generic_belief(st)
        self.assertGreater(float(b[[90, 91], H.FLAG].sum()),
                           float(b[[60, 61], H.FLAG].sum()))
        self.assertTrue(np.allclose(b.sum(axis=0), st.unknown_counts, atol=1e-6))

    def test_no_hidden_is_all_zero(self):
        st = make_state(own={72: H.SCOUT}, opp_vis={62: H.FLAG})
        b = H.estimate_generic_belief(st)
        self.assertTrue(np.allclose(b, 0.0))

    def test_fit_type_marginals_infeasible_falls_back(self):
        # impossible count: a flag is required but ONLY moved cells exist
        allowed = np.ones((2, 12), dtype=bool)
        allowed[:, H.FLAG] = False
        weights = np.ones((2, 12))
        counts = np.zeros(12); counts[H.FLAG] = 1; counts[H.SCOUT] = 1
        p = H.fit_type_marginals(allowed, weights, counts)
        self.assertTrue(np.allclose(p.sum(axis=1), 1.0))
        self.assertTrue(np.allclose(p[:, H.FLAG], 0.0))  # soft fallback: prior only

    def test_unknown_counts_scaled_if_inconsistent(self):
        # counts sum 2 but 3 hidden cells -> IPF is fed a rescaled count vector
        st = make_state(hidden=[60, 61, 62], unknown_counts=[0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1])
        b = H.estimate_generic_belief(st)
        self.assertTrue(np.allclose(b.sum(axis=1)[st.opp_hidden], 1.0))


# ---------------------------------------------------------------------------
# Open-book belief: arrangement pool filter
# ---------------------------------------------------------------------------
def _arr_state(truth, *, visible_cells=(), moved_cells=(), dead_cells=(),
               player=0, own=None, legal_counts=True):
    """Build PublicState for a full arrangement (all 40 enemy pieces)."""
    truth = np.asarray(truth, dtype=np.int16)
    vis = {}
    hidden = []
    dead = set(int(c) for c in dead_cells)
    counts = H.CLASSIC_COUNTS.astype(np.int64).copy()
    for x in range(60, 100):
        t = int(truth[99 - x])
        if x in dead:
            counts[t] -= 1
            continue
        if x in visible_cells:
            vis[x] = t
            counts[t] -= 1
        else:
            hidden.append(x)
    pids = np.full(100, -1, dtype=np.int16)
    for x in range(60, 100):
        if x not in dead:
            pids[x] = x  # POV initial cell = piece id
    dead_enemy = {int(c): int(truth[99 - int(c)]) for c in dead}
    return make_state(player=player, own=own, opp_vis=vis, hidden=hidden,
                      moved_opp=list(moved_cells), unknown_counts=counts,
                      piece_ids=pids, dead_enemy=dead_enemy)


class TestOpenbookBelief(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not Path(H.DEFAULT_EMA_ARRANGEMENTS).exists():
            raise unittest.SkipTest("ema_arrangements42400.pkl not found")
        s0, s1 = H.load_arrangement_strings(H.DEFAULT_EMA_ARRANGEMENTS)
        cls.mat = H.arrangement_strings_to_matrix(s0)
        cls.mat1 = H.arrangement_strings_to_matrix(s1)
        cls.truth = cls.mat[7].copy()

    def test_pool_matrix_shape_and_counts(self):
        self.assertEqual(self.mat.shape, (1000, 40))
        self.assertEqual(self.mat1.shape, (1000, 40))
        for t in range(12):
            self.assertTrue(np.all((self.mat == t).sum(axis=1) == H.CLASSIC_COUNTS[t]))
        bad = ["A" * 40, "C" * 40]
        with self.assertRaises(ValueError):
            H.arrangement_strings_to_matrix(bad)

    def test_initial_filter_keeps_all_and_equals_static_marginal(self):
        st = _arr_state(self.truth)
        keep, b = H.filter_openbook_candidates(self.mat, st)
        self.assertEqual(int(keep.sum()), 1000)
        self.assertIsNotNone(b)
        marg = H.openbook_static_marginal(self.mat)
        self.assertTrue(np.allclose(b, marg))
        self.assertTrue(np.allclose(b[60:100].sum(axis=1), 1.0))
        self.assertTrue(np.allclose(b[0:60], 0.0))
        self.assertAlmostEqual(float(marg[60:100].sum()), 40.0, places=6)

    def test_visible_reveal_filters_exactly(self):
        x = 65
        t = int(self.truth[99 - x])
        st = _arr_state(self.truth, visible_cells=[x])
        keep, b = H.filter_openbook_candidates(self.mat, st)
        expected = (self.mat[:, 99 - x] == t)
        self.assertTrue(np.array_equal(keep, expected))
        self.assertGreater(int(keep.sum()), 0)
        self.assertTrue(np.all(b[x] == 0.0))  # visible cell is not in the hidden belief
        hid = st.hidden_cells
        self.assertTrue(np.allclose(b[hid].sum(axis=1), 1.0))
        # posterior equals frequency among surviving candidates at another hidden cell
        z = hid[0]
        freq = np.bincount(self.mat[keep][:, 99 - z].astype(np.int64), minlength=12) / keep.sum()
        self.assertTrue(np.allclose(b[z], freq))

    def test_moved_constraint_filters_candidates(self):
        y = next(x for x in range(60, 100) if int(self.truth[99 - x]) not in (H.FLAG, H.BOMB))
        st = _arr_state(self.truth, moved_cells=[y])
        keep, b = H.filter_openbook_candidates(self.mat, st)
        expected = (self.mat[:, 99 - y] != H.FLAG) & (self.mat[:, 99 - y] != H.BOMB)
        self.assertTrue(np.array_equal(keep, expected))
        self.assertAlmostEqual(float(b[y, H.FLAG]), 0.0)
        self.assertAlmostEqual(float(b[y, H.BOMB]), 0.0)
        self.assertTrue(keep[7])  # the true arrangement always survives

    def test_dead_type_constraint_filters_candidates(self):
        z = 60
        t = int(self.truth[99 - z])
        st = _arr_state(self.truth, dead_cells=[z])
        keep, b = H.filter_openbook_candidates(self.mat, st)
        expected = (self.mat[:, 99 - z] == t)
        self.assertTrue(np.array_equal(keep, expected))
        self.assertTrue(keep[7])
        self.assertEqual(int(keep.sum()), int(expected.sum()))

    def test_impossible_counts_give_no_candidates(self):
        st = _arr_state(self.truth)
        st.unknown_counts = np.zeros(12, dtype=np.int64)
        keep, b = H.filter_openbook_candidates(self.mat, st)
        self.assertIsNone(b)
        self.assertEqual(int(keep.sum()), 0)

    def test_player1_uses_same_pov_mapping(self):
        x = 65
        t = int(self.truth[99 - x])
        st0 = _arr_state(self.truth, visible_cells=[x], player=0)
        st1 = _arr_state(self.truth, visible_cells=[x], player=1)
        k0, _ = H.filter_openbook_candidates(self.mat, st0)
        k1, _ = H.filter_openbook_candidates(self.mat, st1)
        self.assertTrue(np.array_equal(k0, k1))

    def test_static_marginal_fallback_is_normalised(self):
        st = _arr_state(self.truth, visible_cells=[65])
        marg = H.openbook_static_marginal(self.mat)
        b = H.estimate_belief_from_cell_prior(st, marg)
        hid = st.hidden_cells
        self.assertTrue(np.allclose(b[hid].sum(axis=1), 1.0))
        self.assertTrue(np.allclose(b.sum(axis=0), st.unknown_counts, atol=1e-5))


# ---------------------------------------------------------------------------
# Leak-safety of the board-string helper, and no forbidden env attribute use
# ---------------------------------------------------------------------------
class TestLeakSafety(unittest.TestCase):
    def test_board_string_ignores_uppercase_hidden_letter(self):
        board = "a@" * 100
        board = list(board)
        board[0] = "L"  # hidden Marshal in ABSOLUTE cell 0 (uppercase leak in official string)
        board[1] = "@"
        parsed = H.parse_board_string_pov("".join(board), player=0)
        self.assertTrue(parsed["occupied"][0])
        self.assertEqual(int(parsed["visible_type"][0]), -1)  # must NOT read the letter!
        self.assertFalse(parsed["moved"][0])
        # lowercase = publicly visible -> type is readable
        board[0] = "l"
        parsed = H.parse_board_string_pov("".join(board), player=0)
        self.assertEqual(int(parsed["visible_type"][0]), H.MARSHAL)
        # player 1 rotates absolute cell 0 -> POV cell 99
        parsed1 = H.parse_board_string_pov("".join(board), player=1)
        self.assertEqual(int(parsed1["visible_type"][99]), H.MARSHAL)
        self.assertEqual(int(parsed1["visible_type"][0]), -1)
        # moved marker
        board[0] = "l"; board[1] = "."
        parsed = H.parse_board_string_pov("".join(board), player=0)
        self.assertTrue(parsed["moved"][0])

    def test_agent_never_touches_forbidden_env_attributes(self):
        # FakeEnv raises AssertionError for ANY attribute not in the allowed set.
        st = make_state(own={72: H.SCOUT}, opp_vis={62: H.FLAG})
        env = fake_env_from_states([st], [[672, 772]])
        agent = H.HeuristicAgent(mode="generic", seed=0)
        out = agent.act(env)
        self.assertEqual(int(np.asarray(out).reshape(-1)[0]), 672)
        self.assertEqual(agent.last_diagnostics[0]["belief"], "generic")
        # openbook path on an arrangement-based state also must not touch them
        if Path(H.DEFAULT_EMA_ARRANGEMENTS).exists():
            s0, _ = H.load_arrangement_strings(H.DEFAULT_EMA_ARRANGEMENTS)
            mat = H.arrangement_strings_to_matrix(s0)
            truth = mat[7].copy()
            st2 = _arr_state(truth, visible_cells=[65], moved_cells=[60], own={2: H.SCOUT})
            env2 = fake_env_from_states([st2], [[2]])
            a2 = H.HeuristicAgent(mode="openbook", seed=0)
            out2 = a2.act(env2)
            self.assertEqual(int(np.asarray(out2).reshape(-1)[0]), 2)
            self.assertEqual(a2.last_diagnostics[0]["belief"], "openbook")
            self.assertGreater(a2.last_diagnostics[0]["n_kept"], 0)

    def test_generic_mode_never_loads_arrangements(self):
        orig = H.load_arrangement_strings
        def boom(*a, **k):
            raise AssertionError("generic mode tried to load arrangement data!")
        H.load_arrangement_strings = boom
        try:
            agent = H.HeuristicAgent(mode="generic")
            st = make_state(own={72: H.SCOUT}, opp_vis={62: H.FLAG})
            out = agent.act(fake_env_from_states([st], [[672, 772]]))
            self.assertEqual(int(np.asarray(out).reshape(-1)[0]), 672)
        finally:
            H.load_arrangement_strings = orig


# ---------------------------------------------------------------------------
# Tactical scoring and the HeuristicAgent interface
# ---------------------------------------------------------------------------
class TestScoringAndAgent(unittest.TestCase):
    def test_takes_free_flag_capture(self):
        st = make_state(own={72: H.SCOUT}, opp_vis={62: H.FLAG})
        chosen, agent = one_state_agent(st, [672, 772])
        self.assertEqual(chosen, 672)
        self.assertEqual(agent.last_diagnostics[0]["belief"], "generic")

    def test_miner_takes_bomb_but_sergeant_does_not(self):
        st = make_state(own={72: H.MINER}, opp_vis={62: H.BOMB})
        self.assertEqual(one_state_agent(st, [672, 772])[0], 672)
        st2 = make_state(own={72: H.SERGEANT}, opp_vis={62: H.BOMB})
        self.assertEqual(one_state_agent(st2, [672, 772])[0], 772)

    def test_spy_vs_marshal_both_directions(self):
        # spy attacking marshal -> wins; marshal attacking spy -> marshal wins
        st = make_state(own={72: H.SPY}, opp_vis={62: H.MARSHAL})
        self.assertEqual(one_state_agent(st, [672, 772])[0], 672)
        st2 = make_state(own={72: H.MARSHAL}, opp_vis={62: H.SPY})
        self.assertEqual(one_state_agent(st2, [672, 772])[0], 672)
        # spy attacking a scout loses -> avoid it
        st3 = make_state(own={72: H.SPY}, opp_vis={62: H.SCOUT})
        self.assertEqual(one_state_agent(st3, [672, 772])[0], 772)

    def test_hidden_belief_drives_attacks(self):
        # one hidden enemy at 62 with a one-hot count -> belief is a point mass
        def cs(t):
            c = np.zeros(12, dtype=np.int64); c[t] = 1; return c
        st = make_state(own={72: H.MINER}, hidden=[62], unknown_counts=cs(H.BOMB))
        self.assertEqual(one_state_agent(st, [672, 772])[0], 672)
        st = make_state(own={72: H.SCOUT}, hidden=[62], unknown_counts=cs(H.SPY))
        self.assertEqual(one_state_agent(st, [672, 772])[0], 672)
        st = make_state(own={72: H.SCOUT}, hidden=[62], unknown_counts=cs(H.FLAG))
        self.assertEqual(one_state_agent(st, [672, 772])[0], 672)
        st = make_state(own={72: H.MARSHAL}, hidden=[62], unknown_counts=cs(H.BOMB))
        self.assertEqual(one_state_agent(st, [672, 772])[0], 772)

    def test_safety_penalises_stepping_next_to_known_marshal(self):
        st = make_state(own={72: H.GENERAL}, opp_vis={74: H.MARSHAL})
        # 1172: 72 -> 73 (adjacent to the Marshal); 772: 72 -> 82 (safe)
        self.assertEqual(H.decode_action(1172), (72, 73))
        b = np.zeros((100, 12))
        s = H.score_legal_actions(st, b, [1172, 772])
        self.assertGreater(float(s[1]), float(s[0]))
        chosen, _ = one_state_agent(st, [1172, 772])
        self.assertEqual(chosen, 772)

    def test_own_flag_guard_penalty(self):
        # scout at 86 guards flag at 96; moving 86 -> 85 leaves the flag adjacent
        st_with = make_state(own={96: H.FLAG, 86: H.SCOUT})
        st_without = make_state(own={86: H.SCOUT})
        b = np.zeros((100, 12))
        s_with = float(H.score_legal_actions(st_with, b, [1486])[0])
        s_without = float(H.score_legal_actions(st_without, b, [1486])[0])
        self.assertEqual(H.decode_action(1486), (86, 85))
        self.assertAlmostEqual(s_without - s_with, 0.15 * float(H.DEFAULT_MATERIAL[H.SCOUT]), places=7)

    def test_advance_gradient_towards_flag_posterior(self):
        st = make_state(own={72: H.SCOUT})
        b = np.zeros((100, 12)); b[99, H.FLAG] = 1.0
        s = H.score_legal_actions(st, b, [672, 772])
        # 772 = 72->82 moves toward the back-rank flag; 672 = 72->62 moves away
        self.assertGreater(float(s[1]), float(s[0]))
        self.assertLess(float(s[0]), 0.0)

    def test_information_weight_only_affects_hidden_targets(self):
        st = make_state(own={72: H.SCOUT}, hidden=[62], unknown_counts=[1] * 12)
        b_uni = np.zeros((100, 12)); b_uni[62] = 1.0 / 12.0
        b_one = np.zeros((100, 12)); b_one[62, H.SCOUT] = 1.0
        w = {k: 0.0 for k in H.DEFAULT_WEIGHTS}
        w["info"] = 1.0
        su = float(H.score_legal_actions(st, b_uni, [672], weights=w)[0])
        so = float(H.score_legal_actions(st, b_one, [672], weights=w)[0])
        self.assertAlmostEqual(su, np.log2(12.0), places=6)
        self.assertAlmostEqual(so, 0.0, places=9)

    def test_batch_act_returns_one_action_per_env(self):
        s1 = make_state(own={72: H.SCOUT}, opp_vis={62: H.FLAG})
        s2 = make_state(own={72: H.SERGEANT}, opp_vis={62: H.BOMB})
        env = fake_env_from_states([s1, s2], [[672, 772], [672, 772]])
        agent = H.HeuristicAgent(mode="generic", seed=0)
        out = np.asarray(agent.act(env)).reshape(-1)
        self.assertEqual(out.shape, (2,))
        self.assertEqual(out.tolist(), [672, 772])
        self.assertEqual(len(agent.last_diagnostics), 2)

    def test_effective_values_adjust_spy_and_miner(self):
        st = make_state(own={72: H.SPY}, opp_vis={62: H.MARSHAL})
        v = H.effective_values(st)
        self.assertAlmostEqual(float(v[H.SPY]), float(H.DEFAULT_MATERIAL[H.SPY]))
        st2 = make_state(own={72: H.SPY})
        v2 = H.effective_values(st2)
        self.assertLess(float(v2[H.SPY]), float(H.DEFAULT_MATERIAL[H.SPY]))
        st3 = make_state(own={72: H.MINER})
        self.assertLess(float(H.effective_values(st3)[H.MINER]),
                        float(H.DEFAULT_MATERIAL[H.MINER]))

    def test_lifecycle_and_weight_validation(self):
        agent = H.HeuristicAgent(mode="generic", seed=3)
        agent.reset(); agent.reset(None); agent.on_episode_start(None)
        st = make_state(own={72: H.SCOUT}, opp_vis={62: H.FLAG})
        out = agent.act(fake_env_from_states([st], [[672, 772]]))
        self.assertEqual(int(np.asarray(out).reshape(-1)[0]), 672)
        with self.assertRaises(KeyError):
            H.HeuristicAgent(mode="generic", weights={"not_a_weight": 1.0})
        with self.assertRaises(ValueError):
            H.HeuristicAgent(mode="bogus")
        with self.assertRaises(ValueError):
            H.HeuristicAgent(mode="generic", values=[1.0, 2.0])

    def test_custom_weights_override(self):
        # With safety=0 the two non-attacking moves tie; the default safety term
        # is what separates the safe move from stepping next to the Marshal.
        st = make_state(own={72: H.GENERAL}, opp_vis={74: H.MARSHAL})
        b = np.zeros((100, 12))
        w0 = dict(H.DEFAULT_WEIGHTS); w0["safety"] = 0.0
        s0 = H.score_legal_actions(st, b, [1172, 772], weights=w0)
        self.assertTrue(np.allclose(s0[0], s0[1], atol=1e-9))
        s1 = H.score_legal_actions(st, b, [1172, 772])
        self.assertLess(float(s1[0]), float(s1[1]))



if __name__ == '__main__':
    unittest.main(verbosity=2)

