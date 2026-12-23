#!/usr/bin/env bash
set -euo pipefail
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/usr/local/cuda/bin:$PATH
cd "/mnt/e/project/双陆棋研究/repos/ataraxos/build"
ninja -t commands > /tmp/ataraxos_all_commands.txt
grep -m1 nvcc /tmp/ataraxos_all_commands.txt > /tmp/ataraxos_nvcc_cmd.txt
echo "chars: $(wc -c < /tmp/ataraxos_nvcc_cmd.txt)"
grep -o -- '--generate-code[^ ]*\|-gencode[^ ]*\|-arch[^ ]*\|sm_75\|compute_75' /tmp/ataraxos_nvcc_cmd.txt || echo "NO ARCH FLAG FOUND"
tail -c 600 /tmp/ataraxos_nvcc_cmd.txt
echo
