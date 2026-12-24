"""Replay frozen games and record Ataraxos value-head trajectories.

Diagnostic only.  We replay each recorded action sequence (no agent decisions),
and at every challenger decision query the official move network's value head
from the challenger's information state.  We also query the opponent's value
*after* the challenger's recorded action using the true state (Oracle-value
diagnostic, because the opponent's infostate contains hidden types).

Output: JSONL with one row per challenger decision:
  game_id, agent, outcome, ply, our_value, their_value_after_action,
  value_delta, material_diff, our_top2, their_top2
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path:
    sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))

import numpy as np
import torch

from study.arena import make_eval_env, EMA_POLICY_PATH
from study.agents.search_v2 import decode_world_board_types, material_diff_from_world
from study.agents.heuristic import (GENERAL, MARSHAL, N_TYPES, decode_action, states_from_env,
                                    FLAG, BOMB, DEFAULT_MATERIAL)
from pyengine.utils import eval_mode
from pyengine.utils.loading import load_rl_model


def value_probs(model, env):
    with torch.inference_mode(), eval_mode(model):
        _, v = model.forward_main(
            env.current_infostate_tensor, env.current_piece_ids,
            env.current_legal_action_mask,
        )
    p = torch.exp(v.to(torch.float32)).detach().cpu().numpy()[0]
    return p  # [lose, tie, win] for player to move


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-games", type=int, default=0)
    ap.add_argument("--every", type=int, default=1)
    args = ap.parse_args()

    model, _ = load_rl_model(str(EMA_POLICY_PATH))
    env = make_eval_env(1)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    games = 0
    with out.open("w", encoding="utf-8") as fout:
        for rf in args.results:
            for line in open(rf, encoding="utf-8"):
                if not line.strip():
                    continue
                rec = json.loads(line)
                if rec.get("error"):
                    continue
                games += 1
                if args.max_games and games > args.max_games:
                    break
                c = int(rec["challenger_color"])
                env.change_reset_behavior_to_random_initial_arrangement(
                    [[rec["p0_setup"]], [rec["p1_setup"]]]
                )
                env.reset()
                top2 = {GENERAL, MARSHAL}
                game_rows = []
                for i, a in enumerate(rec["actions"]):
                    acting = int(env.current_player)
                    pre = None
                    if acting == c:
                        p = value_probs(model, env)
                        our_value = 0.5 * p[1] + p[2]
                        states, _legal, _player = states_from_env(env)
                        st = states[0]
                        src, dst = decode_action(int(a))
                        attacker = int(st.own[src])
                        target_hidden = bool(st.opp_hidden[dst])
                        target_type = int(st.opp_vis[dst])
                        # truth board: used only for diagnostic material / hidden truth
                        snap = env.snapshot_state(int(env.current_step))
                        types, colors = decode_world_board_types(snap.boards)
                        truth_pov = types[0]  # absolute POV; never flip for color 1
                        if target_type < 0 and target_hidden:
                            target_type = int(truth_pov[dst])
                        is_attack = bool(target_hidden or (st.opp_vis[dst] >= 0))
                        mat = material_diff_from_world(types, colors, c, DEFAULT_MATERIAL)
                        our_top2 = int(((colors[0] == (1 if c == 0 else 2)) &
                                        np.isin(types[0], list(top2))).sum())
                        their_top2 = int(((colors[0] == (2 if c == 0 else 1)) &
                                          np.isin(types[0], list(top2))).sum())
                        pre = {
                            "game_id": rec["game_id"], "agent": rec.get("agent"),
                            "outcome": rec["outcome"], "ply": i,
                            "our_value": float(our_value),
                            "material_diff": float(mat),
                            "our_top2": our_top2, "their_top2": their_top2,
                            "action": int(a), "attacker_type": attacker,
                            "target_type": int(target_type),
                            "target_hidden": target_hidden,
                            "is_attack": is_attack,
                        }
                    env.apply_actions(torch.tensor([a], dtype=torch.int32, device=env.device))
                    if pre is not None:
                        if not bool(env.current_is_terminal[0].item()):
                            p2 = value_probs(model, env)
                            their_value = 0.5 * p2[1] + p2[2]
                            our_after = 1.0 - their_value
                        else:
                            sign = 1.0 if c == 0 else -1.0
                            our_after = 0.5 + 0.5 * sign * float(
                                env.current_reward_pl0[0].item())
                        pre["our_value_after"] = float(our_after)
                        pre["value_delta"] = float(our_after - pre["our_value"])
                        game_rows.append(pre)
                if game_rows:
                    # value at the next challenger decision, or the terminal score
                    for k in range(len(game_rows) - 1):
                        game_rows[k]["our_value_next"] = game_rows[k + 1]["our_value"]
                    game_rows[-1]["our_value_next"] = float(
                        0.5 + 0.5 * float(rec["outcome"]))
                    for row in game_rows:
                        row["value_delta_next"] = float(
                            row["our_value_next"] - row["our_value_after"])
                        fout.write(json.dumps(row, ensure_ascii=False) + "\n")
                        rows += 1
                if args.max_games and games >= args.max_games:
                    break
            if args.max_games and games >= args.max_games:
                break
    print(f"games={games} rows={rows} -> {out}")


if __name__ == "__main__":
    main()
