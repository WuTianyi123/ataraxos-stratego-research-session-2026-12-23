#!/usr/bin/env bash
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
SECONDS=0
python -m study.run_eval run --agent llm_generic --opponent ataraxos --scenario-file experiments/scenarios/dev.json --out /tmp/omp1_test.jsonl --run-id omp1_test --start 0 --end 1 --no-resume
echo ELAPSED=$SECONDS
ls -l /tmp/omp1_test.jsonl 2>/dev/null