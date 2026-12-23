#!/usr/bin/env bash
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
python -m study.analyze phase2/final2/results --compare v1_generic v1_safety1 --compare v1_openbook search_openbook --compare v1_generic v1_openbook --compare v1_safety1 v1_openbook --out phase2/final2/report.md --json-out phase2/final2/report.json 2>&1 | tail -10
sed -n '1,72p' phase2/final2/report.md