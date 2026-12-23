"""Write a SHA-256 freeze manifest for candidate/analysis code before final scenario generation."""
from __future__ import annotations
import hashlib, json, os, platform, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

FILE_GLOBS = [
    "study/arena.py", "study/run_eval.py", "study/inspect_env.py",
    "study/PROTOCOL.md",
    "study/agents/__init__.py", "study/agents/heuristic.py", "study/agents/baselines.py", "study/agents/oracle.py",
    "study/tests/test_heuristic.py", "study/tests/test_baselines.py", "study/tests/test_stats.py",
    "study/stats.py", "study/analyze.py",
    "scripts/build_ataraxos.sh",
]

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def main():
    entries = {}
    for rel in FILE_GLOBS:
        p = ROOT / rel
        if p.exists():
            st = p.stat()
            entries[rel] = {"sha256": sha256(p), "size": st.st_size}
        else:
            entries[rel] = {"missing": True}
    weights = {}
    for rel in ["repos/ataraxos/pretrained/final_run/model42400.pthm", "repos/ataraxos/pretrained/final_run/ema_arrangements42400.pkl"]:
        p = ROOT / rel
        if p.exists():
            weights[rel] = {"sha256": sha256(p), "size": p.stat().st_size}
    manifest = {
        "schema": "strategro-study-freeze-v1",
        "created_at_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "note": "Candidate/analysis code frozen before final scenario seed generation. No code edits after this point (documentation/report edits allowed).",
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "files": entries,
        "weights": weights,
        "official_repo_commit_from_zip": "92db29e8ffc323b1b8a2804b5c3f84695d036b05",
    }
    out = ROOT / "experiments" / "freeze_manifest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", out)
    print(json.dumps({k: v.get("sha256", "MISSING")[:16] for k,v in entries.items()}, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()