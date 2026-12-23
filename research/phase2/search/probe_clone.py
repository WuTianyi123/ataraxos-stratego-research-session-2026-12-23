"""Probe: state cloning / snapshot restore feasibility for phase-2 shallow search."""
import sys, time, json
from pathlib import Path
ROOT = Path('/mnt/e/project/双陆棋研究')
sys.path[:0] = [str(ROOT), str(ROOT / 'repos' / 'ataraxos')]

import numpy as np
import torch
from study.arena import make_eval_env, arr_pool
from study.agents.heuristic import (
    HeuristicAgent, states_from_env, estimate_generic_belief,
    state_from_public_planes, _as_numpy,
)
from pyengine.utils import get_pystratego

pystratego = get_pystratego()


def main():
    t0 = time.perf_counter()
    env = make_eval_env(1)
    print(f'[init] make_eval_env: {time.perf_counter()-t0:.2f}s')
    pool = arr_pool()
    env.change_reset_behavior_to_random_initial_arrangement([[pool[0]], [pool[1]]])
    env.reset()
    agent = HeuristicAgent(mode='generic', name='probe')
    for i in range(30):
        a = agent.act(env)
        env.apply_actions(a)
    print('step', env.current_step, 'player', env.current_player, 'num_moves', int(env.current_num_moves[0]))

    step = int(env.current_step)
    t0 = time.perf_counter()
    st = env.snapshot_state(step)
    print(f'[snapshot] {time.perf_counter()-t0:.4f}s')
    print('EnvState attrs:', [a for a in dir(st) if not a.startswith('_')])
    for attr in ('boards', 'zero_boards', 'num_moves', 'num_moves_since_last_attack',
                 'terminated_since', 'has_legal_movement', 'flag_captured',
                 'action_history', 'board_history', 'move_summary_history'):
        v = getattr(st, attr)
        print(' ', attr, tuple(v.shape), v.dtype, v.device)
    print(' to_play', st.to_play, 'num_envs', st.num_envs)
    print(' chase_state?', getattr(st, 'chase_state', None) is not None)

    info0 = env.current_infostate_tensor.clone()
    mask0 = env.current_legal_action_mask.clone()
    pids0 = env.current_piece_ids.clone()
    rw0 = env.current_reward_pl0.clone()
    print('info shape', tuple(info0.shape), 'mask sum', int(mask0.sum()), 'legal', int(mask0[0].sum()))

    # --- restore exact snapshot in same env ---
    t0 = time.perf_counter()
    env.change_reset_behavior_to_env_state(st.clone())
    env.reset()
    t_restore = time.perf_counter() - t0
    print(f'[restore] change_reset_behavior_to_env_state+reset: {t_restore:.4f}s; step now {env.current_step}')
    print(' info equal:', bool(torch.equal(env.current_infostate_tensor, info0)),
          'mask equal:', bool(torch.equal(env.current_legal_action_mask, mask0)),
          'pids equal:', bool(torch.equal(env.current_piece_ids, pids0)))
    print(' current_player', env.current_player, 'num_moves', int(env.current_num_moves[0]),
          'reward', float(env.current_reward_pl0[0].item()), 'was', float(rw0[0].item()))

    # --- state for a candidate action, then restore again ---
    acts = np.flatnonzero(_as_numpy(mask0)[0])
    print('num legal actions', len(acts))
    a0 = int(acts[0])
    t0 = time.perf_counter()
    env.apply_actions(torch.tensor([a0], dtype=torch.int32, device=env.device))
    t_apply = time.perf_counter() - t0
    print(f'[apply] {t_apply:.4f}s; new step {env.current_step}; terminal {bool(env.current_is_terminal[0])}')
    print(' next mask sum', int(env.current_legal_action_mask[0].sum()), 'player', env.current_player)

    env.change_reset_behavior_to_env_state(st.clone()); env.reset()
    print('after restore2: step', env.current_step, 'info equal:', bool(torch.equal(env.current_infostate_tensor, info0)),
          'mask equal:', bool(torch.equal(env.current_legal_action_mask, mask0)))

    # --- hidden-piece assignment test ---
    states, legal, player = states_from_env(env)
    s = states[0]
    belief = estimate_generic_belief(s)
    hc = s.hidden_cells
    print('hidden cells', hc.size, 'unknown counts', s.unknown_counts.tolist(), 'player', player)

    # simple sequential multivariate-hypergeometric sampler from belief (count-constrained)
    rng = np.random.default_rng(0)
    n_worlds = 4
    def sample_worlds(n, belief, state):
        hc = state.hidden_cells
        b = belief[hc].copy()  # [K,12]
        # zero FLAG/BOMB on moved cells
        moved = state.moved_opp[hc]
        b[moved, 10] = 0.0; b[moved, 11] = 0.0
        counts = state.unknown_counts.astype(np.int64).copy()
        out = np.zeros((n, hc.size), dtype=np.int64)
        for i in range(n):
            rem = counts.copy()
            used = np.zeros(hc.size, dtype=bool)
            # sequential sampling: draw cells in random order, pick type ~ belief masked by rem
            order = rng.permutation(hc.size)
            for j in order:
                p = b[j].copy()
                p[rem <= 0] = 0.0
                ssum = p.sum()
                if ssum <= 0:
                    # fallback: pick any available type
                    p = (rem > 0).astype(float)
                    ssum = p.sum()
                p = p / ssum
                t = int(rng.choice(12, p=p))
                out[i, j] = t; rem[t] -= 1
            assert rem.sum() == 0 and (rem >= 0).all(), rem
        return out

    types = sample_worlds(n_worlds, belief, s)
    print('sampled worlds', types.shape, 'counts match:', all((np.bincount(t, minlength=12) == s.unknown_counts).all() for t in types))
    oh = np.zeros((n_worlds, 40, 14), dtype=np.uint8)
    for i in range(n_worlds):
        for j in range(hc.size):
            oh[i, j, types[i, j]] = 1
    oh_t = torch.from_numpy(oh).to('cuda')
    t0 = time.perf_counter()
    ws = pystratego.util.assign_opponent_hidden_pieces(st.clone(), oh_t)
    print(f'[assign] {time.perf_counter()-t0:.4f}s; num_envs {ws.num_envs}, to_play {ws.to_play}')
    print(' ws boards shape', tuple(ws.boards.shape))

    t0 = time.perf_counter()
    env.change_reset_behavior_to_env_state(ws)
    env.reset()
    print(f'[reset worlds] {time.perf_counter()-t0:.4f}s; env.num_envs still {env.num_envs} (! conflict expected)')

    print('DONE')

if __name__ == '__main__':
    main()
