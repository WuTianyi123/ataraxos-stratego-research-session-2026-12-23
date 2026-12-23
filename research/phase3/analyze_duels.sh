#!/usr/bin/env bash
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
python -m study.analyze phase3/duels/results --out phase3/duels/report.md --json-out phase3/duels/report.json 2>&1 | tail -5
sed -n '1,38p' phase3/duels/report.md