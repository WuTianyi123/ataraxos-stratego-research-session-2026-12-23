#!/usr/bin/env bash
set -euo pipefail
VENV=$HOME/venvs/ataraxos
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv --without-pip "$VENV"
fi
"$VENV/bin/python" /tmp/get-pip.py --no-warn-script-location
"$VENV/bin/python" -m pip --version
"$VENV/bin/python" -m pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple
"$VENV/bin/python" -m pip config set global.trusted-host pypi.tuna.tsinghua.edu.cn
"$VENV/bin/python" -m pip install --upgrade 'cmake==3.27.9' ninja setuptools wheel
"$VENV/bin/python" -m cmake --version | head -1