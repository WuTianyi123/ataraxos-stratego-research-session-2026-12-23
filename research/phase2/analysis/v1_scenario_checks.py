"""Deterministic sanity checks of heuristic v1 scoring (not an eval run).

Three hand-built positions / prior calculations document three properties of
the frozen v1 scorer that the phase-2 patch list refers to:

  S1  a winning attack that is immediately recaptured is still the top move;
      default safety weight 0.5 only halves the loss; weight 1.0 flips it.
  S2  at the opening generic prior, a hidden Marshal's attack EV into an
      adjacent unknown back-row cell is strongly positive (because of the
      flag=100 tail) even though p(bomb)+p(marshal) ~ 25% means instant loss.
  S3  the reveal charge for that hidden Marshal attack is only 0.18 points.

Run:  python phase2/analysis/v1_scenario_checks.py
"""
from __future__ import annotations
import numpy as np
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import study.agents.heuristic as H  # noqa: E402
from study.agents.heuristic import (  # noqa: E402
    PublicState, LAKE_MASK, encode_action, decode_action, score_legal_actions,
    estimate_generic_belief, attack_ev, CLASSIC_COUNTS,
    SPY, SCOUT, MINER, SERGEANT, LIEUTENANT, CAPTAIN, MAJOR, COLONEL,
    GENERAL, MARSHAL, FLAG, BOMB, N_TYPES,
)


def blank_state(player=0):
    return PublicState(
        player=player, own=np.full(100, -1, dtype=np.int16),
        opp_vis=np.full(100, -1, dtype=np.int16),
        opp_hidden=np.zeros(100, dtype=bool), empty=(~LAKE_MASK).copy(),
        lake=LAKE_MASK.copy(), moved_own=np.zeros(100, dtype=bool),
        moved_opp=np.zeros(100, dtype=bool),
        own_hidden=np.zeros(100, dtype=bool),
        unknown_counts=np.zeros(N_TYPES, dtype=np.int64),
        piece_ids=np.full(100, -1, dtype=np.int16),
        dead_enemy_type=np.full(100, -1, dtype=np.int16),
    )


def put(s, cell, side, typ, hidden=False):
    if side == 'own':
        s.own[cell] = typ
        s.own_hidden[cell] = hidden
    else:
        s.opp_vis[cell] = typ
    s.empty[cell] = False
    return s


def legal_actions(s):
    acts = []
    for src in np.flatnonzero(s.own >= 0):
        r, c = divmod(int(src), 10)
        for dst in range(100):
            if s.lake[dst] or s.own[dst] >= 0:
                continue
            rr, cc = divmod(dst, 10)
            if abs(r - rr) + abs(c - cc) == 1:
                acts.append(encode_action(int(src), dst))
    return np.array(acts, dtype=np.int64)


def s1_recapture():
    # Our Captain (5,4) can take a known Lieutenant (5,5); enemy Major (6,5)
    # is orthogonally adjacent to the destination and can recapture next turn.
    s = blank_state()
    put(s, 54, 'own', CAPTAIN)
    put(s, 55, 'opp', LIEUTENANT)
    put(s, 65, 'opp', MAJOR)
    acts = legal_actions(s)
    b = np.zeros((100, N_TYPES))
    sc = score_legal_actions(s, b, acts)
    ad = [i for i, a in enumerate(acts) if tuple(decode_action(int(a))) == (54, 55)][0]
    print('S1 recapture trap: Captain(54)xLt(55); enemy Major(65) can recapture at 55')
    print('  true material if recaptured: +3.5 - 4.5 = -1.0')
    print('  v1 attack score = %.3f; is top action? %s; chosen=%s'
          % (sc[ad], bool(ad == int(np.argmax(sc))), decode_action(int(acts[int(np.argmax(sc))]))))
    print('  same attack with safety=0 -> %.3f ; safety=1 -> %.3f'
          % (score_legal_actions(s, b, [acts[ad]], weights={'safety': 0.0})[0],
             score_legal_actions(s, b, [acts[ad]], weights={'safety': 1.0})[0]))
    print('  all legal scores:', np.round(sc, 2).tolist())


def opening_unknown_state():
    # 40 hidden enemies on POV rows 6..9 (their half); own Marshal at 84.
    s = blank_state()
    for r in range(6, 10):
        for c in range(10):
            s.opp_hidden[10 * r + c] = True
            s.empty[10 * r + c] = False
    s.own[84] = MARSHAL
    s.own_hidden[84] = True
    s.empty[84] = False
    s.unknown_counts = CLASSIC_COUNTS.copy()
    b = estimate_generic_belief(s)
    return s, b


def s2_unknown_attack():
    s, b = opening_unknown_state()
    for c in (95, 94, 85, 75, 65):
        p = b[c]
        cc = H.expected_attack_components(MARSHAL, p)
        print('S2 cell %d: p(flag)=%.4f p(bomb)=%.4f p_win=%.3f p_tie=%.3f p_loss=%.3f  attack_ev=%.3f'
              % (c, p[FLAG], p[BOMB], cc['p_win'], cc['p_tie'], cc['p_loss'], attack_ev(MARSHAL, p)))
    acts = legal_actions(s)
    sc = score_legal_actions(s, b, acts)
    top = np.argsort(-sc)[:5]
    print('  top v1 actions from Marshal at 84:',
          [(tuple(decode_action(int(acts[i]))), round(float(sc[i]), 2)) for i in top])
    p94 = b[94]
    cc = H.expected_attack_components(MARSHAL, p94)
    print('  at 94: p_win=%.3f p_tie=%.3f p_loss=%.3f ; p(flag)=%.4f ; p(bomb)=%.4f'
          % (cc['p_win'], cc['p_tie'], cc['p_loss'], p94[FLAG], p94[BOMB]))


def s3_reveal_charge():
    s, b = opening_unknown_state()
    acts = legal_actions(s)
    ad = [i for i, a in enumerate(acts) if tuple(decode_action(int(a))) == (84, 94)][0]
    base = score_legal_actions(s, b, [acts[ad]])[0]
    no_reveal = score_legal_actions(s, b, [acts[ad]], weights={'reveal': 0.0})[0]
    print('S3 hidden Marshal attack (84->94): v1 score %.3f; reveal charge %.3f (=0.04*11); score without reveal %.3f'
          % (base, base - no_reveal, no_reveal))


if __name__ == '__main__':
    s1_recapture()
    print()
    s2_unknown_attack()
    print()
    s3_reveal_charge()