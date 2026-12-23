#!/usr/bin/env bash
set -euo pipefail
source "$HOME/venvs/ataraxos/bin/activate"
python -m pip config set global.index-url https://mirrors.aliyun.com/pypi/simple/
python -m pip config set global.trusted-host mirrors.aliyun.com
WHL=/tmp/torch-2.5.1+cu124-cp311-cp311-linux_x86_64.whl
python -m pip install --no-cache-dir "$WHL"
python -m pip install --no-cache-dir 'numpy==1.26.4' 'einops==0.7.0' pyyaml==6.0.1 scipy==1.11.4 tabulate==0.9.0 parameterized==0.9.0 'h5py==3.11.0' 'matplotlib==3.8.2' 'pyrallis==0.3.1' typeguard==4.1.5 flask==2.3.3 flask-socketio==5.3 wandb==0.16.1 submitit==1.5.1 pynvml==12.0.0
python - <<'PY'
import torch, numpy, einops
print('torch', torch.__version__, 'cuda_available', torch.cuda.is_available(), 'device', torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)
print('cxx11_abi', torch._C._GLIBCXX_USE_CXX11_ABI)
PY