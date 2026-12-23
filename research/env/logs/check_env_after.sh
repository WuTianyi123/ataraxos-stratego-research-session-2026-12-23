#!/usr/bin/env bash
set -euo pipefail
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
cd /mnt/e/project/双陆棋研究/repos/ataraxos
export PYTHONPATH=/mnt/e/project/双陆棋研究/repos/ataraxos
python - <<'PY'
import numpy, wandb, torch
print("numpy", numpy.__version__, "wandb", wandb.__version__, "torch", torch.__version__)
from pyengine.utils import get_pystratego
p = get_pystratego()
print("PLAIN IMPORT OK", p.NUM_ACTIONS, p.NUM_BOARD_STATE_CHANNELS, getattr(p, "__file__", None))
PY
