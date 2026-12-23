#!/usr/bin/env bash
set -euo pipefail
PY=$HOME/micromamba/envs/torch/bin/python
$PY -m pip install --no-cache-dir wandb==0.16.1 2>&1 | tail -8
$PY -c 'import wandb; print(wandb.__version__)'