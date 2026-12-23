"""Hand-written, training-free Stratego heuristic agent (v1).

This module is the LLM-authored research baseline for the local Ataraxos
arena.  It contains **no learned weights**: everything is rule logic,
combinatorial belief reasoning and a small, interpretable linear scoring
model over immediate combat EV, information, advancement, safety and
flag-defence terms.

Modes
-----
generic   T0 / closed-book.  Uses only the legal public observation:
          infostate channels 0..42 (+ 120..130 dead-enemy types), the
          unknown-piece counts, piece ids and the legal action mask.
          No arrangement file is opened.
openbook  T2 / open-book.  Same as generic, but additionally maintains a
          posterior over the opponent's *initial arrangement* obtained by
          exact hard-constraint filtering of the public arrangement pool
          (default: repos/ataraxos/pretrained/final_run/ema_arrangements42400.pkl).
          Assumes the opponent's setup was sampled from that pool ("opponent
          side list known").  Falls back to a static setup-marginal prior and
          then to the generic prior when the candidate set becomes empty.
oracle    T3 / upper bound only.  Reads the true opponent piece types via
          env.snapshot_state(env.current_step).boards (ABSOLUTE board bytes,
          low nibble = piece type).  This is cheating and must only be used
          as an upper bound / diagnosis, never as a fair result.

Legal observations actually used (all current-player / POV relative)
--------------------------------------------------------------------
* current_infostate_tensor[:, 0:12]  own piece one-hot          -> own types
* current_infostate_tensor[:, 12:24] opponent type posterior    -> visible types
* current_infostate_tensor[:, 36:43] hidden/moved/empty/step fracs
* current_infostate_tensor[:, 120:131] dead enemy type by zero-board POV cell
* current_unknown_piece_counts  [B,12] (SPY..BOMB hidden multiset)
* current_piece_ids             [B,10,10] POV initial-cell identity
* current_legal_action_mask     [B,1800]
* current_player                scalar (all envs share the acting player)
* current_board_strs (optional helper only; NOT read by the agent loop)

DELIBERATELY NOT READ (these leak hidden truth):
  * snapshot_state(...).boards / .zero_boards (except mode="oracle")
  * env.env.board_state_tensor / infostate channels outside the list above
  * current_unknown_piece_type_onehot   (true types of hidden enemies!)
  * current_piece_type_onehot           (true one-hot for every piece!)
  * current_zero_board_strs / current_zero_boards
  * IMPORTANT: current_board_strs is *not* secret-free either.  The C++
    BoardString() writes PIECE_ENCODING[color][type] for hidden pieces too
    (uppercase = hidden is purely a case convention).  In other words the
    uppercase LETTER of a hidden enemy piece is its true type.  Our parser
    treats any uppercase enemy letter as "hidden, type unknown" and never
    reads the letter; only lowercase (visible) letters are converted to types.

Coordinate conventions
---------------------
All internal cells are 0..99 in the *acting player's* point of view:
POV = absolute for player 0, and 99 - absolute for player 1 (180 degree
rotation, both rows and columns).  The infostate tensor and
current_piece_ids are already POV-normalised by the engine.
Actions are POV-encoded: from = action % 100 and
  new = action // 100
  new < 9  -> vertical,   dst_row = new  + (new  >= from_row)
  new >= 9 -> horizontal, dst_col = new-9 + (new-9 >= from_col)
i.e. the "coordinate excluded" indexing from the official C++ code.
decode_action()/encode_action() reproduce that exactly; POV->absolute is a
simple 99 - cell for player 1 (also mirrored by actions_to_abs_coords()).

Relevant official rules encoded here
------------------------------------
* flag: immobile; loses to any attacker (captures the game).
* bomb: immobile; beats every attacker except Miner.
* spy: beats Marshal only when the spy is the *attacker*; when Marshal
  attacks a Spy the Marshal wins (normal rank comparison).
* otherwise higher rank wins; equal ranks both die ("tie").
* A pinned flag/bomb or any piece with no legal move loses; draws/timeouts
  are not modelled beyond the values.

Scoring model (per legal action, POV coordinates)
-------------------------------------------------
  score =  material * EV_material
         + terminal * 1[known enemy flag at destination]
         + info     * entropy(p_hidden[destination]) * 1[target hidden]
         - reveal   * value(attacker) * 1[attacker hidden & attack]
         + advance  * (flag_potential[dst] - flag_potential[src])
         + safety   * value(attacker) * (threat[src] - threat[dst])
         + defense  * value(attacker) * (adjacent_to_own_flag[dst] -
                                         adjacent_to_own_flag[src])
where
  EV_material(a, s) = sum_t p(t | s) * payoff(a, t)
      win:  +value(t)         tie: value(t) - value(a)      loss: -value(a)
  info gain: Shannon entropy (bits) of the hidden-target type posterior
  threat[x, a]: sum over orthogonal neighbours e of P(enemy type at e)
                * 1[that type could kill/tie our type a if it attacked].
  flag_potential[x] = 18 - manhattan(x, s) averaged over the flag posterior
  p_flag; FLAG is valued at DEFAULT_MATERIAL[FLAG]=100 so that a likely
  flag capture naturally dominates any material temptation.

Weights (DEFAULT_WEIGHTS, all configurable through the weights= dict):
  material  scale on immediate attack material EV            (default 1.0)
  terminal  bonus for attacking a known revealed flag       (default 500)
  info      per-bit entropy premium for probing hidden cells (default 0.25)
  reveal    cost of revealing a hidden attacker, * value      (default 0.04)
  advance   per-cell approach gradient to the flag posterior (default 1.2)
  safety    risk reduction: value * delta 1[can be killed next] (default 0.5)
  defense   own-flag guard value delta                        (default 0.15)
  noise     uniform tie-break noise added to every score     (default 0.0)
  temperature  softmax temperature: 0 -> argmax              (default 0.0)

DEFAULT_MATERIAL (SPY..BOMB):
  [2.0, 1.5, 3.5, 2.5, 3.5, 4.5, 5.5, 7.0, 9.0, 11.0, 100.0, 3.0]
effective_values lowers SPY when the enemy Marshal is gone and lowers
MINER when no enemy bombs remain.  Users may pass values= to override.

Interface
---------
    agent = HeuristicAgent(mode="generic", seed=0)   # or "openbook"/"oracle"
    agent.reset(env)          # called when a new wave/episode starts (optional:
                              # the belief is recomputed from observations each
                              # act(), so leaving reset() out is harmless).
    actions = agent.act(env)  # -> torch.int32 tensor [num_envs] on env device
                              #    (numpy int array if torch is not importable)

env is the official pyengine.core.env.Stratego wrapper (batch >1 is
fine; all envs share the scalar env.current_player at a step).  Optional
hooks: on_episode_start(env) is an alias of reset(), and
agent.last_diagnostics holds per-env belief-source info after act().

Known limitations (v1)
----------------------
* No search: attack EV is 1-ply and the only opponent reply considered is
  "enemy adjacent could kill this piece next turn".  No rollout, no
  expectimax, no PIMC.
* Belief uses only hard constraints (visible type, has_moved, hidden counts,
  dead types, candidate setup pool).  No opponent-move likelihood, no
  battle-result inference beyond what the observations give, no long-move
  scout detection (we do not track "ever moved >= 2 squares"), no
  threat/evade history channels.
* Scout long-range attacks are not part of the threat map.
* The openbook prior assumes the opponent's setup comes from exactly the
  given arrangement pool and is uniform over it.  If the arena samples the
  opponent's arrangement from somewhere else, the filter will either find
  no candidates (fallback) or a wrong subset.
* The generic handcrafted setup prior only encodes "flag/bomb tend to sit
  in the back rows"; no empirical Ataraxos arrangement statistics are used.
* The engine's legal mask already enforces the two-square and chasing
  rules, so no rule logic for those is implemented here.
* batch dimension: env.current_player is a scalar in the PyTorch wrapper
  (all envs act for the same colour at a step); the code assumes that.
  If your arena mixes colours in a batch, call the agent once per colour
  subset (or wrap it).
"""


from __future__ import annotations

import math
import os
import pickle
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

import numpy as np

__all__ = [
    "SPY", "SCOUT", "MINER", "SERGEANT", "LIEUTENANT", "CAPTAIN",
    "MAJOR", "COLONEL", "GENERAL", "MARSHAL", "FLAG", "BOMB", "N_TYPES",
    "DEFAULT_MATERIAL", "DEFAULT_WEIGHTS", "HeuristicAgent", "PublicState",
    "combat_outcome", "attack_ev", "decode_action", "encode_action",
    "decode_actions", "encode_actions", "actions_to_abs_coords",
    "abs_coords_to_actions", "parse_board_string_pov", "state_from_public_planes",
    "estimate_generic_belief", "fit_type_marginals", "filter_openbook_candidates",
    "load_arrangement_strings", "arrangement_strings_to_matrix",
    "score_legal_actions", "effective_values",
]

# ---------------------------------------------------------------------------
# Piece types (Ataraxos / stratego_board.h ordering) and constants
# ---------------------------------------------------------------------------
SPY = 0
SCOUT = 1
MINER = 2
SERGEANT = 3
LIEUTENANT = 4
CAPTAIN = 5
MAJOR = 6
COLONEL = 7
GENERAL = 8
MARSHAL = 9
FLAG = 10
BOMB = 11
N_TYPES = 12
N_CELLS = 100
N_ACTIONS = 1800

PIECE_NAMES = (
    "SPY", "SCOUT", "MINER", "SERGEANT", "LIEUTENANT", "CAPTAIN",
    "MAJOR", "COLONEL", "GENERAL", "MARSHAL", "FLAG", "BOMB",
)

# Arrangement / board-string alphabet (Ataraxos init_helpers.CHAR_TO_VAL).
# Both side pools of ema_arrangements42400.pkl use the RED letters C..M / B.
CHAR_TO_TYPE = {
    "C": SPY, "D": SCOUT, "E": MINER, "F": SERGEANT, "G": LIEUTENANT,
    "H": CAPTAIN, "I": MAJOR, "J": COLONEL, "K": GENERAL, "L": MARSHAL,
    "M": FLAG, "B": BOMB,
}
TYPE_TO_CHAR = {v: k for k, v in CHAR_TO_TYPE.items()}

# Classic initial counts per side, SPY..BOMB (used only as sanity/assert).
CLASSIC_COUNTS = np.array([1, 8, 5, 4, 4, 4, 3, 2, 1, 1, 1, 6], dtype=np.int64)

# Default per-type material values, SPY..BOMB.  The flag is worth ~a win.
DEFAULT_MATERIAL = np.array(
    [2.0, 1.5, 3.5, 2.5, 3.5, 4.5, 5.5, 7.0, 9.0, 11.0, 100.0, 3.0],
    dtype=np.float64,
)

# Default scoring weights (see module docstring).
DEFAULT_WEIGHTS = {
    "material": 1.0,
    "terminal": 500.0,
    "info": 0.25,
    "reveal": 0.04,
    "advance": 1.2,
    "safety": 0.5,
    "defense": 0.15,
    "noise": 0.0,
    "temperature": 0.0,
}


# ---------------------------------------------------------------------------
# Rule primitives: combat outcome and expected attack value
# ---------------------------------------------------------------------------
def combat_outcome(attacker: int, defender: int) -> str:
    """Return "win" | "tie" | "loss" for the ATTACKER.

    Official rules encoded here:
      * attacking a flag always wins (the flag is captured);
      * a bomb beats any attacker except MINER;
      * SPY beats MARSHAL only when the SPY is the attacker (a Marshal
        attacking a Spy wins by normal rank comparison);
      * otherwise higher rank wins, equal ranks tie (both die).
    """
    a = int(attacker)
    d = int(defender)
    if not (0 <= a < N_TYPES and 0 <= d < N_TYPES):
        raise ValueError(f"piece type out of range: attacker={a}, defender={d}")
    if a in (FLAG, BOMB):
        raise ValueError(f"type {PIECE_NAMES[a]} cannot attack")
    if d == FLAG:
        return "win"
    if d == BOMB:
        return "win" if a == MINER else "loss"
    if a == SPY and d == MARSHAL:
        return "win"
    if a == d:
        return "tie"
    return "win" if a > d else "loss"


# outcome[a, d] in {+1 win, 0 tie, -1 loss}; rows for immutable attackers are -1.
COMBAT_OUTCOME = np.full((N_TYPES, N_TYPES), -1, dtype=np.int8)
for _a in range(N_TYPES):
    if _a in (FLAG, BOMB):
        continue
    for _d in range(N_TYPES):
        COMBAT_OUTCOME[_a, _d] = {"win": 1, "tie": 0, "loss": -1}[combat_outcome(_a, _d)]

# kill[a, t] = 1 iff a hypothetical enemy of type t, orthogonally adjacent and
# free to attack, could kill (or tie => also kill) our piece of type a.
KILL_MATRIX = np.zeros((N_TYPES, N_TYPES), dtype=np.float64)
for _a in range(N_TYPES):
    for _t in range(N_TYPES):
        if _t in (FLAG, BOMB):
            continue  # immobile: cannot attack
        if combat_outcome(_t, _a) != "loss":
            KILL_MATRIX[_a, _t] = 1.0


def _outcome_payoff(a: int, d: int, values: np.ndarray) -> float:
    """Material delta for one attack: win = +V(d), tie = V(d)-V(a), loss = -V(a)."""
    out = combat_outcome(a, d)
    if out == "win":
        return float(values[d])
    if out == "tie":
        return float(values[d]) - float(values[a])
    return -float(values[a])


def attack_ev(attacker: int, defender_probs: Sequence[float],
              values: Optional[Sequence[float]] = None) -> float:
    """Expected material delta of attacking a target with type distribution p.

    values[t] is the value of a type-t piece (default DEFAULT_MATERIAL).
    defender_probs[np.int64] is renormalised if its sum is not 1.
    A flag is worth DEFAULT_MATERIAL[FLAG] = 100, so a probable flag capture
    contributes a dominating expected material gain.
    """
    p = np.asarray(defender_probs, dtype=np.float64).reshape(-1)
    if p.size != N_TYPES:
        raise ValueError(f"defender_probs must have length {N_TYPES}, got {p.size}")
    v = DEFAULT_MATERIAL if values is None else np.asarray(values, dtype=np.float64).reshape(-1)
    if v.size != N_TYPES:
        raise ValueError("values must have length 12")
    total = float(p.sum())
    if total <= 0.0:
        return 0.0
    p = p / total
    return float(sum(p[d] * _outcome_payoff(int(attacker), d, v) for d in range(N_TYPES) if p[d] > 0.0))


def expected_attack_components(attacker: int, defender_probs: Sequence[float],
                               values: Optional[Sequence[float]] = None) -> dict:
    """Return {"ev", "p_win", "p_tie", "p_loss"} for a type distribution."""
    p = np.asarray(defender_probs, dtype=np.float64).reshape(-1).copy()
    v = DEFAULT_MATERIAL if values is None else np.asarray(values, dtype=np.float64).reshape(-1)
    s = float(p.sum())
    if s > 0:
        p = p / s
    out = COMBAT_OUTCOME[int(attacker)]
    ev = float(sum(p[d] * _outcome_payoff(int(attacker), d, v) for d in range(N_TYPES) if p[d] > 0))
    return {
        "ev": ev,
        "p_win": float(p[out == 1].sum()),
        "p_tie": float(p[out == 0].sum()),
        "p_loss": float(p[out == -1].sum()),
    }


def effective_values(state: "PublicState",
                     base: Optional[Sequence[float]] = None) -> np.ndarray:
    """Material table with a couple of dynamic, rule-based adjustments.

    * SPY is almost useless once the enemy Marshal is gone (set to 0.6).
    * MINER is worth less once no enemy bombs remain (set to 2.0).
    """
    v = (DEFAULT_MATERIAL if base is None else np.asarray(base, dtype=np.float64)).copy()
    marshal_possible = bool(state.unknown_counts[MARSHAL] > 0 or np.any(state.opp_vis == MARSHAL))
    if not marshal_possible:
        v[SPY] = min(float(v[SPY]), 0.6)
    bombs_possible = bool(state.unknown_counts[BOMB] > 0 or np.any(state.opp_vis == BOMB))
    if not bombs_possible:
        v[MINER] = min(float(v[MINER]), 2.0)
    return v


# ---------------------------------------------------------------------------
# Action encoding / decoding and coordinate transforms (POV <-> absolute)
# ---------------------------------------------------------------------------
def decode_action(action: int) -> tuple[int, int]:
    """Decode a POV action id (0..1799) into POV (src, dst) cell indices.

    This reproduces the official C++ ActionsToAbsCoordinates() formula (with
    player=0, i.e. POV cells) exactly.  Use actions_to_abs_coords() to convert
    the result to the absolute board orientation.
    """
    a = int(action)
    if not (0 <= a < N_ACTIONS):
        raise ValueError(f"action out of range [0, {N_ACTIONS}): {a}")
    src = a % 100
    nc = a // 100
    if nc < 9:
        dst = 10 * (nc + (1 if nc >= src // 10 else 0)) + src % 10
    else:
        nc2 = nc - 9
        dst = 10 * (src // 10) + (nc2 + (1 if nc2 >= src % 10 else 0))
    return src, dst


def encode_action(src: int, dst: int) -> int:
    """Inverse of decode_action: POV (src, dst) -> POV action id."""
    src = int(src)
    dst = int(dst)
    if not (0 <= src < 100 and 0 <= dst < 100):
        raise ValueError("cells must be in [0, 99]")
    sr, sc = divmod(src, 10)
    dr, dc = divmod(dst, 10)
    if sr == dr and sc == dc:
        raise ValueError("src == dst is not an action")
    if sr != dr and sc != dc:
        raise ValueError(f"not a rook move: {src} -> {dst}")
    if sc == dc:
        nc = dr if dr < sr else dr - 1
        return 100 * nc + src
    nc = 9 + (dc if dc < sc else dc - 1)
    return 100 * nc + src


def decode_actions(actions: Sequence[int]) -> tuple[np.ndarray, np.ndarray]:
    """Vectorised decode_action; returns (srcs, dsts) as int64 arrays."""
    a = np.asarray(actions, dtype=np.int64).reshape(-1)
    if a.size and (a.min() < 0 or a.max() >= N_ACTIONS):
        raise ValueError("action out of range")
    src = a % 100
    nc = a // 100
    row = src // 10
    col = src % 10
    vert = nc < 9
    nc2 = nc - 9
    dst_v = 10 * (nc + (nc >= row)) + col
    dst_h = 10 * row + (nc2 + (nc2 >= col))
    return src, np.where(vert, dst_v, dst_h).astype(np.int64)


def encode_actions(srcs: Sequence[int], dsts: Sequence[int]) -> np.ndarray:
    """Vectorised encode_action (loop; small arrays only)."""
    return np.asarray([encode_action(int(s), int(d)) for s, d in zip(srcs, dsts)], dtype=np.int64)


def pov_to_abs_cell(cell: int, player: int) -> int:
    return int(cell) if int(player) == 0 else 99 - int(cell)


def abs_to_pov_cell(cell: int, player: int) -> int:
    return int(cell) if int(player) == 0 else 99 - int(cell)


def actions_to_abs_coords(actions: Sequence[int], player: int) -> list[tuple[int, int]]:
    """POV actions -> absolute (src, dst) coordinate pairs (mirrors pystratego.util)."""
    out = []
    for action in actions:
        s, d = decode_action(int(action))
        out.append((s if int(player) == 0 else 99 - s, d if int(player) == 0 else 99 - d))
    return out


def abs_coords_to_actions(coords: Sequence[tuple[int, int]], player: int) -> list[int]:
    """Absolute (src, dst) pairs -> POV action ids (mirrors pystratego.util)."""
    out = []
    for s, d in coords:
        ps = int(s) if int(player) == 0 else 99 - int(s)
        pd = int(d) if int(player) == 0 else 99 - int(d)
        out.append(encode_action(ps, pd))
    return out


# ---------------------------------------------------------------------------
# Board geometry (POV-relative; classic 10x10 with the two 2x2 lakes)
# ---------------------------------------------------------------------------
def _build_geometry():
    adj = np.zeros((N_CELLS, N_CELLS), dtype=np.float32)
    neighbours = [[] for _ in range(N_CELLS)]
    for r in range(10):
        for c in range(10):
            i = 10 * r + c
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                rr, cc = r + dr, c + dc
                if 0 <= rr < 10 and 0 <= cc < 10:
                    j = 10 * rr + cc
                    adj[i, j] = 1.0
                    neighbours[i].append(j)
    lake = np.zeros(N_CELLS, dtype=bool)
    for r in (4, 5):
        for c in (2, 3, 6, 7):
            lake[10 * r + c] = True
    rr = np.arange(N_CELLS) // 10
    cc = np.arange(N_CELLS) % 10
    dist = np.abs(rr[:, None] - rr[None, :]) + np.abs(cc[:, None] - cc[None, :])
    return adj, neighbours, lake, dist.astype(np.float32)


ADJACENCY, NEIGHBOURS, LAKE_MASK, MANHATTAN = _build_geometry()
ADJACENCY_BOOL = ADJACENCY > 0
# Potential used by the "advance toward the flag posterior" term.
FLAG_POTENTIAL = np.maximum(0.0, 18.0 - MANHATTAN).astype(np.float64)


# ---------------------------------------------------------------------------
# Public (information-state) representation, POV-normalised
# ---------------------------------------------------------------------------
@dataclass
class PublicState:
    """Everything the heuristic may know about one env, in POV coordinates."""

    player: int
    own: np.ndarray          # int16 [100], own piece type or -1
    opp_vis: np.ndarray      # int16 [100], visible enemy type or -1
    opp_hidden: np.ndarray   # bool  [100], hidden enemy piece present
    empty: np.ndarray        # bool  [100]
    lake: np.ndarray         # bool  [100] (classic board geometry)
    moved_own: np.ndarray    # bool  [100]
    moved_opp: np.ndarray    # bool  [100]
    own_hidden: np.ndarray   # bool  [100] (our own piece invisible to opponent)
    unknown_counts: np.ndarray  # int64 [12], hidden enemy multiset SPY..BOMB
    piece_ids: np.ndarray    # int16 [100], POV initial cell identity (-1 none)
    dead_enemy_type: np.ndarray  # int16 [100], by zero-board POV cell, -1 none

    @property
    def hidden_cells(self) -> np.ndarray:
        return np.flatnonzero(self.opp_hidden)

    @property
    def num_hidden(self) -> int:
        return int(self.opp_hidden.sum())

    @property
    def visible_enemy_cells(self) -> np.ndarray:
        return np.flatnonzero(self.opp_vis >= 0)

    def copy(self) -> "PublicState":
        return PublicState(
            player=int(self.player), own=self.own.copy(), opp_vis=self.opp_vis.copy(),
            opp_hidden=self.opp_hidden.copy(), empty=self.empty.copy(),
            lake=self.lake.copy(), moved_own=self.moved_own.copy(),
            moved_opp=self.moved_opp.copy(), own_hidden=self.own_hidden.copy(),
            unknown_counts=self.unknown_counts.copy(), piece_ids=self.piece_ids.copy(),
            dead_enemy_type=self.dead_enemy_type.copy(),
        )


def _as_numpy(value: Any) -> np.ndarray:
    """Convert torch tensor / list / numpy array to numpy (no grad, CPU)."""
    if isinstance(value, np.ndarray):
        return value
    if hasattr(value, "detach"):
        value = value.detach()
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "numpy"):
        return value.numpy()
    return np.asarray(value)


def state_from_public_planes(planes: np.ndarray, player: int,
                             unknown_counts: Optional[Sequence[int]] = None,
                             piece_ids: Optional[Sequence[int]] = None) -> PublicState:
    """Build a PublicState from POV infostate planes.

    planes layout: rows 0..42 = the standard board-state channels 0..42;
    optionally rows 43..53 = the dead-enemy type planes (channels 120..130);
    optionally full 131-row layout where those planes live at 120..130.

    Channel semantics used:
      0..11   own piece type one-hot
      12..23  opponent type posterior (one-hot for visible enemies)
      36 own_hidden, 37 opp_hidden, 38 empty, 39 own moved, 40 opp moved
      120..130 dead enemy piece type, at its zero-board (initial) POV cell
    """
    p = np.asarray(planes, dtype=np.float32)
    if p.ndim != 3 or p.shape[1] != 10 or p.shape[2] != 10:
        raise ValueError(f"planes must have shape [C,10,10], got {p.shape}")
    c = int(p.shape[0])
    if c < 43:
        raise ValueError(f"need at least 43 infostate channels, got {c}")
    flat = p.reshape(c, 100)

    own_one = flat[0:12]
    own_sum = own_one.sum(axis=0)
    own_mask = own_sum > 0.5
    own = np.full(100, -1, dtype=np.int16)
    if own_mask.any():
        own[own_mask] = own_one.argmax(axis=0)[own_mask].astype(np.int16)

    own_hidden = flat[36] > 0.5
    hidden_raw = flat[37] > 0.5
    empty = flat[38] > 0.5
    moved_own = flat[39] > 0.5
    moved_opp = flat[40] > 0.5

    lakes = LAKE_MASK.copy()
    opp_present = (~own_mask) & (~empty) & (~lakes)
    opp_hidden = hidden_raw & opp_present
    vis_mask = opp_present & (~hidden_raw)
    opp_vis = np.full(100, -1, dtype=np.int16)
    if vis_mask.any():
        opp_vis[vis_mask] = flat[12:24].argmax(axis=0)[vis_mask].astype(np.int16)

    if unknown_counts is None:
        counts = np.zeros(N_TYPES, dtype=np.int64)
    else:
        counts = np.asarray(unknown_counts, dtype=np.int64).reshape(-1).copy()
        if counts.size != N_TYPES:
            raise ValueError(f"unknown_counts must have length 12, got {counts.size}")

    if piece_ids is None:
        pids = np.full(100, -1, dtype=np.int16)
    else:
        pids = np.asarray(piece_ids).reshape(-1).astype(np.int16)
        if pids.size != 100:
            raise ValueError(f"piece_ids must have 100 entries, got {pids.size}")

    dead = np.full(100, -1, dtype=np.int16)
    if c >= 54:
        death_offset = 43  # our sliced layout: 0..42 + 120..130
    elif c >= 131:
        death_offset = 120
    else:
        death_offset = None
    if death_offset is not None:
        for i in range(11):
            cells = np.flatnonzero(flat[death_offset + i] > 0.5)
            if cells.size:
                dead[cells] = (BOMB if i == 10 else i)

    return PublicState(
        player=int(player), own=own, opp_vis=opp_vis, opp_hidden=opp_hidden,
        empty=empty, lake=lakes, moved_own=moved_own, moved_opp=moved_opp,
        own_hidden=own_hidden, unknown_counts=counts, piece_ids=pids,
        dead_enemy_type=dead,
    )


def parse_board_string_pov(board: str, player: int) -> dict:
    """Parse a 200-char absolute board string into POV arrays, LEAK-SAFE.

    The board string is absolute orientation; for player 1 we rotate by
    99 - cell.  The pair after each piece char is "@" (never moved) or "."
    (moved).  "a" = empty, "_" = lake.  Lowercase = visible (type readable).

    CRITICAL: the uppercase letter of a hidden piece is *also* its true type
    in the official BoardString() implementation.  We intentionally do NOT
    decode uppercase letters: visible_type is -1 for them.  Only lowercase
    (publicly revealed) pieces yield a type here.

    Returns {"occupied", "moved", "visible_type", "lake"} arrays of length 100.
    """
    if not isinstance(board, str) or len(board) != 200:
        raise ValueError("board_str must be a 200-character string")
    occupied = np.zeros(100, dtype=bool)
    moved = np.zeros(100, dtype=bool)
    visible_type = np.full(100, -1, dtype=np.int16)
    lake = np.zeros(100, dtype=bool)
    for abs_cell in range(100):
        ch = board[2 * abs_cell]
        mv = board[2 * abs_cell + 1]
        x = abs_cell if int(player) == 0 else 99 - abs_cell
        if ch == "a":
            continue
        if ch == "_":
            lake[x] = True
            continue
        if mv not in ("@", "."):
            raise ValueError(f"invalid moved marker {mv!r} at cell {abs_cell}")
        occupied[x] = True
        moved[x] = mv == "."
        if ch.islower():
            t = CHAR_TO_TYPE.get(ch.upper())
            if t is not None:
                visible_type[x] = t
        # else: hidden (uppercase) - deliberately do not read the letter type
    return {"occupied": occupied, "moved": moved,
            "visible_type": visible_type, "lake": lake}


def _slice_public_planes(env: Any) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, int]:
    """Read only the allowed public tensors from an official Stratego env."""
    raw = _as_numpy(env.current_infostate_tensor)
    if raw.ndim != 4 or raw.shape[2] != 10 or raw.shape[3] != 10:
        raise ValueError(f"unexpected infostate shape: {raw.shape}")
    b = int(raw.shape[0])
    c = int(raw.shape[1])
    channels = list(range(0, 43))
    if c >= 131:
        channels += list(range(120, 131))
    planes = np.ascontiguousarray(raw[:, channels]).astype(np.float32, copy=False)
    legal = _as_numpy(env.current_legal_action_mask).astype(bool, copy=False)
    pids = _as_numpy(env.current_piece_ids).reshape(b, 100)
    counts = _as_numpy(env.current_unknown_piece_counts).reshape(b, 12).astype(np.int64)
    player = int(env.current_player)
    return planes, legal, pids, counts, player


def states_from_env(env: Any) -> tuple[list[PublicState], np.ndarray, int]:
    """Extract the list of PublicState objects + legal mask + player from env."""
    planes, legal, pids, counts, player = _slice_public_planes(env)
    b = planes.shape[0]
    states = [state_from_public_planes(planes[i], player, counts[i], pids[i]) for i in range(b)]
    return states, legal, player


# ---------------------------------------------------------------------------
# Belief one: generic (closed book) posterior over hidden enemy types
# ---------------------------------------------------------------------------
# Handcrafted setup-shape prior only (T0, no arrangement data): flag and bomb
# are more likely to sit in the opponent's back rows.  Index 0 = their back
# rank (POV row 9), 3 = their front rank (POV row 6).
GENERIC_FLAG_BACK_ROW = np.array([0.55, 0.25, 0.15, 0.05], dtype=np.float64)
GENERIC_BOMB_BACK_ROW = np.array([0.40, 0.30, 0.20, 0.10], dtype=np.float64)


def _counts_for_k(unknown_counts: Sequence[int], k: int) -> np.ndarray:
    """Turn the hidden-count multiset into non-negative floats summing to k."""
    c = np.asarray(unknown_counts, dtype=np.float64).reshape(-1).copy()
    if c.size != N_TYPES:
        raise ValueError("unknown_counts must have 12 entries")
    c = np.maximum(c, 0.0)
    if k <= 0:
        return np.zeros(N_TYPES, dtype=np.float64)
    s = float(c.sum())
    if s <= 0.0:
        return np.full(N_TYPES, k / N_TYPES, dtype=np.float64)
    if abs(s - k) > 1e-9:
        c *= k / s
    return c


def fit_type_marginals(allowed: np.ndarray, weights: np.ndarray, counts: Sequence[float],
                       max_iter: int = 100, tol: float = 1e-7) -> np.ndarray:
    """Iterative proportional fitting of a hidden-piece type matrix.

    allowed[i, t] is a hard 0/1 feasibility mask; weights[i, t] > 0 is a prior
    shape; counts[t] is the known number of hidden enemies of type t.  Returns
    a row-stochastic P with approximately P.sum(0) == counts.  If the count
    constraints are infeasible (should not happen with a consistent state),
    the prior is merely row-normalised.
    """
    allowed = np.asarray(allowed, dtype=bool)
    w = np.asarray(weights, dtype=np.float64).copy()
    if w.shape != allowed.shape:
        raise ValueError(f"weights {w.shape} != allowed {allowed.shape}")
    k, t = allowed.shape
    if k == 0:
        return np.zeros((0, t), dtype=np.float64)
    w = np.where(allowed & np.isfinite(w) & (w > 0), w, 0.0)
    bad = w.sum(axis=1) <= 0
    if bad.any():
        w[bad] = allowed[bad].astype(np.float64)
        bad2 = w.sum(axis=1) <= 0
        w[bad2] = 1.0
    c = np.asarray(counts, dtype=np.float64).reshape(-1).copy()
    if c.size != t:
        raise ValueError("counts size mismatch")
    c = np.maximum(c, 0.0)
    csum = float(c.sum())
    if csum > 0 and abs(csum - k) > 1e-9:
        c *= k / csum

    p = w / w.sum(axis=1, keepdims=True)
    feasible = csum > 0 and bool(np.all(c <= allowed.sum(axis=0) + 1e-9))
    if not feasible:
        return p

    for it in range(max_iter):
        col = p.sum(axis=0)
        scale = np.where(col > 0, c / np.maximum(col, 1e-300), 0.0)
        p *= scale[None, :]
        rs = p.sum(axis=1, keepdims=True)
        rs[rs <= 0] = 1.0
        p /= rs
        if it % 5 == 0:
            if float(np.abs(p.sum(axis=0) - c).max()) < tol:
                break
    return p


def generic_structural_prior(hidden_cells: np.ndarray) -> np.ndarray:
    """Handcrafted [K,12] prior: flag/bomb favour the opponent's back rows."""
    cells = np.asarray(hidden_cells, dtype=np.int64).reshape(-1)
    prior = np.ones((cells.size, N_TYPES), dtype=np.float64)
    if cells.size == 0:
        return prior
    rows = cells // 10
    # 0 = opponent back rank (POV row 9), 3 = opponent front rank (POV row 6)
    back_idx = np.clip(9 - rows, 0, 3).astype(np.int64)
    prior[:, FLAG] = GENERIC_FLAG_BACK_ROW[back_idx]
    prior[:, BOMB] = GENERIC_BOMB_BACK_ROW[back_idx]
    return prior


def _allowed_hidden_types(state: "PublicState") -> np.ndarray:
    """Hard move constraints: a hidden piece that has moved is not flag/bomb."""
    cells = state.hidden_cells
    allowed = np.ones((cells.size, N_TYPES), dtype=bool)
    if cells.size:
        moved = state.moved_opp[cells]
        allowed[moved, FLAG] = False
        allowed[moved, BOMB] = False
    return allowed


def estimate_generic_belief(state: "PublicState") -> np.ndarray:
    """Closed-book posterior over hidden enemy types, shape [100, 12].

    Uses: has_moved -> not flag/bomb; the exact hidden-type counts from
    current_unknown_piece_counts (via IPF); and a handcrafted back-row shape
    prior for flag/bomb.  Rows of non-hidden cells are all zero.
    """
    belief = np.zeros((N_CELLS, N_TYPES), dtype=np.float64)
    cells = state.hidden_cells
    k = int(cells.size)
    if k == 0:
        return belief
    allowed = _allowed_hidden_types(state)
    prior = generic_structural_prior(cells)
    counts = _counts_for_k(state.unknown_counts, k)
    p = fit_type_marginals(allowed, prior, counts)
    belief[cells] = p
    return belief


def estimate_belief_from_cell_prior(state: "PublicState",
                                    cell_prior: np.ndarray) -> np.ndarray:
    """IPF posterior using an arbitrary per-cell [100,12] prior (openbook fallback)."""
    belief = np.zeros((N_CELLS, N_TYPES), dtype=np.float64)
    cells = state.hidden_cells
    k = int(cells.size)
    if k == 0:
        return belief
    prior = np.asarray(cell_prior, dtype=np.float64)[cells].copy()
    prior = np.maximum(prior, 0.0) + 1e-9
    allowed = _allowed_hidden_types(state)
    counts = _counts_for_k(state.unknown_counts, k)
    belief[cells] = fit_type_marginals(allowed, prior, counts)
    return belief


# ---------------------------------------------------------------------------
# Belief two: open-book arrangement particle filtering (T2)
# ---------------------------------------------------------------------------
DEFAULT_EMA_ARRANGEMENTS = (
    Path(__file__).resolve().parents[2] / "repos" / "ataraxos" / "pretrained"
    / "final_run" / "ema_arrangements42400.pkl"
)


def load_arrangement_strings(path: str | os.PathLike) -> tuple[list[str], list[str]]:
    """Load a tuple(pl0 list, pl1 list) of 40-char arrangement strings from pkl."""
    with open(path, "rb") as f:
        obj = pickle.load(f)

    def _norm(x):
        out = []
        for s in x:
            if isinstance(s, (bytes, np.bytes_)):
                s = s.decode("ascii")
            elif isinstance(s, np.ndarray):
                s = "".join(str(c) for c in s.tolist())
            else:
                s = str(s)
            out.append(s)
        return out

    if isinstance(obj, dict):
        if 0 in obj and 1 in obj:
            return _norm(obj[0]), _norm(obj[1])
    if isinstance(obj, (tuple, list)) and len(obj) == 2:
        return _norm(obj[0]), _norm(obj[1])
    raise ValueError(f"unrecognised arrangement pickle structure in {path}")


def arrangement_strings_to_matrix(strings: Sequence[str]) -> np.ndarray:
    """Convert 40-char arrangement strings to an int8 [N,40] type matrix."""
    if isinstance(strings, np.ndarray) and strings.dtype.kind in ("S", "U"):
        strings = ["".join(str(c) for c in row) if isinstance(row, np.ndarray) else str(row)
                   for row in strings]
    out = np.full((len(strings), 40), -1, dtype=np.int8)
    for i, s in enumerate(strings):
        if isinstance(s, (bytes, np.bytes_)):
            s = s.decode("ascii")
        if len(s) != 40:
            raise ValueError(f"arrangement {i} has length {len(s)} != 40")
        for j, ch in enumerate(s):
            t = CHAR_TO_TYPE.get(ch)
            if t is None:
                raise ValueError(f"invalid arrangement char {ch!r} at {i}:{j}")
            out[i, j] = t
    # Sanity: every arrangement must have the classic multiset.
    if out.shape[0]:
        counts = np.stack([(out == t).sum(axis=1) for t in range(N_TYPES)], axis=1)
        if not np.all(counts == CLASSIC_COUNTS[None, :]):
            raise ValueError("arrangement pool contains a non-classic multiset")
    return out


def openbook_static_marginal(candidates: np.ndarray) -> np.ndarray:
    """[100,12] static setup marginal of a candidate arrangement matrix.

    Only the opponent setup half (POV cells 60..99) is covered; arrangement
    index i corresponds to POV cell 99 - i.  Rows for cells 0..59 stay 0 and
    are treated with a flat epsilon prior when used in the IPF fallback.
    """
    cand = np.asarray(candidates)
    n = int(cand.shape[0])
    marg = np.zeros((N_CELLS, N_TYPES), dtype=np.float64)
    if n == 0:
        return marg
    for x in range(60, 100):
        idx = 99 - x
        marg[x] = np.bincount(cand[:, idx].astype(np.int64), minlength=N_TYPES) / n
    return marg


def filter_openbook_candidates(candidates: np.ndarray, state: "PublicState"):
    """Exact hard-constraint filtering of the arrangement pool.

    Candidate arrangement index i belongs to POV initial cell 99 - i; a
    piece's current piece_id is its POV initial cell, so arr_idx = 99 - pid.
    Constraints applied:
      * every visible enemy piece must match its observed type;
      * a hidden enemy that has moved cannot be FLAG or BOMB;
      * the hidden-type histogram must equal current_unknown_piece_counts;
      * dead enemy types (infostate ch120..130, by zero-board POV cell) must
        match arrangement[99 - zero_cell].

    Returns (keep_mask [N] bool, belief [100,12] or None).  None means zero
    candidates survived -> caller should fall back to a marginal prior.
    """
    cand = np.asarray(candidates)
    n = int(cand.shape[0])
    keep = np.ones(n, dtype=bool)
    if n == 0:
        return keep, None
    alive = np.flatnonzero((state.opp_vis >= 0) | state.opp_hidden)
    hidden_cells = state.hidden_cells
    if alive.size == 0:
        # No enemy pieces: no constraints; posterior is empty.
        return keep, np.zeros((N_CELLS, N_TYPES), dtype=np.float64)

    pid = state.piece_ids[alive].astype(np.int64)
    arr_idx = 99 - pid
    if np.any(arr_idx < 0) or np.any(arr_idx >= 40):
        return np.zeros(n, dtype=bool), None
    col = cand[:, arr_idx]  # [N, n_alive]

    vis = state.opp_vis[alive] >= 0
    for j in np.flatnonzero(vis):
        keep &= (col[:, j] == state.opp_vis[alive[j]])

    hid = state.opp_hidden[alive]
    for j in np.flatnonzero(hid):
        if state.moved_opp[alive[j]]:
            keep &= (col[:, j] != FLAG) & (col[:, j] != BOMB)

    if hidden_cells.size:
        hid_idx = arr_idx[hid]
        sub = cand[:, hid_idx]  # [N, K]
        for t in range(N_TYPES):
            c = int(state.unknown_counts[t])
            keep &= (sub == t).sum(axis=1) == c

    dead_cells = np.flatnonzero(state.dead_enemy_type >= 0)
    for cell in dead_cells:
        idx = 99 - int(cell)
        if 0 <= idx < 40:
            keep &= (cand[:, idx] == state.dead_enemy_type[cell])

    n_kept = int(keep.sum())
    if n_kept == 0:
        return keep, None
    belief = np.zeros((N_CELLS, N_TYPES), dtype=np.float64)
    if hidden_cells.size:
        sub = cand[keep][:, 99 - state.piece_ids[hidden_cells].astype(np.int64)]
        for j, cell in enumerate(hidden_cells):
            belief[cell] = np.bincount(sub[:, j].astype(np.int64), minlength=N_TYPES) / n_kept
    return keep, belief


# ---------------------------------------------------------------------------
# Action scoring: combat EV + information + advancement + safety + defence
# ---------------------------------------------------------------------------
def _entropy_rows(p: np.ndarray) -> np.ndarray:
    """Shannon entropy (bits) of each row of a [N,12] probability matrix."""
    p = np.asarray(p, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        term = np.where(p > 0.0, p * np.log2(np.where(p > 0.0, p, 1.0)), 0.0)
    return -term.sum(axis=1)


def _enemy_type_mass(state: "PublicState", belief: np.ndarray) -> np.ndarray:
    """[100,12] enemy type distribution: belief for hidden, one-hot for visible."""
    mass = np.array(belief, dtype=np.float64, copy=True)
    vr = state.opp_vis >= 0
    if vr.any():
        mass[vr] = 0.0
        mass[vr, state.opp_vis[vr].astype(np.int64)] = 1.0
    return mass


def _win_bonus_terms() -> None:  # placeholder doc anchor; no-op
    return None


def score_legal_actions(state: "PublicState", belief: np.ndarray,
                        actions: Sequence[int],
                        values: Optional[Sequence[float]] = None,
                        weights: Optional[Mapping[str, float]] = None) -> np.ndarray:
    """Score every legal POV action; higher is better (argmax selects).

    Parameters
    ----------
    state   : PublicState (POV arrays)
    belief  : [100,12] hidden-enemy type posterior (rows of non-hidden cells 0)
    actions : legal POV action ids (e.g. np.flatnonzero(legal_mask[i]))
    values  : length-12 material values (default DEFAULT_MATERIAL)
    weights : overrides for DEFAULT_WEIGHTS

    Returns float64 scores aligned with ``actions``.
    """
    w = dict(DEFAULT_WEIGHTS)
    if weights:
        w.update({k: float(v) for k, v in weights.items() if k in DEFAULT_WEIGHTS})
    vals = (DEFAULT_MATERIAL if values is None
            else np.asarray(values, dtype=np.float64).reshape(-1).copy())
    if vals.size != N_TYPES:
        raise ValueError("values must have length 12")
    acts = np.asarray(actions, dtype=np.int64).reshape(-1)
    a_n = int(acts.size)
    if a_n == 0:
        return np.zeros(0, dtype=np.float64)

    src, dst = decode_actions(acts)
    a_raw = state.own[src].astype(np.int64)
    valid = a_raw >= 0
    valid &= state.own[dst] < 0
    valid &= ~state.lake[dst]
    at = np.where(valid, a_raw, 0).astype(np.int64)

    vis = state.opp_vis[dst].astype(np.int64)
    hid = state.opp_hidden[dst].astype(bool)
    target_present = hid | (vis >= 0)

    # ---- defender type distribution per action ----------------------------
    dp = np.zeros((a_n, N_TYPES), dtype=np.float64)
    if hid.any():
        dp[hid] = belief[dst[hid]]
    vis_any = vis >= 0
    if vis_any.any():
        dp[vis_any, vis[vis_any]] = 1.0

    # ---- immediate attack EV (material units) -----------------------------
    outcome = COMBAT_OUTCOME[at]  # [A,12]
    v_at = vals[at][:, None]
    v_def = vals[None, :]
    pay = np.where(outcome == 1, v_def,
                   np.where(outcome == 0, v_def - v_at, -v_at))
    ev_material = (dp * pay).sum(axis=1)
    scores = w["material"] * ev_material

    # a known displayed flag is an immediate win: always take it
    scores += w["terminal"] * (vis == FLAG).astype(np.float64)

    # ---- information value of probing a hidden target ---------------------
    ent = _entropy_rows(belief)
    scores += w["info"] * ent[dst] * hid.astype(np.float64)

    # ---- cost of revealing our hidden attacker ----------------------------
    reveal = state.own_hidden[src] & target_present
    scores -= w["reveal"] * vals[at] * reveal.astype(np.float64)

    # ---- threat map: could an adjacent enemy kill/tie our type next turn? -
    mass = _enemy_type_mass(state, belief)
    threat = ADJACENCY.astype(np.float64) @ (mass @ KILL_MATRIX.T)  # [100,12]
    threat_dst = threat[dst, at]
    threat_src = threat[src, at]
    scores += w["safety"] * vals[at] * (threat_src - threat_dst)

    # ---- flag-hunting gradient: move toward the flag posterior ------------
    pflag = belief[:, FLAG].copy()
    pflag[state.opp_vis == FLAG] = 1.0
    pot = FLAG_POTENTIAL @ pflag  # [100]
    scores += w["advance"] * (pot[dst] - pot[src])

    # ---- own-flag guard: prefer keeping pieces adjacent to our flag ------
    flag_cells = np.flatnonzero(state.own == FLAG)
    if flag_cells.size:
        f = int(flag_cells[0])
        adj_flag = ADJACENCY_BOOL[f]
        guard = (adj_flag[dst].astype(np.float64) - adj_flag[src].astype(np.float64))
        scores += w["defense"] * guard * vals[at]

    scores[~valid] = -1e9
    return scores


# ---------------------------------------------------------------------------
# The agent class
# ---------------------------------------------------------------------------
def _actions_to_tensor(actions: np.ndarray, env: Any = None):
    """Return a torch.int32 tensor if torch is importable, else the numpy array."""
    try:
        import torch
    except Exception:
        return np.asarray(actions, dtype=np.int64)
    device = None
    try:
        device = env.current_legal_action_mask.device
    except Exception:
        device = None
    try:
        return torch.as_tensor(actions, dtype=torch.int32, device=device)
    except Exception:
        return torch.as_tensor(actions, dtype=torch.int32)


class HeuristicAgent:
    """Training-free Stratego agent (see the module docstring for the model).

    Parameters
    ----------
    mode : "generic" | "openbook" | "oracle"
        generic  - closed-book public-observation heuristic (T0)
        openbook - plus arrangement-pool particle filtering (T2)
        oracle   - true hidden types (T3 upper bound only!)
    seed : int
        Seed for the optional tie-break noise / softmax sampling (the default
        configuration is deterministic argmax and does not use the RNG).
    weights : dict, optional
        Overrides for DEFAULT_WEIGHTS (material, terminal, info, reveal,
        advance, safety, defense, noise, temperature).
    values : sequence of 12 floats, optional
        SPY..BOMB material values (default DEFAULT_MATERIAL).
    arrangement_path / arrangement_paths : path or list of paths, optional
        Open-book pkl path(s); default = ema_arrangements42400.pkl.
        Multiple paths are pooled per side.
    arrangement_lists : (list[str], list[str]), optional
        In-memory arrangement pools (same tuple layout as the pkl), for tests.
    arrangement_side : {0, 1, None}
        Which pool is the opponent's.  None (default) means "the side that is
        not the current acting player" -> 1 - current_player; this is exactly
        the "opponent side list known" assumption.
    """

    def __init__(self, mode: str = "generic", seed: int = 0, *,
                 weights: Optional[Mapping[str, float]] = None,
                 values: Optional[Sequence[float]] = None,
                 arrangement_path: Optional[str | os.PathLike] = None,
                 arrangement_paths: Optional[Sequence[str | os.PathLike]] = None,
                 arrangement_lists: Optional[tuple[Sequence[str], Sequence[str]]] = None,
                 arrangement_side: Optional[int] = None,
                 temperature: Optional[float] = None,
                 verbose: bool = False,
                 name: Optional[str] = None):
        if mode not in ("generic", "openbook", "oracle"):
            raise ValueError(f"unknown mode {mode!r} (use generic | openbook | oracle)")
        self.mode = mode
        # arena.py reads agent.name / optionally uses_hidden_info for records
        self.name = name or {"generic": "llm_heuristic_generic",
                             "openbook": "llm_heuristic_openbook",
                             "oracle": "llm_heuristic_oracle"}[mode]
        self.uses_hidden_info = (mode == "oracle")
        self.uses_arrangements = (mode == "openbook")
        self.seed = int(seed)
        self.verbose = bool(verbose)
        self.rng = np.random.default_rng(self.seed)
        self.weights = dict(DEFAULT_WEIGHTS)
        if weights:
            bad = [k for k in weights if k not in DEFAULT_WEIGHTS]
            if bad:
                raise KeyError(f"unknown weight(s): {bad}; allowed: {sorted(DEFAULT_WEIGHTS)}")
            self.weights.update({k: float(v) for k, v in weights.items()})
        if temperature is not None:
            self.weights["temperature"] = float(temperature)
        self.values = (DEFAULT_MATERIAL.copy() if values is None
                       else np.asarray(values, dtype=np.float64).reshape(-1).copy())
        if self.values.size != N_TYPES:
            raise ValueError("values must have 12 entries (SPY..BOMB)")

        self._arrangement_side = arrangement_side
        self._candidate_pools = None      # tuple of int8 [N,40] matrices
        self._static_marginals = None     # tuple of [100,12] matrices
        if mode == "openbook":
            self._init_openbook(arrangement_path, arrangement_paths,
                                arrangement_lists, arrangement_side)

        self._episode = 0
        self.last_diagnostics: list[dict] = []

    # -- openbook setup -----------------------------------------------------
    def _init_openbook(self, arrangement_path, arrangement_paths, arrangement_lists, side):
        if arrangement_lists is not None:
            s0, s1 = arrangement_lists
            pools = (arrangement_strings_to_matrix(s0), arrangement_strings_to_matrix(s1))
        else:
            if arrangement_paths is None:
                arrangement_paths = ([arrangement_path] if arrangement_path is not None
                                     else [DEFAULT_EMA_ARRANGEMENTS])
            if isinstance(arrangement_paths, (str, os.PathLike)):
                arrangement_paths = [arrangement_paths]
            pool0: list[str] = []
            pool1: list[str] = []
            for path in arrangement_paths:
                a0, a1 = load_arrangement_strings(path)
                pool0.extend(a0)
                pool1.extend(a1)
            pools = (arrangement_strings_to_matrix(pool0), arrangement_strings_to_matrix(pool1))
        self._candidate_pools = pools
        self._static_marginals = (openbook_static_marginal(pools[0]),
                                  openbook_static_marginal(pools[1]))

    def _pool_index(self, state: PublicState) -> int:
        if self._arrangement_side is not None:
            return int(self._arrangement_side)
        return 1 - int(state.player)  # opponent side = list of the other player

    # -- oracle helpers ------------------------------------------------------
    def _read_oracle_truth(self, env: Any, player: int, b: int):
        """Oracle only: read the true opponent types from snapshot_state().boards."""
        try:
            step = int(env.current_step)
            snap = env.snapshot_state(step)
            boards = _as_numpy(snap.boards)
            boards = boards.reshape(b, -1)
            types_abs = (boards[:, 0:1600:16].astype(np.int64) & 0x0F)  # [b,100]
            if int(player) == 1:
                types_abs = types_abs[:, ::-1]  # 180-degree POV rotation
            out = []
            for i in range(b):
                t = types_abs[i].astype(np.int16).copy()
                t[(t < 0) | (t >= N_TYPES)] = -1
                out.append(t)
            return out
        except Exception as exc:  # noqa: BLE001 - oracle must never crash the arena
            if self.verbose:
                print(f"[heuristic] oracle truth unavailable ({type(exc).__name__}: {exc}); "
                      "falling back to generic belief")
            return None

    @staticmethod
    def _oracle_belief(state: PublicState, truth: np.ndarray) -> np.ndarray:
        belief = np.zeros((N_CELLS, N_TYPES), dtype=np.float64)
        for cell in state.hidden_cells:
            t = int(truth[cell])
            if 0 <= t < N_TYPES:
                belief[cell, t] = 1.0
        return belief

    # -- belief dispatch -----------------------------------------------------
    def _belief_for_state(self, state: PublicState, truth=None):
        """Return (belief [100,12], source str, extra dict)."""
        if self.mode == "oracle" and truth is not None:
            return self._oracle_belief(state, truth), "oracle", {}
        if self.mode == "openbook":
            idx = self._pool_index(state)
            cand = self._candidate_pools[idx]
            keep, belief = filter_openbook_candidates(cand, state)
            if belief is not None:
                return belief, "openbook", {"n_kept": int(keep.sum()), "pool": idx}
            # Fallback 1: static setup marginal prior + hard constraints (IPF)
            fb = estimate_belief_from_cell_prior(state, self._static_marginals[idx])
            return fb, "openbook_static_fallback", {"n_kept": 0, "pool": idx}
        return estimate_generic_belief(state), "generic", {}

    # -- lifecycle -----------------------------------------------------------
    def reset(self, env: Any = None) -> None:
        """Call at the start of a new wave/episode.  Optional but recommended.

        The belief is rebuilt from the current public observation on every
        act(), so no state is carried across episodes; reset() only clears
        diagnostics and bumps the episode counter.
        """
        self._episode += 1
        self.last_diagnostics = []

    def on_episode_start(self, env: Any = None) -> None:
        """Alias of reset() (some arenas call this hook instead)."""
        self.reset(env)

    # -- main entry point ----------------------------------------------------
    def act(self, env: Any) -> Any:
        """Return one legal action per env: torch.int32 [num_envs] (or numpy)."""
        states, legal, player = states_from_env(env)
        b = len(states)
        truths = None
        if self.mode == "oracle":
            truths = self._read_oracle_truth(env, player, b)

        choices = np.zeros(b, dtype=np.int64)
        diags: list[dict] = []
        for i in range(b):
            st = states[i]
            truth = None if truths is None else truths[i]
            belief, source, extra = self._belief_for_state(st, truth)
            acts = np.flatnonzero(legal[i])
            d = {"env": i, "player": player, "belief": source, "n_actions": int(acts.size)}
            d.update(extra)
            if acts.size == 0:
                # No legal action (terminal / degenerate): emit 0 defensively.
                choices[i] = 0
                d["chosen"] = 0
                diags.append(d)
                continue
            vals = effective_values(st, self.values)
            scores = score_legal_actions(st, belief, acts, vals, self.weights)
            noise = float(self.weights.get("noise", 0.0))
            if noise > 0.0:
                scores = scores + self.rng.uniform(0.0, noise, size=scores.size)
            temp = float(self.weights.get("temperature", 0.0))
            if temp > 0.0:
                z = (scores - scores.max()) / temp
                p = np.exp(z)
                p /= p.sum()
                j = int(self.rng.choice(scores.size, p=p))
            else:
                j = int(np.argmax(scores))
            choices[i] = int(acts[j])
            d["chosen"] = int(acts[j])
            d["chosen_score"] = float(scores[j])
            diags.append(d)

        self.last_diagnostics = diags
        return _actions_to_tensor(choices, env)

    def __repr__(self) -> str:
        return (f"HeuristicAgent(mode={self.mode!r}, seed={self.seed}, "
                f"weights={self.weights!r})")

