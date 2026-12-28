#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 -B -m jianwei status
if [ -f data/progress.html ]; then open data/progress.html; else echo "请通过「开始使用」配置本机自动模式。"; fi
