#!/usr/bin/env bash
PY=$HOME/micromamba/envs/torch/bin/python
$PY - <<'PY'
import ast, pathlib, sys
mods=set()
for p in pathlib.Path('repos/ataraxos/pyengine').rglob('*.py'):
    try: t=ast.parse(p.read_text())
    except: continue
    for n in ast.walk(t):
        if isinstance(n, ast.Import):
            for a in n.names: mods.add(a.name.split('.')[0])
        elif isinstance(n, ast.ImportFrom) and n.module and n.level==0: mods.add(n.module.split('.')[0])
print('modules:', sorted(mods))
for m in sorted(mods):
    try: __import__(m); print('OK',m)
    except Exception as e: print('MISSING',m, type(e).__name__, str(e)[:120])
PY