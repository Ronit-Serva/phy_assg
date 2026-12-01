#!/usr/bin/env bash
# Independent Stellarium spot-check using core.setDate(..., "local").
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="/tmp/stellarium_sun_spotcheck"
APPIMAGE="${STELLARIUM_APPIMAGE:-/home/ronit/Downloads/Stellarium-26.3-qt6-x86_64.AppImage}"

mkdir -p "$ROOT/data/raw"
rm -rf "$RUN_DIR"
mkdir -p "$RUN_DIR/scripts"
cp "$HOME/.stellarium/config.ini" "$RUN_DIR/config.ini"
grep -q '^\[scripts\]' "$RUN_DIR/config.ini" || printf '\n[scripts]\n' >> "$RUN_DIR/config.ini"
cp "$ROOT/scripts/spotcheck.ssc" "$RUN_DIR/scripts/"

DISPLAY="${DISPLAY:-:0}" timeout 300 "$APPIMAGE" --user-dir "$RUN_DIR" \
    --startup-script spotcheck.ssc --full-screen no >"$RUN_DIR/spotcheck_run.log" 2>&1

if [ ! -f "$RUN_DIR/spotcheck_stellarium.csv" ]; then
    echo "ERROR: spot-check produced no CSV"
    tail -30 "$RUN_DIR/spotcheck_run.log"
    exit 1
fi
cp "$RUN_DIR/spotcheck_stellarium.csv" "$ROOT/data/raw/"
echo "Spot-check rows: $(($(wc -l < "$ROOT/data/raw/spotcheck_stellarium.csv") - 1))"
