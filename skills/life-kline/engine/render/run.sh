#!/bin/sh
# 可从任意目录启动。默认从 person.py 读取人物、音乐和成片名称。
set -eu
HERE=$(CDPATH='' cd -P "$(dirname "$0")" && pwd)
exec "${PYTHON:-python3}" -B "$HERE/build.py" "$@"
