"""ORACLE-ONLY upper-bound agent -- research use only; NOT a legitimate agent.

This module implements the intentional information cheat of the oracle condition in
study/PROTOCOL.md: the SAME one-ply material/attack-EV decision rule as
study.agents.baselines.GreedyAgent, but with the opponent true piece types read from
the official environment raw board bytes.

WARNING: never import this module from an LLM-authored / generic agent, never use
OracleAgent outside an explicitly-labelled oracle upper-bound experiment.  All truth
reading is isolated in this file.  A generic agent may only use the public fields
listed in baselines.py (infostate channels 0..42, unknown_piece_*, piece_ids, legal
mask, current_player, ...).

Verified truth-reading path (checked against repos/ataraxos source):

  env.env.get_board_tensor(step)   # StrategoRolloutBuffer::GetBoardTensor, cheap view
  env.snapshot_state(step).boards  # same bytes; env.current_state.boards also works
  -> torch.uint8 [B, 1920], POV = ABSOLUTE (not rotated per player).

StrategoBoard layout (src/env/stratego_board.h): 100 cells x 16 bytes, row-major,
cell = abs_row * 10 + abs_col.  For each cell, byte 0 packs the bitfields:
    bits 0..3  = piece type (SPY=0 .. MARSHAL=9, FLAG=10, BOMB=11, LAKE=12, EMPTY=13)
    bits 4..5  = color (0=empty, 1=red, 2=blue, 3=lake)
    bit  6     = visible
    bit  7     = has_moved
  byte 1 = piece_id; bytes 2..15 = per-piece history fields (threat/evade/etc.).
  bytes 1600..1611 = num_hidden counts for player 0 (SPY..BOMB); 1612..1623 for player 1.
  bytes 1624.. = hidden-unmoved counts, last-move info, deaths, death status, padding.

The type bits are the TRUE type also for hidden pieces.  BoardString() (used by
board_strs) only lowercases visible pieces, so uppercase letters are truth too.
Other truth-leaking fields to avoid in generic agents: current_board_strs,
current_zero_boards, current_zero_board_strs, current_zero_arrangements,
current_piece_type_onehot, current_unknown_piece_type_onehot, snapshot_state(...).
board_history, and any raw EnvState.boards access.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
import torch

try:  # package import (study.agents.oracle) or direct module import in tests
    from .baselines import (
        GreedyAgent,
        NUM_ACTIONS,
        NUM_PIECE_TYPES,
        greedy_choice,
        own_types_from_infostate,
    )
except ImportError:  # pragma: no cover
    from baselines import (  # type: ignore
        GreedyAgent,
        NUM_ACTIONS,
        NUM_PIECE_TYPES,
        greedy_choice,
        own_types_from_infostate,
    )

__all__ = [
    "TruthBoard",
    "decode_truth_board_bytes",
    "read_truth_board_bytes",
    "read_truth_board",
    "oracle_opponent_probs",
    "OracleAgent",
]

BOARD_BYTES = 1920
CELL_BYTES = 16


@dataclass
class TruthBoard:
    """Decoded ground-truth StrategoBoard (absolute POV), one row per env."""

    piece_type: np.ndarray  # int16 [B, 100], 0..13 (LAKE=12, EMPTY=13)
    color: np.ndarray       # uint8 [B, 100], 0=empty, 1=red, 2=blue, 3=lake
    visible: np.ndarray     # bool [B, 100]
    has_moved: np.ndarray   # bool [B, 100]


def decode_truth_board_bytes(boards) -> TruthBoard:
    """Decode the 1920-byte StrategoBoard images into typed numpy arrays.

    Accepts a torch tensor (any device/dtype) or numpy array shaped [B, 1920] (or
    [1920]).  This is pure decoding; never call it from a generic agent.
    """
    if isinstance(boards, torch.Tensor):
        arr = boards.detach().to(device="cpu", dtype=torch.uint8).numpy()
    else:
        arr = np.asarray(boards, dtype=np.uint8)
    if arr.ndim == 1:
        arr = arr[None, :]
    if arr.ndim != 2 or arr.shape[1] != BOARD_BYTES:
        raise ValueError(f"expected board bytes [B, {BOARD_BYTES}], got {arr.shape}")
    b = arr.shape[0]
    first = arr[:, :1600].reshape(b, 100, CELL_BYTES)[:, :, 0]
    piece_type = (first & 0x0F).astype(np.int16)
    color = ((first >> 4) & 0x03).astype(np.uint8)
    visible = ((first >> 6) & 0x01).astype(bool)
    has_moved = ((first >> 7) & 0x01).astype(bool)
    return TruthBoard(
        piece_type=piece_type, color=color, visible=visible, has_moved=has_moved
    )


def read_truth_board_bytes(env) -> np.ndarray:
    """Return raw truth board bytes [B, 1920] from a live official env.

    Prefers the cheap per-step view env.env.get_board_tensor(env.current_step) and
    falls back to env.current_state.boards (EnvState snapshot, heavier).
    ORACLE-ONLY.
    """
    board = None
    backend = getattr(env, "env", None)
    step = getattr(env, "current_step", None)
    if backend is not None and step is not None and hasattr(backend, "get_board_tensor"):
        try:
            board = backend.get_board_tensor(int(step))
        except Exception:
            board = None
    if board is None:
        state = getattr(env, "current_state", None)
        if state is None:
            raise AttributeError("env exposes neither env.env.get_board_tensor nor current_state")
        board = state.boards
    if isinstance(board, torch.Tensor):
        arr = board.detach().to(device="cpu", dtype=torch.uint8).numpy()
    else:
        arr = np.asarray(board, dtype=np.uint8)
    if arr.ndim == 1:
        arr = arr[None, :]
    if arr.ndim != 2 or arr.shape[1] != BOARD_BYTES:
        raise ValueError(f"unexpected truth board shape {arr.shape}")
    return arr


def read_truth_board(env) -> TruthBoard:
    """Decoded ground truth for the current step. ORACLE-ONLY."""
    return decode_truth_board_bytes(read_truth_board_bytes(env))


def oracle_opponent_probs(truth: TruthBoard, player: int) -> np.ndarray:
    """One-hot [B, 12, 100] opponent type probabilities from truth, in POV cells.

    The mapping from POV to absolute cells follows the infostate kernels:
    POV = absolute for player 0 (red), POV = 99 - absolute for player 1 (blue).
    """
    if player not in (0, 1):
        raise ValueError(f"player must be 0 or 1, got {player}")
    b = truth.piece_type.shape[0]
    out = np.zeros((b, NUM_PIECE_TYPES, 100), dtype=np.float32)
    if player == 0:
        pov_to_abs = np.arange(100, dtype=np.int64)
    else:
        pov_to_abs = np.arange(99, -1, -1, dtype=np.int64)
    pt = truth.piece_type[:, pov_to_abs]
    col = truth.color[:, pov_to_abs]
    opp_color = 2 if player == 0 else 1  # red=1, blue=2
    is_opp = (col == opp_color) & (pt < NUM_PIECE_TYPES)
    b_idx, pov_idx = np.nonzero(is_opp)
    out[b_idx, pt[b_idx, pov_idx], pov_idx] = 1.0
    return out


class OracleAgent(GreedyAgent):
    """Cheating oracle: same 1-ply greedy scaffold as GreedyAgent, true enemy types.

    This is an INFORMATION upper bound at fixed (1-ply greedy) search/eval strength,
    NOT a strong player and NOT a legitimate LLM-authored agent.  It exists only to
    probe whether removing hidden-information uncertainty changes outcomes.
    """

    name = "oracle"
    uses_hidden_info = True

    def __init__(self, name: Optional[str] = None):
        super().__init__(name or "oracle")

    @torch.no_grad()
    def act(self, env) -> torch.Tensor:
        mask = env.current_legal_action_mask
        if mask.ndim == 1:
            mask = mask.unsqueeze(0)
        if mask.ndim != 2 or mask.shape[1] != NUM_ACTIONS:
            raise ValueError(f"unexpected legal mask shape {tuple(mask.shape)}")
        b = int(mask.shape[0])
        device = mask.device
        player = int(env.current_player)
        truth = read_truth_board(env)
        if truth.piece_type.shape[0] != b:
            raise ValueError(f"truth batch {truth.piece_type.shape[0]} != mask batch {b}")
        opp_probs = oracle_opponent_probs(truth, player)
        own_types = own_types_from_infostate(env.current_infostate_tensor)
        mask_np = mask.detach().to(device="cpu").numpy().astype(bool, copy=False)
        out = [0] * b
        for i in range(b):
            legal = np.flatnonzero(mask_np[i]).astype(np.int64)
            if legal.size == 0:
                out[i] = 0
                continue
            a = greedy_choice(own_types[i], opp_probs[i], legal)
            out[i] = int(legal[0]) if a < 0 else int(a)
        return torch.as_tensor(out, dtype=torch.int32, device=device).reshape(b)
