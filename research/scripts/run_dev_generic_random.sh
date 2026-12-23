#!/usr/bin/env bash
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
python -m study.run_eval make-scenarios --pairs 4 --seed 20261224 --out experiments/scenarios/dev.json
python -m study.run_eval run --agent llm_generic --opponent random --scenario-file experiments/scenarios/dev.json --out experiments/results/dev_generic_vs_random.jsonl --run-id dev_generic_vs_random 2>&1 | tee env/logs/dev_generic_vs_random.log