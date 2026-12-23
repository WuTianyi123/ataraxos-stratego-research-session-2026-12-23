#!/usr/bin/env bash
# Run the Ataraxos smoke test in WSL with the reused torch 2.4.1+cu124 env.
set -euo pipefail
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究/repos/ataraxos
cd /mnt/e/project/双陆棋研究/repos/ataraxos
LOGS=/mnt/e/project/双陆棋研究/env/logs
echo "=== nvidia-smi BEFORE ==="
nvidia-smi --query-gpu=name,memory.total,memory.used,memory.free,driver_version --format=csv
python -u /mnt/e/project/双陆棋研究/env/smoke_test_ataraxos.py "$@" 2>&1 | tee "$LOGS/smoke_test.log"
echo "=== nvidia-smi AFTER ==="
nvidia-smi --query-gpu=name,memory.total,memory.used,memory.free,driver_version --format=csv
