#!/usr/bin/env bash
# Phase-2 replay diagnostics: 180 LLM-vs-Ataraxos games.
# Usage: wsl -- bash '/mnt/e/project/双陆棋研究/phase2/scripts/run_replay_analysis.sh'
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
python -u phase2/scripts/replay_analysis.py --workers "${WORKERS:-4}" --out-dir phase2/analysis "$@"
