# study — runnable code for the local Stratego/Ataraxos pilot

This directory contains the LLM-authored, training-free heuristic agent and the evaluation
infrastructure described in ../report.md.  The authoritative report is [../report.md](../report.md);
this file only explains how to run the code.

## Layout

| Path | What |
|---|---|
| ../repos/ataraxos | Official AtaraxosAI/stratego repo (unmodified; MIT). |
| ../research/ataraxos_dossier.md | Paper/weights/licensing audit. |
| ../research/methods_dossier.md | Rules, prior bots, protocol, methods literature. |
| agents/heuristic.py | LLM-authored agent: generic / openbook / oracle modes. |
| agents/baselines.py | RandomAgent, GreedyAgent (public info only). |
| agents/oracle.py | Greedy decision rule + true hidden types (ORACLE ONLY). |
| arena.py | Single-env sequential game loop, Ataraxos EMA policy wrapper, JSONL records. |
| run_eval.py | Scenario generation + run CLI. |
| stats.py, analyze.py | Wilson/Clopper-Pearson, pair-cluster bootstrap, sign-flip, report. |
| PROTOCOL.md | A-priori plan (written before final results). |
| AUDIT.md | Independent leak/reproducibility audit. |
| tests/ | Unit tests (106 total, including 40 agent tests). |
| ../experiments | Scenarios, per-game JSONL (360 final games), analysis, manifests. |
| ../figures | final_score_summary.png, paired_improvements.png. |
| ../env | Build record/logs; smoke test. |
| ../scripts | Reproduction scripts (open them before changing paths). |

## Environment actually used

- WSL2 Debian 12; RTX 2060 6GB (sm_75); Python 3.11.9; torch 2.4.1+cu124;
  CUDA 12.4.99; GCC 12.2; pybind11 2.14.0.
- Torch environment path on this machine: /home/wutianyi/micromamba/envs/torch/bin/python
  (it is referenced by the scripts; adjust for another machine).
- The official extension is built without source patches by scripts/build_ataraxos.sh to
  repos/ataraxos/build/pystratego.cpython-311-x86_64-linux-gnu.so (10.4 MB).
- Dependencies added: tabulate, typeguard, pynvml, matplotlib, wandb==0.16.1,
  numpy==1.26.4.  (wandb 0.16.1 is imported by pyengine.utils through multi_counter and
  does not import under numpy 2.x.)
- OMP_NUM_THREADS=1 is recommended for concurrent runs on this 16-thread machine: in our
  benchmarks it made single-env games faster than default threading.

## Quick checks

```bash
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0

python -m unittest discover -s study/tests -v     # 106 tests, ~7 s
python -m study.run_eval --help
python -m study.analyze --help
```

Run one pair (writes to the given JSONL; resume is default on for run_eval):

```bash
python -m study.run_eval make-scenarios --pairs 1 --seed 12345 --out /tmp/sc.json
python -m study.run_eval run --agent llm_generic --opponent ataraxos \
  --scenario-file /tmp/sc.json --out /tmp/one.jsonl --run-id smoke
```

The final results were produced by the exact commands in scripts/run_final_main.sh and
scripts/run_final_baselines.sh (six parallel shards each; OMP_NUM_THREADS=1).
The final scenario was generated after candidate code freeze (seed in final_design.json).

## Important interpretation notes

- We evaluated **Ataraxos-42400 EMA move network only** (policy-only, no search, no belief
  network) — not the full 2218-Elo Ataraxos system.  See report.md §1 and §7.
- Both sides used setups sampled from the official EMA arrangement pool.  This is a
  move-policy comparison with fixed setup distribution, not a test of LLM-designed setups.
- `llm_openbook` uses the public 1000-setup pool as a prior (T2). It is not closed-book.
- `llm_oracle` is a cheating information ablation for a fixed 1-ply heuristic. It is NOT
  a valid agent and NOT an upper bound for all possible programs.
- The auto-generated experiments/analysis/final_report.md includes a pooled Overall row and
  an oracle label. Do not quote the pooled row; report.md has the manually ordered table.
- Raw env exposes hidden truth fields (including uppercase letters in board_strs). Our
  generic/openbook agent does not read them (study/AUDIT.md). Do not treat the env object
  as an isolation boundary for future agents.
