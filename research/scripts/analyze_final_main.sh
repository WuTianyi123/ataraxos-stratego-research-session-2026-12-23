#!/usr/bin/env bash
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
python -m study.analyze experiments/results/final --compare llm_generic llm_openbook --compare llm_generic llm_heuristic_oracle --compare llm_openbook llm_heuristic_oracle --out experiments/analysis/final_main_report.md --json-out experiments/analysis/final_main_report.json 2>&1 | tail -20
sed -n '1,80p' experiments/analysis/final_main_report.md