#!/usr/bin/env bash
set -u
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir -p phase2/eval/results phase2/eval/logs
for mode in generic openbook; do
  ( python phase2/search/run_search_eval.py --mode $mode --opponent ataraxos --scenario-file experiments/scenarios/final.json --pairs 0 1 2 3 4 5 6 7 8 9 --n-worlds 8 --top-k 6 --search-weight 1.0 --name screen_search_${mode}_w8k6 --out phase2/eval/results/screen_search_${mode}_w8k6.jsonl > phase2/eval/logs/screen_search_${mode}_w8k6.log 2>&1; echo DONE $mode $? ) &
done
wait
echo ALL_DONE
for f in phase2/eval/logs/screen_search_*.log; do echo ==== $f; grep -E 'outcome=|search-eval|Traceback|Error' $f | tail -4; done