"""Replay both sides and record teacher value changes for both actors.

The existing value_trajectory focuses on the challenger's decisions.  For
learning how the opponent wins, we additionally record opponent decisions:
who acted, how much the challenger's teacher value changed, and the
attacker/target diagnostic (truth only for hidden target labels).
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "repos" / "ataraxos"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import numpy as np
import torch
from study.arena import make_eval_env, EMA_POLICY_PATH
from study.agents.heuristic import (GENERAL, MARSHAL, FLAG, BOMB, N_TYPES,
                                    decode_action, states_from_env, DEFAULT_MATERIAL)
from study.agents.search_v2 import material_diff_from_world
from study.agents.search_v2 import decode_world_board_types
from pyengine.utils import eval_mode
from pyengine.utils.loading import load_rl_model


def value_probs(model, env):
    with torch.inference_mode(), eval_mode(model):
        _, v = model.forward_main(env.current_infostate_tensor, env.current_piece_ids,
                                  env.current_legal_action_mask)
    return torch.exp(v.to(torch.float32)).detach().cpu().numpy()[0]


def our_value(p, acting_player, c):
    current = 0.5 * float(p[1]) + float(p[2])
    return current if int(acting_player) == int(c) else 1.0 - current


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-games", type=int, default=0)
    args = ap.parse_args()
    model, _ = load_rl_model(str(EMA_POLICY_PATH))
    env = make_eval_env(1)
    rows = 0; games = 0
    with open(args.out, "w", encoding="utf-8") as fout:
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
                    [[rec["p0_setup"]], [rec["p1_setup"]]])
                env.reset()
                for i, a in enumerate(rec["actions"]):
                    acting = int(env.current_player)
                    p = value_probs(model, env)
                    before = our_value(p, acting, c)
                    states, _legal, _ = states_from_env(env)
                    st = states[0]
                    src, dst = decode_action(int(a))
                    attacker = int(st.own[src])
                    target_hidden = bool(st.opp_hidden[dst])
                    target_type = int(st.opp_vis[dst])
                    snap = env.snapshot_state(int(env.current_step))
                    types, colors = decode_world_board_types(snap.boards)
                    truth = types[0]
                    if target_type < 0 and target_hidden:
                        target_type = int(truth[dst])
                    is_attack = bool(target_hidden or (st.opp_vis[dst] >= 0))
                    mat = material_diff_from_world(types, colors, c, DEFAULT_MATERIAL)
                    our_top2 = int(((colors[0] == (1 if c == 0 else 2)) &
                                    np.isin(types[0], [GENERAL, MARSHAL])).sum())
                    their_top2 = int(((colors[0] == (2 if c == 0 else 1)) &
                                      np.isin(types[0], [GENERAL, MARSHAL])).sum())
                    env.apply_actions(torch.tensor([a], dtype=torch.int32, device=env.device))
                    if bool(env.current_is_terminal[0].item()):
                        sign = 1.0 if c == 0 else -1.0
                        after = 0.5 + 0.5 * sign * float(env.current_reward_pl0[0].item())
                    else:
                        p2 = value_probs(model, env)
                        after = our_value(p2, int(env.current_player), c)
                    row = {
                        "game_id": rec["game_id"], "outcome": int(rec["outcome"]),
                        "termination": rec.get("termination"),
                        "ply": i, "actor": "us" if acting == c else "opp",
                        "our_value_before": float(before), "our_value_after": float(after),
                        "value_delta": float(after - before),
                        "material_diff": float(mat),
                        "our_top2": our_top2, "their_top2": their_top2,
                        "action": int(a), "attacker_type": attacker,
                        "target_type": int(target_type), "target_hidden": target_hidden,
                        "is_attack": is_attack,
                    }
                    fout.write(json.dumps(row, ensure_ascii=False) + "\n"); rows += 1
                if args.max_games and games >= args.max_games:
                    break
            if args.max_games and games >= args.max_games:
                break
    print(f"games={games} rows={rows} -> {args.out}")


if __name__ == "__main__":
    main()
