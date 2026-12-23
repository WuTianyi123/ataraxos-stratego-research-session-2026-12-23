#!/usr/bin/env bash
set -uo pipefail
CM=/home/wutianyi/micromamba/envs/torch/lib/python3.11/site-packages/cmake/data/share/cmake-3.31/Modules
grep -n 'CMAKE_CUDA_ARCHITECTURES' $CM/CMakeCUDAInformation.cmake | head -30
