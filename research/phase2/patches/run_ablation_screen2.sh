#!/usr/bin/env bash
# Phase-2 ablation screen round 2: safety-based combinations on final pairs 0-9 (generic).
set -u
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir -p phase2/patches/results phase2/patches/logs
COMMON="--agent v2 --mode generic --scenario-file experiments/scenarios/final.json --pair-ids 0 1 2 3 4 5 6 7 8 9"

python -m phase2.eval.run_phase2_eval $COMMON --name abl_v1_safetyprob --preset v1 --features '{"safety_prob":true}' --weights '{"safety":1.0,"reveal":0.04,"risk":0.0}' --out phase2/patches/results/abl_v1_safetyprob.jsonl --run-id abl_v1_safetyprob > phase2/patches/logs/abl_v1_safetyprob.log 2>&1 &
p1=$!
python -m phase2.eval.run_phase2_eval $COMMON --name abl_safety1_reach --preset v1 --features '{"reach_threat":true}' --weights '{"safety":1.0,"reveal":0.04,"risk":0.0}' --out phase2/patches/results/abl_safety1_reach.jsonl --run-id abl_safety1_reach > phase2/patches/logs/abl_safety1_reach.log 2>&1 &
p2=$!
python -m phase2.eval.run_phase2_eval $COMMON --name abl_safety1_advcap --preset v1 --features '{"advance_cap":true}' --weights '{"safety":1.0,"reveal":0.04,"risk":0.0}' --out phase2/patches/results/abl_safety1_advcap.jsonl --run-id abl_safety1_advcap > phase2/patches/logs/abl_safety1_advcap.log 2>&1 &
p3=$!
python -m phase2.eval.run_phase2_eval $COMMON --name abl_safety1_bfs --preset v1 --features '{"bfs_flag_distance":true}' --weights '{"safety":1.0,"reveal":0.04,"risk":0.0}' --out phase2/patches/results/abl_safety1_bfs.jsonl --run-id abl_safety1_bfs > phase2/patches/logs/abl_safety1_bfs.log 2>&1 &
p4=$!
wait $p1 $p2 $p3 $p4
echo ABLATION_BATCH2_DONE
for n in abl_v1_safetyprob abl_safety1_reach abl_safety1_advcap abl_safety1_bfs; do echo ==== $n; grep -E "done in|Traceback|Error" phase2/patches/logs/$n.log | tail -2; done
