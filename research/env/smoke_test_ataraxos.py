#!/usr/bin/env python
"""Smoke test: official Ataraxos EMA checkpoint on the local RTX 2060 (sm_75).

Run via WSL:
    wsl -- bash /mnt/e/project/双陆棋研究/env/run_smoke_test.sh

What it does
------------
1. Loads official pretrained EMA model (model42400.pthm) + EMA arrangements pkl
   through the official loaders (pyengine.utils.loading.load_env / load_rl_model).
2. Builds a Stratego env from train.log config: full_info=0, move_memory=86,
   max_num_moves=4000, max_num_moves_between_attacks=200, traj_len_per_player=101.
3. Resets 1 env with the EMA arrangement distribution, runs one model forward,
   checks that the sampled action is legal, applies it and checks the env state.
4. Times 10 model forwards on that state and reports CUDA memory use.
5. Optionally plays one full game (--play-game) with the model until terminal.

Notes
-----
* torch env: /home/wutianyi/micromamba/envs/torch/bin/python (torch 2.4.1+cu124).
* 'wandb' is not installed in the reused torch env; pyengine.utils imports it
  eagerly via pyengine.utils.multi_counter. We inject a tiny no-op stub so the
  official loader can be imported without touching the shared env.
"""
import argparse
import os
import pickle
import sys
import time
import types

import torch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPO = os.path.join(ROOT, "repos", "ataraxos")
if REPO not in sys.path:
    sys.path.insert(0, REPO)


def install_wandb_shim():
    try:
        import wandb  # noqa: F401
        return False
    except Exception:
        m = types.ModuleType("wandb")
        m.init = lambda *a, **k: None
        m.log = lambda *a, **k: None
        m.finish = lambda *a, **k: None
        sys.modules["wandb"] = m
        return True


def fmt_bytes(n):
    return f"{n / (1024 ** 2):.1f} MiB"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--num-envs", type=int, default=1)
    ap.add_argument("--bench", type=int, default=10, help="number of timed forwards")
    ap.add_argument("--play-game", action="store_true", help="also play one full game to terminal")
    ap.add_argument("--max-game-steps", type=int, default=1500)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    shimmed = install_wandb_shim()
    print(f"[smoke] wandb_shim_installed={shimmed}")

    import pyengine
    from pyengine.utils import get_pystratego
    from pyengine.utils.loading import load_env, load_rl_model, get_train_info

    pystratego = get_pystratego()
    print(f"[smoke] pystratego={getattr(pystratego, '__file__', '?')}")
    print(f"[smoke] torch={torch.__version__} cuda={torch.version.cuda} "
          f"device={torch.cuda.get_device_name(0)} "
          f"capability={torch.cuda.get_device_capability(0)}")

    torch.manual_seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)

    pthm = os.path.join(REPO, "pretrained", "final_run", "model42400.pthm")
    arr_pkl = os.path.join(REPO, "pretrained", "final_run", "ema_arrangements42400.pkl")
    assert os.path.exists(pthm), pthm
    assert os.path.exists(arr_pkl), arr_pkl

    t0 = time.perf_counter()
    model, arrangements = load_rl_model(pthm)
    t_load = time.perf_counter() - t0
    with open(arr_pkl, "rb") as f:
        arrangements_pkl = pickle.load(f)

    assert isinstance(arrangements, tuple) and len(arrangements) == 2
    assert list(arrangements[0]) == list(arrangements_pkl[0])
    assert list(arrangements[1]) == list(arrangements_pkl[1])
    print(f"[smoke] loaded EMA model in {t_load:.2f}s; "
          f"arrangements: 2 lists x {len(arrangements[0])} strings x len {len(arrangements[0][0])}")

    n_params = sum(p.numel() for p in model.parameters())
    param_dtypes = sorted({str(p.dtype) for p in model.parameters()})
    print(f"[smoke] model params={n_params:,} dtypes={param_dtypes} "
          f"training={model.training}")

    t0 = time.perf_counter()
    env = load_env(pthm, num_envs=args.num_envs)
    t_env = time.perf_counter() - t0
    conf = env.conf
    print(f"[smoke] env created in {t_env:.2f}s: num_envs={env.num_envs} "
          f"traj_len_per_player={env.traj_len_per_player} move_memory={env.move_memory} "
          f"full_info={env.full_info} barrage={env.barrage} "
          f"max_num_moves={conf.max_num_moves} "
          f"max_num_moves_between_attacks={conf.max_num_moves_between_attacks} "
          f"obs_shape={tuple(env.obs_shape)} action_dim={env.action_dim} device={env.device}")

    # Use the official EMA arrangement distribution (2 lists: pl0 and pl1).
    env.change_reset_behavior_to_random_initial_arrangement(
        [list(arrangements[0]), list(arrangements[1])]
    )
    env.reset()
    print(f"[smoke] reset: step={env.current_step} current_player={env.current_player} "
          f"current_acting_player={env.current_acting_player} "
          f"num_moves={env.current_num_moves.tolist()} "
          f"num_moves_since_reset={env.current_num_moves_since_reset.tolist()} "
          f"is_terminal={env.current_is_terminal.tolist()}")

    infostate = env.current_infostate_tensor
    piece_ids = env.current_piece_ids
    legal = env.current_legal_action_mask
    num_moves = env.current_num_moves
    acting_player = env.current_acting_player
    print(f"[smoke] infostate shape={tuple(infostate.shape)} dtype={infostate.dtype} "
          f"device={infostate.device}")
    print(f"[smoke] piece_ids shape={tuple(piece_ids.shape)} dtype={piece_ids.dtype} "
          f"range=[{piece_ids.min().item()},{piece_ids.max().item()}]")
    print(f"[smoke] legal_action_mask shape={tuple(legal.shape)} dtype={legal.dtype} "
          f"num_legal={int(legal.sum().item())}")
    assert int(legal.sum().item()) > 0

    print("[smoke] --- single forward ---")
    torch.cuda.synchronize()
    t0 = time.perf_counter()
    with torch.no_grad():
        out = model(
            infostate_tensor=infostate,
            piece_ids=piece_ids,
            legal_action_mask=legal,
            num_moves=num_moves,
            acting_player=acting_player,
        )
    torch.cuda.synchronize()
    t_fwd = time.perf_counter() - t0
    action = out["action"]
    print(f"[smoke] forward done in {t_fwd:.4f}s; action={action.tolist()} "
          f"value={out['value'].tolist()} "
          f"log_prob={out['action_log_prob'].tolist()} "
          f"logits_shape={tuple(out['action_log_probs'].shape)}")
    assert out["action_log_probs"].shape == (args.num_envs, 1800)
    is_legal = legal.gather(1, action.long().unsqueeze(1)).squeeze(1)
    print(f"[smoke] action_is_legal={is_legal.tolist()}")
    assert bool(is_legal.all())

    # Human-readable coordinates via the official helper.
    # NOTE: pystratego.util.actions_to_abs_coordinates requires 1-D int32 actions and a plain int player.
    coords = pystratego.util.actions_to_abs_coordinates(action.to(torch.int32), int(acting_player))
    print(f"[smoke] action abs coordinates (src,dst)={coords}")

    pre_moves = env.current_num_moves.tolist()
    pre_player = env.current_player
    env.apply_actions(action.to(torch.int32))
    post = env.current_num_moves.tolist()
    print(f"[smoke] applied action: num_moves {pre_moves} -> {post} "
          f"(acting player was {pre_player}, now current_player={env.current_player}); "
          f"is_terminal={env.current_is_terminal.tolist()} "
          f"is_newly_terminal={env.current_is_newly_terminal.tolist()} "
          f"reward_pl0={env.current_reward_pl0.tolist()}")
    assert post[0] == pre_moves[0] + 1

    board0 = env.current_board_strs[0]
    print(f"[smoke] board_str(len={len(board0)}) head={board0[:60]!r}")

    print(f"[smoke] --- benchmark: {args.bench} forwards (no grad, same state) ---")
    # Recompute fresh tensors at the current state after the apply.
    inf2 = env.current_infostate_tensor
    pid2 = env.current_piece_ids
    legal2 = env.current_legal_action_mask
    nm2 = env.current_num_moves
    ap2 = env.current_acting_player
    times = []
    torch.cuda.reset_peak_memory_stats()
    with torch.inference_mode():
        for i in range(args.bench):
            torch.cuda.synchronize()
            t0 = time.perf_counter()
            out2 = model(
                infostate_tensor=inf2,
                piece_ids=pid2,
                legal_action_mask=legal2,
                num_moves=nm2,
                acting_player=ap2,
            )
            torch.cuda.synchronize()
            times.append(time.perf_counter() - t0)
            assert bool(legal2.gather(1, out2["action"].long().unsqueeze(1)).all())
    avg = sum(times) / len(times)
    print(f"[smoke] forward times: {[round(t, 4) for t in times]}")
    print(f"[smoke] forward mean={avg:.4f}s median={sorted(times)[len(times)//2]:.4f}s "
          f"min={min(times):.4f}s max={max(times):.4f}s")

    peak_alloc = torch.cuda.max_memory_allocated()
    peak_res = torch.cuda.max_memory_reserved()
    print(f"[smoke] cuda max_memory_allocated={peak_alloc} ({fmt_bytes(peak_alloc)}), "
          f"max_memory_reserved={peak_res} ({fmt_bytes(peak_res)})")
    print(f"[smoke] cuda memory_allocated_now={fmt_bytes(torch.cuda.memory_allocated())}")

    if args.play_game:
        print("[smoke] --- playing one full game (sampled policy) ---")
        # Continue from the state after our first applied action: step loop.
        game_t0 = time.perf_counter()
        steps = 1
        terminal = bool(env.current_is_terminal.any().item())
        while not terminal and steps < args.max_game_steps:
            with torch.inference_mode():
                o = model(
                    infostate_tensor=env.current_infostate_tensor,
                    piece_ids=env.current_piece_ids,
                    legal_action_mask=env.current_legal_action_mask,
                    num_moves=env.current_num_moves,
                    acting_player=env.current_acting_player,
                )
            a = o["action"].to(torch.int32)
            assert bool(env.current_legal_action_mask.gather(1, a.long().unsqueeze(1)).all())
            env.apply_actions(a)
            steps += 1
            terminal = bool(env.current_is_terminal.any().item())
            if steps % 100 == 0:
                print(f"[smoke]   game step {steps}: num_moves={env.current_num_moves.tolist()} "
                      f"since_last_attack={env.current_num_moves_since_last_attack.tolist()} "
                      f"has_legal_movement={env.env.get_has_legal_movement(env.current_step).tolist()} "
                      f"is_terminal={terminal}")
        dt = time.perf_counter() - game_t0
        print(f"[smoke] game loop: steps={steps} terminal={terminal} "
              f"num_moves={env.current_num_moves.tolist()} "
              f"reward_pl0={env.current_reward_pl0.tolist()} wall={dt:.1f}s "
              f"({dt / max(1, steps):.3f}s/step incl. feature extraction)")
        if terminal:
            terms = [x.tolist() for x in env.current_termination_reason]
            print(f"[smoke] termination flags: newly_terminal, gamelen_timeout, battle_timeout, "
                  f"kamikaze, flag_capture, wipe_out = {terms}")

    print("[smoke] OK")


if __name__ == "__main__":
    main()
