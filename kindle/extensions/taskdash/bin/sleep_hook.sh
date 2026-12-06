#!/bin/sh
# Lightweight LIPC event listener for Kindle 4 (FW 4.1.x)
# Draws cached TaskDash PNG cleanly when entering screensaver / suspend.

EXT_DIR="/mnt/us/extensions/taskdash"
. "${EXT_DIR}/config.sh"

# Detach from caller stdio (prevents KUAL from hanging) and ignore SIGHUP
exec </dev/null >/dev/null 2>&1
trap '' HUP

echo "$$" > "$HOOK_PID_FILE"
LIPC_FIFO="/tmp/taskdash_lipc.fifo"
LIPC_PID=""

cleanup() {
    if [ -n "$LIPC_PID" ]; then
        kill "$LIPC_PID" 2>/dev/null || true
    fi
    rm -f "$LIPC_FIFO" "$HOOK_PID_FILE"
    exit 0
}
trap cleanup INT TERM EXIT

handle_event() {
    case "$1" in
        goingToScreenSaver*)
            "${EXT_DIR}/bin/sync_dash.sh" sleep_going >/dev/null 2>&1 &
            ;;
        readyToSuspend*)
            "${EXT_DIR}/bin/sync_dash.sh" sleep_suspend >/dev/null 2>&1
            ;;
        outOfScreenSaver*)
            rm -f /tmp/taskdash_ss_drawn
            ;;
    esac
}

while true; do
    rm -f "$LIPC_FIFO"
    if mkfifo "$LIPC_FIFO" 2>/dev/null; then
        lipc-wait-event -m com.lab126.powerd goingToScreenSaver,readyToSuspend,outOfScreenSaver >"$LIPC_FIFO" 2>/dev/null &
        LIPC_PID=$!
        while read -r _line; do
            handle_event "$_line"
        done < "$LIPC_FIFO"
        kill "$LIPC_PID" 2>/dev/null || true
        wait "$LIPC_PID" 2>/dev/null || true
        LIPC_PID=""
        rm -f "$LIPC_FIFO"
    else
        lipc-wait-event -m com.lab126.powerd goingToScreenSaver,readyToSuspend,outOfScreenSaver 2>/dev/null | while read -r _line; do
            handle_event "$_line"
        done
    fi
    sleep 2
done
