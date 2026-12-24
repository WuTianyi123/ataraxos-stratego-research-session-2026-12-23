"""Record the teacher value-head candidate margins at its own decisions.

Used only for decision-theoretic analysis: R^2/AUC measure state-value
forecast accuracy; the search decision depends on the margin between the
top candidates.  This script runs the teacher ValueSearchAgent (openbook,
top_k=12, n_worlds=8) on dev10 pairs and records per-decision candidate
value scores from its own search diagnostics.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "repos" / "ataraxos") not in sys.path:
    sys.path.insert(0, str(ROOT / "repos" / "ataraxos"))

import torch
import numpy as np

from study.arena import make_eval_env, AtaraxosPolicyAgent
from study.agents.value_search import ValueSearchAgent
from pyengine.utils import set_seed_everywhere


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default=str(ROOT / "experiments/new/dev10.json"))
    ap.add_argument("--out", default=str(ROOT / "phase6/analysis/teacher_margins.jsonl"))
    ap.add_argument("--max-pairs", type=int, default=5)
    args = ap.parse_args()
    sc = json.load(open(args.scenario, encoding="utf-8"))
    pairs = sc["pairs"][:args.max_pairs]
    env = make_eval_env(1)
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for pair in pairs:
        pid = int(pair["pair_id"])
        a, b = pair["arr_challenger"], pair["arr_opponent"]
        for color in (0, 1):
            if color == 0:
                p0_setup, p1_setup = a, b
                agent_p0 = ValueSearchAgent(mode="openbook", seed=0, top_k=12, n_worlds=8, name="teacher")
                agent_p1 = AtaraxosPolicyAgent()
            else:
                p0_setup, p1_setup = b, a
                agent_p0 = AtaraxosPolicyAgent()
                agent_p1 = ValueSearchAgent(mode="openbook", seed=0, top_k=12, n_worlds=8, name="teacher")
            env.change_reset_behavior_to_random_initial_arrangement([[p0_setup], [p1_setup]])
            env.reset()
            seed = int((int(sc["seed"]) + 7919 * pid + 1009 * color + 17) % (2**32 - 1))
            set_seed_everywhere(seed)
            for ag in (agent_p0, agent_p1):
                hook = getattr(ag, "on_episode_start", None)
                if callable(hook):
                    hook(env)
                hook = getattr(ag, "reset", None)
                if callable(hook):
                    hook(env)
            game_id = f"p{pid:04d}_{chr(65+color)}"
            plies = 0
            while not bool(env.current_is_terminal[0].item()):
                acting = int(env.current_player)
                ag = agent_p0 if acting == 0 else agent_p1
                act = ag.act(env)
                if ag is agent_p0 or ag is agent_p1:
                    if isinstance(ag, ValueSearchAgent) and ag.mode == "openbook":
                        info = ag.last_search_info[0] if ag.last_search_info else {}
                        vs = list(info.get("value_score", []))
                        base = list(info.get("base", []))
                        if len(vs) >= 2:
                            sv = sorted(vs, reverse=True)
                            sb = sorted(base, reverse=True)
                            rows.append({
                                "game_id": game_id, "pair_id": pid, "color": color,
                                "ply": plies,
                                "k": len(vs),
                                "value_top1": float(sv[0]),
                                "value_top2": float(sv[1]),
                                "value_margin": float(sv[0] - sv[1]),
                                "base_margin": float(sb[0] - sb[1]),
                                "chosen_idx": int(info.get("chosen_idx", 0)),
                                "changed": bool(info.get("changed", False)),
                            })
                a_t = act.reshape(-1).to(dtype=torch.int32, device=env.device) if isinstance(act, torch.Tensor) else torch.as_tensor(act, dtype=torch.int32, device=env.device).reshape(-1)
                env.apply_actions(a_t)
                plies += 1
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    vals = np.array([r["value_margin"] for r in rows])
    print("rows", len(rows), "median margin", np.median(vals), "mean", vals.mean(),
          "<0.01", (vals < 0.01).mean(), "<0.05", (vals < 0.05).mean(), "<0.1", (vals < 0.1).mean())
    print("wrote", out)


if __name__ == "__main__":
    main()
