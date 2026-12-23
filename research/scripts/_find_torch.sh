#!/usr/bin/env bash
echo '---find torch---'
find /home /opt /usr/local -maxdepth 6 -path '*site-packages/torch/__init__.py' 2>/dev/null | head -20
echo '---conda envs---'
cat ~/.conda/environments.txt 2>/dev/null
ls -d /home/wutianyi/.conda/envs/* 2>/dev/null | head -20
echo '---pip progress---'
ps aux | grep -E 'pip install' | grep -v grep | head -2
ls -lh /tmp/pip-unpack-* 2>/dev/null | tail -5