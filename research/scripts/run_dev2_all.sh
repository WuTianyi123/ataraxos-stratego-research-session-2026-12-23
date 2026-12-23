#!/usr/bin/env bash
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
SC=experiments/scenarios/dev.json
for a in llm_generic llm_openbook llm_oracle; do
  ( python -m study.run_eval run --agent $a --opponent ataraxos --scenario-file $SC --out experiments/results/dev2_${a}_vs_ataraxos.jsonl --run-id dev2_${a}_vs_ataraxos > env/logs/dev2_${a}.log 2>&1; echo DONE_$a $? ) &
done
wait
for a in llm_generic llm_openbook llm_oracle; do echo ==== $a ====; grep -E '^\[dev2|Traceback|Error' env/logs/dev2_${a}.log | tail -12; done