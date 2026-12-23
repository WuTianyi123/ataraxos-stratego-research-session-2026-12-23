"""Probe 3: full PIMC-2 flow on one midgame state (assign -> aux -> reply)."""
import sys, time
from pathlib import Path
ROOT = Path('/mnt/e/project/双陆棋研究')
sys.path[:0] = [str(ROOT), str(ROOT / 'repos' / 'ataraxos')]

import numpy as np
import torch
from study.arena import make_eval_env, arr_pool
from study.agents.heuristic import (
    HeuristicAgent, states_from_env, estimate_generic_belief, score_legal_actions,
    effective_values, decode_actions, COMBAT_OUTCOME, DEFAULT_MATERIAL, _as_numpy,
)
from pyengine.utils import get_pystratego

pystratego = get_pystratego()


def decode_boards(boards):
    """Decode sampled-world boards [E,1920] -> types [E,100] (absolute POV), color [E,100]."""
    a = boards.detach().to('cpu', dtype=torch.uint8).numpy()
    E = a.shape[0]
    first = a[:, :1600].reshape(E, 100, 16)[:, :, 0]
    return (first & 0x0F).astype(np.int16), ((first >> 4) & 0x03).astype(np.uint8)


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
    for i in range(60):
        env.apply_actions(agent.act(env))
    print('at step', env.current_step, 'player', env.current_player)

    N, K = 16, 8
    states, legal, player = states_from_env(env)
    s = states[0]
    belief = estimate_generic_belief(s)
    acts = np.flatnonzero(legal[0])
    vals = effective_values(s)
    base = score_legal_actions(s, belief, acts, vals, agent.weights)
    top = acts[np.argsort(-base)[:K]]
    print('n legal', len(acts), 'top', top.tolist(), 'scores', np.round(base[np.argsort(-base)[:K]], 2).tolist())

    rng = np.random.default_rng(0)
    types = sample_types(rng, belief, s, N)
    hc = s.hidden_cells
    oh = np.zeros((N, 40, 14), dtype=np.uint8)
    for i in range(N):
        oh[i, np.arange(hc.size), types[i]] = 1

    st = env.snapshot_state(int(env.current_step))
    ws = pystratego.util.assign_opponent_hidden_pieces(st.clone(), torch.from_numpy(oh).to('cuda'))
    ws.tile(K)
    aux = make_eval_env(N * K)
    aux.change_reset_behavior_to_env_state(ws)
    aux.reset()

    # 1) is the infostate after reset exactly the root infostate?
    info_root = env.current_infostate_tensor[0]
    info_aux = aux.current_infostate_tensor[0]
    print('aux reset: player', aux.current_player, 'step', aux.current_step, 'num_envs', aux.num_envs)
    print('infostate equal root?', bool(torch.allclose(info_root, info_aux, atol=1e-6)), float((info_root - info_aux).abs().max()))
    print('mask equal root?', bool(torch.equal(aux.current_legal_action_mask[0], env.current_legal_action_mask[0])))
    print('num legal aux', int(aux.current_legal_action_mask[0].sum()))

    # 2) check sampled world consistency: decode types and compare to sample for hidden
    tb, tc = decode_boards(aux.current_state.boards)
    # aux at root is before our action (player to move = us); abs->POV for us
    types_pov = tb if player == 0 else tb[:, ::-1]
    got = types_pov[0, hc]
    print('sample matches decoded:', bool((got == types[0]).all()), 'hidden count', hc.size)
    print('color counts own/enemy', ((tc[0] == 1).sum(), (tc[0] == 2).sum()), 'player', player)

    # 3) apply candidate actions (block ordering: k*N + w)
    a_per_env = torch.tensor(np.tile(top.astype(np.int32), N), dtype=torch.int32, device='cuda')
    aux.apply_actions(a_per_env)
    print('after ours: player', aux.current_player, 'step', aux.current_step)
    term1 = _as_numpy(aux.current_is_terminal).astype(bool)
    rw1 = _as_numpy(aux.current_reward_pl0).astype(np.float64)
    print('term1', int(term1.sum()), 'rw1 nonzero', int((rw1 != 0).sum()))

    # 4) opponent best immediate material reply
    m = _as_numpy(aux.current_legal_action_mask).astype(bool)
    print('mask shape', m.shape, 'legal per env min/max', int(m.sum(1).min()), int(m.sum(1).max()))
    tb2, tc2 = decode_boards(aux.current_state.boards)
    opp_pov = tb2 if (1 - player) == 0 else tb2[:, ::-1]
    src, dst = decode_actions(np.arange(1800))
    # payoff table by atk/def type; def type in 0..13 (13 = empty)
    paytab = np.zeros((12, 14), dtype=np.float64)
    for a in range(12):
        for d in range(12):
            o = int(COMBAT_OUTCOME[a, d])
            if o == 1: paytab[a, d] = DEFAULT_MATERIAL[d]
            elif o == 0: paytab[a, d] = DEFAULT_MATERIAL[d] - DEFAULT_MATERIAL[a]
            else: paytab[a, d] = -DEFAULT_MATERIAL[a]
    at = opp_pov[:, src]  # [E,1800]
    dt = opp_pov[:, dst]
    dt = np.where(dt >= 12, 13, dt)
    pay = paytab[np.clip(at, 0, 11), dt]
    pay = np.where(m, pay, -1e9)
    # flag capture gets huge priority (terminal)
    is_flag_cap = m & (dt == 10) & (at <= 9)
    pay = np.where(is_flag_cap, 1e6, pay)
    best = pay.argmax(1)
    bestpay = pay[np.arange(pay.shape[0]), best]
    print('best reply payoff stats', np.round(np.percentile(bestpay, [0, 25, 50, 75, 100]), 2).tolist())
    print('is_flag_cap any', int(is_flag_cap.any(1).sum()))

    rep = best.astype(np.int32).copy()
    # for envs terminal after our move: mask has only action 0; pay=-1e9+.. -> argmax 0. fine.
    aux.apply_actions(torch.from_numpy(rep).to('cuda'))
    term2 = _as_numpy(aux.current_is_terminal).astype(bool)
    rw2 = _as_numpy(aux.current_reward_pl0).astype(np.float64)
    print('term2', int(term2.sum()), 'rw2 nonzero', int((rw2 != 0).sum()), 'term2&~term1', int((term2 & ~term1).sum()))
    print('rw2 among term2', np.round(rw2[term2], 2).tolist()[:20])
    print('rw1 among term1', np.round(rw1[term1], 2).tolist()[:20])
    # decoded boards after reply: material diff
    tb3, tc3 = decode_boards(aux.current_state.boards)
    # colors: 1=red=player0, 2=blue=player1
    my_color = 1 if player == 0 else 2
    wts = DEFAULT_MATERIAL
    mats = np.zeros((N * K,), dtype=np.float64)
    for e in range(N * K):
        t = tb3[e]; c = tc3[e]
        ours = wts[t[(c == my_color) & (t < 12)]].sum()
        theirs = wts[t[(c != my_color) & (c != 0) & (t < 12)]].sum()
        mats[e] = ours - theirs
    print('leaf mat diff stats', np.round(np.percentile(mats, [0, 25, 50, 75, 100]), 2).tolist())
    print('DONE')

if __name__ == '__main__':
    main()
