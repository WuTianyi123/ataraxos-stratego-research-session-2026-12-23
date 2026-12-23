"""HeuristicAgent v2 -- phase-2 feature-flagged patches on the frozen v1 heuristic.

study/agents/heuristic.py (v1) is frozen and NOT modified.  This module imports the
v1 public primitives (combat rules, action coding, PublicState parsing, generic /
openbook belief machinery) and re-implements the scoring + agent with a small set of
theory-driven, individually switchable patches:

    flag_prior_strong  generic structural prior re-calibrated to the public setup
                        statistics: FLAG is on the opponent back row 98% of the time
                        (v1 used 0.55) and BOMB is 48/31/8/13% rows 9/8/7/6
                        (v1 used 40/30/20/10).  Fixes a strongly miscalibrated
                        flag-hunting gradient and hidden-attack EV.
    advance_cap        cap the per-move `advance` gain to `advance_max_delta` cells,
                        so a scout long jump counts as ONE step (v1 scored a 5-cell
                        jump as +6.0 and sent scouts on suicidal deep attacks).
    safety_prob        safety term uses P(at least one adjacent enemy can kill this
                        piece) instead of Sigma(prob) expected-killer-count.  With the
                        default safety weight 1.0 this charges the full value of a
                        certain recapture (v1: 0.5 x value with a count).
    reach_threat       add enemy SCOUT line-of-sight attacks to the threat map.  In
                        this engine only the scout can move >1 square (stratego.h);
                        v1 only looked at orthogonal adjacency.
    bfs_flag_distance  flag-distance potential uses BFS over the lake-aware board
                        graph instead of Manhattan distance.
    tie_break          uniform random choice among exactly tied top-scoring actions
                        (v1 np.argmax is biased to the lowest action id; 32% of
                        v1 decisions had >1 tied top action in the replay audit).

Optional numeric additions (default 0 -> no effect unless set in weights):
    risk               loss-aversion on hidden attacks: -risk * P(loss) * value(att)
    bomb_hunt          extra flag-style potential for MINERs towards BOMB posterior

Interface (same shape as v1 HeuristicAgent):
    agent = HeuristicV2Agent(mode="generic", seed=0)  # generic | openbook | oracle
    agent.reset(env)        # optional; called on episode start
    actions = agent.act(env) # torch.int32 [num_envs] on env device (numpy fallback)
    agent.last_diagnostics   # per-env chosen action / score term decomposition

Feature presets:
    feature_preset="v2" (default)  -> FEATURES_V2
    feature_preset="v1"            -> FEATURES_V1 (all off; weights default to v1
                                      DEFAULT_WEIGHTS -> bit-exact v1 behaviour)
    features={...}                 -> per-key overrides for ablation

Leak safety is identical to v1: only infostate channels 0..42 + 120..130,
current_unknown_piece_counts, current_piece_ids, current_legal_action_mask and
current_player are read.  Oracle mode (explicit cheating upper bound only) reads
snapshot_state(...).boards exactly like v1.
"""

from __future__ import annotations

import os
from typing import Any, Mapping, Optional, Sequence

import numpy as np

from study.agents import heuristic as H

# ---------------------------------------------------------------------------
# Re-export v1 primitives (keeps existing imports / tests working)
# ---------------------------------------------------------------------------
SPY, SCOUT, MINER, SERGEANT, LIEUTENANT, CAPTAIN = (H.SPY, H.SCOUT, H.MINER,
                                                   H.SERGEANT, H.LIEUTENANT, H.CAPTAIN)
MAJOR, COLONEL, GENERAL, MARSHAL, FLAG, BOMB = (H.MAJOR, H.COLONEL, H.GENERAL,
                                                H.MARSHAL, H.FLAG, H.BOMB)
N_TYPES, N_CELLS, N_ACTIONS = H.N_TYPES, H.N_CELLS, H.N_ACTIONS
DEFAULT_MATERIAL = H.DEFAULT_MATERIAL
PIECE_NAMES = H.PIECE_NAMES
PublicState = H.PublicState
combat_outcome = H.combat_outcome
attack_ev = H.attack_ev
decode_action = H.decode_action
encode_action = H.encode_action
decode_actions = H.decode_actions
encode_actions = H.encode_actions
actions_to_abs_coords = H.actions_to_abs_coords
abs_coords_to_actions = H.abs_coords_to_actions
parse_board_string_pov = H.parse_board_string_pov
state_from_public_planes = H.state_from_public_planes
states_from_env = H.states_from_env
effective_values = H.effective_values
fit_type_marginals = H.fit_type_marginals
filter_openbook_candidates = H.filter_openbook_candidates
openbook_static_marginal = H.openbook_static_marginal
estimate_belief_from_cell_prior = H.estimate_belief_from_cell_prior
load_arrangement_strings = H.load_arrangement_strings
arrangement_strings_to_matrix = H.arrangement_strings_to_matrix
CLASSIC_COUNTS = H.CLASSIC_COUNTS
DEFAULT_EMA_ARRANGEMENTS = H.DEFAULT_EMA_ARRANGEMENTS
LAKE_MASK = H.LAKE_MASK
ADJACENCY = H.ADJACENCY
ADJACENCY_BOOL = H.ADJACENCY_BOOL
FLAG_POTENTIAL = H.FLAG_POTENTIAL
KILL_MATRIX = H.KILL_MATRIX
COMBAT_OUTCOME = H.COMBAT_OUTCOME


# ---------------------------------------------------------------------------
# Feature flags and weight presets
# ---------------------------------------------------------------------------
FEATURE_NAMES = (
    "flag_prior_strong",
    "advance_cap",
    "safety_prob",
    "reach_threat",
    "bfs_flag_distance",
    "tie_break",
)

FEATURES_V1 = {k: False for k in FEATURE_NAMES}
FEATURES_V2 = {
    "flag_prior_strong": True,
    "advance_cap": True,
    "safety_prob": True,
    "reach_threat": True,
    "bfs_flag_distance": True,
    "tie_break": True,
}

# v1 weights are exactly H.DEFAULT_WEIGHTS.  v2 changes only the safety scale
# (probabilistic safety needs weight 1.0 = full value of a certain loss) and adds
# two optional terms that default to 0 (no effect unless enabled by the caller).
DEFAULT_WEIGHTS_V2 = dict(H.DEFAULT_WEIGHTS)
DEFAULT_WEIGHTS_V2.update({
    "safety": 1.0,
    "advance_max_delta": 1.0,  # cap in "flag-potential cells" when advance_cap is on
    "reveal": 0.10,            # v1: 0.04 (a Marshal's stealth was worth only 0.44)
    "risk": 1.0,               # loss aversion on HIDDEN attacks: -risk * p_loss * V(att)
    "risk_high": 0.0,          # extra multiplier for Major+ attackers (V >= threshold)
    "risk_high_threshold": 5.5,
    "bomb_risk": 0.0,          # extra -bomb_risk * p_bomb * V(att) on hidden attacks
    "bomb_hunt": 0.0,
})


def resolve_features(preset: Any = "v2", overrides: Optional[Mapping[str, Any]] = None) -> dict:
    """Return a full boolean feature dict from a preset name and per-key overrides."""
    if preset is None:
        preset = "v2"
    if isinstance(preset, Mapping):
        f = dict(FEATURES_V1); f.update({str(k): bool(v) for k, v in preset.items()})
    elif str(preset) == "v1":
        f = dict(FEATURES_V1)
    elif str(preset) == "v2":
        f = dict(FEATURES_V2)
    else:
        raise ValueError(f"unknown feature_preset {preset!r} (use v1 | v2)")
    if overrides:
        bad = [k for k in overrides if k not in FEATURE_NAMES]
        if bad:
            raise KeyError(f"unknown feature(s): {bad}; allowed: {sorted(FEATURE_NAMES)}")
        f.update({str(k): bool(v) for k, v in overrides.items()})
    return f


def _base_weights(features: Mapping[str, Any]) -> dict:
    """v1-equivalent feature set -> exact v1 defaults; otherwise v2 defaults."""
    if all(not bool(features.get(k, False)) for k in FEATURE_NAMES):
        return dict(H.DEFAULT_WEIGHTS)
    return dict(DEFAULT_WEIGHTS_V2)


def merge_weights(features: Mapping[str, Any], overrides: Optional[Mapping[str, Any]]) -> dict:
    w = _base_weights(features)
    if overrides:
        allowed = set(w) | set(DEFAULT_WEIGHTS_V2)
        bad = [k for k in overrides if k not in allowed]
        if bad:
            raise KeyError(f"unknown weight(s): {bad}; allowed: {sorted(allowed)}")
        w.update({str(k): float(v) for k, v in overrides.items()})
    return w


# ---------------------------------------------------------------------------
# Geometry: lake-aware BFS flag-distance potential
# ---------------------------------------------------------------------------
def _bfs_all_pairs() -> np.ndarray:
    """Shortest-path step distance between all non-lake cells (100x100, inf if lake)."""
    from collections import deque
    dist = np.full((N_CELLS, N_CELLS), np.inf, dtype=np.float64)
    for start in range(N_CELLS):
        if LAKE_MASK[start]:
            continue
        d = np.full(N_CELLS, -1, dtype=np.int32)
        d[start] = 0
        q = deque([start])
        while q:
            x = q.popleft()
            r, c = divmod(int(x), 10)
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                rr, cc = r + dr, c + dc
                if 0 <= rr < 10 and 0 <= cc < 10:
                    y = 10 * rr + cc
                    if LAKE_MASK[y] or d[y] >= 0:
                        continue
                    d[y] = d[x] + 1
                    q.append(y)
        ok = d >= 0
        dist[start, ok] = d[ok]
    return dist


BFS_DISTANCE = _bfs_all_pairs()
BFS_FLAG_POTENTIAL = np.maximum(0.0, 18.0 - BFS_DISTANCE)


# ---------------------------------------------------------------------------
# Re-calibrated generic structural prior (public setup statistics)
# ---------------------------------------------------------------------------
# Rows of the opponent setup are POV rows 6..9; index 0 = opponent back rank (row 9).
# Empirical EMA-pool frequencies: FLAG rows 6..9 = [0.000, 0.000, 0.016, 0.984];
# BOMB rows 6..9 = [0.130, 0.080, 0.310, 0.480].  Smoothed a little for safety.
GENERIC_FLAG_BACK_ROW_V2 = np.array([0.94, 0.04, 0.015, 0.005], dtype=np.float64)
GENERIC_BOMB_BACK_ROW_V2 = np.array([0.48, 0.31, 0.08, 0.13], dtype=np.float64)


def generic_structural_prior_v2(hidden_cells: np.ndarray, features: Optional[Mapping[str, Any]] = None) -> np.ndarray:
    """[K,12] prior: v1 handcrafted prior or the re-calibrated back-row prior."""
    f = FEATURES_V2 if features is None else features
    cells = np.asarray(hidden_cells, dtype=np.int64).reshape(-1)
    prior = np.ones((cells.size, N_TYPES), dtype=np.float64)
    if cells.size == 0:
        return prior
    rows = cells // 10
    back_idx = np.clip(9 - rows, 0, 3).astype(np.int64)
    if bool(f.get("flag_prior_strong", False)):
        prior[:, FLAG] = GENERIC_FLAG_BACK_ROW_V2[back_idx]
        prior[:, BOMB] = GENERIC_BOMB_BACK_ROW_V2[back_idx]
    else:
        prior[:, FLAG] = H.GENERIC_FLAG_BACK_ROW[back_idx]
        prior[:, BOMB] = H.GENERIC_BOMB_BACK_ROW[back_idx]
    return prior


def estimate_generic_belief_v2(state: "PublicState", features: Optional[Mapping[str, Any]] = None) -> np.ndarray:
    """Closed-book hidden-type posterior with the v2 (or v1) structural prior."""
    belief = np.zeros((N_CELLS, N_TYPES), dtype=np.float64)
    cells = state.hidden_cells
    k = int(cells.size)
    if k == 0:
        return belief
    allowed = H._allowed_hidden_types(state)
    prior = generic_structural_prior_v2(cells, features)
    counts = H._counts_for_k(state.unknown_counts, k)
    belief[cells] = fit_type_marginals(allowed, prior, counts)
    return belief


# ---------------------------------------------------------------------------
# Scout line-of-sight threats and probabilistic kill-danger map
# ---------------------------------------------------------------------------
def scout_los_probability(state: "PublicState", mass: np.ndarray) -> np.ndarray:
    """[100] P(at least one enemy SCOUT can attack a piece on this cell).

    In the Ataraxos engine only the scout may move more than one square
    (src/env/stratego.h: "Only the scout can move by more than +/- 1").  A scout
    attacks along a clear row/column ray.  `mass` is the [100,12] enemy-type
    distribution.  Occupied cells block the ray; the first occupied cell on the ray
    can itself be attacked.  Lakes block.  This is a one-ply reach approximation:
    the two-square/chase state is ignored.
    """
    los = np.zeros(N_CELLS, dtype=np.float64)
    p_scout = np.asarray(mass[:, SCOUT], dtype=np.float64)
    occupied = (state.own >= 0) | state.opp_hidden | (state.opp_vis >= 0) | state.lake
    for y in np.flatnonzero(p_scout > 1e-12):
        py = float(p_scout[y])
        r0, c0 = divmod(int(y), 10)
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            r, c = r0 + dr, c0 + dc
            while 0 <= r < 10 and 0 <= c < 10:
                x = 10 * r + c
                if state.lake[x]:
                    break
                los[x] = 1.0 - (1.0 - los[x]) * (1.0 - py)
                if occupied[x]:
                    break
                r += dr
                c += dc
    return los


def kill_probability_map(state: "PublicState", belief: np.ndarray,
                         features: Optional[Mapping[str, Any]] = None) -> np.ndarray:
    """[100,12] P(at least one enemy can capture our type-a piece on cell x next turn).

    Adjacent killers: 1 - prod_{adj y} (1 - sum_t mass[y,t] KILL[a,t]).
    With reach_threat: additionally any enemy SCOUT with a clear line of sight
    (KILL[a, SCOUT] is only 1 for SPY and SCOUT).
    """
    f = FEATURES_V2 if features is None else features
    mass = H._enemy_type_mass(state, belief)
    q = np.clip(mass @ KILL_MATRIX.T, 0.0, 1.0)  # [100,12]: killer prob at the origin cell
    log_surv = ADJACENCY.astype(np.float64) @ np.log(np.maximum(1.0 - q, 1e-12))
    if bool(f.get("reach_threat", False)):
        los = scout_los_probability(state, mass)
        for a in (SPY, SCOUT):
            if KILL_MATRIX[a, SCOUT] > 0:
                log_surv[:, a] += np.log(np.maximum(1.0 - los * KILL_MATRIX[a, SCOUT], 1e-12))
    return 1.0 - np.exp(log_surv)


# ---------------------------------------------------------------------------
# v2 scoring
# ---------------------------------------------------------------------------
def score_legal_actions_v2(state: "PublicState", belief: np.ndarray,
                           actions: Sequence[int],
                           values: Optional[Sequence[float]] = None,
                           weights: Optional[Mapping[str, float]] = None,
                           features: Optional[Mapping[str, Any]] = None,
                           return_terms: bool = False):
    """Score every legal POV action (higher is better); optional per-term breakdown.

    `features` is a full feature dict (use resolve_features/preset); default = v2.
    `weights` overrides the preset defaults (see DEFAULT_WEIGHTS_V2).
    """
    f = dict(FEATURES_V2)
    if features is not None:
        f.update({k: bool(v) for k, v in features.items()})
    w = _base_weights(f)
    if weights:
        allowed = set(w) | set(DEFAULT_WEIGHTS_V2)
        bad = [k for k in weights if k not in allowed]
        if bad:
            raise KeyError(f"unknown weight(s): {bad}; allowed: {sorted(allowed)}")
        w.update({str(k): float(v) for k, v in weights.items()})
    vals = (DEFAULT_MATERIAL if values is None
            else np.asarray(values, dtype=np.float64).reshape(-1).copy())
    if vals.size != N_TYPES:
        raise ValueError("values must have length 12")
    acts = np.asarray(actions, dtype=np.int64).reshape(-1)
    a_n = int(acts.size)
    if a_n == 0:
        z = np.zeros(0, dtype=np.float64)
        return (z, {}) if return_terms else z

    src, dst = decode_actions(acts)
    a_raw = state.own[src].astype(np.int64)
    valid = a_raw >= 0
    valid &= state.own[dst] < 0
    valid &= ~state.lake[dst]
    at = np.where(valid, a_raw, 0).astype(np.int64)

    vis = state.opp_vis[dst].astype(np.int64)
    hid = state.opp_hidden[dst].astype(bool)
    target_present = hid | (vis >= 0)

    # ---- defender distribution --------------------------------------------
    dp = np.zeros((a_n, N_TYPES), dtype=np.float64)
    if hid.any():
        dp[hid] = belief[dst[hid]]
    vis_any = vis >= 0
    if vis_any.any():
        dp[vis_any, vis[vis_any]] = 1.0
    dp_sum = dp.sum(axis=1)
    dp_norm = np.where(dp_sum[:, None] > 0, dp / np.maximum(dp_sum[:, None], 1e-12), dp)

    # ---- 1) immediate material EV -----------------------------------------
    outcome = COMBAT_OUTCOME[at]  # [A,12]
    v_at = vals[at][:, None]
    v_def = vals[None, :]
    pay = np.where(outcome == 1, v_def,
                   np.where(outcome == 0, v_def - v_at, -v_at))
    ev_material = (dp * pay).sum(axis=1)
    t_material = w["material"] * ev_material

    # ---- 2) known flag capture ---------------------------------------------
    t_terminal = w["terminal"] * (vis == FLAG).astype(np.float64)

    # ---- 3) information value of a hidden probe ----------------------------
    ent = H._entropy_rows(belief)
    t_info = w["info"] * ent[dst] * hid.astype(np.float64)

    # ---- 4) cost of revealing a hidden attacker ----------------------------
    reveal = state.own_hidden[src] & target_present
    t_reveal = -w["reveal"] * vals[at] * reveal.astype(np.float64)

    # ---- 5) flag-hunting gradient ------------------------------------------
    pflag = np.asarray(belief[:, FLAG], dtype=np.float64).copy()
    pflag[state.opp_vis == FLAG] = 1.0
    if bool(f.get("bfs_flag_distance", False)):
        pot = BFS_FLAG_POTENTIAL @ pflag
    else:
        pot = FLAG_POTENTIAL @ pflag
    delta = pot[dst] - pot[src]
    if bool(f.get("advance_cap", False)):
        cap = float(w.get("advance_max_delta", 1.0))
        delta = np.clip(delta, -cap, cap)
    t_advance = w["advance"] * delta

    # ---- 6) safety: move away from enemy killers ----------------------------
    if bool(f.get("safety_prob", False)) or bool(f.get("reach_threat", False)):
        p_kill = kill_probability_map(state, belief, f)  # [100,12]
        if bool(f.get("safety_prob", False)):
            danger_src = p_kill[src, at]
            danger_dst = p_kill[dst, at]
            t_safety = w["safety"] * vals[at] * (danger_src - danger_dst)
        else:
            # count-style threat + optional scout LOS addition
            mass = H._enemy_type_mass(state, belief)
            q = mass @ KILL_MATRIX.T
            thr = ADJACENCY.astype(np.float64) @ q
            if bool(f.get("reach_threat", False)):
                los = scout_los_probability(state, mass)
                thr = thr + los[:, None] * KILL_MATRIX[None, :, SCOUT]
            t_safety = w["safety"] * vals[at] * (thr[src, at] - thr[dst, at])
        danger_after = p_kill[dst, at] if bool(f.get("safety_prob", False)) else None
    else:
        mass = H._enemy_type_mass(state, belief)
        thr = ADJACENCY.astype(np.float64) @ (mass @ KILL_MATRIX.T)
        t_safety = w["safety"] * vals[at] * (thr[src, at] - thr[dst, at])
        danger_after = None

    # ---- 7) own-flag guard (v1 term, unchanged) -----------------------------
    flag_cells = np.flatnonzero(state.own == FLAG)
    t_defense = np.zeros(a_n, dtype=np.float64)
    if flag_cells.size:
        fc = int(flag_cells[0])
        adj_flag = ADJACENCY_BOOL[fc]
        guard = adj_flag[dst].astype(np.float64) - adj_flag[src].astype(np.float64)
        t_defense = w["defense"] * guard * vals[at]

    # ---- 8) loss aversion / high-value risk on hidden attacks ---------------
    # The v1 EV is risk-neutral and its tail is dominated by p(flag)*100, which
    # let a Marshal attack an unknown back-row cell at +5.97 although ~24% of
    # the time it dies (strong_bot_lessons S2; loss_metrics: 163 high losses
    # from own_attack_hidden).  Add an explicit extra penalty:
    #   -risk      * p_loss * V(att) * 1[hidden target]
    #   -risk_high * p_loss * V(att) * 1[hidden target] * 1[V(att) >= threshold]
    #   -bomb_risk * p_bomb * V(att) * 1[hidden target]
    t_risk = np.zeros(a_n, dtype=np.float64)
    risk = float(w.get("risk", 0.0))
    risk_high = float(w.get("risk_high", 0.0))
    bomb_risk = float(w.get("bomb_risk", 0.0))
    if risk > 0.0 or risk_high > 0.0 or bomb_risk > 0.0:
        hid_f = hid.astype(np.float64)
        p_loss = np.where(outcome == -1, dp, 0.0).sum(axis=1)
        base_pen = p_loss * vals[at] * hid_f
        if risk > 0.0:
            t_risk -= risk * base_pen
        if risk_high > 0.0:
            high = (vals[at] >= float(w.get("risk_high_threshold", 5.5))).astype(np.float64)
            t_risk -= risk_high * base_pen * high
        if bomb_risk > 0.0:
            t_risk -= bomb_risk * dp[:, BOMB] * vals[at] * hid_f

    # ---- 9) optional miner -> bomb hunting gradient -------------------------
    t_bomb = np.zeros(a_n, dtype=np.float64)
    if float(w.get("bomb_hunt", 0.0)) > 0.0:
        pb = np.asarray(belief[:, BOMB], dtype=np.float64)
        bpot = (BFS_FLAG_POTENTIAL if bool(f.get("bfs_flag_distance", False))
                else FLAG_POTENTIAL) @ pb
        miner = (at == MINER).astype(np.float64)
        t_bomb = float(w["bomb_hunt"]) * (bpot[dst] - bpot[src]) * miner

    scores = (t_material + t_terminal + t_info + t_reveal + t_advance + t_safety
              + t_defense + t_risk + t_bomb)
    scores = np.where(valid, scores, -1e9)

    if not return_terms:
        return scores
    terms = {
        "material": t_material, "terminal": t_terminal, "info": t_info,
        "reveal": t_reveal, "advance": t_advance, "safety": t_safety,
        "defense": t_defense, "risk": t_risk, "bomb_hunt": t_bomb,
        "ev_material": ev_material,
    }
    return scores, terms


# ---------------------------------------------------------------------------
# The agent
# ---------------------------------------------------------------------------
def _actions_to_tensor(actions: np.ndarray, env: Any = None):
    return H._actions_to_tensor(actions, env)


class HeuristicV2Agent:
    """Feature-flagged v2 of the v1 HeuristicAgent (same interface).

    Parameters
    ----------
    mode : "generic" | "openbook" | "oracle"
    seed : int, RNG seed used for tie-break / noise / temperature.
    features : dict, optional  per-feature overrides (ablation switches).
    feature_preset : "v2" (default) or "v1".  "v1" with weights=None reproduces
        the frozen v1 scorer exactly (same belief, same scores, same action).
    weights : dict, optional  weight overrides (see DEFAULT_WEIGHTS_V2).
    values : length-12 material values (default DEFAULT_MATERIAL).
    """

    def __init__(self, mode: str = "generic", seed: int = 0, *,
                 weights: Optional[Mapping[str, float]] = None,
                 values: Optional[Sequence[float]] = None,
                 features: Optional[Mapping[str, Any]] = None,
                 feature_preset: Any = "v2",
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
        self.name = name or {"generic": "llm_heuristic_v2_generic",
                             "openbook": "llm_heuristic_v2_openbook",
                             "oracle": "llm_heuristic_v2_oracle"}[mode]
        self.uses_hidden_info = (mode == "oracle")
        self.uses_arrangements = (mode == "openbook")
        self.seed = int(seed)
        self.verbose = bool(verbose)
        self.rng = np.random.default_rng(self.seed)
        self.features = resolve_features(feature_preset, features)
        self.weights = merge_weights(self.features, weights)
        if temperature is not None:
            self.weights["temperature"] = float(temperature)
        self.values = (DEFAULT_MATERIAL.copy() if values is None
                       else np.asarray(values, dtype=np.float64).reshape(-1).copy())
        if self.values.size != N_TYPES:
            raise ValueError("values must have 12 entries (SPY..BOMB)")

        self._arrangement_side = arrangement_side
        self._candidate_pools = None
        self._static_marginals = None
        if mode == "openbook":
            self._init_openbook(arrangement_path, arrangement_paths,
                                arrangement_lists, arrangement_side)

        self._episode = 0
        self._decisions = 0
        self.last_diagnostics: list[dict] = []

    # -- openbook setup (same logic as v1) ----------------------------------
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

    def _pool_index(self, state: "PublicState") -> int:
        if self._arrangement_side is not None:
            return int(self._arrangement_side)
        return 1 - int(state.player)

    # -- oracle helpers (same as v1; oracle only) ---------------------------
    def _read_oracle_truth(self, env: Any, player: int, b: int):
        try:
            step = int(env.current_step)
            snap = env.snapshot_state(step)
            boards = H._as_numpy(snap.boards)
            boards = boards.reshape(b, -1)
            types_abs = (boards[:, 0:1600:16].astype(np.int64) & 0x0F)
            if int(player) == 1:
                types_abs = types_abs[:, ::-1]
            out = []
            for i in range(b):
                t = types_abs[i].astype(np.int16).copy()
                t[(t < 0) | (t >= N_TYPES)] = -1
                out.append(t)
            return out
        except Exception as exc:  # noqa: BLE001
            if self.verbose:
                print(f"[heuristic_v2] oracle truth unavailable ({type(exc).__name__}: {exc}); "
                      "falling back to generic belief")
            return None

    @staticmethod
    def _oracle_belief(state: "PublicState", truth: np.ndarray) -> np.ndarray:
        belief = np.zeros((N_CELLS, N_TYPES), dtype=np.float64)
        for cell in state.hidden_cells:
            t = int(truth[cell])
            if 0 <= t < N_TYPES:
                belief[cell, t] = 1.0
        return belief

    # -- belief dispatch -----------------------------------------------------
    def _belief_for_state(self, state: "PublicState", truth=None):
        if self.mode == "oracle" and truth is not None:
            return self._oracle_belief(state, truth), "oracle", {}
        if self.mode == "openbook":
            idx = self._pool_index(state)
            cand = self._candidate_pools[idx]
            keep, belief = filter_openbook_candidates(cand, state)
            if belief is not None:
                return belief, "openbook", {"n_kept": int(keep.sum()), "pool": idx}
            fb = estimate_belief_from_cell_prior(state, self._static_marginals[idx])
            return fb, "openbook_static_fallback", {"n_kept": 0, "pool": idx}
        return estimate_generic_belief_v2(state, self.features), "generic", {}

    # -- lifecycle -----------------------------------------------------------
    def reset(self, env: Any = None) -> None:
        self._episode += 1
        self.last_diagnostics = []
        self._decisions = 0
        # re-seed per episode: tie-break choices are reproducible game-to-game
        self.rng = np.random.default_rng(self.seed)

    def on_episode_start(self, env: Any = None) -> None:
        self.reset(env)

    # -- main entry point ----------------------------------------------------
    def act(self, env: Any) -> Any:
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
                choices[i] = 0
                d["chosen"] = 0
                diags.append(d)
                continue
            vals = effective_values(st, self.values)
            scores, terms = score_legal_actions_v2(st, belief, acts, vals, self.weights,
                                                  self.features, return_terms=True)
            noise = float(self.weights.get("noise", 0.0))
            if noise > 0.0:
                scores = scores + self.rng.uniform(0.0, noise, size=scores.size)
            temp = float(self.weights.get("temperature", 0.0))
            mx = float(scores.max())
            tied = np.flatnonzero(scores >= mx - 1e-9)
            if temp > 0.0:
                z = (scores - mx) / temp
                p = np.exp(z); p /= p.sum()
                j = int(self.rng.choice(scores.size, p=p))
            elif bool(self.features.get("tie_break", False)) and tied.size > 1:
                j = int(self.rng.choice(tied))
            else:
                j = int(np.argmax(scores))
            choices[i] = int(acts[j])
            d["chosen"] = int(acts[j])
            d["chosen_score"] = float(scores[j])
            d["ties"] = int(tied.size)
            d["top_margin"] = float(mx - np.partition(scores, -2)[-2]) if scores.size > 1 else 0.0
            d["terms"] = {k: float(v[j]) for k, v in terms.items()}
            diags.append(d)
        self._decisions += 1
        self.last_diagnostics = diags
        return _actions_to_tensor(choices, env)

    def __repr__(self) -> str:
        on = [k for k, v in self.features.items() if v]
        return f"HeuristicV2Agent(mode={self.mode!r}, seed={self.seed}, features_on={on})"


# Short alias (some tooling expects a HeuristicAgent-style name).
HeuristicAgent = HeuristicV2Agent


def make_agent(mode: str = "generic", *, preset: str = "v2",
               features: Optional[Mapping[str, Any]] = None,
               weights: Optional[Mapping[str, float]] = None, seed: int = 0,
               **kw) -> HeuristicV2Agent:
    return HeuristicV2Agent(mode=mode, seed=seed, feature_preset=preset,
                            features=features, weights=weights, **kw)


if __name__ == "__main__":  # tiny smoke: print resolved presets
    print("FEATURES_V1:", FEATURES_V1)
    print("FEATURES_V2:", FEATURES_V2)
    print("DEFAULT_WEIGHTS_V2:", DEFAULT_WEIGHTS_V2)
