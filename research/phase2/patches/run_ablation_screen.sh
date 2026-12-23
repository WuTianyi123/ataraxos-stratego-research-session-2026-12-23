#!/usr/bin/env bash
# Phase-2 single-factor ablation screen on phase1 final pairs 0-9 (generic only).
# Each config is v1 baseline + ONE v2 patch (or v2core); weights override restores
# the v1 weights because the v2 base weight preset changes safety/reveal/risk.
set -u
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir -p phase2/patches/results phase2/patches/logs
SC=experiments/scenarios/final.json
COMMON="--agent v2 --mode generic --scenario-file $SC --pair-ids 0 1 2 3 4 5 6 7 8 9"

# (a) v1 + hidden-attack loss aversion (risk=1.0) only
python -m phase2.eval.run_phase2_eval $COMMON --name abl_v1_risk --preset v1 --weights '{"risk":1.0}' --out phase2/patches/results/abl_v1_risk.jsonl --run-id abl_v1_risk > phase2/patches/logs/abl_v1_risk.log 2>&1 &
p1=$!
# (c) v1 + advance_cap only
python -m phase2.eval.run_phase2_eval $COMMON --name abl_v1_advcap --preset v1 --features '{"advance_cap":true}' --weights '{"safety":0.5,"reveal":0.04,"risk":0.0}' --out phase2/patches/results/abl_v1_advcap.jsonl --run-id abl_v1_advcap > phase2/patches/logs/abl_v1_advcap.log 2>&1 &
p2=$!
# (d) v1 + flag_prior_strong only
python -m phase2.eval.run_phase2_eval $COMMON --name abl_v1_flagprior --preset v1 --features '{"flag_prior_strong":true}' --weights '{"safety":0.5,"reveal":0.04,"risk":0.0}' --out phase2/patches/results/abl_v1_flagprior.jsonl --run-id abl_v1_flagprior > phase2/patches/logs/abl_v1_flagprior.log 2>&1 &
p3=$!
# (e) v1 + tie_break only
python -m phase2.eval.run_phase2_eval $COMMON --name abl_v1_tiebreak --preset v1 --features '{"tie_break":true}' --weights '{"safety":0.5,"reveal":0.04,"risk":0.0}' --out phase2/patches/results/abl_v1_tiebreak.jsonl --run-id abl_v1_tiebreak > phase2/patches/logs/abl_v1_tiebreak.log 2>&1 &
p4=$!
wait $p1 $p2 $p3 $p4
echo ABLATION_BATCH1_DONE
for n in abl_v1_risk abl_v1_advcap abl_v1_flagprior abl_v1_tiebreak; do echo ==== $n; grep -E "done in|Traceback|Error" phase2/patches/logs/$n.log | tail -3; done
