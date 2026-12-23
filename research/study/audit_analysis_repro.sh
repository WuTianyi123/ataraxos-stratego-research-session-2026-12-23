#!/usr/bin/env bash
# Re-run the dev2 analysis with the exact command from scripts/analyze_dev2.sh and diff.
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos
mkdir -p study/audit_logs
python -m study.analyze experiments/results/dev/dev2_*_vs_ataraxos.jsonl \
  --compare llm_generic llm_openbook --compare llm_generic llm_oracle \
  --no-timestamp --out study/audit_logs/dev2_report_rerun.md \
  --json-out study/audit_logs/dev2_report_rerun.json 2>&1 | tail -2
python - <<'PY'
import json, hashlib
a = json.load(open("experiments/analysis/dev/dev2_report.json"))
b = json.load(open("study/audit_logs/dev2_report_rerun.json"))
# generated_at is empty in both (--no-timestamp)
print("json_equal:", a == b)
if a != b:
    for k in a:
        if a[k] != b.get(k): print("  differs:", k)
ma = open("experiments/analysis/dev/dev2_report.md", encoding="utf-8").read()
mb = open("study/audit_logs/dev2_report_rerun.md", encoding="utf-8").read()
print("md_equal:", ma == mb)
print("md_sha_orig:", hashlib.sha256(ma.encode()).hexdigest()[:16],
      "md_sha_rerun:", hashlib.sha256(mb.encode()).hexdigest()[:16])
PY
