#!/usr/bin/env bash
set -u
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
OUT=phase4/screen/results; LOG=phase4/screen/logs; mkdir -p $OUT $LOG
SC=experiments/scenarios/final.json
# four theory-guided arms x two modes, pairs 0-9 (same dev screen as phase 2)
for spec in 'miner {"miner_discipline":1.0,"bomb_hunt":0.5}' 'tie {"tie_aversion":0.3}' 'ace {"ace_risk":1.0}' 'all {"miner_discipline":1.0,"bomb_hunt":0.5,"tie_aversion":0.3,"ace_risk":1.0}'; do
  set -- $spec; arm=$1; vw=$2
  for mode in generic openbook; do
    ( python -m phase2.eval.run_phase2_eval --agent v3 --mode $mode --name v3_${arm}_${mode} --preset v1 --v3-weights "$vw" --scenario-file $SC --pair-ids 0 1 2 3 4 5 6 7 8 9 --out $OUT/v3_${arm}_${mode}.jsonl --run-id screen_v3_${arm}_${mode} > $LOG/v3_${arm}_${mode}.log 2>&1; echo DONE $arm $mode $? ) &
  done
done
wait
echo ALL_DONE