import os, zipfile
from pathlib import Path
ROOT = Path(r"E:\\project\\双陆棋研究")
ROOT = Path("E:/project/双陆棋研究")
items = ["report.md", "report_phase2.md", "README.md", "study", "experiments", "figures", "env", "scripts", "phase2", "phase3", "phase4", "report_phase3.md", "report_phase4.md",
         "research/ataraxos_dossier.md", "research/methods_dossier.md", "research/sources/evidence_manifest.json"]
files = []
for it in items:
    p = ROOT / it
    if p.is_file(): files.append(p)
    elif p.is_dir():
        for f in p.rglob("*"):
            if not f.is_file(): continue
            parts = f.relative_to(ROOT).parts
            if "sources" in parts or "__pycache__" in parts: continue
            if f.name == "decision_events.jsonl": continue  # 27MB raw event file stays in workspace
            files.append(f)
out = ROOT / "deliverables.zip"
if out.exists(): out.unlink()
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for f in sorted(set(files)):
        z.write(f, f.relative_to(ROOT).as_posix())
print("wrote", out, out.stat().st_size, "bytes", len(files), "files")