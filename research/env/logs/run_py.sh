#!/usr/bin/env bash
# Convenience runner: torch-env python with PYTHONPATH set to the ataraxos repo.
set -euo pipefail
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究/repos/ataraxos
cd /mnt/e/project/双陆棋研究/repos/ataraxos
exec python "$@"
