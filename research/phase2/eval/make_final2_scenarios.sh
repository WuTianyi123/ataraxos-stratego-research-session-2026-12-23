#!/usr/bin/env bash
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
python -m study.run_eval make-scenarios --pairs 20 --out experiments/scenarios/final2.json 2>&1 | tail -3
cat experiments/scenarios/final2.json | head -4