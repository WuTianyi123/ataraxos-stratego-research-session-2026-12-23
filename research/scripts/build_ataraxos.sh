#!/usr/bin/env bash
# Build the official Ataraxos CUDA / pybind11 extension ("pystratego") in WSL Debian 12.
#
# Environment (pre-existing, reused; do NOT reinstall torch):
#   - torch 2.4.1+cu124, Python 3.11.9, torch._C._GLIBCXX_USE_CXX11_ABI == False
#     at /home/wutianyi/micromamba/envs/torch/bin/python
#   - CUDA toolkit 12.4 (nvcc) at /usr/local/cuda
#   - cmake / ninja from /home/wutianyi/venvs/ataraxos/bin or PATH
# Target GPU: RTX 2060 (sm_75), 6 GiB.
#
# Usage (from Windows PowerShell):
#   wsl -- bash /mnt/e/project/双陆棋研究/scripts/build_ataraxos.sh [configure|build|all]
#
# Logs are written to env/logs/{cmake_configure,build_ninja}.log.
set -euo pipefail

export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
ROOT=/mnt/e/project/双陆棋研究
REPO="$ROOT/repos/ataraxos"
BUILD="$REPO/build"
LOGS="$ROOT/env/logs"
JOBS="${JOBS:-4}"   # 16 threads but only 16 GB RAM -> keep CUDA compile parallelism modest

mkdir -p "$LOGS" "$BUILD"
cd "$REPO"

# Sanity: the python used by CMake's get_pybind_flags.py / torch must be the torch env python.
echo "[build_ataraxos] python=$(command -v python) $(python --version 2>&1)"
echo "[build_ataraxos] nvcc=$(command -v nvcc) | $(nvcc --version | tail -1)"
echo "[build_ataraxos] cmake=$(command -v cmake) $(cmake --version | head -1)"
python - <<'PY'
import torch
print("[build_ataraxos] torch=%s cuda=%s avail=%s abi=%s" % (
    torch.__version__, torch.version.cuda, torch.cuda.is_available(),
    torch._C._GLIBCXX_USE_CXX11_ABI))
PY

do_configure() {
  cmake -S . -B "$BUILD" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_CUDA_ARCHITECTURES=75 \
    -DCMAKE_CUDA_COMPILER=/usr/local/cuda/bin/nvcc \
    2>&1 | tee "$LOGS/cmake_configure.log"
}

do_build() {
  ninja -C "$BUILD" -j "$JOBS" 2>&1 | tee "$LOGS/build_ninja.log"
  echo "[build_ataraxos] built module(s):"
  find "$BUILD" -maxdepth 1 -name 'pystratego*.so' -ls
}

case "${1:-all}" in
  configure) do_configure ;;
  build) do_build ;;
  all) do_configure; do_build ;;
  *) echo "usage: $0 [configure|build|all]" >&2; exit 2 ;;
esac
