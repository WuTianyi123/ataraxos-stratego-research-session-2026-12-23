#!/usr/bin/env bash
for i in $(seq 1 72); do
  if ls /mnt/e/project/双陆棋研究/repos/ataraxos/build/pystratego*.so >/dev/null 2>&1; then echo SO_FOUND; break; fi
  if ! pgrep -f 'ninja -C /mnt/e/project' >/dev/null; then echo NINJA_EXITED; break; fi
  sleep 5
done
date
tail -3 /mnt/e/project/双陆棋研究/env/logs/build_ninja.log
ls -l /mnt/e/project/双陆棋研究/repos/ataraxos/build/pystratego*.so 2>/dev/null