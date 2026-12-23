#!/usr/bin/env bash
set -u
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir -p phase2/eval/results phase2/eval/logs
for mode in generic openbook; do
  ( python -m phase2.eval.run_phase2_eval --agent v2 --mode $mode --name v2r_${mode}_default --scenario-file experiments/scenarios/final.json --pair-ids 0 1 2 3 4 5 6 7 8 9 --out phase2/eval/results/screen_v2r_${mode}_default.jsonl --run-id screen_v2r_${mode}_default > phase2/eval/logs/screen_v2r_${mode}_default.log 2>&1; echo DONE $mode $? ) &
done
wait
echo ALL_DONE
for f in phase2/eval/logs/screen_v2r_*.log; do echo ==== $f; grep -E 'outcome=|phase2-eval|Traceback|Error' $f | tail -4; done