#!/usr/bin/env bash
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:$PATH
export MPLBACKEND=Agg
python phase2/figures/plot_loss_anatomy.py 2>&1