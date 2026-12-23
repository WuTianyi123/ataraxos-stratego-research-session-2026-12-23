#!/usr/bin/env bash
set -u
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir -p phase2/eval/results phase2/eval/logs
( python -m phase2.eval.run_phase2_eval --agent v1 --mode openbook --name v1_safety1_openbook --scenario-file experiments/scenarios/final.json --pair-ids 0 1 2 3 4 5 6 7 8 9 --weights '{"safety":1.0}' --out phase2/eval/results/screen_v1_safety1_openbook.jsonl --run-id screen_v1_safety1_openbook > phase2/eval/logs/screen_v1_safety1_openbook.log 2>&1; echo DONE ob $? ) &
( python -m phase2.eval.run_phase2_eval --agent v1 --mode generic --name v1_safety1 --scenario-file experiments/scenarios/final.json --start 10 --end 20 --weights '{"safety":1.0}' --out phase2/eval/results/screen_v1_safety1_rest10.jsonl --run-id screen_v1_safety1_rest10 > phase2/eval/logs/screen_v1_safety1_rest10.log 2>&1; echo DONE r10 $? ) &
( python -m phase2.eval.run_phase2_eval --agent v1 --mode generic --name v1_safety1 --scenario-file experiments/scenarios/final.json --start 20 --end 30 --weights '{"safety":1.0}' --out phase2/eval/results/screen_v1_safety1_rest20.jsonl --run-id screen_v1_safety1_rest20 > phase2/eval/logs/screen_v1_safety1_rest20.log 2>&1; echo DONE r20 $? ) &
wait
echo ALL_DONE