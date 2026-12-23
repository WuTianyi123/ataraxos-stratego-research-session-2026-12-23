#!/usr/bin/env bash
set -u
echo '---TLS TUNA---'
curl -sS -I --max-time 20 https://pypi.tuna.tsinghua.edu.cn/simple/pip/ 2>&1 | head -3
echo '---PYTORCH INDEX---'
for u in https://download.pytorch.org/whl/cu124/torch/ https://mirrors.aliyun.com/pytorch-wheels/cu124/ https://mirrors.tuna.tsinghua.edu.cn/anaconda/cloud/pytorch/; do printf '%s ' "$u"; curl -sS -L --max-time 15 -o /dev/null -w '%{http_code} %{speed_download} %{size_download}\n' "$u" 2>&1 | tail -1; done
echo '---PIP WHEEL---'
curl -sS --max-time 30 https://pypi.tuna.tsinghua.edu.cn/simple/pip/ -o /tmp/pip_index.html
grep -o 'href="[^"]*pip-[^"]*-py3-none-any.whl[^"]*"' /tmp/pip_index.html | tail -3
echo '---GET PIP---'
curl -sS -L --max-time 30 -o /tmp/get-pip.py https://ghproxy.io/https://raw.githubusercontent.com/pypa/get-pip/main/public/get-pip.py && wc -c /tmp/get-pip.py
echo '---VENV---'
ls /tmp/testvenv/bin 2>/dev/null | head