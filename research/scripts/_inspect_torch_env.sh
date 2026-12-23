#!/usr/bin/env bash
set +e
PY=$HOME/micromamba/envs/torch/bin/python
$PY --version
$PY -c 'import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available(), torch.cuda.get_device_name(0)); print(torch._C._GLIBCXX_USE_CXX11_ABI)' 2>&1
$PY -m pip list 2>/dev/null | grep -Ei 'torch|numpy|einops|scipy|h5py|yaml|parameterized|pyrallis|wandb|tabulate|flask|pynvml|matplotlib'
echo ---other envs---
for e in mpart agentless; do echo $e; ls $HOME/micromamba/envs/$e/bin/python 2>/dev/null; $HOME/micromamba/envs/$e/bin/python -c 'import torch; print(torch.__version__)' 2>&1 | head -2; done