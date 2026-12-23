#!/usr/bin/env bash
set -euo pipefail
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/usr/local/cuda/bin:$PATH
cd "/mnt/e/project/双陆棋研究/repos/ataraxos/build"
python - <<'PY'
rows = open(".ninja_log").read().splitlines()
starts, ends = [], []
for line in rows[1:]:
    parts = line.split("\t")
    starts.append(int(parts[0])); ends.append(int(parts[1]))
print("n_edges:", len(starts), "min_start_ms:", min(starts), "max_end_ms:", max(ends),
      "duration_s:", round((max(ends)-min(starts))/1000, 1))
edges = sorted(((int(l.split("\t")[1])-int(l.split("\t")[0]), l.split("\t")[3]) for l in rows[1:]), reverse=True)[:15]
for d, name in edges: print(round(d/1000,1), name)
PY
stat -c '%n %s %y' pystratego*.so
