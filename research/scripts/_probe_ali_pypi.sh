#!/usr/bin/env bash
set -u
curl -sS --max-time 20 https://mirrors.aliyun.com/pypi/simple/nvidia-cudnn-cu12/ -o /tmp/ali_cudnn.html
echo size $(stat -c %s /tmp/ali_cudnn.html)
grep -o 'href="[^"]*nvidia_cudnn_cu12-9.1.0.70[^"]*"' /tmp/ali_cudnn.html | tail -2
grep -o 'href="[^"]*nvidia_cudnn_cu12-9.1.0.70[^"]*"' /tmp/ali_cudnn.html | tail -1 | sed 's/href="//;s/"$//'
# speed test first 20MB of the wheel
URL=$(grep -o 'href="[^"]*nvidia_cudnn_cu12-9.1.0.70[^"]*"' /tmp/ali_cudnn.html | tail -1 | sed 's/href="//;s/"$//')
BASE=https://mirrors.aliyun.com/pypi/simple/nvidia-cudnn-cu12/
curl -sS -L --max-time 15 -r 0-20971519 -o /tmp/ali_cudnn.test -w '%{http_code} %{size_download} %{speed_download}\n' "$BASE$URL"