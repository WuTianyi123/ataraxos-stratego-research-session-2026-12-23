"""Unit tests for study.agents.baselines and study.agents.oracle.

These tests are fake-env / import-safe: no pystratego, no CUDA, no arena import.
Run from the repo root with either:

    python study/tests/test_baselines.py -v
    python -m unittest discover -s study/tests -p "test_baselines.py" -v

The fake env only exposes the public observation fields used by GreedyAgent; truth
fields raise AssertionError if a generic baseline tries to read them.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from study.agents import baselines  # noqa: E402
from study.agents import oracle  # noqa: E402


# ---------------------------------------------------------------------------
# Tiny fake envs / infostate builders
# ---------------------------------------------------------------------------

TRUTH_FIELDS = (
    "current_state",
    "current_board_strs",
    "current_zero_boards",
    "current_zero_board_strs",
    "current_zero_arrangements",
    "current_piece_type_onehot",
    "current_unknown_piece_type_onehot",
    "current_unknown_piece_has_moved",
    "current_unknown_piece_position_onehot",
    "snapshot_state",
    "board_strs",
    "zero_board_strs",
    "zero_boards",
)


class FakePublicEnv:
    """Only the public fields a generic agent is allowed to use."""

    def __init__(self, infostate: torch.Tensor, legal_mask: torch.Tensor, player: int = 0,
                 sampled: torch.Tensor | None = None):
        self.current_infostate_tensor = infostate
        self.current_legal_action_mask = legal_mask
        self.current_player = player
        self.num_envs = int(legal_mask.shape[0])
        self.device = legal_mask.device
        self._sampled = sampled
        self.seed_calls: list[int] = []

    def __getattr__(self, name):
        if name in TRUTH_FIELDS:
            raise AssertionError(f"generic baseline touched hidden-truth field {name!r}")
        raise AttributeError(name)

    def sample_random_legal_action(self, out=None):
        if self._sampled is not None:
            return self._sampled.clone()
        if out is None:
            out = torch.zeros(self.num_envs, dtype=torch.int32)
        return out

    def seed_action_sampler(self, seed: int) -> None:
        self.seed_calls.append(int(seed))


class FakeOracleEnv(FakePublicEnv):
    """Public fields plus explicit truth bytes for oracle tests only."""

    def __init__(self, infostate, legal_mask, truth_bytes: np.ndarray, player: int = 0):
        super().__init__(infostate, legal_mask, player=player)
        self.current_step = 0
        self.current_state = SimpleNamespace(
            boards=torch.as_tensor(np.asarray(truth_bytes, dtype=np.uint8)),
        )


def make_infostate(B: int = 1) -> torch.Tensor:
    """24-channel (only 0..23 used) public infostate skeleton."""
    return torch.zeros(B, 24, 10, 10, dtype=torch.float32)


def set_own(inf: torch.Tensor, b: int, cell: int, ptype: int) -> None:
    inf[b, ptype, cell // 10, cell % 10] = 1.0


def set_opp_prob(inf: torch.Tensor, b: int, cell: int, mapping: dict[int, float]) -> None:
    for t, p in mapping.items():
        inf[b, 12 + t, cell // 10, cell % 10] = float(p)


def make_mask(B: int = 1, legal: list[int] | None = None) -> torch.Tensor:
    m = torch.zeros(B, baselines.NUM_ACTIONS, dtype=torch.bool)
    if legal:
        m[0, legal] = True
    return m


def make_truth_bytes(items: list[tuple[int, int, int, bool, bool]]) -> np.ndarray:
    """items: (abs_cell, type, color, visible, has_moved); all other cells EMPTY."""
    a = np.zeros(1920, dtype=np.uint8)
    for cell in range(100):
        a[cell * 16] = 13 | (1 << 6)  # EMPTY, visible=1
        a[cell * 16 + 1] = 255
    for cell, t, color, vis, moved in items:
        a[cell * 16] = (int(t) & 0x0F) | ((int(color) & 3) << 4) | (int(bool(vis)) << 6) | (int(bool(moved)) << 7)
        a[cell * 16 + 1] = cell % 40
    return a


# ---------------------------------------------------------------------------
# Action encode/decode + combat tables
# ---------------------------------------------------------------------------

class TestActionEncoding(unittest.TestCase):
    def test_known_examples(self):
        cases = {
            0: (0, 10),
            9: (9, 19),
            10: (10, 0),
            999: (99, 90),
            1790: (90, 99),
        }
        for a, (s, d) in cases.items():
            src, dst = baselines.decode_actions_to_pov_steps([a])
            self.assertEqual((int(src[0]), int(dst[0])), (s, d), msg=f"action {a}")

    def test_all_1800_actions_roundtrip(self):
        acts = np.arange(baselines.NUM_ACTIONS, dtype=np.int64)
        src, dst = baselines.decode_actions_to_pov_steps(acts)
        self.assertTrue((src != dst).all())
        self.assertTrue(((src // 10 == dst // 10) | (src % 10 == dst % 10)).all())
        for a, s, d in zip(acts.tolist(), src.tolist(), dst.tolist()):
            self.assertEqual(baselines.encode_pov_move(s, d), a)

    def test_encode_rejects_diagonal(self):
        with self.assertRaises(ValueError):
            baselines.encode_pov_move(0, 11)


class TestCombat(unittest.TestCase):
    def test_combat_exceptions(self):
        self.assertEqual(baselines.attack_result(baselines.MINER, baselines.BOMB), 1)
        self.assertEqual(baselines.attack_result(baselines.SCOUT, baselines.BOMB), -1)
        self.assertEqual(baselines.attack_result(baselines.SPY, baselines.MARSHAL), 1)
        self.assertEqual(baselines.attack_result(baselines.MARSHAL, baselines.SPY), 1)
        self.assertEqual(baselines.attack_result(baselines.SPY, baselines.SCOUT), -1)
        self.assertEqual(baselines.attack_result(baselines.MARSHAL, baselines.GENERAL), 1)
        self.assertEqual(baselines.attack_result(baselines.GENERAL, baselines.MARSHAL), -1)
        self.assertEqual(baselines.attack_result(baselines.COLONEL, baselines.COLONEL), 0)
        self.assertEqual(baselines.attack_result(baselines.SCOUT, baselines.FLAG), 1)

    def test_payoff(self):
        self.assertAlmostEqual(baselines.attack_payoff(baselines.MINER, baselines.BOMB), 3.0)
        self.assertAlmostEqual(baselines.attack_payoff(baselines.SCOUT, baselines.BOMB), -1.5)
        self.assertAlmostEqual(baselines.attack_payoff(baselines.SPY, baselines.MARSHAL), 11.0)
        self.assertAlmostEqual(baselines.attack_payoff(baselines.SPY, baselines.GENERAL), -1.5)
        self.assertAlmostEqual(baselines.attack_payoff(baselines.SCOUT, baselines.FLAG), 1000.0)
        self.assertAlmostEqual(
            baselines.attack_payoff(baselines.COLONEL, baselines.COLONEL), 0.0
        )


# ---------------------------------------------------------------------------
# GreedyAgent (public only)
# ---------------------------------------------------------------------------

class TestGreedy(unittest.TestCase):
    def test_takes_positive_ev_attack(self):
        inf = make_infostate()
        set_own(inf, 0, 44, baselines.MARSHAL)
        set_opp_prob(inf, 0, 54, {baselines.SPY: 0.5, baselines.GENERAL: 0.5})
        attack = baselines.encode_pov_move(44, 54)
        quiet = baselines.encode_pov_move(44, 43)
        env = FakePublicEnv(inf, make_mask(1, [attack, quiet]))
        a = baselines.GreedyAgent().act(env)
        self.assertEqual(a.dtype, torch.int32)
        self.assertEqual(a.shape, (1,))
        self.assertEqual(int(a[0]), attack)

    def test_declines_negative_ev_attack(self):
        inf = make_infostate()
        set_own(inf, 0, 44, baselines.SCOUT)
        set_opp_prob(inf, 0, 54, {baselines.MARSHAL: 0.5, baselines.COLONEL: 0.5})
        attack = baselines.encode_pov_move(44, 54)
        quiet = baselines.encode_pov_move(44, 43)
        env = FakePublicEnv(inf, make_mask(1, [attack, quiet]))
        a = baselines.GreedyAgent().act(env)
        self.assertEqual(int(a[0]), quiet)

    def test_flag_probability_gives_huge_ev(self):
        inf = make_infostate()
        set_own(inf, 0, 44, baselines.SCOUT)
        set_opp_prob(inf, 0, 54, {baselines.FLAG: 0.1, baselines.MARSHAL: 0.9})
        attack = baselines.encode_pov_move(44, 54)
        quiet = baselines.encode_pov_move(44, 43)
        env = FakePublicEnv(inf, make_mask(1, [attack, quiet]))
        a = baselines.GreedyAgent().act(env)
        self.assertEqual(int(a[0]), attack)

    def test_public_only_no_truth_access(self):
        inf = make_infostate()
        set_own(inf, 0, 44, baselines.MARSHAL)
        set_opp_prob(inf, 0, 54, {baselines.SPY: 1.0})
        attack = baselines.encode_pov_move(44, 54)
        env = FakePublicEnv(inf, make_mask(1, [attack]))
        a = baselines.GreedyAgent().act(env)
        self.assertEqual(int(a[0]), attack)

    def test_parse_works_with_441_channel_infostate(self):
        inf = torch.zeros(1, 441, 10, 10, dtype=torch.float32)
        set_own(inf, 0, 44, baselines.MARSHAL)
        set_opp_prob(inf, 0, 54, {baselines.SPY: 1.0})
        own, opp = baselines.parse_public_infostate(inf)
        self.assertEqual(int(own[0, 44]), baselines.MARSHAL)
        self.assertAlmostEqual(float(opp[0, baselines.SPY, 54]), 1.0)

    def test_baselines_ast_does_not_access_truth_attributes(self):
        import ast

        tree = ast.parse(Path(baselines.__file__).read_text(encoding='utf-8'))
        banned = {
            'current_state', 'snapshot_state', 'current_board_strs', 'board_strs',
            'current_zero_boards', 'zero_board_strs', 'current_zero_arrangements',
            'zero_arrangements', 'current_piece_type_onehot',
            'current_unknown_piece_type_onehot', 'current_unknown_piece_has_moved',
            'current_unknown_piece_position_onehot', 'get_board_tensor',
            'snapshot_env_history', 'current_zero_board_strs',
        }
        accessed = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        self.assertFalse(banned & accessed)

    def test_batch(self):
        inf = make_infostate(2)
        set_own(inf, 0, 44, baselines.MARSHAL)
        set_opp_prob(inf, 0, 54, {baselines.GENERAL: 1.0})
        set_own(inf, 1, 44, baselines.SCOUT)
        set_opp_prob(inf, 1, 54, {baselines.MARSHAL: 1.0})
        m = make_mask(2)
        act0 = baselines.encode_pov_move(44, 54)
        act1 = baselines.encode_pov_move(44, 43)
        m[0, act0] = True
        m[1, act0] = True
        m[1, act1] = True
        env = FakePublicEnv(inf, m)
        out = baselines.GreedyAgent().act(env)
        self.assertEqual(out.tolist(), [act0, act1])


class TestRandomAgent(unittest.TestCase):
    def test_act_uses_env_sampler_and_returns_int32(self):
        env = FakePublicEnv(make_infostate(), make_mask(1), sampled=torch.tensor([123], dtype=torch.int32))
        a = baselines.RandomAgent().act(env)
        self.assertEqual(a.dtype, torch.int32)
        self.assertEqual(a.tolist(), [123])
        self.assertEqual(baselines.RandomAgent().name, "random")

    def test_reset_seeds_env_sampler_from_torch_seed(self):
        env = FakePublicEnv(make_infostate(), make_mask(1))
        torch.manual_seed(4321)
        baselines.RandomAgent().reset(env)
        self.assertEqual(env.seed_calls, [4321])


# ---------------------------------------------------------------------------
# Oracle truth decoding and oracle agent
# ---------------------------------------------------------------------------

class TestOracleDecode(unittest.TestCase):
    def test_decode_truth_board(self):
        b = make_truth_bytes([
            (44, baselines.SPY, 1, False, False),
            (54, baselines.MARSHAL, 2, False, True),
            (0, baselines.FLAG, 1, True, False),
        ])
        truth = oracle.decode_truth_board_bytes(b)
        self.assertEqual(truth.piece_type.shape, (1, 100))
        self.assertEqual(int(truth.piece_type[0, 44]), baselines.SPY)
        self.assertEqual(int(truth.color[0, 44]), 1)
        self.assertEqual(int(truth.piece_type[0, 54]), baselines.MARSHAL)
        self.assertEqual(int(truth.color[0, 54]), 2)
        self.assertTrue(bool(truth.has_moved[0, 54]))
        self.assertTrue(bool(truth.visible[0, 0]))
        self.assertEqual(int(truth.piece_type[0, 1]), baselines.EMPTY)

    def test_decode_batch(self):
        b1 = make_truth_bytes([(44, baselines.SPY, 1, False, False)])
        b2 = make_truth_bytes([(54, baselines.MARSHAL, 2, False, False)])
        truth = oracle.decode_truth_board_bytes(np.stack([b1, b2]))
        self.assertEqual(truth.piece_type.shape, (2, 100))
        self.assertEqual(int(truth.piece_type[1, 54]), baselines.MARSHAL)

    def test_decode_from_torch_tensor(self):
        b = make_truth_bytes([(44, baselines.SPY, 1, False, False)])
        truth = oracle.decode_truth_board_bytes(torch.as_tensor(b))
        self.assertEqual(int(truth.piece_type[0, 44]), baselines.SPY)

    def test_oracle_opponent_probs_red_pov(self):
        b = make_truth_bytes([(54, baselines.MARSHAL, 2, False, False)])
        truth = oracle.decode_truth_board_bytes(b)
        p = oracle.oracle_opponent_probs(truth, player=0)
        self.assertEqual(p.shape, (1, 12, 100))
        self.assertAlmostEqual(float(p[0, baselines.MARSHAL, 54]), 1.0)
        self.assertEqual(float(p.sum()), 1.0)

    def test_oracle_opponent_probs_blue_pov_maps_abs_to_99_minus(self):
        b = make_truth_bytes([(0, baselines.FLAG, 1, False, False)])  # red flag at abs 0
        truth = oracle.decode_truth_board_bytes(b)
        p = oracle.oracle_opponent_probs(truth, player=1)
        self.assertAlmostEqual(float(p[0, baselines.FLAG, 99]), 1.0)  # 99 - 0
        self.assertAlmostEqual(float(p[0, baselines.FLAG, 0]), 0.0)

    def test_reader_prefers_get_board_tensor(self):
        b = make_truth_bytes([(44, baselines.SPY, 1, False, False)])
        calls = []

        class Backend:
            def get_board_tensor(self, step):
                calls.append(step)
                return torch.as_tensor(b)

        env = FakeOracleEnv(make_infostate(), make_mask(1), b)
        env.current_step = 7
        env.env = Backend()
        truth = oracle.read_truth_board(env)
        self.assertEqual(calls, [7])
        self.assertEqual(int(truth.piece_type[0, 44]), baselines.SPY)

    def test_reader_falls_back_to_current_state_boards(self):
        b = make_truth_bytes([(44, baselines.SPY, 1, False, False)])
        env = FakeOracleEnv(make_infostate(), make_mask(1), b)
        truth = oracle.read_truth_board(env)
        self.assertEqual(int(truth.piece_type[0, 44]), baselines.SPY)

    def test_usage_marker(self):
        self.assertIs(baselines.GreedyAgent.uses_hidden_info, False)
        self.assertIs(oracle.OracleAgent.uses_hidden_info, True)
        self.assertEqual(oracle.OracleAgent().name, "oracle")


class TestOracleAgent(unittest.TestCase):
    def _spy_vs_marshal_env(self):
        inf = make_infostate()
        set_own(inf, 0, 44, baselines.SPY)
        set_opp_prob(inf, 0, 54, {baselines.GENERAL: 0.5, baselines.COLONEL: 0.5})
        attack = baselines.encode_pov_move(44, 54)
        quiet = baselines.encode_pov_move(44, 43)
        truth_bytes = make_truth_bytes([
            (44, baselines.SPY, 1, False, False),
            (54, baselines.MARSHAL, 2, False, False),
        ])
        env = FakeOracleEnv(inf, make_mask(1, [attack, quiet]), truth_bytes, player=0)
        return env, attack, quiet

    def test_public_greedy_declines_but_oracle_takes_spy_marshal_attack(self):
        env, attack, quiet = self._spy_vs_marshal_env()
        self.assertEqual(int(baselines.GreedyAgent().act(env)[0]), quiet)
        self.assertEqual(int(oracle.OracleAgent().act(env)[0]), attack)

    def test_oracle_batch_shape_dtype(self):
        env, attack, quiet = self._spy_vs_marshal_env()
        out = oracle.OracleAgent().act(env)
        self.assertEqual(out.dtype, torch.int32)
        self.assertEqual(out.shape, (1,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
