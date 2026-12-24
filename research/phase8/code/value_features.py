"""Theory-driven state features for distilling the Ataraxos value head.

The feature extractor works from ``study.agents.heuristic.PublicState`` only
(+ optional public legal mask / move-count metadata).  It never reads hidden
types: for the player to move, opponent hidden cells are represented only by
the public count vector and the hidden-cell mask.

The features are deliberately grouped by game-theoretic role:

* material / type counts
* top-2 survival
* miner / bomb economy
* own-flag defence
* opponent-flag access
* threat (adjacent killer probability, using a uniform prior over the hidden
  count vector)
* mobility / best immediate attack (legal-mask based)
* history / information (moved pieces, revealed pieces, ply, moves-since-attack)
* spatial maps (own value, visible-enemy value, hidden masks, key type masks,
  row occupancy)

The module is used by both the offline dataset collector and the distilled
search agent so the representation cannot drift between training and play.
"""
from __future__ import annotations

from typing import Any, Iterable, Optional, Sequence

import numpy as np

from . import heuristic as H
from . import heuristic_v2 as V2

N_TYPES = H.N_TYPES
N_CELLS = H.N_CELLS
N_ACTIONS = H.N_ACTIONS
FLAG = H.FLAG
BOMB = H.BOMB
SPY = H.SPY
SCOUT = H.SCOUT
MINER = H.MINER
SERGEANT = H.SERGEANT
LIEUTENANT = H.LIEUTENANT
CAPTAIN = H.CAPTAIN
MAJOR = H.MAJOR
COLONEL = H.COLONEL
GENERAL = H.GENERAL
MARSHAL = H.MARSHAL

MATERIAL = np.asarray(H.DEFAULT_MATERIAL, dtype=np.float64)
MATERIAL_NOFLAG = MATERIAL.copy()
MATERIAL_NOFLAG[FLAG] = 0.0
MOBILE_TYPES = np.ones(N_TYPES, dtype=bool)
MOBILE_TYPES[[FLAG, BOMB]] = False
TOP2_TYPES = np.zeros(N_TYPES, dtype=bool)
TOP2_TYPES[[GENERAL, MARSHAL]] = True
HIGH_TYPES = np.zeros(N_TYPES, dtype=bool)
HIGH_TYPES[[MAJOR, COLONEL, GENERAL, MARSHAL]] = True

ADJ = H.ADJACENCY.astype(np.float64)
ADJ_BOOL = H.ADJACENCY_BOOL
KILL = H.KILL_MATRIX.astype(np.float64)
COMBAT = H.COMBAT_OUTCOME
LAKE = H.LAKE_MASK.astype(bool)
ROW = (np.arange(N_CELLS) // 10).astype(np.int64)
COL = (np.arange(N_CELLS) % 10).astype(np.int64)
ROW9 = ROW == 9
ROW6_9 = ROW >= 6
ROW5_9 = ROW >= 5
BFS = np.asarray(V2.BFS_DISTANCE, dtype=np.float64).copy()
BFS[~np.isfinite(BFS)] = 18.0
BFS_TO_BACK = BFS[:, ROW9].min(axis=1)  # distance from every cell to opponent back rank

# action id -> POV source / destination cells
_ALL_SRC, _ALL_DST = H.decode_actions(np.arange(N_ACTIONS, dtype=np.int64))
ALL_SRCS = _ALL_SRC.astype(np.int64)
ALL_DSTS = _ALL_DST.astype(np.int64)

# material payoff of an attack (flag capture is valued at MATERIAL[FLAG]=100)
PAY = np.zeros((N_TYPES, N_TYPES), dtype=np.float64)
for _a in range(N_TYPES):
    if _a in (FLAG, BOMB):
        continue
    for _d in range(N_TYPES):
        _o = int(COMBAT[_a, _d])
        if _o == 1:
            PAY[_a, _d] = MATERIAL[_d]
        elif _o == 0:
            PAY[_a, _d] = MATERIAL[_d] - MATERIAL[_a]
        else:
            PAY[_a, _d] = -MATERIAL[_a]


def _stack_states(states: Sequence[Any]):
    own = np.stack([np.asarray(s.own, dtype=np.int64) for s in states], axis=0)
    opp_vis = np.stack([np.asarray(s.opp_vis, dtype=np.int64) for s in states], axis=0)
    opp_hidden = np.stack([np.asarray(s.opp_hidden, dtype=bool) for s in states], axis=0)
    moved_own = np.stack([np.asarray(s.moved_own, dtype=bool) for s in states], axis=0)
    moved_opp = np.stack([np.asarray(s.moved_opp, dtype=bool) for s in states], axis=0)
    own_hidden = np.stack([np.asarray(s.own_hidden, dtype=bool) for s in states], axis=0)
    unknown = np.stack([np.asarray(s.unknown_counts, dtype=np.float64) for s in states], axis=0)
    dead = np.stack([np.asarray(s.dead_enemy_type, dtype=np.int64) for s in states], axis=0)
    return own, opp_vis, opp_hidden, moved_own, moved_opp, own_hidden, unknown, dead


def _one_hot_counts(values: np.ndarray, present: np.ndarray, n_types: int = N_TYPES) -> np.ndarray:
    """[B,100] type array + presence mask -> [B,12] counts."""
    vals = np.clip(values, 0, n_types - 1)
    out = np.zeros((values.shape[0], n_types), dtype=np.float64)
    for t in range(n_types):
        out[:, t] = ((vals == t) & present).sum(axis=1)
    return out


def extract_features(
    states: Sequence[Any],
    legal_masks: Optional[np.ndarray] = None,
    num_moves: Optional[np.ndarray] = None,
    moves_since_attack: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Return a [B,F] float32 feature matrix for the player to move in each state.

    Parameters
    ----------
    states : sequence of PublicState (each from the player-to-move POV)
    legal_masks : optional [B,1800] bool, the player-to-move legal actions
    num_moves, moves_since_attack : optional [B] public move counters
    """
    if len(states) == 0:
        return np.zeros((0, 0), dtype=np.float32)
    b = len(states)
    own, opp_vis, opp_hidden, moved_own, moved_opp, own_hidden, unknown, dead = _stack_states(states)
    own_present = own >= 0
    opp_visible = opp_vis >= 0
    opp_present = opp_visible | opp_hidden
    own_clip = np.clip(own, 0, N_TYPES - 1)
    opp_vis_clip = np.clip(opp_vis, 0, N_TYPES - 1)

    feats: list[np.ndarray] = []
    names: list[str] = []
    groups: list[str] = []

    def add(name: str, group: str, arr: Any):
        a = np.asarray(arr, dtype=np.float64)
        if a.ndim == 1:
            a = a[:, None]
        if a.shape[0] != b:
            raise ValueError(f"feature {name} has shape {a.shape}, expected batch {b}")
        feats.append(a)
        for j in range(a.shape[1]):
            names.append(name if a.shape[1] == 1 else f"{name}_{j}")
            groups.append(group)

    # ---- type counts (own known, opponent visible + unknown) ----------------
    own_counts = _one_hot_counts(own, own_present)
    opp_vis_counts = _one_hot_counts(opp_vis, opp_visible)
    opp_unknown_counts = unknown.copy()
    opp_total_counts = opp_vis_counts + opp_unknown_counts
    dead_counts = _one_hot_counts(dead, dead >= 0)
    for t in range(N_TYPES):
        add(f"own_count_{t}", "own_counts", own_counts[:, t])
    for t in range(N_TYPES):
        add(f"opp_visible_count_{t}", "opp_visible_counts", opp_vis_counts[:, t])
    for t in range(N_TYPES):
        add(f"opp_unknown_count_{t}", "opp_unknown_counts", opp_unknown_counts[:, t])
    for t in range(N_TYPES):
        add(f"opp_total_count_{t}", "opp_total_counts", opp_total_counts[:, t])
    for t in range(N_TYPES):
        add(f"dead_enemy_count_{t}", "dead_counts", dead_counts[:, t])

    # ---- material ------------------------------------------------------------
    own_vals = np.where(own_present, MATERIAL_NOFLAG[own_clip], 0.0)
    opp_vis_vals = np.where(opp_visible, MATERIAL_NOFLAG[opp_vis_clip], 0.0)
    mat_own = own_vals.sum(axis=1)
    mat_opp_known = opp_vis_vals.sum(axis=1)
    mat_opp_unknown = opp_unknown_counts @ MATERIAL_NOFLAG
    mat_opp_total = mat_opp_known + mat_opp_unknown
    mat_diff = mat_own - mat_opp_total
    add("mat_own", "material", mat_own)
    add("mat_opp_known", "material", mat_opp_known)
    add("mat_opp_unknown", "material", mat_opp_unknown)
    add("mat_opp_total", "material", mat_opp_total)
    add("mat_diff", "material", mat_diff)
    add("own_piece_count", "material", own_present.sum(axis=1))
    add("opp_visible_count", "material", opp_visible.sum(axis=1))
    add("opp_hidden_count", "material", opp_hidden.sum(axis=1))
    add("opp_piece_count", "material", opp_present.sum(axis=1))

    # ---- type summaries ------------------------------------------------------
    def _sum_types(counts, types):
        return counts[:, np.asarray(types, dtype=np.int64)].sum(axis=1)

    own_top2 = _sum_types(own_counts, [GENERAL, MARSHAL])
    opp_top2_known = _sum_types(opp_vis_counts, [GENERAL, MARSHAL])
    opp_top2_unknown = _sum_types(opp_unknown_counts, [GENERAL, MARSHAL])
    top2_diff = own_top2 - (opp_top2_known + opp_top2_unknown)
    add("own_top2", "top2", own_top2)
    add("opp_top2_known", "top2", opp_top2_known)
    add("opp_top2_unknown", "top2", opp_top2_unknown)
    add("top2_diff", "top2", top2_diff)
    add("own_high", "top2", _sum_types(own_counts, np.flatnonzero(HIGH_TYPES)))
    add("opp_high_known", "top2", _sum_types(opp_vis_counts, np.flatnonzero(HIGH_TYPES)))
    add("opp_high_unknown", "top2", _sum_types(opp_unknown_counts, np.flatnonzero(HIGH_TYPES)))
    add("own_miners", "miner_bomb", own_counts[:, MINER])
    add("opp_known_miners", "miner_bomb", opp_vis_counts[:, MINER])
    add("opp_unknown_miners", "miner_bomb", opp_unknown_counts[:, MINER])
    add("own_bombs", "miner_bomb", own_counts[:, BOMB])
    add("opp_known_bombs", "miner_bomb", opp_vis_counts[:, BOMB])
    add("opp_unknown_bombs", "miner_bomb", opp_unknown_counts[:, BOMB])
    add("own_spies", "miner_bomb", own_counts[:, SPY])
    add("opp_unknown_spies", "miner_bomb", opp_unknown_counts[:, SPY])
    add("own_scouts", "miner_bomb", own_counts[:, SCOUT])
    add("opp_unknown_scouts", "miner_bomb", opp_unknown_counts[:, SCOUT])
    add("own_moved", "history", (moved_own & own_present).sum(axis=1))
    add("own_unmoved", "history", (~moved_own & own_present).sum(axis=1))
    add("opp_moved", "history", (moved_opp & opp_present).sum(axis=1))
    add("opp_hidden_moved", "history", (opp_hidden & moved_opp).sum(axis=1))
    add("opp_hidden_unmoved", "history", (opp_hidden & ~moved_opp).sum(axis=1))
    add("own_hidden_count", "history", own_hidden.sum(axis=1))
    add("own_hidden_value", "history", (own_hidden & own_present).sum(axis=1) * 0.0 +
        np.where(own_hidden & own_present, MATERIAL[own_clip], 0.0).sum(axis=1))
    add("own_revealed_count", "history", (own_present & ~own_hidden).sum(axis=1))
    add("opp_revealed_count", "history", opp_visible.sum(axis=1))

    # ---- own flag ------------------------------------------------------------
    flag_exists = (own == FLAG).any(axis=1)
    flag_cell = np.argmax(own == FLAG, axis=1)
    adj_flag = ADJ_BOOL[flag_cell] & flag_exists[:, None]  # [B,100]
    add("own_flag_adj_bombs", "flag_defense", (adj_flag & (own == BOMB)).sum(axis=1))
    movable_own = own_present & (own != BOMB) & (own != FLAG)
    add("own_flag_adj_movable", "flag_defense", (adj_flag & movable_own).sum(axis=1))
    add("own_flag_adj_empty", "flag_defense",
        (adj_flag & ~own_present & ~opp_present & ~LAKE[None, :]).sum(axis=1))
    add("own_flag_adj_enemy_visible", "flag_defense",
        (adj_flag & opp_visible).sum(axis=1))
    add("own_flag_adj_enemy_hidden", "flag_defense",
        (adj_flag & opp_hidden).sum(axis=1))
    add("own_flag_adj_lake", "flag_defense", (adj_flag & LAKE[None, :]).sum(axis=1))
    add("own_flag_adj_total", "flag_defense", adj_flag.sum(axis=1))

    dist_to_flag = BFS[:, flag_cell].T  # [B,100]
    add("own_flag_guard_2", "flag_defense",
        (movable_own & (dist_to_flag <= 2)).sum(axis=1))
    add("own_flag_guard_3", "flag_defense",
        (movable_own & (dist_to_flag <= 3)).sum(axis=1))
    add("own_flag_bombs_within_2", "flag_defense",
        ((own == BOMB) & (dist_to_flag <= 2)).sum(axis=1))
    add("own_flag_enemy_visible_within_2", "flag_defense",
        (opp_visible & (dist_to_flag <= 2)).sum(axis=1))
    add("own_flag_enemy_hidden_within_2", "flag_defense",
        (opp_hidden & (dist_to_flag <= 2)).sum(axis=1))
    add("own_flag_enemy_hidden_within_4", "flag_defense",
        (opp_hidden & (dist_to_flag <= 4)).sum(axis=1))
    vis_miner = opp_visible & (opp_vis == MINER)
    add("own_flag_visible_miners_within_4", "flag_defense",
        (vis_miner & (dist_to_flag <= 4)).sum(axis=1))
    add("own_flag_visible_miner_min_dist", "flag_defense",
        np.where(vis_miner, dist_to_flag, 18.0).min(axis=1))
    add("own_flag_visible_enemy_min_dist", "flag_defense",
        np.where(opp_visible, dist_to_flag, 18.0).min(axis=1))
    add("own_flag_col", "flag_defense", flag_cell % 10)
    add("own_flag_exists", "flag_defense", flag_exists.astype(np.float64))
    # one-hot flag column (geometry / lake side)
    flag_col_oh = np.zeros((b, 10), dtype=np.float64)
    flag_col_oh[np.arange(b), flag_cell % 10] = flag_exists.astype(np.float64)
    for c in range(10):
        add(f"own_flag_col_onehot_{c}", "flag_defense", flag_col_oh[:, c])

    # ---- opponent-flag access (flag unknown; use public back-rank facts) -----
    add("opp_back_hidden_unmoved", "flag_offense",
        (opp_hidden & ~moved_opp & ROW9[None, :]).sum(axis=1))
    add("opp_back_hidden_total", "flag_offense",
        (opp_hidden & ROW9[None, :]).sum(axis=1))
    add("opp_back_hidden_moved", "flag_offense",
        (opp_hidden & moved_opp & ROW9[None, :]).sum(axis=1))
    add("opp_back_visible", "flag_offense",
        (opp_visible & ROW9[None, :]).sum(axis=1))
    add("own_back_pieces", "flag_offense", (own_present & ROW9[None, :]).sum(axis=1))
    own_in_opp_half = own_present & ROW5_9[None, :]
    own_in_opp_setup = own_present & ROW6_9[None, :]
    add("own_in_opp_half", "flag_offense", own_in_opp_half.sum(axis=1))
    add("own_in_opp_setup_half", "flag_offense", own_in_opp_setup.sum(axis=1))
    own_high_mask = own_present & HIGH_TYPES[own_clip]
    own_top2_mask = own_present & TOP2_TYPES[own_clip]
    own_miner_mask = own_present & (own == MINER)
    own_scout_mask = own_present & (own == SCOUT)
    add("own_high_in_opp_half", "flag_offense", (own_high_mask & ROW5_9[None, :]).sum(axis=1))
    add("own_miners_in_opp_half", "flag_offense", (own_miner_mask & ROW5_9[None, :]).sum(axis=1))
    add("own_scouts_in_opp_half", "flag_offense", (own_scout_mask & ROW5_9[None, :]).sum(axis=1))
    add("own_high_min_dist_to_opp_back", "flag_offense",
        np.where(own_high_mask, BFS_TO_BACK[None, :], 18.0).min(axis=1))
    add("own_miner_min_dist_to_opp_back", "flag_offense",
        np.where(own_miner_mask, BFS_TO_BACK[None, :], 18.0).min(axis=1))
    add("own_scout_min_dist_to_opp_back", "flag_offense",
        np.where(own_scout_mask, BFS_TO_BACK[None, :], 18.0).min(axis=1))
    add("own_min_dist_to_opp_back", "flag_offense",
        np.where(movable_own, BFS_TO_BACK[None, :], 18.0).min(axis=1))
    add("own_high_within_3_opp_back", "flag_offense",
        (own_high_mask & (BFS_TO_BACK[None, :] <= 3)).sum(axis=1))
    add("own_miners_within_4_opp_back", "flag_offense",
        (own_miner_mask & (BFS_TO_BACK[None, :] <= 4)).sum(axis=1))

    # ---- threat map (uniform prior over the hidden count vector) ------------
    hidden_n = opp_hidden.sum(axis=1)
    frac_unknown = opp_unknown_counts / np.maximum(opp_unknown_counts.sum(axis=1, keepdims=True), 1.0)
    mass_vis = np.stack([(opp_vis == t) for t in range(N_TYPES)], axis=2).astype(np.float64)
    mass_hid = opp_hidden[..., None].astype(np.float64) * frac_unknown[:, None, :]
    mass_all = mass_vis + mass_hid
    threat_vis = np.einsum("ij,bja->bia", ADJ, mass_vis @ KILL.T)
    threat_hid = np.einsum("ij,bja->bia", ADJ, mass_hid @ KILL.T)
    threat_all = np.einsum("ij,bja->bia", ADJ, mass_all @ KILL.T)
    own_threat_cell = np.take_along_axis(threat_all, own_clip[..., None], axis=2)[..., 0]
    own_threat_vis_cell = np.take_along_axis(threat_vis, own_clip[..., None], axis=2)[..., 0]
    own_threat_hid_cell = np.take_along_axis(threat_hid, own_clip[..., None], axis=2)[..., 0]
    own_threat_value = np.where(own_present, own_threat_cell * MATERIAL_NOFLAG[own_clip], 0.0).sum(axis=1)
    own_threat_vis_value = np.where(own_present, own_threat_vis_cell * MATERIAL_NOFLAG[own_clip], 0.0).sum(axis=1)
    own_threat_hid_value = np.where(own_present, own_threat_hid_cell * MATERIAL_NOFLAG[own_clip], 0.0).sum(axis=1)
    high_threat = np.where(own_high_mask, own_threat_cell * MATERIAL_NOFLAG[own_clip], 0.0).sum(axis=1)
    top2_threat = np.where(own_top2_mask, own_threat_cell * MATERIAL_NOFLAG[own_clip], 0.0).sum(axis=1)
    add("own_threat_value", "threat", own_threat_value)
    add("own_threat_visible_value", "threat", own_threat_vis_value)
    add("own_threat_hidden_value", "threat", own_threat_hid_value)
    add("own_high_threat_value", "threat", high_threat)
    add("own_top2_threat_value", "threat", top2_threat)
    add("own_high_adjacent_hidden", "threat",
        ((opp_hidden.astype(np.float64) @ ADJ.T) * own_high_mask).sum(axis=1))
    add("own_top2_adjacent_hidden", "threat",
        ((opp_hidden.astype(np.float64) @ ADJ.T) * own_top2_mask).sum(axis=1))
    add("own_flag_threat_total", "threat",
        threat_all[np.arange(b), flag_cell, FLAG] * flag_exists)
    add("own_flag_threat_visible", "threat",
        threat_vis[np.arange(b), flag_cell, FLAG] * flag_exists)
    add("own_flag_threat_hidden", "threat",
        threat_hid[np.arange(b), flag_cell, FLAG] * flag_exists)
    add("own_flag_attackers_within_2", "threat",
        (opp_present & (dist_to_flag <= 2)).sum(axis=1))

    # ---- legal-mask: mobility and immediate attack opportunities -------------
    if legal_masks is not None:
        legal = np.asarray(legal_masks, dtype=bool)
        if legal.ndim == 1:
            legal = legal[None, :]
        if legal.shape[0] != b:
            raise ValueError(f"legal mask shape {legal.shape} does not match {b} states")
    else:
        legal = np.zeros((b, N_ACTIONS), dtype=bool)
    add("n_legal", "mobility_attack", legal.sum(axis=1))
    attacker = own[:, ALL_SRCS]  # [B,1800]
    attacker_clip = np.clip(attacker, 0, N_TYPES - 1)
    dst_vis = opp_vis[:, ALL_DSTS]
    dst_hidden = opp_hidden[:, ALL_DSTS]
    victim_vis = dst_vis >= 0
    dst_vis_clip = np.clip(dst_vis, 0, N_TYPES - 1)
    is_attack = victim_vis | dst_hidden
    n_attack = (legal & is_attack).sum(axis=1)
    add("n_legal_attacks", "mobility_attack", n_attack)
    add("n_legal_nonattacks", "mobility_attack", legal.sum(axis=1) - n_attack)
    add("n_legal_visible_attacks", "mobility_attack", (legal & victim_vis).sum(axis=1))
    add("n_legal_hidden_attacks", "mobility_attack", (legal & dst_hidden).sum(axis=1))
    # exact visible material payoff
    pay_vis = PAY[attacker_clip, dst_vis_clip]
    pay_vis = np.where(legal & victim_vis, pay_vis, 0.0)
    # expected hidden payoff under uniform hidden counts
    exp_hidden = frac_unknown @ PAY.T  # [B,12] expected payoff for attacker type at hidden target
    pay_hid = exp_hidden[np.arange(b)[:, None], attacker_clip]
    pay_hid = np.where(legal & dst_hidden, pay_hid, 0.0)
    pay_total = pay_vis + pay_hid
    add("best_attack_payoff", "mobility_attack",
        np.where(legal & is_attack, pay_total, -1000.0).max(axis=1))
    add("best_visible_attack_payoff", "mobility_attack",
        np.where(legal & victim_vis, pay_vis, -1000.0).max(axis=1))
    add("best_hidden_attack_payoff", "mobility_attack",
        np.where(legal & dst_hidden, pay_hid, -1000.0).max(axis=1))
    add("sum_positive_attack_payoff", "mobility_attack",
        np.maximum(pay_total, 0.0).sum(axis=1))
    add("n_positive_attack_moves", "mobility_attack", (pay_total > 0).sum(axis=1))
    add("n_visible_winning_attacks", "mobility_attack",
        (legal & victim_vis & (COMBAT[attacker_clip, dst_vis_clip] == 1)).sum(axis=1))
    add("n_visible_tie_attacks", "mobility_attack",
        (legal & victim_vis & (COMBAT[attacker_clip, dst_vis_clip] == 0)).sum(axis=1))
    # attacks that win a scout/miner etc. are already captured by pay_vis.

    # ---- history / move-count metadata --------------------------------------
    if num_moves is None:
        nm = np.zeros(b, dtype=np.float64)
    else:
        nm = np.asarray(num_moves, dtype=np.float64).reshape(-1)
    if moves_since_attack is None:
        msa = np.zeros(b, dtype=np.float64)
    else:
        msa = np.asarray(moves_since_attack, dtype=np.float64).reshape(-1)
    add("num_moves", "history", nm)
    add("num_moves_norm", "history", np.clip(nm / 1000.0, 0.0, 4.0))
    add("moves_since_attack", "history", msa)
    add("moves_since_attack_norm", "history", np.clip(msa / 200.0, 0.0, 1.0))

    # ---- spatial maps --------------------------------------------------------
    own_value_map = np.where(own_present, MATERIAL[own_clip], 0.0)
    opp_value_map = np.where(opp_visible, MATERIAL[opp_vis_clip], 0.0)
    own_flag_map = (own == FLAG).astype(np.float64)
    own_bomb_map = (own == BOMB).astype(np.float64)
    own_miner_map = own_miner_mask.astype(np.float64)
    own_high_map = own_high_mask.astype(np.float64)
    opp_vis_high_map = (opp_visible & HIGH_TYPES[np.clip(opp_vis, 0, N_TYPES - 1)]).astype(np.float64)
    opp_vis_miner_map = (opp_visible & (opp_vis == MINER)).astype(np.float64)
    opp_vis_bomb_map = (opp_visible & (opp_vis == BOMB)).astype(np.float64)
    maps = [
        ("own_value", own_value_map, "spatial_own"),
        ("opp_vis_value", opp_value_map, "spatial_opp"),
        ("own_flag", own_flag_map, "spatial_own"),
        ("own_bomb", own_bomb_map, "spatial_own"),
        ("own_miner", own_miner_map, "spatial_own"),
        ("own_high", own_high_map, "spatial_own"),
        ("opp_hidden", opp_hidden.astype(np.float64), "spatial_opp"),
        ("opp_vis_high", opp_vis_high_map, "spatial_opp"),
        ("opp_vis_miner", opp_vis_miner_map, "spatial_opp"),
        ("opp_vis_bomb", opp_vis_bomb_map, "spatial_opp"),
        ("own_hidden", own_hidden.astype(np.float64), "spatial_own"),
        ("moved_own", (moved_own & own_present).astype(np.float64), "spatial_history"),
        ("moved_opp", (moved_opp & opp_present).astype(np.float64), "spatial_history"),
    ]
    for label, mat, group in maps:
        for cell in range(N_CELLS):
            add(f"{label}_cell_{cell:02d}", group, mat[:, cell])
    # row occupancy
    own_row = np.stack([(own_present & (ROW == r)[None, :]).sum(axis=1) for r in range(10)], axis=1)
    opp_row = np.stack([(opp_present & (ROW == r)[None, :]).sum(axis=1) for r in range(10)], axis=1)
    for r in range(10):
        add(f"own_row_{r}", "row_counts", own_row[:, r])
    for r in range(10):
        add(f"opp_row_{r}", "row_counts", opp_row[:, r])

    X = np.concatenate(feats, axis=1).astype(np.float32)
    return X, names, groups


FEATURE_NAMES: list[str] = []
FEATURE_GROUPS: list[str] = []


def build_feature_meta() -> tuple[list[str], list[str]]:
    """Materialise the feature names/groups once (needs a dummy batch)."""
    global FEATURE_NAMES, FEATURE_GROUPS
    if FEATURE_NAMES:
        return FEATURE_NAMES, FEATURE_GROUPS
    # A one-state dummy is enough to enumerate names; caller should use the
    # returned names from extract_features for actual data.
    dummy = _DummyState()
    X, names, groups = extract_features([dummy], legal_masks=np.zeros((1, N_ACTIONS), dtype=bool))
    FEATURE_NAMES, FEATURE_GROUPS = names, groups
    return FEATURE_NAMES, FEATURE_GROUPS


class _DummyState:
    """Minimal PublicState-like object used only to enumerate feature names."""
    player = 0
    own = np.full(N_CELLS, -1, dtype=np.int16)
    opp_vis = np.full(N_CELLS, -1, dtype=np.int16)
    opp_hidden = np.zeros(N_CELLS, dtype=bool)
    empty = np.ones(N_CELLS, dtype=bool)
    lake = H.LAKE_MASK.copy()
    moved_own = np.zeros(N_CELLS, dtype=bool)
    moved_opp = np.zeros(N_CELLS, dtype=bool)
    own_hidden = np.zeros(N_CELLS, dtype=bool)
    unknown_counts = np.zeros(N_TYPES, dtype=np.int64)
    piece_ids = np.full(N_CELLS, -1, dtype=np.int16)
    dead_enemy_type = np.full(N_CELLS, -1, dtype=np.int16)


# ---------------------------------------------------------------------------
# Official Ataraxos tactical channels (43..440)
# ---------------------------------------------------------------------------
# The value head sees 355 board-state channels plus 86 move-memory channels.
# Channels 0..42 are already represented by the hand-written theory features;
# channels 43..440 (threatened / evaded / actively_adj / dead / deathstatus /
# protected / move-memory) are summarised here by their board sum.  This is a
# compact public-information extension, not hidden truth.
OFFICIAL_CHANNEL_START = 43
OFFICIAL_CHANNEL_END = 441
OFFICIAL_BOARD_CHANNEL_END = 355
N_OFFICIAL_CHANNELS = OFFICIAL_CHANNEL_END - OFFICIAL_CHANNEL_START


def _official_channel_names() -> tuple[list[str], list[str]]:
    try:
        from pyengine.utils import get_pystratego
        desc = list(get_pystratego().BOARDSTATE_CHANNEL_DESCRIPTION)
        if len(desc) < OFFICIAL_BOARD_CHANNEL_END:
            raise ValueError("short channel description")
    except Exception:
        desc = [f"ch{i}" for i in range(OFFICIAL_BOARD_CHANNEL_END)]
    names: list[str] = []
    groups: list[str] = []
    for i in range(OFFICIAL_CHANNEL_START, OFFICIAL_CHANNEL_END):
        if i < OFFICIAL_BOARD_CHANNEL_END:
            names.append(f"off_{desc[i]}")
            groups.append("official_tactical")
        else:
            names.append(f"off_hist_{i - OFFICIAL_BOARD_CHANNEL_END:02d}")
            groups.append("official_history")
    return names, groups


def extract_official_features(infostate: Any) -> np.ndarray:
    """[B,441,10,10] public infostate -> [B,398] channel sums (43..440)."""
    if infostate is None:
        raise ValueError("infostate is required for official features")
    if hasattr(infostate, "detach"):
        arr = infostate.detach().cpu().numpy()
    else:
        arr = np.asarray(infostate)
    arr = np.asarray(arr, dtype=np.float32)
    if arr.ndim == 3:
        arr = arr[None, ...]
    if arr.ndim != 4:
        raise ValueError(f"infostate must be [B,441,10,10], got {arr.shape}")
    if arr.shape[1] < OFFICIAL_CHANNEL_END:
        raise ValueError(f"infostate has {arr.shape[1]} channels, expected >= {OFFICIAL_CHANNEL_END}")
    return arr[:, OFFICIAL_CHANNEL_START:OFFICIAL_CHANNEL_END].sum(axis=(2, 3)).astype(np.float32)


def extract_features_extended(
    states: Sequence[Any],
    legal_masks: Optional[np.ndarray] = None,
    num_moves: Optional[np.ndarray] = None,
    moves_since_attack: Optional[np.ndarray] = None,
    infostate: Any = None,
) -> tuple[np.ndarray, list[str], list[str]]:
    """Theory features + official tactical/history channel sums."""
    base_X, base_names, base_groups = extract_features(
        states, legal_masks=legal_masks, num_moves=num_moves,
        moves_since_attack=moves_since_attack,
    )
    if infostate is None:
        return base_X, base_names, base_groups
    off = extract_official_features(infostate)
    if off.shape[0] != base_X.shape[0]:
        raise ValueError(f"official feature batch {off.shape[0]} != states {base_X.shape[0]}")
    off_names, off_groups = _official_channel_names()
    X = np.concatenate([base_X, off], axis=1).astype(np.float32)
    return X, base_names + off_names, base_groups + off_groups


def build_extended_feature_meta() -> tuple[list[str], list[str]]:
    base_names, base_groups = build_feature_meta()
    off_names, off_groups = _official_channel_names()
    return base_names + off_names, base_groups + off_groups
