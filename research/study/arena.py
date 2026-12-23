"""Evaluation arena for the local Ataraxos / LLM-authored Stratego study.

This module intentionally keeps the *referee* (env) and the *agents* separate.
Generic LLM-authored agents receive only the official information-state fields
exposed by the env; only explicitly-labelled oracle experiments may read hidden
types.  See study/README.md for the protocol.
"""

from __future__ import annotations

import json
import math
import pickle
import random
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, Sequence

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT / "repos" / "ataraxos"
for _p in (str(ROOT), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from pyengine.core.env import Stratego  # noqa: E402
from pyengine.utils import eval_mode, set_seed_everywhere, get_pystratego  # noqa: E402
from pyengine.utils.loading import load_env, load_rl_model  # noqa: E402

PRETRAINED_DIR = REPO / "pretrained" / "final_run"
EMA_POLICY_PATH = PRETRAINED_DIR / "model42400.pthm"
CURRENT_POLICY_PATH = PRETRAINED_DIR / "model42400.pthw"
EMA_ARRANGEMENTS_PATH = PRETRAINED_DIR / "ema_arrangements42400.pkl"
DEFAULT_MAX_MOVES = 4000
DEFAULT_MAX_MOVES_BETWEEN_ATTACKS = 200
DEFAULT_MOVE_MEMORY = 86


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------

def arr_pool(path: Path | str = EMA_ARRANGEMENTS_PATH) -> list[str]:
    """Return the 1000-setup pool used for evaluation (EMA setup pool)."""
    with open(path, "rb") as f:
        obj = pickle.load(f)
    if isinstance(obj, (tuple, list)) and len(obj) == 2:
        a, b = list(obj[0]), list(obj[1])
        if a == b:
            return list(a)
        # both sides use same distribution; union is documented in the report
        return list(dict.fromkeys(a + b))
    return list(obj)


def make_pairs(n_pairs: int, seed: int = 20261223, pool: Optional[Sequence[str]] = None) -> list[dict]:
    """Deterministically sample duplicate pairs (a, b) without replacement.

    Pair semantics:
      game A: challenger is player 0 and uses arrangement a; opponent is player 1 and uses b.
      game B: challenger is player 1 and uses arrangement a; opponent is player 0 and uses b.
    Thus each player keeps its own initial setup but colors are swapped across the pair.
    """
    if pool is None:
        pool = arr_pool()
    if 2 * n_pairs > len(pool):
        raise ValueError(f"need {2*n_pairs} distinct arrangements, pool has {len(pool)}")
    rng = random.Random(seed)
    perm = rng.sample(range(len(pool)), 2 * n_pairs)
    pairs = []
    for i in range(n_pairs):
        a, b = pool[perm[2 * i]], pool[perm[2 * i + 1]]
        pairs.append({"pair_id": i, "arr_challenger": a, "arr_opponent": b})
    return pairs


# ---------------------------------------------------------------------------
# Built-in Ataraxos policy wrapper (official pretrained network)
# ---------------------------------------------------------------------------

class AtaraxosPolicyAgent:
    """Blue-print (move-network-only) Ataraxos policy from the official repo.

    We load the EMA weights `model42400.pthm` (the paper says EMA weights were
    used for evaluation).  This is the policy network only, *not* the full
    Ataraxos system (which also needs the unreleased 57.1M belief network and
    expensive test-time search).  Sampling from the policy is the official
    eval behaviour (`TransformerRL.forward` samples a Categorical action).
    """

    def __init__(
        self,
        model_path: str | Path = EMA_POLICY_PATH,
        deterministic: bool = False,
        name: Optional[str] = None,
    ):
        self.model_path = Path(model_path)
        self.model, self.arrangements = load_rl_model(str(self.model_path))
        self.deterministic = deterministic
        self.name = name or ("ataraxos_ema_policy_greedy" if deterministic else "ataraxos_ema_policy")

    @torch.inference_mode()
    def act(self, env: Stratego) -> torch.Tensor:
        with eval_mode(self.model):
            logits, value = self.model.forward_main(
                env.current_infostate_tensor,
                env.current_piece_ids,
                env.current_legal_action_mask,
            )
            if self.deterministic:
                actions = logits.argmax(dim=-1)
            else:
                actions = torch.distributions.Categorical(logits=logits).sample()
        return actions.to(torch.int32)


# ---------------------------------------------------------------------------
# Record and game loop
# ---------------------------------------------------------------------------

@dataclass
class GameRecord:
    run_id: str
    agent: str
    opponent: str
    pair_id: int
    game_id: str
    challenger_color: int
    outcome: int  # challenger perspective: +1 win, 0 draw, -1 loss
    reward_pl0: float
    plies: int
    termination: str
    duration_sec: float
    think_sec: float
    setup_challenger: str
    setup_opponent: str
    p0_setup: str
    p1_setup: str
    seed: int
    actions: list[int]
    error: Optional[str] = None


def _maybe_hook(agent: Any, hook: str, *args, **kwargs) -> None:
    fn = getattr(agent, hook, None)
    if callable(fn):
        fn(*args, **kwargs)


def _termination_name(env: Stratego) -> str:
    flags = env.current_termination_reason
    names = ["flag_capture", "wipe_out", "battle_timeout", "gamelen_timeout", "kamikaze"]
    # termination_reason returns (newly, gamelen, battle, kamikaze, flag, wipeout)
    vals = [bool(x[0].item()) if hasattr(x, "__len__") else bool(x) for x in flags]
    if len(vals) >= 6:
        newly, gl, bt, ka, fc, wo = vals[:6]
        if fc: return "flag_capture"
        if wo: return "wipe_out"
        if bt: return "battle_timeout"
        if gl: return "gamelen_timeout"
        if ka: return "kamikaze"
    return "unknown"


def play_game(
    env: Stratego,
    agent_p0: Any,
    agent_p1: Any,
    p0_setup: str,
    p1_setup: str,
    *,
    challenger_color: int,
    agent_name: str,
    opponent_name: str,
    pair_id: int,
    game_id: str,
    seed: int,
    run_id: str = "pilot",
    max_steps: int = DEFAULT_MAX_MOVES + 20,
    raise_on_illegal: bool = True,
) -> GameRecord:
    """Play one complete game from an exact arrangement and return a record.

    This is the sequential, auditable path (batch size 1).  It sets reset
    behaviour with lists of length 1 so the exact setup strings are used.
    """
    if env.num_envs != 1:
        raise ValueError("play_game expects env.num_envs == 1")
    if challenger_color == 0:
        setup_challenger, setup_opponent = p0_setup, p1_setup
    else:
        setup_challenger, setup_opponent = p1_setup, p0_setup

    t0 = time.perf_counter()
    env.change_reset_behavior_to_random_initial_arrangement([[p0_setup], [p1_setup]])
    env.reset()
    # Seed after env.reset so model sampling is reproducible for this (pair, color).
    set_seed_everywhere(seed)
    _maybe_hook(agent_p0, "on_episode_start", env)
    _maybe_hook(agent_p1, "on_episode_start", env)
    _maybe_hook(agent_p0, "reset", env)
    _maybe_hook(agent_p1, "reset", env)

    actions: list[int] = []
    think_sec = 0.0
    termination = "max_steps_exceeded"
    try:
        for _ in range(max_steps):
            if bool(env.current_is_terminal[0].item()):
                termination = _termination_name(env)
                break
            acting = int(env.current_player)
            agent = agent_p0 if acting == 0 else agent_p1
            ts = time.perf_counter()
            act = agent.act(env)
            think_sec += time.perf_counter() - ts
            if isinstance(act, torch.Tensor):
                a_t = act.reshape(-1).to(dtype=torch.int32, device=env.device)
            else:
                a_t = torch.as_tensor(act, dtype=torch.int32, device=env.device).reshape(-1)
            if a_t.numel() != 1:
                raise ValueError(f"agent returned {a_t.numel()} actions for one env")
            ai = int(a_t.item())
            if not (0 <= ai < 1800):
                raise ValueError(f"illegal action index {ai}")
            if not bool(env.current_legal_action_mask[0, ai].item()):
                msg = f"agent {getattr(agent, 'name', agent)!r} chose illegal action {ai} at ply {len(actions)}"
                if raise_on_illegal:
                    raise ValueError(msg)
                raise ValueError(msg)
            actions.append(ai)
            env.apply_actions(a_t)
            _maybe_hook(agent_p0, "on_step", env, a_t, acting)
            _maybe_hook(agent_p1, "on_step", env, a_t, acting)
            if bool(env.current_is_newly_terminal[0].item()):
                termination = _termination_name(env)
                break
        else:
            termination = "max_steps_exceeded"
        reward_pl0 = float(env.current_reward_pl0[0].item())
        plies = int(env.current_num_moves[0].item())
    except Exception as e:
        # Return a record with error so caller can surface it without silently losing the game.
        return GameRecord(
            run_id=run_id, agent=agent_name, opponent=opponent_name, pair_id=pair_id,
            game_id=game_id, challenger_color=challenger_color, outcome=-1,
            reward_pl0=float("nan"), plies=len(actions), termination="error",
            duration_sec=time.perf_counter() - t0, think_sec=think_sec,
            setup_challenger=setup_challenger, setup_opponent=setup_opponent,
            p0_setup=p0_setup, p1_setup=p1_setup, seed=seed, actions=actions,
            error=f"{type(e).__name__}: {e}",
        )
    outcome = int(round(reward_pl0 * (1 if challenger_color == 0 else -1)))
    return GameRecord(
        run_id=run_id, agent=agent_name, opponent=opponent_name, pair_id=pair_id,
        game_id=game_id, challenger_color=challenger_color, outcome=outcome,
        reward_pl0=reward_pl0, plies=plies, termination=termination,
        duration_sec=time.perf_counter() - t0, think_sec=think_sec,
        setup_challenger=setup_challenger, setup_opponent=setup_opponent,
        p0_setup=p0_setup, p1_setup=p1_setup, seed=seed, actions=actions,
    )


# ---------------------------------------------------------------------------
# Tournament loop with resume support
# ---------------------------------------------------------------------------

def load_records(path: str | Path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    out = []
    with p.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def append_record(path: str | Path, rec: GameRecord | dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    d = asdict(rec) if isinstance(rec, GameRecord) else dict(rec)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n")


def run_duplicate_pairs(
    env: Stratego,
    challenger,
    opponent,
    pairs: Sequence[dict],
    out_path: str | Path,
    *,
    run_id: str,
    seed_base: int = 0,
    resume: bool = True,
    verbose: bool = True,
    progress_every: int = 1,
    note: Optional[str] = None,
) -> list[dict]:
    """Play both color assignments for each pair and append records to JSONL.

    For pair (arr_challenger=a, arr_opponent=b):
      - game A: challenger=P0 (setup a), opponent=P1 (setup b) -> p0_setup=a, p1_setup=b
      - game B: challenger=P1 (setup a), opponent=P0 (setup b) -> p0_setup=b, p1_setup=a
    """
    out = Path(out_path)
    existing = load_records(out) if resume else []
    done = {int(r["pair_id"]) for r in existing if r.get("error") is None and r.get("termination") != "error"}
    # only skip pairs with both games present
    counts: dict[int, int] = {}
    for r in existing:
        if r.get("error") is None:
            counts[int(r["pair_id"])] = counts.get(int(r["pair_id"]), 0) + 1
    complete = {k for k, v in counts.items() if v >= 2}
    if not resume:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("", encoding="utf-8")
        complete = set()
    records = [r for r in existing if r.get("error") is None]
    for pair in pairs:
        pid = int(pair["pair_id"])
        if pid in complete:
            continue
        a, b = pair["arr_challenger"], pair["arr_opponent"]
        for color in (0, 1):
            # Skip a half-finished pair if the exact game record already exists.
            gid = f"p{pid:04d}_{chr(65+color)}"
            if resume and any(r.get("game_id") == gid and r.get("error") is None for r in existing):
                continue
            if color == 0:
                p0_setup, p1_setup = a, b
                a0, a1 = challenger, opponent
            else:
                p0_setup, p1_setup = b, a
                a0, a1 = opponent, challenger
            # numpy.random.seed requires a uint32; normalize the scenario seed (which is 64-bit).
            seed = int((seed_base + 7919 * pid + 1009 * color + 17) % (2**32 - 1))
            rec = play_game(
                env, a0, a1, p0_setup, p1_setup,
                challenger_color=color, agent_name=getattr(challenger, "name", "challenger"),
                opponent_name=getattr(opponent, "name", "opponent"),
                pair_id=pid, game_id=gid, seed=seed, run_id=run_id,
            )
            append_record(out, rec)
            records.append(asdict(rec))
            if verbose and (len(records) % progress_every == 0):
                print(
                    f"[{run_id}] pair {pid} color {color}: outcome={rec.outcome:+d} "
                    f"plies={rec.plies} term={rec.termination} "
                    f"wall={rec.duration_sec:.1f}s think={rec.think_sec:.1f}s "
                    f"err={rec.error}",
                    flush=True,
                )
            if rec.error:
                raise RuntimeError(f"game failed: {rec.error} (see {out})")
    return records


# ---------------------------------------------------------------------------
# Convenience constructors
# ---------------------------------------------------------------------------

def make_eval_env(num_envs: int = 1) -> Stratego:
    """Create the official classic-Stratego eval env with training-log settings."""
    return load_env(
        str(EMA_POLICY_PATH), num_envs=num_envs, max_num_moves=DEFAULT_MAX_MOVES, quiet=2
    )


def write_manifest(path: str | Path, payload: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    # Tiny CLI for a smoke test: python -m study.arena --pairs 1 --out /tmp/arena_smoke.jsonl
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=1)
    ap.add_argument("--seed", type=int, default=20261223)
    ap.add_argument("--out", type=str, default="experiments/results/smoke_ataraxos_vs_random.jsonl")
    ap.add_argument("--challenger", type=str, default="random")
    args = ap.parse_args()
    class _SmokeRandom:
        name = "random_smoke"
        def act(self, env):
            out = torch.empty(env.num_envs, dtype=torch.int32, device=env.device)
            env.sample_random_legal_action(out)
            return out

    env = make_eval_env(1)
    chal = _SmokeRandom()
    opp = AtaraxosPolicyAgent()
    pairs = make_pairs(args.pairs, args.seed)
    run_duplicate_pairs(env, chal, opp, pairs, args.out, run_id="smoke", resume=False)