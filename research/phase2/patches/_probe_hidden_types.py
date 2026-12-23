import sys, json
from pathlib import Path
ROOT = Path("/mnt/e/project/双陆棋研究")
sys.path[:0] = [str(ROOT), str(ROOT / "repos" / "ataraxos")]
import numpy as np, torch
from collections import Counter
from study.arena import make_eval_env
from study.agents import heuristic as H
from study.agents.oracle import read_truth_board

env = make_eval_env(1)
recs = [json.loads(l) for l in open(ROOT / "experiments/results/final/llm_generic_vs_ataraxos_s0.jsonl") if l.strip()][:12]
cnt_moved = Counter(); cnt_unmoved = Counter()
row_moved = {r: Counter() for r in range(10)}; row_unmoved = {r: Counter() for r in range(10)}
for rec in recs:
    env.change_reset_behavior_to_random_initial_arrangement([[rec["p0_setup"]], [rec["p1_setup"]]])
    env.reset()
    our = int(rec["challenger_color"])
    for i, a in enumerate(rec["actions"]):
        if int(env.current_player) == our and not bool(env.current_is_terminal[0].item()):
            st, legal, player = H.states_from_env(env)
            st = st[0]
            tb = read_truth_board(env)
            truth = tb.piece_type[0].copy() if player == 0 else tb.piece_type[0][::-1].copy()
            for c in st.hidden_cells:
                t = int(truth[c])
                if not (0 <= t < 12): continue
                if st.moved_opp[c]: cnt_moved[t] += 1
                else: cnt_unmoved[t] += 1
            for c in st.hidden_cells:
                t = int(truth[c])
                if 0 <= t < 12:
                    (row_moved if st.moved_opp[c] else row_unmoved)[int(c)//10][t] += 1
        env.apply_actions(torch.tensor([int(a)], dtype=torch.int32, device=env.device))
print("moved", sum(cnt_moved.values()), [cnt_moved[t] for t in range(12)])
print("unmoved", sum(cnt_unmoved.values()), [cnt_unmoved[t] for t in range(12)])
for nm, c in [("moved", cnt_moved), ("unmoved", cnt_unmoved)]:
    n = sum(c.values()); print(nm, "frac", [round(c[t]/n, 3) for t in range(12)])
print("unmoved by row:" )
for r in range(6,10): print(r, sum(row_unmoved[r].values()), [row_unmoved[r][t] for t in range(12)])
print("moved by row:" )
for r in range(10): print(r, sum(row_moved[r].values()), [row_moved[r][t] for t in range(12)])
