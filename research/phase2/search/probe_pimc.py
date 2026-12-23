"""Probe 2: aux-env PIMC throughput (N worlds x K candidates), B=1."""
import sys, time
from pathlib import Path
ROOT = Path('/mnt/e/project/双陆棋研究')
sys.path[:0] = [str(ROOT), str(ROOT / 'repos' / 'ataraxos')]

import numpy as np
import torch
from study.arena import make_eval_env, arr_pool
from study.agents.heuristic import HeuristicAgent, states_from_env, estimate_generic_belief, _as_numpy
from pyengine.utils import get_pystratego

pystratego = get_pystratego()


def sample_types(rng, belief, state, n):
    hc = state.hidden_cells
    b = belief[hc].copy()
    moved = state.moved_opp[hc]
    b[moved, 10] = 0.0; b[moved, 11] = 0.0
    counts = state.unknown_counts.astype(np.int64).copy()
    out = np.zeros((n, hc.size), dtype=np.int64)
    for i in range(n):
        rem = counts.copy()
        for j in rng.permutation(hc.size):
            p = b[j].copy(); p[rem <= 0] = 0.0
            s = p.sum()
            if s <= 0:
                p = (rem > 0).astype(float); s = p.sum()
            out[i, j] = int(rng.choice(12, p=p / s)); rem[out[i, j]] -= 1
    return out


def main():
    env = make_eval_env(1)
    pool = arr_pool()
    env.change_reset_behavior_to_random_initial_arrangement([[pool[0]], [pool[1]]])
    env.reset()
    agent = HeuristicAgent(mode='generic', name='probe')
    for i in range(30):
        env.apply_actions(agent.act(env))

    N, K = 16, 8
    states, legal, player = states_from_env(env)
    s = states[0]
    belief = estimate_generic_belief(s)
    acts = np.flatnonzero(legal[0])
    rng = np.random.default_rng(0)
    types = sample_types(rng, belief, s, N)
    hc = s.hidden_cells
    oh = np.zeros((N, 40, 14), dtype=np.uint8)
    for i in range(N):
        oh[i, np.arange(hc.size), types[i]] = 1
    oh_t = torch.from_numpy(oh).to('cuda')
    st = env.snapshot_state(int(env.current_step))

    t0 = time.perf_counter(); worlds = pystratego.util.assign_opponent_hidden_pieces(st.clone(), oh_t); print(f'assign {time.perf_counter()-t0:.4f}s')
    t0 = time.perf_counter(); worlds.tile(K); print(f'tile {time.perf_counter()-t0:.4f}s, n={worlds.num_envs}')

    t0 = time.perf_counter(); aux = make_eval_env(N * K); print(f'make aux env {N*K}: {time.perf_counter()-t0:.2f}s')
    t0 = time.perf_counter(); aux.change_reset_behavior_to_env_state(worlds); aux.reset(); print(f'aux reset to {N*K} worlds: {time.perf_counter()-t0:.4f}s')
    print('aux step', aux.current_step, 'player', aux.current_player, 'mask sum', int(aux.current_legal_action_mask.sum()))

    # candidate actions: top-K by heuristic score
    from study.agents.heuristic import score_legal_actions, effective_values
    sc = score_legal_actions(s, belief, acts, effective_values(s), None)
    top = acts[np.argsort(-sc)[:K]]
    print('top acts', top.tolist())
    # per-env action: candidate = env_index // N (tile ordering: blocks of N worlds)
    a_per_env = torch.tensor(np.tile(np.asarray(top, dtype=np.int32), N), dtype=torch.int32, device='cuda')
    print('a_per_env shape', tuple(a_per_env.shape), 'blocks', (N*K)//N)
    t0 = time.perf_counter(); aux.apply_actions(a_per_env); print(f'apply ours {N*K} envs: {time.perf_counter()-t0:.4f}s')
    print('after ours: player', aux.current_player, 'terminal count', int(aux.current_is_terminal.sum()), 'mask sum', int(aux.current_legal_action_mask.sum()))
    t0 = time.perf_counter(); m = aux.current_legal_action_mask; print(f'read legal mask {tuple(m.shape)}: {time.perf_counter()-t0:.4f}s')
    t0 = time.perf_counter(); info = aux.current_infostate_tensor; print(f'read infostate {tuple(info.shape)}: {time.perf_counter()-t0:.4f}s')
    t0 = time.perf_counter(); rw = aux.current_reward_pl0; print(f'read reward: {time.perf_counter()-t0:.4f}s', rw.dtype, rw.device, 'nonzero', int((rw != 0).sum()))
    t0 = time.perf_counter(); term = aux.current_is_terminal; print(f'read terminal: {time.perf_counter()-t0:.4f}s', int(term.sum()))

    print('inspect infostate channels:')
    desc = aux.INFOSTATE_CHANNEL_DESCRIPTION
    print(len(desc)); print('\n'.join(f'{i}: {d}' for i, d in enumerate(desc[:60])))

    print('DONE')

if __name__ == '__main__':
    main()
