"""Introspection helper for the official Ataraxos Stratego environment.
Run after building pystratego:  PYTHONPATH=repos/ataraxos python study/inspect_env.py
"""
from __future__ import annotations
import sys, torch
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))
from study.arena import make_eval_env, AtaraxosPolicyAgent, arr_pool
from pyengine.utils import get_pystratego, set_seed_everywhere
from pyengine.utils.init_helpers import CHAR_TO_VAL, VAL_TO_CHAR

pystratego = get_pystratego()
print("pystratego loaded; NUM_ACTIONS", pystratego.NUM_ACTIONS, "NUM_CHANNELS", pystratego.NUM_BOARD_STATE_CHANNELS)

env = make_eval_env(1)
print("env device", env.device, "num_envs", env.num_envs, "obs shape", tuple(env.obs_shape), "action_dim", env.action_dim)
print("env conf: full_info", env.full_info, "max_num_moves", env.conf.max_num_moves, "move_memory", env.conf.move_memory,
      "two_square", env.conf.two_square_rule, "chasing", env.conf.continuous_chasing_rule,
      "max_between_attacks", env.conf.max_num_moves_between_attacks)

pool = arr_pool()
set_seed_everywhere(0)
env.change_reset_behavior_to_random_initial_arrangement([[pool[0]], [pool[1]]])
env.reset()
print("after reset: current_player", env.current_player, "num_moves", env.current_num_moves.tolist(), "terminal", env.current_is_terminal.tolist())
print("board_strs[0] raw:", env.current_board_strs[0][:80], "...")
print(env.current_board_strs_pretty[0])
print("zero board pretty:", env.current_board_strs_pretty[0][:200])
print("piece_ids shape", tuple(env.current_piece_ids.shape), "sample", env.current_piece_ids[0].flatten()[:20].tolist())
print("infostate shape", tuple(env.current_infostate_tensor.shape))
print("unknown_piece_counts", env.current_unknown_piece_counts.tolist())
print("unknown_piece_has_moved shape", tuple(env.current_unknown_piece_has_moved.shape), env.current_unknown_piece_has_moved[0].tolist())
print("unknown_piece_position_onehot shape", tuple(env.current_unknown_piece_position_onehot.shape))
print("piece_type_onehot shape", tuple(env.current_piece_type_onehot.shape), "sum", env.current_piece_type_onehot.sum().item())
print("is_unknown_piece shape", tuple(env.current_is_unknown_piece.shape), "sum", env.current_is_unknown_piece.sum().item())
print("legal count", env.current_legal_action_mask.sum().item(), "shape", tuple(env.current_legal_action_mask.shape))

# Decode first 10 legal actions from the acting player viewpoint.
mask = env.current_legal_action_mask[0]
acts = torch.nonzero(mask, as_tuple=False).squeeze(-1).to(torch.int32)
print("first legal action ids", acts[:10].tolist())
coords = pystratego.util.actions_to_abs_coordinates(acts[:10].cpu(), env.current_player)
bs = env.current_board_strs[0][::2]
for aid, (s, d) in zip(acts[:10].tolist(), coords):
    print(f"  action {aid}: ({s//10},{s%10})->({d//10},{d%10}) board {bs[s]!r}->{bs[d]!r}")

# Inspect a step chosen by greedy policy and info channel semantics.
agent = AtaraxosPolicyAgent()
print("model type", type(agent.model), "arrangements lens", [len(x) for x in agent.arrangements])
for i in range(2):
    a = agent.act(env)
    print("model action", a.tolist(), "legal", bool(env.current_legal_action_mask[0, int(a.item())].item()))
    env.apply_actions(a)
    print(" after action: player", env.current_player, "moves", env.current_num_moves.tolist(), "terminal", env.current_is_terminal.tolist())
print("max cuda allocated MB", torch.cuda.max_memory_allocated()/2**20)

# Info channel summary: check own type channel argmax against our arrangement board (only own side).
inf = env.current_infostate_tensor[0].detach().cpu().float()
print("own-type sum per cell max/min", inf[:12].sum(0).max().item(), inf[:12].sum(0).min().item())
print("top channels at a nonempty cell:")
bs2 = env.current_board_strs[0][::2]
for c in range(100):
    if bs2[c] not in "a_":
        print(" cell", c, bs2[c], "own argmax", int(inf[:12,c//10,c%10].argmax()), "sum", float(inf[:12,c//10,c%10].sum()))
        break
print("channel names 0-12", env.INFOSTATE_CHANNEL_DESCRIPTION[:13])
print("done")