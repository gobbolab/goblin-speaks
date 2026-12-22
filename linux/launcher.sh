#!/bin/bash

# Starts Goblin Speaks and starts it again if it crashes.
# Exit codes of `goblin-speaks run`: 0 stopped on purpose, 1 a problem a restart cannot fix
# (config, pins in use), anything else a crash. Updates are manual: run `goblin-speaks update`.
DATA_DIR="${GOBLIN_HOME:-/home/goblin/goblin-speaks}"
EXEC="${GOBLIN_EXEC:-/opt/goblin-speaks/goblin-speaks}"
DELAYS=(${GOBLIN_RESTART_DELAYS:-2 5 10 30})   # seconds to wait before each restart in a quick run of crashes
STABLE_S="${GOBLIN_STABLE_SECONDS:-300}"       # a run this long counts as healthy
MAX_QUICK="${GOBLIN_MAX_QUICK_CRASHES:-5}"     # give up after this many crashes in a row

cd "$DATA_DIR" || exit 1

# Everything below, this script's own lines and the application's output, also goes to a log file
# (read it with `goblin-speaks logs`), so that a crash is still explained after the tmux session is gone.
LOG="${GOBLIN_LOG_FILE:-/var/log/goblin-speaks/goblin.log}"
LOG_MAX="${GOBLIN_LOG_MAX_BYTES:-5000000}"      # rotated at start-up past this size; logrotate handles a long run
export PYTHONUNBUFFERED=1                       # lines reach the log as they happen, not in blocks

rotate_log() {
    [ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt "$LOG_MAX" ] || return 0
    rm -f "$LOG.3"; [ -f "$LOG.2" ] && mv "$LOG.2" "$LOG.3"; [ -f "$LOG.1" ] && mv "$LOG.1" "$LOG.2"
    mv "$LOG" "$LOG.1"
}

stamp_lines() {
    local now
    while IFS= read -r line || [ -n "$line" ]; do
        printf -v now '%(%F %T)T' -1 2>/dev/null || now=$(date '+%F %T')     # the builtin needs bash 4.2
        printf '%s %s\n' "$now" "$line"
    done | tee -a "$LOG"
}

LOGGER_PID=0
if mkdir -p "$(dirname "$LOG")" 2>/dev/null && rotate_log && touch "$LOG" 2>/dev/null; then
    exec > >(stamp_lines) 2>&1
    LOGGER_PID=$!
    # let the last lines be written before the script ends
    trap 'exec >&- 2>&-; [ "$LOGGER_PID" -ne 0 ] && wait "$LOGGER_PID" 2>/dev/null' EXIT
else
    echo "Note: cannot write the log file $LOG, so this run is not being logged."
fi

if [ ! -x "$EXEC" ]; then
    echo "Error: Executable not found at $EXEC."
    exit 1
fi

child=0
stopping=0
on_signal() {
    stopping=1
    [ "$child" -ne 0 ] && kill -TERM "$child" 2>/dev/null
}
trap on_signal TERM INT HUP

quick=0
while true; do
    echo "Starting application..."
    started=$SECONDS
    "$EXEC" run "$@" &
    child=$!
    wait "$child"
    code=$?
    # a trapped signal interrupts the first wait: wait again for the child to finish
    while kill -0 "$child" 2>/dev/null; do wait "$child"; code=$?; done
    child=0

    if [ "$stopping" -eq 1 ] || [ "$code" -eq 0 ]; then
        echo "Stopped."
        exit 0
    fi
    if [ "$code" -eq 1 ]; then
        echo "Goblin Speaks cannot start until the problem above is fixed (exit code 1). Not restarting."
        exit 1
    fi

    if [ $((SECONDS - started)) -ge "$STABLE_S" ]; then
        quick=0
    fi
    quick=$((quick + 1))
    if [ "$quick" -ge "$MAX_QUICK" ]; then
        echo "Goblin Speaks crashed $quick times in a row (last exit code $code). Giving up."
        exit "$code"
    fi
    idx=$((quick - 1))
    [ "$idx" -ge "${#DELAYS[@]}" ] && idx=$((${#DELAYS[@]} - 1))
    delay="${DELAYS[$idx]}"
    echo "Goblin Speaks crashed (exit code $code). Starting again in ${delay}s (crash $quick of $MAX_QUICK)..."
    sleep "$delay" &
    child=$!
    wait "$child"
    child=0
    [ "$stopping" -eq 1 ] && { echo "Stopped."; exit 0; }
done
