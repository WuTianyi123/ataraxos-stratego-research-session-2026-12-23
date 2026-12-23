#!/usr/bin/env bash
set -u
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
SC=experiments/scenarios/final.json
OUT=experiments/results/final
mkdir -p $OUT env/logs/final
pids=()
for agent in llm_generic llm_openbook llm_oracle; do
  for shard in 0 1; do
    start=$((shard*15)); end=$((start+15))
    ( python -m study.run_eval run --agent $agent --opponent ataraxos --scenario-file $SC --out $OUT/${agent}_vs_ataraxos_s${shard}.jsonl --run-id final_${agent}_vs_ataraxos --start $start --end $end > env/logs/final/${agent}_s${shard}.log 2>&1; echo DONE $agent $shard $? ) &
    pids+=($!)
  done
done
for pid in "${pids[@]}"; do wait $pid; done
echo ALL_DONE
for f in env/logs/final/*.log; do echo ==== $f; grep -E 'run_eval|outcome=|Traceback|Error|error' $f | tail -6; done