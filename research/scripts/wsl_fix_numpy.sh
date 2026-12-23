#!/usr/bin/env bash
set -euo pipefail
PY=$HOME/micromamba/envs/torch/bin/python
$PY -m pip install --no-cache-dir 'numpy==1.26.4' 2>&1 | tail -3
$PY - <<'PY'
import numpy, wandb, torch, scipy, matplotlib
print('numpy', numpy.__version__, 'wandb', wandb.__version__, 'torch', torch.__version__, 'scipy', scipy.__version__)
PY