#!/data/data/com.termux/files/usr/bin/bash
set -eu
umask 077
mkdir -p "$HOME/.config/edge-radar" "$HOME/.cache/edge-radar" "$HOME/.termux/boot"
cd "$HOME/edge-radar"
for tool in python3 git crontab crond flock timeout pgrep; do command -v "$tool" >/dev/null; done
python3 -m pipeline.daily verify
boot="$HOME/.termux/boot/05-edge-radar"
if [ ! -e "$boot" ]; then
    printf '#!%s/bin/bash\n%s/bin/crond\n' "$PREFIX" "$PREFIX" >"$boot"
    chmod 700 "$boot"
fi
tab=$(mktemp)
trap 'rm -f "$tab" "$tab.err"' EXIT
if ! crontab -l >"$tab" 2>"$tab.err"; then
    grep -q "no crontab" "$tab.err" || { cat "$tab.err"; exit 1; }
fi
if ! grep -qF 'edge-radar/scripts/hk1.sh' "$tab"; then
    printf '\n0 7 * * * %s/bin/timeout 15m %s/bin/bash %s/edge-radar/scripts/hk1.sh >>%s/.cache/edge-radar/daily.log 2>&1\n' "$PREFIX" "$PREFIX" "$HOME" "$HOME" >>"$tab"
    crontab "$tab"
fi
pgrep -x crond >/dev/null || crond
