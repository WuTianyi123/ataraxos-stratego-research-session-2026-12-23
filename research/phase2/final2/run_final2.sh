#!/usr/bin/env bash
set -u
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
SC=experiments/scenarios/final2.json
OUT=phase2/final2/results
LOG=phase2/final2/logs
mkdir -p $OUT $LOG
# v1 generic baseline, 2 shards
for shard in 0 1; do
  start=$((shard*10)); end=$((start+10))
  ( python -m phase2.eval.run_phase2_eval --agent v1 --mode generic --name v1_generic --scenario-file $SC --start $start --end $end --out $OUT/v1_generic_s${shard}.jsonl --run-id final2_v1_generic > $LOG/v1_generic_s${shard}.log 2>&1; echo DONE v1g $shard $? ) &
  ( python -m phase2.eval.run_phase2_eval --agent v1 --mode generic --name v1_safety1 --scenario-file $SC --start $start --end $end --weights '{"safety":1.0}' --out $OUT/v1_safety1_s${shard}.jsonl --run-id final2_v1_safety1 > $LOG/v1_safety1_s${shard}.log 2>&1; echo DONE v1s $shard $? ) &
  ( python -m phase2.eval.run_phase2_eval --agent v1 --mode openbook --name v1_openbook --scenario-file $SC --start $start --end $end --out $OUT/v1_openbook_s${shard}.jsonl --run-id final2_v1_openbook > $LOG/v1_openbook_s${shard}.log 2>&1; echo DONE v1o $shard $? ) &
done
# search openbook 2 shards (explicit pair lists)
( python phase2/search/run_search_eval.py --mode openbook --opponent ataraxos --scenario-file $SC --pairs 0 1 2 3 4 5 6 7 8 9 --n-worlds 8 --top-k 6 --search-weight 1.0 --name search_openbook --out $OUT/search_openbook_s0.jsonl > $LOG/search_openbook_s0.log 2>&1; echo DONE srch 0 $? ) &
( python phase2/search/run_search_eval.py --mode openbook --opponent ataraxos --scenario-file $SC --pairs 10 11 12 13 14 15 16 17 18 19 --n-worlds 8 --top-k 6 --search-weight 1.0 --name search_openbook --out $OUT/search_openbook_s1.jsonl > $LOG/search_openbook_s1.log 2>&1; echo DONE srch 1 $? ) &
wait
echo ALL_DONE
for f in $LOG/*.log; do echo ==== $f; grep -E 'outcome=|run_eval|phase2-eval|search-eval|Traceback|Error' $f | tail -2; done