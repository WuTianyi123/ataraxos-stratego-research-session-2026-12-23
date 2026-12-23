#!/usr/bin/env bash
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
python -m study.analyze experiments/results/smoke_ataraxos_vs_random.jsonl experiments/results/dev_generic_vs_ataraxos.jsonl --out experiments/analysis/prelim.md --json-out experiments/analysis/prelim.json --no-timestamp 2>&1 | tail -80