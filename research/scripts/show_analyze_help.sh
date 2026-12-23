#!/usr/bin/env bash
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
python study/analyze.py --help 2>&1 | head -80
echo ---STATS---
python study/stats.py --help 2>&1 | head -30