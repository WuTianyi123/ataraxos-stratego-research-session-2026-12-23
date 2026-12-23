#!/usr/bin/env bash
set -u
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir -p phase2/eval/results phase2/eval/logs
for spec in 'v1_def1 {"defense":1.0}' 'v1_safety1 {"safety":1.0}'; do
  set -- $spec; name=$1; wjson=$2
  ( python -m phase2.eval.run_phase2_eval --agent v1 --mode generic --name $name --scenario-file experiments/scenarios/final.json --pair-ids 0 1 2 3 4 5 6 7 8 9 --weights "$wjson" --out phase2/eval/results/screen_${name}.jsonl --run-id screen_${name} > phase2/eval/logs/screen_${name}.log 2>&1; echo DONE $name $? ) &
done
wait
echo ALL_DONE