#!/usr/bin/env python3
"""Dynamic information-access (leak) audit for the Stratego study (task-7).

What it does
------------
1. Builds a real official Stratego env (1 env, final.json pair 0 setups).
2. Wraps the env in an attribute-access recorder and calls each agent on REAL
   states (start + after a series of random legal moves, so both players'
   POVs and hidden/visible/possibly-dead pieces are covered).
3. Compares the set of env attributes touched by each mode against the
   documented public whitelist:
       current_infostate_tensor, current_legal_action_mask, current_piece_ids,
       current_unknown_piece_counts, current_player
   generic / openbook / greedy must stay inside this whitelist.
   oracle may additionally use snapshot_state / current_step / env backend.
4. Demonstrates the current_board_strs truth leak: uppercase letters of hidden
   pieces really do equal their true type (read from the oracle truth board),
   and checks that heuristic.parse_board_string_pov refuses to read them.
5. Checks that generic-mode act() does not open any file (sys.addaudithook)
   and works even if arrangement loading is monkeypatched to explode.
6. Checks that zeroing all non-whitelisted infostate channels does not change
   the action chosen by generic/openbook (decision depends only on allowed
   channels).
7. Reports openbook candidate count statistics (n_kept) and belief source.

Output: JSON summary to study/audit_logs/leak_audit.json (+ printed text).

Run inside WSL via study/audit_leak.sh.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "repos" / "ataraxos")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np
import torch

from study.arena import make_eval_env
from study.agents.heuristic import (
    HeuristicAgent,
    parse_board_string_pov,
    CHAR_TO_TYPE,
)
from study.agents.baselines import GreedyAgent, RandomAgent
from study.agents.oracle import OracleAgent, read_truth_board

PUBLIC_FIELDS = {
    "current_infostate_tensor",
    "current_legal_action_mask",
    "current_piece_ids",
    "current_unknown_piece_counts",
    "current_player",
}
RANDOM_FIELDS = PUBLIC_FIELDS | {"sample_random_legal_action", "seed_action_sampler"}
ORACLE_EXTRA = {"current_step", "snapshot_state", "current_state", "env"}

ALLOWED = {
    "heuristic_generic": PUBLIC_FIELDS,
    "heuristic_openbook": PUBLIC_FIELDS,
    "greedy": PUBLIC_FIELDS,
    "random": RANDOM_FIELDS,
    "heuristic_oracle": PUBLIC_FIELDS | ORACLE_EXTRA,
    "oracle_greedy": PUBLIC_FIELDS | ORACLE_EXTRA,
}

# blue letters from stratego_board.h PIECE_ENCODING[2]
BLUE_LETTER_TO_TYPE = {c: i for i, c in enumerate("OPQRSTUVWXYN")}


class AccessTracer:
    """Transparent proxy that records every top-level attribute read."""

    def __init__(self, inner):
        object.__setattr__(self, "_inner", inner)
        object.__setattr__(self, "seen", [])
        object.__setattr__(self, "seen_counts", Counter())

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        self.seen.append(name)
        self.seen_counts[name] += 1
        return getattr(self._inner, name)


class SanitizedEnv(AccessTracer):
    """Same env, but infostate has all channels outside 0..42,120..130 zeroed."""

    def __getattr__(self, name):
        v = AccessTracer.__getattr__(self, name)
        if name == "current_infostate_tensor":
            t = v.clone()
            keep = list(range(0, 43)) + list(range(120, 131))
            mask = torch.zeros(t.shape[1], dtype=torch.bool, device=t.device)
            mask[keep] = True
            t[:, ~mask] = 0
            return t
        return v


def _as_int(out) -> int:
    if torch.is_tensor(out):
        return int(out.reshape(-1)[0].item())
    return int(np.asarray(out).reshape(-1)[0])


def _check_board_str_leak(board: str, truth_type: np.ndarray, truth_color: np.ndarray) -> dict:
    """Verify that uppercase letters in board_strs equal the hidden true types."""
    n_upper = n_mapped = n_type_match = n_color_match = 0
    mismatches = []
    for cell in range(100):
        ch = board[2 * cell]
        if not ch.isupper():
            continue
        n_upper += 1
        if ch in CHAR_TO_TYPE:
            t = CHAR_TO_TYPE[ch]
            want_color = 1  # red
        elif ch in BLUE_LETTER_TO_TYPE:
            t = BLUE_LETTER_TO_TYPE[ch]
            want_color = 2  # blue
        else:
            continue
        n_mapped += 1
        if int(truth_type[cell]) == int(t):
            n_type_match += 1
        else:
            mismatches.append({"cell": cell, "letter": ch, "decoded": int(t),
                               "truth": int(truth_type[cell])})
        if int(truth_color[cell]) == want_color:
            n_color_match += 1
    return {
        "n_uppercase_hidden": n_upper,
        "n_mapped_to_true_type": n_mapped,
        "n_type_match": n_type_match,
        "n_color_match": n_color_match,
        "uppercase_matches_truth": n_upper > 0 and n_upper == n_type_match == n_color_match,
        "mismatch_examples": mismatches[:5],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--moves", type=int, default=30)
    ap.add_argument("--pair", type=int, default=0)
    ap.add_argument("--json-out", default=str(ROOT / "study" / "audit_logs" / "leak_audit.json"))
    args = ap.parse_args(argv)

    t_start = time.time()
    sc = json.loads((ROOT / "experiments" / "scenarios" / "final.json").read_text(encoding="utf-8"))
    pair = sc["pairs"][args.pair]

    env = make_eval_env(1)
    env.change_reset_behavior_to_random_initial_arrangement(
        [[pair["arr_challenger"]], [pair["arr_opponent"]]]
    )
    env.reset()
    print(f"[leak] env ready: num_envs={env.num_envs} step={env.current_step} "
          f"player={env.current_player} obs_shape={tuple(env.obs_shape)}")
    desc = list(env.INFOSTATE_CHANNEL_DESCRIPTION)
    print(f"[leak] channel desc n={len(desc)} ch0={desc[0]!r} ch12={desc[12]!r} "
          f"ch36={desc[36]!r} ch37={desc[37]!r} ch38={desc[38]!r} ch120={desc[120]!r}")

    # --- enumerate truth-leaking surfaces exposed by the live raw env -------
    # (proves what an agent *could* read; the whitelist trace below shows what
    #  the shipped agents actually read.)
    truth_surfaces = {}
    for name in ["current_board_strs", "current_piece_type_onehot",
                 "current_unknown_piece_type_onehot", "current_zero_boards",
                 "current_zero_board_strs", "current_zero_arrangements",
                 "current_unknown_piece_position_onehot", "current_unknown_piece_has_moved"]:
        try:
            v = getattr(env, name)
            info = {"accessible": True, "type": type(v).__name__}
            if hasattr(v, "shape"):
                info["shape"] = [int(x) for x in v.shape]
            elif isinstance(v, (list, tuple)):
                info["len"] = len(v)
            truth_surfaces[name] = info
        except Exception as e:  # noqa: BLE001
            truth_surfaces[name] = {"accessible": False, "error": f"{type(e).__name__}: {e}"}
    try:
        snap = env.snapshot_state(env.current_step)
        truth_surfaces["snapshot_state(step).boards"] = {
            "accessible": True, "shape": [int(x) for x in snap.boards.shape]}
    except Exception as e:  # noqa: BLE001
        truth_surfaces["snapshot_state(step).boards"] = {"accessible": False, "error": str(e)}
    try:
        ia = env.conf.initial_arrangements
        info = {"accessible": ia is not None, "type": type(ia).__name__}
        if ia is not None:
            info["n_sides"] = len(ia)
            info["side_lens"] = [len(x) for x in ia]
            info["matches_p0_setup"] = bool(list(ia[0])[0] == pair["arr_challenger"])
            info["matches_p1_setup"] = bool(list(ia[1])[0] == pair["arr_opponent"])
        truth_surfaces["env.conf.initial_arrangements"] = info
    except Exception as e:  # noqa: BLE001
        truth_surfaces["env.conf.initial_arrangements"] = {"accessible": False, "error": str(e)}
    print(f"[leak] truth surfaces accessible from raw env: {json.dumps(truth_surfaces)[:1500]}")

    # --- board_strs truth leak demo -----------------------------------------
    board = env.current_board_strs[0]
    tb = read_truth_board(env)
    leak = _check_board_str_leak(board, tb.piece_type[0], tb.color[0])
    print(f"[leak] board_strs uppercase leak: {leak}")
    player = int(env.current_player)
    parsed = parse_board_string_pov(board, player)
    upper_pov = [c if player == 0 else 99 - c for c in range(100) if board[2 * c].isupper()]
    parse_ignores_upper = all(int(parsed["visible_type"][c]) == -1 for c in upper_pov) if upper_pov else True
    print(f"[leak] parse_board_string_pov hides all {len(upper_pov)} uppercase hidden cells: {parse_ignores_upper}")

    # --- attribute access tracing over real states ---------------------------
    ag = {
        "heuristic_generic": HeuristicAgent(mode="generic"),
        "heuristic_openbook": HeuristicAgent(mode="openbook"),
        "greedy": GreedyAgent(),
        "random": RandomAgent(),
        "heuristic_oracle": HeuristicAgent(mode="oracle"),
        "oracle_greedy": OracleAgent(),
    }
    access: dict[str, Counter] = {k: Counter() for k in ALLOWED}
    n_illegal = Counter()
    n_states = 0
    rng = np.random.default_rng(1234)

    for _step in range(args.moves + 1):
        for k, agent in ag.items():
            if k != "random":
                try:
                    agent.reset(env)
                except Exception:
                    pass
            tr = AccessTracer(env)
            try:
                out = agent.act(tr)
            except Exception as e:  # noqa: BLE001
                access[k]["__error__"] += 1
                access[k][f"__error__:{type(e).__name__}"] += 1
                print(f"[leak] {k} act raised {type(e).__name__}: {e}")
                continue
            ai = _as_int(out)
            for name, c in tr.seen_counts.items():
                access[k][name] += c
            if not bool(env.current_legal_action_mask[0, ai].item()):
                n_illegal[k] += 1
        n_states += 1
        legal = np.flatnonzero(env.current_legal_action_mask[0].detach().cpu().numpy())
        a = int(rng.choice(legal))
        env.apply_actions(torch.tensor([a], dtype=torch.int32, device=env.device))
        if bool(env.current_is_terminal[0].item()):
            break

    print(f"[leak] traced {n_states} real states ({env.current_step} plies into the game)")
    violations = {}
    for k in ALLOWED:
        bad = sorted(set(access[k]) - ALLOWED[k])
        if bad:
            violations[k] = bad
    print("[leak] access violations (attribute beyond whitelist):", violations)
    for k in ALLOWED:
        print(f"[leak] {k}: fields={sorted(access[k])}")

    # --- generic should not open files during act() -------------------------
    opened = []

    def hook(event, evargs):
        if event == "open":
            opened.append(str(evargs[0]))

    sys.addaudithook(hook)
    g = HeuristicAgent(mode="generic")
    before = len(opened)
    _ = g.act(env)
    opened_during_generic = opened[before:]
    print(f"[leak] files opened by generic act(): {len(opened_during_generic)} {opened_during_generic[:3]}")

    # --- generic works with arrangement loader sabotaged ---------------------
    import study.agents.heuristic as H

    orig_loader = H.load_arrangement_strings
    H.load_arrangement_strings = lambda *a, **kw: (_ for _ in ()).throw(
        AssertionError("generic tried to load arrangement data")
    )
    try:
        g2 = HeuristicAgent(mode="generic")
        _ = g2.act(env)
        generic_no_loader = True
    except Exception as e:  # noqa: BLE001
        generic_no_loader = f"FAILED: {type(e).__name__}: {e}"
    finally:
        H.load_arrangement_strings = orig_loader
    print(f"[leak] generic with sabotaged arrangement loader: {generic_no_loader}")

    # --- sanitized-infostate equivalence ------------------------------------
    sanit_checks = {}
    for mode in ("generic", "openbook"):
        a = HeuristicAgent(mode=mode)
        a0 = _as_int(a.act(env))
        se = SanitizedEnv(env)
        a1 = _as_int(a.act(se))
        sanit_checks[mode] = {"real_action": a0, "sanitized_action": a1, "equal": a0 == a1}
    print(f"[leak] sanitized-infostate equivalence: {sanit_checks}")

    # --- openbook diagnostics the current state ------------------------------
    ob = HeuristicAgent(mode="openbook")
    sources = Counter()
    nk = []
    for _ in range(10):
        if bool(env.current_is_terminal[0].item()):
            break
        ob.act(env)
        d = ob.last_diagnostics[0]
        sources[d["belief"]] += 1
        nk.append(int(d.get("n_kept", -1)))
        legal = np.flatnonzero(env.current_legal_action_mask[0].detach().cpu().numpy())
        env.apply_actions(torch.tensor([int(rng.choice(legal))], dtype=torch.int32, device=env.device))
    print(f"[leak] openbook belief sources over {sum(sources.values())} states: {dict(sources)}; n_kept={nk}")

    result = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "n_states_traced": n_states,
        "n_illegal_actions": dict(n_illegal),
        "public_whitelist": sorted(PUBLIC_FIELDS),
        "access_counts": {k: dict(access[k]) for k in ALLOWED},
        "violations": violations,
        "truth_surfaces_accessible_from_raw_env": truth_surfaces,
        "board_strs_uppercase_leak_demo": leak,
        "parse_board_string_pov_ignores_uppercase": bool(parse_ignores_upper),
        "files_opened_by_generic_act": opened_during_generic,
        "generic_with_sabotaged_arrangement_loader": generic_no_loader,
        "sanitized_infostate_equivalence": sanit_checks,
        "openbook_diagnostics": {"sources": dict(sources), "n_kept": nk},
        "elapsed_sec": round(time.time() - t_start, 1),
    }
    outp = Path(args.json_out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[leak] wrote", outp)

    failed = bool(violations) or bool(n_illegal) or bool(access["heuristic_generic"].get("__error__"))
    failed = failed or not (leak["uppercase_matches_truth"] and parse_ignores_upper)
    failed = failed or not generic_no_loader
    failed = failed or any(not v["equal"] for v in sanit_checks.values())
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
