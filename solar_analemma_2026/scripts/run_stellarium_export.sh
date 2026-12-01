#!/usr/bin/env bash
# Run the Stellarium Sun-position export and collect its raw output.
# Tested with Stellarium 26.3 AppImage on Fedora 44 / KDE / X11 (:0).
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="/tmp/stellarium_sun_run"
APPIMAGE="${STELLARIUM_APPIMAGE:-/home/ronit/Downloads/Stellarium-26.3-qt6-x86_64.AppImage}"
DISPLAY_ID="${DISPLAY:-:0}"

mkdir -p "$ROOT/data/raw"
rm -rf "$RUN_DIR"
mkdir -p "$RUN_DIR/scripts"

# Reuse the installed desktop configuration so location/time-zone conventions
# match the local Stellarium installation.
cp "$HOME/.stellarium/config.ini" "$RUN_DIR/config.ini"
grep -q '^\[scripts\]' "$RUN_DIR/config.ini" || printf '\n[scripts]\n' >> "$RUN_DIR/config.ini"
printf 'flag_allow_write_absolute_path = true\n' >> "$RUN_DIR/config.ini"

cp "$ROOT/scripts/sun_positions_2026.ssc" "$RUN_DIR/scripts/"

echo "=== Stellarium version ==="
DISPLAY="$DISPLAY_ID" timeout 90 "$APPIMAGE" --version 2>&1 | grep -i stellarium | head -2

rm -f "$RUN_DIR/sun_status.txt" "$RUN_DIR/sun_ERROR.txt"

echo "=== Running sun_positions_2026.ssc ==="
DISPLAY="$DISPLAY_ID" HOME="$HOME" timeout 900 \
    "$APPIMAGE" --user-dir "$RUN_DIR" \
    --startup-script sun_positions_2026.ssc \
    --full-screen no >"$RUN_DIR/sun_run.log" 2>&1

for _ in $(seq 1 15); do
    [ -f "$RUN_DIR/sun_status.txt" ] && break
    [ -f "$RUN_DIR/sun_ERROR.txt" ] && break
    sleep 1
done

if [ -f "$RUN_DIR/sun_ERROR.txt" ]; then
    echo "ERROR: Sun script reported a fatal error:"
    cat "$RUN_DIR/sun_ERROR.txt"
    exit 1
fi
if [ ! -f "$RUN_DIR/sun_status.txt" ]; then
    echo "ERROR: Sun script did not produce a status file."
    tail -40 "$RUN_DIR/sun_run.log"
    exit 1
fi

cat "$RUN_DIR/sun_status.txt"
cp "$RUN_DIR/raw_sun_positions_2026.csv" "$ROOT/data/raw/"
cp "$RUN_DIR/sun_metadata.txt" "$ROOT/data/raw/"
cp "$RUN_DIR/sun_status.txt" "$ROOT/data/raw/"
cp "$RUN_DIR/sun_run.log" "$ROOT/data/raw/"
echo "=== Raw export collected ==="
wc -l "$ROOT/data/raw/raw_sun_positions_2026.csv"
