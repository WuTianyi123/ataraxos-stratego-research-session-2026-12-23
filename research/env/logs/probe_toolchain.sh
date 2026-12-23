#!/usr/bin/env bash
set -u
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
cd /mnt/e/project/双陆棋研究/repos/ataraxos || exit 1
echo '=== pwd ==='; pwd
echo '=== pybind flags ==='; python get_pybind_flags.py; echo
echo '=== pybind11 dir ==='; ls -la pybind11 | head -20; ls pybind11/CMakeLists.txt 2>&1
echo '=== torch libs ==='; ls $(python -c 'import torch,os; print(os.path.dirname(torch.__file__))')/lib | head -30
echo '=== nvcc host compiler ==='; nvcc --version | tail -1
echo '=== cmake paths ==='; ls -la /home/wutianyi/venvs/ataraxos/bin/cmake /home/wutianyi/venvs/ataraxos/bin/ 2>&1 | head; which -a cmake
echo '=== torch cuda arch support ==='; python -c 'import torch; print(torch.cuda.get_arch_list())'
echo '=== tests imports ==='; ls tests | head; ls scripts