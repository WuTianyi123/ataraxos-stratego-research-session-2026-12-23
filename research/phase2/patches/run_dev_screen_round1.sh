#!/usr/bin/env bash
# Round-1 dev screen on phase-1 dev.json (4 pairs = 8 games). DEV ONLY.
set -u
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir -p phase2/patches/results phase2/patches/logs
python phase2/patches/eval_v2_dev.py --tag v2core --weights '{"risk": 0.0, "reveal": 0.04}' > phase2/patches/logs/dev_v2core.log 2>&1 &
p1=$!
python phase2/patches/eval_v2_dev.py --tag v2risk > phase2/patches/logs/dev_v2risk.log 2>&1 &
p2=$!
wait $p1 $p2
echo ROUND1_DONE
for f in phase2/patches/logs/dev_v2core.log phase2/patches/logs/dev_v2risk.log; do echo ==== $f; grep -E "outcome=|SUMMARY|Traceback|Error" $f | tail -8; done
