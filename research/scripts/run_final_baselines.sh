#!/usr/bin/env bash
set -u
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
SC=experiments/scenarios/final.json
OUT=experiments/results/final
mkdir -p $OUT env/logs/final_baselines
pids=()
for spec in 'random ataraxos final_random_vs_ataraxos' 'greedy ataraxos final_greedy_vs_ataraxos' 'llm_generic random final_llm_generic_vs_random'; do
  set -- $spec; agent=$1; opp=$2; rid=$3
  for shard in 0 1; do
    start=$((shard*15)); end=$((start+15))
    ( python -m study.run_eval run --agent $agent --opponent $opp --scenario-file $SC --out $OUT/${rid}_s${shard}.jsonl --run-id $rid --start $start --end $end > env/logs/final_baselines/${rid}_s${shard}.log 2>&1; echo DONE $rid $shard $? ) &
    pids+=($!)
  done
done
for pid in "${pids[@]}"; do wait $pid; done
echo ALL_DONE
for f in env/logs/final_baselines/*.log; do echo ==== $f; grep -E 'run_eval|outcome=|Traceback|Error' $f | tail -3; done