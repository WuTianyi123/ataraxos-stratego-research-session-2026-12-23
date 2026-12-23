#!/usr/bin/env bash
set -euo pipefail
PY=$HOME/micromamba/envs/torch/bin/python
$PY -m pip install --no-cache-dir tabulate typeguard pynvml matplotlib 2>&1 | tail -20
$PY - <<'PY'
for m in ['tabulate','typeguard','pynvml','matplotlib','torch']:
    mod=__import__(m); print('OK', m, getattr(mod,'__version__',''))
PY