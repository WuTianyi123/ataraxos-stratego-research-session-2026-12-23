#!/usr/bin/env bash
set -uo pipefail
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
echo "== date =="; date -Is
echo "== os =="; cat /etc/os-release | head -4
echo "== kernel =="; uname -a
echo "== cpu/mem =="; nproc; lscpu | grep -E 'Model name|^CPU\(s\)|Thread|Core' | head -5; free -h | head -2
echo "== disk =="; df -h /mnt/e | tail -1
echo "== gpu =="; nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv; nvidia-smi | head -15
echo "== toolchain =="
python --version; which python
python -c 'import torch; print("torch", torch.__version__, "cuda", torch.version.cuda, "abi", torch._C._GLIBCXX_USE_CXX11_ABI)'
cmake --version | head -1; which cmake
nvcc --version | tail -1; g++ --version | head -1; ninja --version
python -c 'import importlib.metadata as m; print({k: m.version(k) for k in ["numpy","wandb","einops","scipy","tabulate","typeguard","torch"]})'
echo "== so =="; ls -l --time-style=full-iso /mnt/e/project/双陆棋研究/repos/ataraxos/build/pystratego*.so
echo "== build log errors =="; grep -c -i 'error' /mnt/e/project/双陆棋研究/env/logs/build_ninja.log || true
grep -ci 'FAILED\|build stopped' /mnt/e/project/双陆棋研究/env/logs/build_ninja.log || true
