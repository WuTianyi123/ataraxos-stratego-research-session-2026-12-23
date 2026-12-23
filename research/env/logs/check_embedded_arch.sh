#!/usr/bin/env bash
set -uo pipefail
export PATH=/usr/local/cuda/bin:$PATH
SO=/mnt/e/project/双陆棋研究/repos/ataraxos/build/pystratego.cpython-311-x86_64-linux-gnu.so
echo "== cuobjdump --list-elf =="
cuobjdump --list-elf "$SO" 2>&1 | head -20
echo "== cuobjdump --list-ptx =="
cuobjdump --list-ptx "$SO" 2>&1 | head -20
echo "== nvcc default arch =="
nvcc --help 2>&1 | grep -i -A2 'default.*arch' | head -10
