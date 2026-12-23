#!/usr/bin/env bash
set -euo pipefail
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究/repos/ataraxos
cd /mnt/e/project/双陆棋研究/repos/ataraxos
python /mnt/e/project/双陆棋研究/env/logs/verify_import.py
