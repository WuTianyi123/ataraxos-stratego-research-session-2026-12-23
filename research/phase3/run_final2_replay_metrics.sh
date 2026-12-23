#!/usr/bin/env bash
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1
python phase3/final2_replay_metrics.py 2>&1 | tee phase3/final2_metrics.log