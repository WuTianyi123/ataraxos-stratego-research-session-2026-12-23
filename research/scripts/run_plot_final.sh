#!/usr/bin/env bash
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:$PATH
export MPLBACKEND=Agg
python scripts/plot_final_results.py 2>&1