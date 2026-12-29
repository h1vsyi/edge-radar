#!/data/data/com.termux/files/usr/bin/bash
set -eu
umask 077
export PREFIX=/data/data/com.termux/files/usr
export PATH="$PREFIX/bin:/system/bin" TMPDIR="$PREFIX/tmp" LANG=en_US.UTF-8
export GIT_TERMINAL_PROMPT=0
cd "$HOME/edge-radar"
if [ -r "$HOME/.config/edge-radar/env" ]; then
    set -a
    . "$HOME/.config/edge-radar/env"
    set +a
fi
exec 9>"$HOME/.cache/edge-radar/publish.lock"
flock -n 9 || exit 0
date
git pull --ff-only
python3 -m pipeline.daily push
git pull --ff-only
python3 -m pipeline.daily verify
