#!/usr/bin/env bash
# Re-run the final all-conditions analyses (same args as scripts/analyze_final_all.sh and
# scripts/analyze_final_extra.sh) into audit_logs and diff against the generated reports.
set -euo pipefail
cd /mnt/e/project/双陆棋研究
export PATH=/home/wutianyi/micromamba/envs/torch/bin:$PATH
export PYTHONPATH=/mnt/e/project/双陆棋研究:/mnt/e/project/双陆棋研究/repos/ataraxos

python -m study.analyze experiments/results/final \
  --compare llm_generic llm_openbook --compare llm_generic llm_heuristic_oracle --compare llm_openbook llm_heuristic_oracle \
  --out study/audit_logs/final_report_rerun.md --json-out study/audit_logs/final_report_rerun.json 2>&1 | tail -1
python -m study.analyze experiments/results/final \
  --compare greedy llm_generic --compare greedy llm_openbook --compare random greedy --compare llm_generic random \
  --out study/audit_logs/final_extra_comparisons_rerun.md --json-out study/audit_logs/final_extra_comparisons_rerun.json 2>&1 | tail -1

python - <<'PY'
import json, re
for name in ("final_report", "final_extra_comparisons"):
    a = json.load(open(f"experiments/analysis/{name}.json"))
    b = json.load(open(f"study/audit_logs/{name}_rerun.json"))
    ga = a["meta"].pop("generated_at"); gb = b["meta"].pop("generated_at")
    print(name, "json_equal_ignoring_generated_at:", a == b, "| generated_at:", ga, "->", gb)
    ma = re.sub(r"生成时间：.*", "生成时间：<TS>", open(f"experiments/analysis/{name}.md", encoding="utf-8").read())
    mb = re.sub(r"生成时间：.*", "生成时间：<TS>", open(f"study/audit_logs/{name}_rerun.md", encoding="utf-8").read())
    print(name, "md_equal_ignoring_timestamp:", ma == mb)
PY
