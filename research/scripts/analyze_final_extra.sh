#!/usr/bin/env bash
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
python -m study.analyze experiments/results/final --compare greedy llm_generic --compare greedy llm_openbook --compare random greedy --compare llm_generic random --out experiments/analysis/final_extra_comparisons.md --json-out experiments/analysis/final_extra_comparisons.json 2>&1 | tail -5
sed -n '/## 3. 配对比较/,/## 4/p' experiments/analysis/final_extra_comparisons.md | head -30