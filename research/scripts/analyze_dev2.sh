#!/usr/bin/env bash
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
python -m study.analyze experiments/results/dev/dev2_*_vs_ataraxos.jsonl --compare llm_generic llm_openbook --compare llm_generic llm_oracle --no-timestamp --out experiments/analysis/dev/dev2_report.md --json-out experiments/analysis/dev/dev2_report.json 2>&1 | tail -20
python -m study.analyze experiments/results/dev/dev2_*_vs_ataraxos.jsonl --no-timestamp --out /tmp/dev2_report.md >/dev/null 2>&1; sed -n '1,30p' experiments/analysis/dev/dev2_report.md