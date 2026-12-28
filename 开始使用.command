#!/bin/sh
set -eu
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
cd "$(dirname "$0")"
if ! python3 -c 'import sys;sys.exit(sys.version_info < (3,9))'; then
 echo "请先安装 Python 3.9 或以上版本 https://www.python.org/downloads/"
 exit 1
fi
python3 -B -m jianwei setup
mode=$(python3 -B -c 'from pathlib import Path;from jianwei.automatic import plan; print(plan(Path.cwd())["mode"])')
if [ "$mode" = "desktop" ]; then
 open data/progress.html
else
 if [ "$mode" = "manual" ]; then python3 -B -m jianwei build; fi
 open index.html
fi
