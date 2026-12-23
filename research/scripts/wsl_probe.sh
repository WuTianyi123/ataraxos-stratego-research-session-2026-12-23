#!/usr/bin/env bash
set -u
echo '---TOOLS---'
for x in conda micromamba mamba uv pip pip3 nvcc cmake ninja nvidia-smi git; do printf '%s: ' "$x"; command -v "$x" || true; done
echo '---CUDA---'
/usr/local/cuda/bin/nvcc --version 2>&1 | tail -3
ls -d /usr/local/cuda* 2>/dev/null
echo '---PY---'
python3 --version
python3 -m pip --version 2>&1 | head -2
echo '---LINUX---'
cat /etc/os-release | head -4
echo '---DOCKER---'
docker --version 2>&1 | head -1
echo '---DONE---'