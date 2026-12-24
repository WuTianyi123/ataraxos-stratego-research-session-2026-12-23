"""Collect (theory features, value-head label) pairs from replay of frozen games.

Runs in the working tree where `study` and `repos/ataraxos` are importable.
The value head is the *teacher*; no action is chosen from it here.

Usage:
  python scripts_new/collect_value_dataset.py --mode train --out experiments/new/distill_train.npz
  python scripts_new/collect_value_dataset.py --mode dev   --out experiments/new/distill_dev.npz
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
from study.agents.heuristic import states_from_env
from study.agents.value_features import extract_features
from pyengine.utils import eval_mode
from pyengine.utils.loading import load_rl_model

TRAIN_FILES = [
    "experiments/results/final/llm_generic_vs_ataraxos_s0.jsonl",
    "experiments/results/final/llm_generic_vs_ataraxos_s1.jsonl",
    "experiments/results/final/llm_openbook_vs_ataraxos_s0.jsonl",
    "experiments/results/final/llm_openbook_vs_ataraxos_s1.jsonl",
    "experiments/results/final/llm_oracle_vs_ataraxos_s0.jsonl",
    "experiments/results/final/llm_oracle_vs_ataraxos_s1.jsonl",
]
DEV_FILES = ["experiments/new/dev10_generic.jsonl", "experiments/new/dev10_openbook.jsonl",
             "experiments/new/dev10_value_openbook.jsonl", "experiments/new/dev10_value_generic.jsonl"]


def load_records(files):
    out = []
    for rel in files:
        p = ROOT / rel
        if not p.exists():
            print("WARN missing", p)
            continue
        for line in open(p, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                if not r.get("error"):
                    out.append((rel, r))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["train", "dev"], default="train")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-games", type=int, default=0)
    ap.add_argument("--batch", type=int, default=128)
    args = ap.parse_args()

    files = TRAIN_FILES if args.mode == "train" else DEV_FILES
    records = load_records(files)
    if args.max_games:
        records = records[:args.max_games]
    print(f"records={len(records)}", flush=True)

    model, _ = load_rl_model(str(EMA_POLICY_PATH))
    env = make_eval_env(1)

    Xs, yvals, yprobs, youts = [], [], [], []
    game_index, plies, players, agent_names, game_ids = [], [], [], [], []
    names = None
    for gi, (rel, rec) in enumerate(records):
        c = int(rec["challenger_color"])
        env.change_reset_behavior_to_random_initial_arrangement([[rec["p0_setup"]], [rec["p1_setup"]]])
        env.reset()
        feats = []
        infos = []
        pids_list = []
        legal_list = []
        meta_ply = []
        meta_player = []
        meta_out = []
        for i, a in enumerate(rec["actions"]):
            states, legal, player = states_from_env(env)
            nm = float(env.current_num_moves[0].item())
            msa = float(env.current_num_moves_since_last_attack[0].item())
            X, names_cur, _groups = extract_features(
                states, legal, num_moves=np.array([nm]), moves_since_attack=np.array([msa])
            )
            if names is None:
                names = names_cur
            feats.append(X[0])
            infos.append(env.current_infostate_tensor[0].clone())
            pids_list.append(env.current_piece_ids[0].clone())
            legal_list.append(env.current_legal_action_mask[0].clone())
            meta_ply.append(i)
            meta_player.append(player)
            out = int(rec["outcome"])
            meta_out.append(out if player == c else -out)
            env.apply_actions(torch.tensor([a], dtype=torch.int32, device=env.device))
        if not feats:
            continue
        Xg = np.asarray(feats, dtype=np.float32)
        inf = torch.stack(infos, dim=0)
        pids = torch.stack(pids_list, dim=0)
        leg = torch.stack(legal_list, dim=0)
        probs = []
        for s in range(0, len(feats), args.batch):
            with torch.inference_mode(), eval_mode(model):
                _, v = model.forward_main(inf[s:s+args.batch], pids[s:s+args.batch], leg[s:s+args.batch])
            p = torch.exp(v.to(torch.float32)).detach().cpu().numpy()
            probs.append(p)
        p = np.concatenate(probs, axis=0)
        value = 0.5 * p[:, 1] + p[:, 2]
        Xs.append(Xg)
        yvals.append(value.astype(np.float32))
        yprobs.append(p.astype(np.float32))
        youts.append(np.asarray(meta_out, dtype=np.int8))
        game_index.append(np.full(len(feats), gi, dtype=np.int32))
        plies.append(np.asarray(meta_ply, dtype=np.int32))
        players.append(np.asarray(meta_player, dtype=np.int8))
        agent_names.extend([rec.get("agent", rel)] * len(feats))
        game_ids.extend([rec["game_id"]] * len(feats))
        if (gi + 1) % 10 == 0:
            print(f"games={gi+1} states={sum(len(x) for x in Xs)}", flush=True)

    X = np.concatenate(Xs, axis=0)
    yv = np.concatenate(yvals, axis=0)
    yp = np.concatenate(yprobs, axis=0)
    yo = np.concatenate(youts, axis=0)
    gi_arr = np.concatenate(game_index, axis=0)
    pl = np.concatenate(plies, axis=0)
    pp = np.concatenate(players, axis=0)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        out, X=X, y_value=yv, y_prob=yp, y_outcome=yo,
        game_index=gi_arr, ply=pl, player=pp,
        feature_names=np.asarray(names, dtype=object),
        agent=np.asarray(agent_names), game_id=np.asarray(game_ids),
    )
    print(f"wrote {out} X={X.shape} y={yv.shape} value_mean={yv.mean():.3f}", flush=True)


if __name__ == "__main__":
    main()
