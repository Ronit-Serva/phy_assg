#!/usr/bin/env bash
# Run the two Stellarium export scripts and collect their raw output.
# Tested with Stellarium 26.3 AppImage on Fedora 44 / KDE / X11 (:0).

set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="/tmp/stellarium_tracking_run"
APPIMAGE="${STELLARIUM_APPIMAGE:-/home/ronit/Downloads/Stellarium-26.3-qt6-x86_64.AppImage}"
DISPLAY_ID="${DISPLAY:-:0}"

mkdir -p "$ROOT/data/raw"
rm -rf "$RUN_DIR"
mkdir -p "$RUN_DIR/scripts"

# Start from the user's real Stellarium configuration so the observer
# location/time-zone conventions match the installed desktop application.
cp "$HOME/.stellarium/config.ini" "$RUN_DIR/config.ini"

# Allow scripts to write files (we still use relative names and copy them).
if ! grep -q '^\[scripts\]' "$RUN_DIR/config.ini"; then
    printf '\n[scripts]\n' >> "$RUN_DIR/config.ini"
fi
printf 'flag_allow_write_absolute_path = true\n' >> "$RUN_DIR/config.ini"

cp "$ROOT/scripts/betelgeuse_2026.ssc" "$RUN_DIR/scripts/"
cp "$ROOT/scripts/mirach_2026.ssc" "$RUN_DIR/scripts/"

run_one() {
    local name="$1"
    local log="$RUN_DIR/${name}_run.log"
    local status="$RUN_DIR/${name}_status.txt"
    local error="$RUN_DIR/${name}_ERROR.txt"

    echo "=== Running ${name} ==="
    rm -f "$status" "$error"

    DISPLAY="$DISPLAY_ID" HOME="$HOME" timeout 420 \
        "$APPIMAGE" --user-dir "$RUN_DIR" \
        --startup-script "${name}_2026.ssc" \
        --full-screen no >"$log" 2>&1

    # The script writes a status file only after a successful complete run.
    # If Stellarium is still shutting down, give it a moment and check again.
    for _ in $(seq 1 10); do
        [ -f "$status" ] && break
        [ -f "$error" ] && break
        sleep 1
    done

    if [ -f "$error" ]; then
        echo "ERROR: ${name} script reported a fatal error:"
        cat "$error"
        return 1
    fi
    if [ ! -f "$status" ]; then
        echo "ERROR: ${name} did not produce a status file."
        tail -40 "$log"
        return 1
    fi

    cat "$status"
    cp "$RUN_DIR/${name}_raw_2026.csv" "$ROOT/data/raw/"
    cp "$RUN_DIR/${name}_metadata.txt" "$ROOT/data/raw/"
    cp "$status" "$ROOT/data/raw/"
    cp "$log" "$ROOT/data/raw/"
}

run_one betelgeuse || exit 1
run_one mirach || exit 1

echo "=== Raw exports collected in $ROOT/data/raw ==="
ls -l "$ROOT/data/raw"
