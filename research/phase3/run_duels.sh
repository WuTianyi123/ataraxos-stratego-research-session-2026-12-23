#!/usr/bin/env bash
set -u
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
OUT=phase3/duels/results; LOG=phase3/duels/logs; mkdir -p $OUT $LOG
for shard in 0 1; do
  start=$((shard*10)); end=$((start+10))
  ( python phase3/duel_eval.py --challenger v1_safety1 --opponent v1_generic --start $start --end $end --out $OUT/safety1_vs_generic_s${shard}.jsonl --run-id duel_safety1_vs_generic > $LOG/safety1_vs_generic_s${shard}.log 2>&1; echo DONE sg $shard $? ) &
  ( python phase3/duel_eval.py --challenger search_openbook --opponent v1_openbook --start $start --end $end --out $OUT/search_openbook_vs_v1openbook_s${shard}.jsonl --run-id duel_search_openbook_vs_v1openbook > $LOG/search_openbook_vs_v1openbook_s${shard}.log 2>&1; echo DONE so $shard $? ) &
done
wait
echo ALL_DONE
for f in $LOG/*.log; do echo ==== $f; grep -E 'outcome=|duel|Traceback|Error' $f | tail -2; done