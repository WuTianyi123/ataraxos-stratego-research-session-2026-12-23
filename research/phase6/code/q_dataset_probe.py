"""Collect teacher top-K candidate Q values + distilled model predictions.

The teacher ValueSearchAgent chooses the game actions (openbook, top_k=12,
n_worlds=8).  At each of its decisions we also compute the same candidate
afterstate features and the predictions of the distilled programs.  The output
is a Q-dataset suitable for decision metrics: top-1 agreement, pairwise ranking,
decision regret, margin-bucketed regret, etc.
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

import torch
import numpy as np

from study.arena import make_eval_env, AtaraxosPolicyAgent
from study.agents.diagnostic_value import DiagnosticValueAgent
from study.agents.distilled_value import load_value_model
from pyengine.utils import set_seed_everywhere


MODELS = {
    "theory": "experiments/new/distill/distilled_theory_only_linear.npz",
    "mlp": "experiments/new/distill/distilled_mlp.pt",
    "all_linear": "experiments/new/distill/distilled_linear.npz",
    "core": "experiments/new/distill/distilled_core_theory_linear.npz",
    "ultra": "experiments/new/distill/distilled_ultra_theory_linear.npz",
    "material": "experiments/new/distill/distilled_material_counts_linear.npz",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default=str(ROOT / "experiments/new/dev10.json"))
    ap.add_argument("--out", default=str(ROOT / "experiments/new/q_dataset_dev.jsonl"))
    ap.add_argument("--games-out", default=str(ROOT / "experiments/new/q_dataset_games.json"))
    ap.add_argument("--max-pairs", type=int, default=10)
    args = ap.parse_args()
    sc = json.load(open(args.scenario, encoding="utf-8"))
    pairs = sc["pairs"][:args.max_pairs]
    models = {}
    for name, rel in MODELS.items():
        p = ROOT / rel
        kind = "mlp" if p.suffix == ".pt" else "linear"
        models[name] = load_value_model(p, kind)
    teacher = DiagnosticValueAgent(mode="openbook", seed=0, top_k=12, n_worlds=8,
                                   distilled_models=models, name="diagnostic_teacher")
    opponent = AtaraxosPolicyAgent()
    env = make_eval_env(1)
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    games = []
    n_rows = 0
    with open(out, "w", encoding="utf-8") as fout:
        for pair in pairs:
            pid = int(pair["pair_id"])
            a, b = pair["arr_challenger"], pair["arr_opponent"]
            for color in (0, 1):
                if color == 0:
                    p0_setup, p1_setup = a, b
                    agent_p0, agent_p1 = teacher, opponent
                else:
                    p0_setup, p1_setup = b, a
                    agent_p0, agent_p1 = opponent, teacher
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
                    if ag is teacher and teacher.last_search_info:
                        info = teacher.last_search_info[0]
                        vs = info.get("value_score")
                        ds = info.get("distilled_value_score")
                        if vs and ds and len(vs) >= 2:
                            fout.write(json.dumps({
                                "game_id": game_id, "pair_id": pid, "color": color,
                                "ply": plies,
                                "candidates": info.get("candidates"),
                                "base": info.get("base"),
                                "teacher": [float(x) for x in vs],
                                "distilled": {k: [float(x) for x in v] for k, v in ds.items()},
                                "chosen": info.get("chosen"),
                                "chosen_idx": int(info.get("chosen_idx", 0)),
                                "changed": bool(info.get("changed", False)),
                            }, ensure_ascii=False) + "\n")
                            n_rows += 1
                    a_t = act.reshape(-1).to(dtype=torch.int32, device=env.device) if isinstance(act, torch.Tensor) else torch.as_tensor(act, dtype=torch.int32, device=env.device).reshape(-1)
                    env.apply_actions(a_t)
                    plies += 1
                rw = float(env.current_reward_pl0[0].item())
                outcome = int(round(rw * (1 if color == 0 else -1)))
                games.append({"game_id": game_id, "pair_id": pid, "color": color,
                              "outcome": outcome, "plies": plies})
    json.dump(games, open(args.games_out, "w"), indent=2)
    print("rows", n_rows, "games", len(games), "->", out, flush=True)


if __name__ == "__main__":
    main()
