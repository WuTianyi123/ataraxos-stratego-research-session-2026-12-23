"""Public-information baseline agents for the local Stratego study.

Interface expected by study/arena.py (see study/PROTOCOL.md):

    agent.name : str
    agent.act(env) -> torch.Tensor   # dtype int32, shape (num_envs,), on env.device
    agent.reset(env) -> None         # optional; called after env.reset()

ONLY public observations are used by this module:
  * env.current_legal_action_mask   (bool [B, 1800], POV action ids)
  * env.current_player              (0 = red, 1 = blue; official env is batch-homogeneous)
  * env.current_infostate_tensor    (channels 0..23 only: own one-hot types and the
                                     policy-independent public opponent marginal probs)
  * env.num_envs                    (optional; inferred from the mask if absent)

Deliberately NOT touched (they contain hidden ground truth -- see oracle.py):
  env.current_state / env.snapshot_state(...), env.current_board_strs,
  env.current_zero_boards, env.current_zero_arrangements,
  env.current_piece_type_onehot, env.current_unknown_piece_type_onehot,
  env.env.get_board_tensor(...), env.board_strs(...).

Action encoding (official pystratego, NUM_ACTIONS = 1800):
  a % 100 is the source cell in the acting player point of view (POV);
  a // 100 < 9  -> vertical: target row = q + (q >= source row), q = a // 100;
  a // 100 >= 9 -> horizontal: q = a // 100 - 9, target col = q + (q >= source col).
  POV cell = absolute cell when player == 0 (red), else 99 - absolute cell.
  (Verified against repos/ataraxos/src/env/stratego.cu::ActionsToAbsCoordinates.)

RandomAgent uses env.sample_random_legal_action().  GreedyAgent is a fixed,
non-configurable 1-ply material/attack-EV policy over public probabilities; it is
a control baseline, not a strong player.
"""

from __future__ import annotations

from typing import Optional, Sequence

import numpy as np
import torch

__all__ = [
    "NUM_ACTIONS",
    "NUM_CELLS",
    "RandomAgent",
    "GreedyAgent",
    "decode_actions_to_pov_steps",
    "encode_pov_move",
    "attack_result",
    "attack_payoff",
    "ATTACK_PAYOFF",
    "own_types_from_infostate",
    "opponent_probs_from_infostate",
    "parse_public_infostate",
    "greedy_choice",
]

NUM_ACTIONS = 1800
NUM_CELLS = 100
NUM_PIECE_TYPES = 12

# Type ordering used by StrategoBoard and by infostate channels 0..11.
SPY, SCOUT, MINER, SERGEANT, LIEUTENANT, CAPTAIN, MAJOR, COLONEL, GENERAL, MARSHAL, FLAG, BOMB = range(12)
LAKE, EMPTY = 12, 13

# Fixed hand-set material values.  Deliberately NOT tuned (GreedyAgent has no
# configurable policy parameters); they only need to order material correctly.
# FLAG is a game-ending capture, hence the huge value.
PIECE_VALUE = np.array(
    [1.5, 1.5, 3.5, 2.5, 3.5, 4.5, 5.5, 7.0, 9.0, 11.0, 1000.0, 3.0],
    dtype=np.float32,
)
RANK = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 0, 0], dtype=np.int16)


def attack_result(attacker: int, defender: int) -> int:
    """Return +1 if attacker wins, 0 if both are removed, -1 if attacker loses.

    Implements the combat exceptions (miner vs bomb, spy vs marshal) and the
    normal rank comparison.  Types are constants 0..11 above.
    """
    attacker = int(attacker)
    defender = int(defender)
    if not (0 <= attacker < NUM_PIECE_TYPES and 0 <= defender < NUM_PIECE_TYPES):
        raise ValueError(f"bad piece type: attacker={attacker}, defender={defender}")
    if defender == FLAG:
        return 1  # any attacker captures the flag and wins the game
    if defender == BOMB:
        return 1 if attacker == MINER else -1
    if attacker == SPY and defender == MARSHAL:
        return 1  # spy only wins when it is the attacker
    ra = int(RANK[attacker])
    rd = int(RANK[defender])
    if ra > rd:
        return 1
    if ra == rd:
        return 0
    return -1


def attack_payoff(attacker: int, defender: int) -> float:
    """Immediate material payoff of an attack (change relative to not attacking)."""
    res = attack_result(attacker, defender)
    if res > 0:
        return float(PIECE_VALUE[defender])
    if res == 0:
        return float(PIECE_VALUE[defender] - PIECE_VALUE[attacker])
    return -float(PIECE_VALUE[attacker])


def _build_attack_payoff_table() -> np.ndarray:
    table = np.zeros((NUM_PIECE_TYPES, NUM_PIECE_TYPES), dtype=np.float32)
    for a in range(NUM_PIECE_TYPES):
        for d in range(NUM_PIECE_TYPES):
            table[a, d] = attack_payoff(a, d)
    return table


ATTACK_PAYOFF = _build_attack_payoff_table()


def decode_actions_to_pov_steps(actions: Sequence[int] | np.ndarray):
    """Decode official action ids to (source, destination) flat POV cells [0, 99].

    Vectorised; both return arrays of int64.  Does not require pystratego.
    """
    a = np.asarray(actions, dtype=np.int64).reshape(-1)
    src = a % 100
    q = a // 100
    sr = src // 10
    sc = src % 10
    vertical = q < 9
    tr = np.where(vertical, q + (q >= sr), sr)
    h = q - 9
    tc = np.where(vertical, sc, h + (h >= sc))
    dst = tr * 10 + tc
    return src, dst


def encode_pov_move(src: int, dst: int) -> int:
    """Inverse of decode_actions_to_pov_steps for one POV move (orthogonal only)."""
    src = int(src)
    dst = int(dst)
    sr, sc = divmod(src, 10)
    tr, tc = divmod(dst, 10)
    if src == dst or (sr != tr) == (sc != tc):
        raise ValueError(f"not an orthogonal move: {src} -> {dst}")
    if sc == tc:
        return src + 100 * (tr - (1 if tr > sr else 0))
    return src + 900 + 100 * (tc - (1 if tc > sc else 0))


def _as_infostate_4d(infostate: torch.Tensor) -> torch.Tensor:
    if infostate.ndim == 3:
        infostate = infostate.unsqueeze(0)
    if infostate.ndim != 4:
        raise ValueError(f"expected infostate with 3 or 4 dims, got shape {tuple(infostate.shape)}")
    if infostate.shape[1] < 24:
        raise ValueError(f"expected at least 24 infostate channels, got {infostate.shape[1]}")
    return infostate


def own_types_from_infostate(infostate: torch.Tensor) -> np.ndarray:
    """Return int8 [B, 100]: own piece type per POV cell, or -1 when not our piece.

    Uses only channels 0..11 (own piece type one-hot), which are public to the owner.
    """
    inf = _as_infostate_4d(infostate)
    x = inf[:, :12].detach().to(device="cpu", dtype=torch.float32).reshape(-1, 12, 100)
    x = x.numpy()
    types = x.argmax(axis=1).astype(np.int8)
    occupied = x.sum(axis=1) > 0.5
    types[~occupied] = -1
    return types


def opponent_probs_from_infostate(infostate: torch.Tensor) -> np.ndarray:
    """Return float32 [B, 12, 100]: public, policy-independent opponent type marginals.

    Uses only channels 12..23.  The official kernel computes these from public
    constraints (which pieces moved, revealed pieces, remaining counts) and they sum
    to 1 on every opponent-occupied cell, to 0 elsewhere.  They are NOT truth.
    """
    inf = _as_infostate_4d(infostate)
    x = inf[:, 12:24].detach().to(device="cpu", dtype=torch.float32).reshape(-1, 12, 100)
    return x.numpy().astype(np.float32, copy=False)


def parse_public_infostate(infostate: torch.Tensor):
    """Convenience wrapper: (own_types int8 [B,100], opponent_prob float32 [B,12,100])."""
    return own_types_from_infostate(infostate), opponent_probs_from_infostate(infostate)


def greedy_choice(
    own_types: np.ndarray,
    opp_probs: np.ndarray,
    legal_actions: np.ndarray | Sequence[int],
) -> int:
    """1-ply material/attack-EV greedy action over PUBLIC probabilities.

    Args:
        own_types: int array [100], own type at POV cell or -1 (see own_types_from_infostate).
        opp_probs: float array [12, 100], public opponent-type marginals in POV cells.
        legal_actions: array of legal official action ids for this env.

    Returns: chosen action id, or -1 if legal_actions is empty.

    Scoring:
      * attack: sum_t p(t) * attack_payoff(my_type, t)  (FLAG gives +1000).
      * non-attack: tiny forward/centralisation tie-break only (0.02 per row forward,
        -0.001 per unit closer to the centre column).
    The same function is reused by the oracle agent with truth-derived one-hot
    opp_probs, so both share the identical decision scaffold.
    """
    legal = np.asarray(legal_actions, dtype=np.int64).reshape(-1)
    if legal.size == 0:
        return -1
    src, dst = decode_actions_to_pov_steps(legal)
    atk = own_types[src].astype(np.int64)
    valid = (atk >= 0) & (atk < NUM_PIECE_TYPES)
    score = np.full(legal.size, -np.inf, dtype=np.float32)
    # Small deterministic positional fallback so the agent always has a move.
    dr = (dst // 10 - src // 10).astype(np.float32)
    dc = (np.abs(dst % 10 - 4.5) - np.abs(src % 10 - 4.5)).astype(np.float32)
    nonattack = 0.02 * dr - 0.001 * dc
    p = np.asarray(opp_probs, dtype=np.float32)[:, dst].T  # [n, 12]
    is_attack = p.sum(axis=1) > 0.5
    safe = np.where(valid, atk, 0)
    ev = np.einsum("nt,nt->n", p, ATTACK_PAYOFF[safe], optimize=True).astype(np.float32)
    score = np.where(is_attack, ev, nonattack).astype(np.float32)
    score = np.where(valid, score, -np.inf)
    if not np.isfinite(score).any():
        return int(legal[0])
    return int(legal[int(np.argmax(score))])


class RandomAgent:
    """Uniform-random legal-action baseline (uses the env action sampler)."""

    name = "random"
    uses_hidden_info = False

    def __init__(self, name: Optional[str] = None):
        self.name = name or "random"

    def reset(self, env=None) -> None:
        """Seed the C++ action sampler from torch.initial_seed() when possible.

        arena.play_game() calls set_seed_everywhere(seed) after env.reset(), which
        does not touch pystratego action sampler RNG.  Re-seeding it here makes a
        RandomAgent game reproducible from the same torch seed.
        """
        if env is None:
            return
        fn = getattr(env, "seed_action_sampler", None)
        if fn is not None:
            try:
                fn(int(torch.initial_seed()) & ((1 << 63) - 1))
            except Exception:
                # Older shims may not expose it; act() still works with the sampler default.
                pass

    @torch.no_grad()
    def act(self, env) -> torch.Tensor:
        actions = env.sample_random_legal_action()
        if not torch.is_tensor(actions):
            actions = torch.as_tensor(actions)
        return actions.to(dtype=torch.int32).reshape(-1)


class GreedyAgent:
    """Fixed 1-ply public-information greedy/E[...] baseline (control).

    No learned parameters, no randomness, no search.  Scores all legal actions with
    the immediate material attack EV computed from the PUBLIC opponent type
    marginals (infostate channels 12..23), using a small forward-move tie-break
    when no attack is chosen.
    """

    name = "greedy"
    uses_hidden_info = False

    def __init__(self, name: Optional[str] = None):
        self.name = name or "greedy"

    def reset(self, env=None) -> None:
        return None

    @torch.no_grad()
    def act(self, env) -> torch.Tensor:
        mask = env.current_legal_action_mask
        if mask.ndim == 1:
            mask = mask.unsqueeze(0)
        if mask.ndim != 2 or mask.shape[1] != NUM_ACTIONS:
            raise ValueError(f"unexpected legal mask shape {tuple(mask.shape)}")
        B = int(mask.shape[0])
        device = mask.device
        own_types, opp_probs = parse_public_infostate(env.current_infostate_tensor)
        if own_types.shape[0] != B:
            raise ValueError(f"batch mismatch: mask B={B}, infostate B={own_types.shape[0]}")
        mask_np = mask.detach().to(device="cpu").numpy().astype(bool, copy=False)
        out = [0] * B
        for b in range(B):
            legal = np.flatnonzero(mask_np[b]).astype(np.int64)
            if legal.size == 0:
                out[b] = 0  # no legal action (terminal lane); arena never calls this in B=1
                continue
            a = greedy_choice(own_types[b], opp_probs[b], legal)
            out[b] = int(legal[0]) if a < 0 else int(a)
        return torch.as_tensor(out, dtype=torch.int32, device=device).reshape(B)

