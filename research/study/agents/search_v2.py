"""Phase-2 shallow search augmentation for the LLM-authored heuristic (v1).

This module adds a small, practical *lookahead* layer on top of
study.agents.heuristic.HeuristicAgent WITHOUT touching any v1 file and WITHOUT
reading hidden game truth.  It is a phase-2 prototype; see phase2/search/ for
the feasibility probe and timing evidence.

What it does
------------
For the current public observation we reuse exactly the v1 belief + 1-ply
score (score_legal_actions) and then, for the top-K candidate actions, run a
PIMC-style 2-ply lookahead:

  1. Sample N hidden worlds from the *public-info* belief:
       generic  -> count-constrained sampling from the v1 IPF marginal;
       openbook -> uniform samples from the kept arrangement candidates;
       oracle   -> (diagnostic upper bound only) the true hidden types.
  2. Clone the official env state with env.snapshot_state(step) and overwrite
     the OPPONENT-HIDDEN pieces of the clone with the sampled types using
     pystratego.util.assign_opponent_hidden_pieces(state, onehot[N,40,14]).
     The acting player's own pieces are already known, everything else is
     unchanged; after resetting a "world env" from that state the public
     infostate must equal the real env's infostate exactly.
  3. Apply each candidate action to all its worlds with one aux-env batch.
     If that ends the game, use the terminal reward.  Otherwise let the
     opponent make its best *immediate material reply* in each world
     (computed by decoding the sampled-world board bytes - the sampled world
     is ours, not the real engine truth).  A reply capturing our flag is
     valued as a terminal loss.
  4. final_score(a) = v1_score(a) + search_weight * (mean_w leaf_util(a,w) - mat_ev(a))
     where leaf_util = terminal value for terminal outcomes, else the material
     difference after the opponent's reply (both relative to the root world's
     material), and mat_ev(a) is the v1 analytic material-EV component of
     v1_score(a).  search_weight=1 replaces the 1-ply material term by the
     2-ply MC leaf value and keeps the v1 positional terms; search_weight=0 is
     exactly the v1 argmax (checked by tests).

Information safety
------------------
* The only env fields read by the search are public: current_infostate_tensor
  (via states_from_env), current_legal_action_mask, current_player,
  current_step.  The snapshot EnvState is used as an opaque object: we never
  read its boards to choose an action.  The board bytes decoded inside the
  search are those of worlds whose opponent-hidden types WE sampled from the
  belief (assign_opponent_hidden_pieces).  They can therefore only contain
  information that was already in the public belief.
* mode="oracle" intentionally breaks this (true types from snapshot_state
  boards, as in v1) and is ONLY an upper-bound diagnostic; it must never be
  reported as a fair result.

Env API used (verified on the official build; see phase2/search/):
  env.snapshot_state(step)                  # owned EnvState, ~0.9 ms
  pystratego.util.assign_opponent_hidden_pieces(state, onehot)  # ~7 ms/N=16
  env.change_reset_behavior_to_env_state(state); env.reset()    # ~20 ms/128
  env.apply_actions(actions)                # batch on all worlds ~4 ms/128
Only a B=1 arena call is optimised; B>1 loops over snapshot slices.

Known limits (prototype)
------------------------
* The opponent reply model is "best immediate material gain" (plus terminal
  flag capture).  It does not model positional replies, threat build-up, or
  the real Ataraxos policy.  A reply that sets up a capture NEXT turn is
  outside the 2-ply horizon.
* 2-ply horizon only: no recursive minimax; no transposition table.
* The generic world sampler uses the IPF marginals, not an exact joint.
* Per-act cost scales with top_k * n_worlds; see DEFAULT timings in
  phase2/search/README.md.
"""

from __future__ import annotations

import time
from typing import Any, Optional, Sequence

import numpy as np

try:  # torch is only needed for the env-facing path (not for the pure helpers)
    import torch
except Exception:  # pragma: no cover
    torch = None  # type: ignore

from .heuristic import (
    BOMB,
    COMBAT_OUTCOME,
    DEFAULT_MATERIAL,
    FLAG,
    N_ACTIONS,
    N_CELLS,
    N_TYPES,
    HeuristicAgent,
    PublicState,
    _actions_to_tensor,
    _as_numpy,
    decode_actions,
    effective_values,
    estimate_generic_belief,
    filter_openbook_candidates,
    score_legal_actions,
    states_from_env,
)

__all__ = [
    "SearchAgent",
    "decode_world_board_types",
    "material_diff_from_world",
    "choose_material_reply",
    "sample_belief_worlds",
    "build_onehot_assignments",
    "SEARCH_WEIGHTS_DEFAULT",
]

EMPTY_TYPE = 13
LAKE_TYPE = 12
SEARCH_WEIGHTS_DEFAULT = {
    "search_weight": 1.0,
    "terminal_value": 100.0,
}

# decoding constants of the official StrategoBoard (see study/agents/oracle.py)
_BOARD_BYTES = 1920
_CELL_BYTES = 16

# For an 1800-action space: source cell = a % 100, destination = decode_action(a).
ALL_SRCS = np.arange(N_ACTIONS, dtype=np.int64) % 100
_all_src, _all_dst = decode_actions(np.arange(N_ACTIONS, dtype=np.int64))
ALL_DSTS = _all_dst.astype(np.int64)
del _all_src, _all_dst


# ---------------------------------------------------------------------------
# Pure-numpy helpers (unit-testable without CUDA)
# ---------------------------------------------------------------------------
def decode_world_board_types(boards: Any) -> tuple[np.ndarray, np.ndarray]:
    """Decode 1920-byte StrategoBoard images of *sampled worlds*.

    Returns (piece_type [E,100] int16, color [E,100] uint8) in ABSOLUTE POV.
    color: 0=empty, 1=red (player 0), 2=blue (player 1), 3=lake.

    IMPORTANT: this must only ever be called on board bytes of worlds that
    were constructed by assign_opponent_hidden_pieces from a *sampled*
    belief world.  Never call it on the live env state (that would be truth).
    """
    if hasattr(boards, "detach"):
        arr = boards.detach().to("cpu", dtype=torch.uint8).numpy()
    else:
        arr = np.asarray(boards, dtype=np.uint8)
    if arr.ndim == 1:
        arr = arr[None, :]
    if arr.ndim != 2 or arr.shape[1] != _BOARD_BYTES:
        raise ValueError(f"expected board bytes [E,{_BOARD_BYTES}], got {arr.shape}")
    e = arr.shape[0]
    first = arr[:, :1600].reshape(e, 100, _CELL_BYTES)[:, :, 0]
    piece_type = (first & 0x0F).astype(np.int16)
    color = ((first >> 4) & 0x03).astype(np.uint8)
    return piece_type, color


def material_diff_from_world(
    piece_type: np.ndarray,
    color: np.ndarray,
    player: int,
    values: Optional[Sequence[float]] = None,
) -> np.ndarray:
    """Material (ours - theirs) for each sampled world, from *player*'s view.

    Flag is valued at values[FLAG] (default 100) exactly like the v1 material
    table; terminal states are handled separately by the caller.
    """
    t = np.asarray(piece_type, dtype=np.int64)
    c = np.asarray(color, dtype=np.int64)
    if t.ndim == 1:
        t = t[None, :]
    if c.ndim == 1:
        c = c[None, :]
    v = (DEFAULT_MATERIAL if values is None else np.asarray(values, dtype=np.float64)).copy()
    v = np.asarray(v, dtype=np.float64)
    my_col = 1 if int(player) == 0 else 2
    opp_col = 2 if int(player) == 0 else 1
    is_piece = (t >= 0) & (t < N_TYPES)
    ours = np.where((c == my_col) & is_piece, v[np.clip(t, 0, N_TYPES - 1)], 0.0)
    theirs = np.where((c == opp_col) & is_piece, v[np.clip(t, 0, N_TYPES - 1)], 0.0)
    return ours.sum(axis=1) - theirs.sum(axis=1)


def _payoff_table(values: np.ndarray) -> np.ndarray:
    """[12, 14] material payoff for attacker type a against defender type d.

    d = 0..11 is a piece, 13 means EMPTY (payoff 0) and 12 (LAKE) is never a
    legal destination.  Flag capture is NOT included here; the caller gives
    it the terminal value.
    """
    v = np.asarray(values, dtype=np.float64)
    tab = np.zeros((N_TYPES, N_TYPES + 2), dtype=np.float64)
    for a in range(N_TYPES):
        if a in (FLAG, BOMB):
            continue
        for d in range(N_TYPES):
            o = int(COMBAT_OUTCOME[a, d])
            if o == 1:
                tab[a, d] = v[d]
            elif o == 0:
                tab[a, d] = v[d] - v[a]
            else:
                tab[a, d] = -v[a]
    tab[:, EMPTY_TYPE] = 0.0
    return tab


def choose_material_reply(
    types_pov: np.ndarray,
    legal_mask: np.ndarray,
    values: Optional[Sequence[float]] = None,
    terminal_value: float = 100.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Opponent's best immediate material reply in each sampled world.

    Parameters
    ----------
    types_pov  : [E,100] int, piece types from the *player-to-move* POV
                 (after our candidate action the player to move is the
                 opponent); EMPTY=13, LAKE=12.
    legal_mask : [E,1800] bool, the opponent's legal actions in that POV.
    values     : material table (default DEFAULT_MATERIAL).
    terminal_value : payoff used for a move that captures the flag.

    Returns (reply_actions int64 [E], best_payoff float64 [E]).  Payoff is the
    opponent's material gain; >= 0 because a non-attacking legal move scores 0
    (and a flag-capture reply scores terminal_value).
    """
    t = np.asarray(types_pov, dtype=np.int64)
    m = np.asarray(legal_mask, dtype=bool)
    if t.ndim == 1:
        t = t[None, :]
    if m.ndim == 1:
        m = m[None, :]
    if t.shape[0] != m.shape[0]:
        raise ValueError(f"world count mismatch: {t.shape[0]} vs {m.shape[0]}")
    v = DEFAULT_MATERIAL if values is None else np.asarray(values, dtype=np.float64)
    tab = _payoff_table(v)
    e = t.shape[0]
    atk = np.clip(t[:, ALL_SRCS], 0, N_TYPES - 1)          # [E,1800]
    dst_t = np.clip(t[:, ALL_DSTS], 0, N_TYPES + 1)       # 12/13 stay as-is
    pay = tab[atk, dst_t]
    # flag capture: any movable attacker wins the game (terminal)
    flagcap = m & (dst_t == FLAG) & (atk < FLAG)
    pay = np.where(flagcap, float(terminal_value), pay)
    pay = np.where(m, pay, -np.inf)
    reply = pay.argmax(axis=1).astype(np.int64)
    bestpay = pay[np.arange(e), reply].astype(np.float64)
    # Fallback for an empty mask (should not happen): action 0, payoff 0.
    empty = ~m.any(axis=1)
    if empty.any():
        reply[empty] = 0
        bestpay[empty] = 0.0
    return reply, bestpay


def sample_belief_worlds(
    belief: np.ndarray,
    state: PublicState,
    n_worlds: int,
    rng: np.random.Generator,
    max_retries: int = 64,
) -> np.ndarray:
    """Sample n_worlds hidden-enemy type assignments from the marginal belief.

    Returns int64 [n_worlds, K] aligned with state.hidden_cells (POV row-major,
    the ordering expected by pystratego.util.assign_opponent_hidden_pieces).
    Every sample satisfies the exact unknown_piece_counts histogram and the
    hard "moved => not FLAG/BOMB" constraint.
    """
    hc = state.hidden_cells
    k = int(hc.size)
    n = int(n_worlds)
    if k == 0:
        return np.zeros((n, 0), dtype=np.int64)
    b = np.asarray(belief, dtype=np.float64)[hc].copy()
    b = np.maximum(b, 0.0)
    moved = state.moved_opp[hc].astype(bool)
    b[moved, FLAG] = 0.0
    b[moved, BOMB] = 0.0
    # rows with all-zero belief -> uniform over remaining possibilities (safety)
    rs = b.sum(axis=1, keepdims=True)
    badrow = rs[:, 0] <= 0
    if badrow.any():
        b[badrow] = 1.0
        b[badrow & moved] = 1.0
        b[badrow & moved, FLAG] = 0.0
        b[badrow & moved, BOMB] = 0.0
        rs = b.sum(axis=1, keepdims=True)
    b /= rs
    counts = np.maximum(np.asarray(state.unknown_counts, dtype=np.int64).reshape(-1).copy(), 0)
    if counts.size != N_TYPES:
        raise ValueError("state.unknown_counts must have length 12")
    if int(counts.sum()) != k:
        # be robust: rescale if the state is slightly inconsistent (should not happen)
        counts = np.maximum(counts, 0)
        counts = np.floor(counts * (k / max(int(counts.sum()), 1))).astype(np.int64)
        counts[:k - int(counts.sum())] += 1
    out = np.zeros((n, k), dtype=np.int64)
    for i in range(n):
        done = False
        for _ in range(max_retries):
            rem = counts.copy()
            assign = np.full(k, -1, dtype=np.int64)
            order = rng.permutation(k)
            ok = True
            for j in order:
                p = b[j].copy()
                p[rem <= 0] = 0.0
                s = p.sum()
                if s <= 0.0:
                    # allowed remainder only (moved cells never take FLAG/BOMB)
                    p = (rem > 0).astype(np.float64)
                    if moved[j]:
                        p[FLAG] = 0.0
                        p[BOMB] = 0.0
                    s = p.sum()
                    if s <= 0.0:
                        ok = False
                        break
                t = int(rng.choice(N_TYPES, p=p / s))
                assign[j] = t
                rem[t] -= 1
            if ok and int(rem.sum()) == 0 and bool((rem >= 0).all()):
                out[i] = assign
                done = True
                break
        if not done:
            out[i] = _greedy_valid_assignment(b, counts, moved)
    return out


def _greedy_valid_assignment(
    b: np.ndarray, counts: np.ndarray, moved: np.ndarray
) -> np.ndarray:
    """Deterministic fallback: assign by marginal, then repair to exact counts."""
    k = b.shape[0]
    assign = np.argmax(b, axis=1).astype(np.int64)
    # Repair counts by moving cells from over-represented types to missing ones.
    for _ in range(1000):
        cur = np.bincount(assign, minlength=N_TYPES)
        over = [t for t in range(N_TYPES) if cur[t] > counts[t]]
        under = [t for t in range(N_TYPES) if cur[t] < counts[t]]
        if not over and not under:
            break
        changed = False
        for t_over in over:
            cells = np.flatnonzero(assign == t_over)
            for c in cells:
                for t_under in under:
                    if cur[t_under] < counts[t_under] and not (moved[c] and t_under in (FLAG, BOMB)):
                        assign[c] = t_under
                        cur[t_over] -= 1
                        cur[t_under] += 1
                        changed = True
                        break
                if changed:
                    break
            if changed:
                break
        if not changed:
            break
    return assign


def build_onehot_assignments(types: np.ndarray, n_cells: int = 40) -> np.ndarray:
    """[N,K] sampled types -> uint8 one-hot [N,40,14] for assign_opponent_hidden_pieces."""
    t = np.asarray(types, dtype=np.int64)
    if t.ndim == 1:
        t = t[None, :]
    n, k = t.shape
    if k > n_cells:
        raise ValueError(f"too many hidden cells ({k}) for {n_cells}-row one-hot")
    oh = np.zeros((n, n_cells, 14), dtype=np.uint8)
    if k:
        rows = np.arange(n)[:, None]
        cols = np.arange(k)[None, :]
        oh[rows, cols, t] = 1
    return oh


# ---------------------------------------------------------------------------
# SearchAgent
# ---------------------------------------------------------------------------
class SearchAgent(HeuristicAgent):
    """HeuristicAgent + PIMC 2-ply reply lookahead (phase-2 prototype).

    Parameters (search-specific)
    ----------------------------
    n_worlds : int, default 16
        Number of sampled hidden worlds; each top-K candidate is evaluated in
        every world (aux env has top_k * n_worlds envs).
    top_k : int, default 8
        Number of v1-top-scored candidate actions to expand.  All other
        actions keep their v1 score and cannot be chosen by the search.
    search_weight : float, default 1.0
        final = v1_score + search_weight * (mean_w leaf_util - mat_ev).
        weight=1: replace the 1-ply material EV by the 2-ply MC leaf value;
        weight=0: exactly the v1 argmax.
    terminal_value : float, default 100.0
        Material-units value used for a terminal win/loss inside the search;
        the default matches DEFAULT_MATERIAL[FLAG] = 100 so the search stays on
        the same scale as the v1 material term.
    search : bool, default True
        Set False to get exactly the v1 argmax (useful for A/B and tests).
    fallback_on_error : bool, default True
        If anything in the search machinery fails, fall back to the v1 choice
        and record the error in last_diagnostics instead of crashing the arena.

    All other keyword arguments are forwarded to HeuristicAgent (mode, seed,
    weights, values, arrangement_path, arrangement_side, temperature, name...).
    """

    def __init__(
        self,
        mode: str = "generic",
        seed: int = 0,
        *,
        n_worlds: int = 16,
        top_k: int = 8,
        search_weight: float = 1.0,
        terminal_value: float = 100.0,
        search: bool = True,
        fallback_on_error: bool = True,
        name: Optional[str] = None,
        **kwargs: Any,
    ):
        if mode not in ("generic", "openbook", "oracle"):
            raise ValueError(f"unknown mode {mode!r}")
        if int(n_worlds) < 1:
            raise ValueError("n_worlds must be >= 1")
        if int(top_k) < 1:
            raise ValueError("top_k must be >= 1")
        super().__init__(
            mode=mode,
            seed=seed,
            name=name or f"llm_search_{mode}",
            **kwargs,
        )
        self.n_worlds = int(n_worlds)
        self.top_k = int(top_k)
        self.search_weight = float(search_weight)
        self.terminal_value = float(terminal_value)
        self.search_enabled = bool(search)
        self.fallback_on_error = bool(fallback_on_error)
        self._aux = None
        self._aux_n = None
        self.last_search_info: list[dict] = []
        self._world_rng = np.random.default_rng(int(seed) + 9173)

    # ------------------------------------------------------------------ aux
    def _ensure_aux(self, n_envs: int):
        """Lazily create a sibling Stratego env with n_envs worlds."""
        if self._aux is not None and self._aux_n == int(n_envs):
            return self._aux
        from study.arena import make_eval_env  # local import: avoids cycles / GPU import at module load
        self._aux = make_eval_env(int(n_envs))
        self._aux_n = int(n_envs)
        return self._aux

    def reset(self, env: Any = None) -> None:
        """Per-episode reset: base bookkeeping + re-seed the world RNG."""
        super().reset(env)
        self._world_rng = np.random.default_rng(int(self.seed) + 9173 * int(self._episode))
        self.last_search_info = []

    # ------------------------------------------------------- world sampling
    def _sample_worlds(self, state: PublicState, belief: np.ndarray, n: int) -> np.ndarray:
        """[n, K] hidden-enemy type assignment (POV row-major hidden_cells order)."""
        if self.mode == "openbook" and self._candidate_pools is not None:
            idx = self._pool_index(state)
            cand = self._candidate_pools[idx]
            keep, _ = filter_openbook_candidates(cand, state)
            n_kept = int(keep.sum())
            if n_kept > 0:
                hc = state.hidden_cells
                arr_idx = 99 - state.piece_ids[hc].astype(np.int64)
                if arr_idx.size == 0:
                    return np.zeros((n, 0), dtype=np.int64)
                if int(arr_idx.min()) >= 0 and int(arr_idx.max()) < cand.shape[1]:
                    rows = np.flatnonzero(keep)
                    sel = rows[self._world_rng.integers(0, n_kept, size=n)]
                    return cand[sel][:, arr_idx].astype(np.int64)
        return sample_belief_worlds(belief, state, n, self._world_rng)

    # ------------------------------------------------------------- main API
    def act(self, env: Any) -> Any:
        """Return one legal action per env: torch.int32 [num_envs] (or numpy)."""
        t_act = time.perf_counter()
        states, legal, player = states_from_env(env)
        b = len(states)
        truths = None
        if self.mode == "oracle":
            truths = self._read_oracle_truth(env, player, b)

        snap = None
        if self.search_enabled and b >= 1:
            snap = env.snapshot_state(int(env.current_step))

        choices = np.zeros(b, dtype=np.int64)
        diags: list[dict] = []
        for i in range(b):
            st = states[i]
            truth = None if truths is None else truths[i]
            belief, source, extra = self._belief_for_state(st, truth)
            acts = np.flatnonzero(legal[i])
            d: dict = {"env": i, "player": int(player), "belief": source,
                       "n_actions": int(acts.size)}
            d.update(extra)
            if acts.size == 0:
                choices[i] = 0
                d["chosen"] = 0
                diags.append(d)
                continue
            vals = effective_values(st, self.values)
            base = score_legal_actions(st, belief, acts, vals, self.weights)
            if not self.search_enabled or acts.size <= 1:
                j = int(np.argmax(base))
                choices[i] = int(acts[j])
                d["chosen"] = int(acts[j])
                d["chosen_score"] = float(base[j])
                d["search"] = {"enabled": False}
                diags.append(d)
                continue
            try:
                snapshot1 = snap if b == 1 else snap.slice(i, i + 1)
                choice, info = self._search_choice(st, belief, acts, vals, base,
                                                   int(player), snapshot1)
            except Exception as exc:  # noqa: BLE001 - never kill the arena
                if not self.fallback_on_error:
                    raise
                j = int(np.argmax(base))
                choice = int(acts[j])
                info = {"enabled": True, "error": f"{type(exc).__name__}: {exc}",
                        "fallback": True}
            choices[i] = int(choice)
            d["chosen"] = int(choice)
            d["search"] = info
            if "final" in info:
                k = int(info["chosen_idx"])
                d["chosen_score"] = float(info["final"][k])
                d["chosen_base"] = float(info["base"][k])
            diags.append(d)

        self.last_diagnostics = diags
        self.last_search_info = [dd.get("search", {}) for dd in diags]
        return _actions_to_tensor(choices, env)

    # ------------------------------------------------------- search for one
    def _search_choice(self, state: PublicState, belief: np.ndarray,
                       acts: np.ndarray, vals: np.ndarray, base: np.ndarray,
                       player: int, snapshot1: Any):
        t0 = time.perf_counter()
        n = int(self.n_worlds)
        k_top = int(min(self.top_k, acts.size))
        order = np.argsort(-base, kind="stable")[:k_top]
        cand = acts[order].astype(np.int64)
        if k_top <= 1:
            return int(cand[0]), {"enabled": True, "k": k_top, "n_worlds": n,
                                  "final": [float(base[order[0]])], "base": [float(base[order[0]])],
                                  "chosen_idx": 0, "changed": False}

        # ---- 1. sample hidden worlds & build the tiled env state ----------
        types = self._sample_worlds(state, belief, n)          # [n, K_hidden]
        k_hidden = int(state.hidden_cells.size)
        e = k_top * n
        oh = build_onehot_assignments(types, 40)
        if torch is None:
            raise RuntimeError("torch is required for SearchAgent.act")
        device = snapshot1.boards.device
        oh_t = torch.from_numpy(oh).to(device=device)
        from pyengine.utils import get_pystratego  # loads the compiled extension
        pystratego = get_pystratego()
        worlds = pystratego.util.assign_opponent_hidden_pieces(snapshot1.clone(), oh_t)
        worlds.tile(k_top)                                     # blocks of n: k*n + w
        aux = self._ensure_aux(e)
        aux.change_reset_behavior_to_env_state(worlds)
        aux.reset()

        # root material (ours - theirs) under the SAME material table the v1
        # heuristic used for this state (effective_values).
        own_cells = state.own >= 0
        root_mat = float(vals[state.own[own_cells]].sum())
        vis_cells = state.opp_vis >= 0
        root_mat -= float(vals[state.opp_vis[vis_cells]].sum())
        if types.size:
            # every sampled world has the same hidden-type multiset, so the
            # material total is identical across worlds (use the per-world mean)
            root_mat -= float(vals[np.clip(types, 0, N_TYPES - 1)].sum(axis=1).mean())
        sign = 1.0 if int(player) == 0 else -1.0

        # ---- 2. apply candidate actions to all (candidate, world) pairs ---
        our_actions = np.repeat(cand.astype(np.int32), n)     # [k*n]
        aux.apply_actions(torch.from_numpy(our_actions).to(device=device))
        term1 = _as_numpy(aux.current_is_terminal).astype(bool).reshape(e)
        rw1 = _as_numpy(aux.current_reward_pl0).astype(np.float64).reshape(e)
        term1_val = sign * rw1 * self.terminal_value
        # material after our action in the sampled world (needed both for the
        # 1-ply reference value and to pick the opponent reply)
        boards1 = aux.snapshot_state(int(aux.current_step)).boards
        types_abs1, colors1 = decode_world_board_types(boards1)
        mat_after_ours = material_diff_from_world(types_abs1, colors1, int(player), vals)

        # ---- 3. opponent best immediate material reply -------------------
        nonterm = ~term1
        n_nonterm = int(nonterm.sum())
        bestpay = np.zeros(e, dtype=np.float64)
        reply = np.zeros(e, dtype=np.int64)
        term2 = np.zeros(e, dtype=bool)
        rw2 = np.zeros(e, dtype=np.float64)
        mat_after_reply = np.full(e, np.nan, dtype=np.float64)
        if n_nonterm > 0:
            mask2 = _as_numpy(aux.current_legal_action_mask).astype(bool)
            opp_player = 1 - int(player)
            types_opp = types_abs1 if opp_player == 0 else types_abs1[:, ::-1]
            reply, bestpay = choose_material_reply(
                types_opp, mask2, values=vals,
                terminal_value=self.terminal_value,
            )
            # terminal rows only have action 0 legal; choose_material_reply picks it
            aux.apply_actions(torch.from_numpy(reply.astype(np.int32)).to(device=device))
            term2 = _as_numpy(aux.current_is_terminal).astype(bool).reshape(e)
            rw2 = _as_numpy(aux.current_reward_pl0).astype(np.float64).reshape(e)
            boards2 = aux.snapshot_state(int(aux.current_step)).boards
            types_abs2, colors2 = decode_world_board_types(boards2)
            mat_after_reply = material_diff_from_world(types_abs2, colors2, int(player), vals)
            # NOTE: for rows already terminal after OUR move the aux env may have
            # auto-reset them on this apply (terminated_since >= 2 and to_play back
            # to the snapshot player), so term2/rw2/mat_after_reply are not valid
            # there; those rows keep the terminal value recorded from term1.

        # ---- 4. 2-ply correction: leaf_util - 1-ply immediate util -------
        # immediate_util = value of our candidate action alone (terminal value
        # if it already ended the game, else material change vs root).
        immediate_util = np.where(term1, term1_val, mat_after_ours - root_mat)
        leaf_util = immediate_util.copy()
        if n_nonterm > 0:
            t2 = term2 & nonterm
            leaf_util = np.where(t2, sign * rw2 * self.terminal_value,
                                 np.where(nonterm, mat_after_reply - root_mat, leaf_util))
        # 1-ply analytic material expectation (same score component the v1
        # score used) - lower variance than the noisy MC immediate_util mean.
        w_mat = {k: 0.0 for k in self.weights}
        w_mat["material"] = 1.0
        mat_ev = score_legal_actions(state, belief, acts, vals, w_mat)[order]
        mean_leaf = leaf_util.reshape(k_top, n).mean(axis=1)
        mean_imm = immediate_util.reshape(k_top, n).mean(axis=1)
        # search_weight=1: replace the 1-ply material term with the 2-ply
        # MC leaf value; the rest of the v1 score (positional terms) stays.
        # search_weight=0: exactly the v1 score.
        mean_corr = mean_leaf - mat_ev
        final = base[order] + self.search_weight * mean_corr
        j = int(np.argmax(final))
        chosen = int(cand[j])
        elapsed = time.perf_counter() - t0
        info = {
            "enabled": True,
            "k": int(k_top),
            "n_worlds": int(n),
            "candidates": cand.tolist(),
            "base": [float(x) for x in base[order]],
            "mat_ev": [float(x) for x in mat_ev],
            "immediate_delta": [float(x) for x in mean_imm],
            "leaf_delta": [float(x) for x in mean_leaf],
            "search_delta": [float(x) for x in mean_corr],
            "final": [float(x) for x in final],
            "chosen_idx": j,
            "chosen": chosen,
            "changed": bool(j != 0),
            "elapsed_sec": float(elapsed),
            "n_terminal_after_ours": int(term1.sum()),
            "term1_rewards": [float(x) for x in (sign * rw1)[term1]],
            "n_terminal_after_reply": int((term2 & nonterm).sum()),
            "term2_rewards": [float(x) for x in (sign * rw2)[term2 & nonterm]],
            "mean_reply_gain": float(np.mean(bestpay[nonterm])) if n_nonterm else 0.0,
            "root_mat": root_mat,
        }
        return chosen, info

    def __repr__(self) -> str:
        return (f"SearchAgent(mode={self.mode!r}, n_worlds={self.n_worlds}, "
                f"top_k={self.top_k}, search_weight={self.search_weight}, "
                f"term={self.terminal_value}, seed={self.seed})")
