#!/bin/sh
# TaskDash sync & mode controller for Kindle 4 (FW 4.1.x, BusyBox ash)

EXT_DIR="/mnt/us/extensions/taskdash"
. "${EXT_DIR}/config.sh"

mkdir -p "$CACHE_DIR"

SS_DRAWN_FLAG="/tmp/taskdash_ss_drawn"
NATIVE_SS_DIRS="/opt/amazon/screen_saver/600x800 /usr/share/blanket/screensaver"

log_eips() {
    # Print a status line near the bottom of the 50x40 K4 eips text grid
    eips 1 38 "                                                " >/dev/null 2>&1 || true
    eips 1 38 "TaskDash: $1" >/dev/null 2>&1 || true
}

get_power_state() {
    lipc-get-prop com.lab126.powerd state 2>/dev/null || echo "unknown"
}

is_mounted() {
    grep -q " $1 " /proc/mounts 2>/dev/null
}

sync_ss_targets() {
    src_img="$1"
    [ -s "$src_img" ] || return 1

    if [ "$src_img" != "$RAM_CACHE_PNG" ]; then
        cp "$src_img" "$RAM_CACHE_PNG" 2>/dev/null || true
    fi
    if [ -d "$LINKSS_DIR" ]; then
        cp "$src_img" "$LINKSS_PNG" 2>/dev/null || true
    fi

    # Native Kindle 4 screensaver bind-mount (works without linkss, keeps / ro and /mnt/us unpinned)
    for target_dir in $NATIVE_SS_DIRS; do
        [ -d "$target_dir" ] || continue
        ram_dir="${SS_RAM_DIR}/$(echo "$target_dir" | tr '/' '_')"

        if is_mounted "$target_dir"; then
            for f in "$ram_dir"/*; do
                [ -f "$f" ] && cp "$src_img" "$f" 2>/dev/null || true
            done
        else
            mkdir -p "$ram_dir"
            count=0
            for f in "$target_dir"/*; do
                if [ -f "$f" ]; then
                    cp "$src_img" "${ram_dir}/$(basename "$f")" 2>/dev/null && count=$((count + 1))
                fi
            done
            if [ "$count" -gt 0 ]; then
                mount --bind "$ram_dir" "$target_dir" >/dev/null 2>&1 || true
            else
                rmdir "$ram_dir" 2>/dev/null || true
            fi
        fi
    done
}

teardown_ss_bind() {
    for target_dir in $NATIVE_SS_DIRS; do
        if is_mounted "$target_dir"; then
            umount "$target_dir" >/dev/null 2>&1 || true
        fi
    done
    rm -rf "$SS_RAM_DIR"
}

pick_cached_image() {
    for candidate in "$RAM_CACHE_PNG" "$TMP_PNG" "$CACHE_PNG" "$LINKSS_PNG"; do
        if [ -s "$candidate" ]; then
            echo "$candidate"
            return 0
        fi
    done
    return 1
}

ensure_wifi() {
    # Bring WiFi up if needed and wait briefly for host reachability
    lipc-set-prop com.lab126.wifid enable 1 >/dev/null 2>&1 || true
    i=0
    while [ "$i" -lt 15 ]; do
        if ping -c 1 -W 1 "$HOST_IP" >/dev/null 2>&1; then
            return 0
        fi
        i=$((i + 1))
        sleep 1
    done
    return 1
}

fetch_dashboard() {
    timeout_sec="${1:-2}"
    url="${2:-$DASH_URL}"
    # Fast reachability check so BusyBox wget doesn't hang on offline WiFi
    if ! ping -c 1 -W "$timeout_sec" "$HOST_IP" >/dev/null 2>&1; then
        return 1
    fi

    rm -f "${TMP_PNG}.part"
    if wget -q -O "${TMP_PNG}.part" "$url" && [ -s "${TMP_PNG}.part" ]; then
        mv "${TMP_PNG}.part" "$TMP_PNG"
        cp "$TMP_PNG" "$CACHE_PNG"
        sync_ss_targets "$TMP_PNG"
        return 0
    fi
    rm -f "${TMP_PNG}.part"
    return 1
}

draw_image() {
    img_path="$1"
    full_refresh="${2:-1}"
    if [ ! -s "$img_path" ]; then
        return 1
    fi
    if [ "$full_refresh" = "1" ]; then
        eips -f -g "$img_path" >/dev/null 2>&1 || eips -g "$img_path" >/dev/null 2>&1
    else
        eips -g "$img_path" >/dev/null 2>&1
    fi
    return $?
}

sync_and_maybe_draw() {
    force_draw="$1"
    if fetch_dashboard 2; then
        active_img="$TMP_PNG"
        fetched=1
    elif active_img="$(pick_cached_image)"; then
        sync_ss_targets "$active_img"
        fetched=0
    else
        return 1
    fi

    state="$(get_power_state)"
    if [ "$force_draw" = "1" ] || [ "$state" = "screenSaver" ] || [ "$state" = "suspended" ] || [ "$state" = "readyToSuspend" ]; then
        draw_image "$active_img" 1
    fi

    if [ "$fetched" = "1" ]; then
        return 0
    fi
    return 2
}

is_hook_running() {
    if [ -f "$HOOK_PID_FILE" ]; then
        old_pid="$(cat "$HOOK_PID_FILE" 2>/dev/null)"
        if [ -n "$old_pid" ] && kill -0 "$old_pid" 2>/dev/null; then
            if [ ! -r "/proc/${old_pid}/cmdline" ] || tr '\0' ' ' < "/proc/${old_pid}/cmdline" 2>/dev/null | grep -q "sleep_hook"; then
                return 0
            fi
        fi
    fi
    return 1
}

start_sleep_hook() {
    if is_hook_running; then
        return 0
    fi
    "${EXT_DIR}/bin/sleep_hook.sh" </dev/null >/dev/null 2>&1 &
}

stop_sleep_hook() {
    if [ -f "$HOOK_PID_FILE" ]; then
        old_pid="$(cat "$HOOK_PID_FILE" 2>/dev/null)"
        if [ -n "$old_pid" ]; then
            kill "$old_pid" 2>/dev/null || true
        fi
        rm -f "$HOOK_PID_FILE"
    fi
    if command -v pkill >/dev/null 2>&1; then
        pkill -f "taskdash/bin/sleep_hook.sh" 2>/dev/null || true
    fi
}

set_root_rw() {
    if command -v mntroot >/dev/null 2>&1; then
        mntroot rw >/dev/null 2>&1 || true
    fi
}

set_root_ro() {
    if command -v mntroot >/dev/null 2>&1; then
        mntroot ro >/dev/null 2>&1 || true
    fi
}

enable_cron() {
    set_root_rw
    CRONTAB="/etc/crontab/root"
    touch "$CRONTAB"
    grep -v "taskdash" "$CRONTAB" > "${CRONTAB}.tmp" 2>/dev/null || true
    echo "*/${CRON_INTERVAL_MIN} * * * * ${EXT_DIR}/bin/sync_dash.sh cron # taskdash" >> "${CRONTAB}.tmp"
    mv "${CRONTAB}.tmp" "$CRONTAB"
    set_root_ro

    if [ -x /etc/init.d/cron ]; then
        /etc/init.d/cron restart >/dev/null 2>&1 || true
    fi
    sync_and_maybe_draw 0 || true
    start_sleep_hook
    log_eips "Enabled (${CRON_INTERVAL_MIN}m cron + sleep hook)"
}

disable_cron() {
    set_root_rw
    CRONTAB="/etc/crontab/root"
    if [ -f "$CRONTAB" ]; then
        grep -v "taskdash" "$CRONTAB" > "${CRONTAB}.tmp" 2>/dev/null || true
        mv "${CRONTAB}.tmp" "$CRONTAB"
    fi
    set_root_ro

    if [ -x /etc/init.d/cron ]; then
        /etc/init.d/cron restart >/dev/null 2>&1 || true
    fi
    stop_sleep_hook
    teardown_ss_bind
    log_eips "Periodic sync & sleep hook disabled"
}

run_sleep_going() {
    rm -f "$SS_DRAWN_FLAG"
    start_ts="$(date +%s 2>/dev/null || echo 0)"
    sleep 1
    now_ts="$(date +%s 2>/dev/null || echo 0)"

    # Abort if the device actually suspended & woke up during sleep 1
    if [ "$start_ts" -ne 0 ] && [ $((now_ts - start_ts)) -gt 4 ]; then
        return 0
    fi
    # Abort if readyToSuspend already drew or user woke device back to active
    [ -f "$SS_DRAWN_FLAG" ] && return 0
    [ "$(get_power_state)" = "active" ] && return 0

    if active_img="$(pick_cached_image)"; then
        draw_image "$active_img" 1
        touch "$SS_DRAWN_FLAG"
    fi

    # Optional quick refresh only if WiFi is still up; never delay cached draw
    if fetch_dashboard 1; then
        now_ts="$(date +%s 2>/dev/null || echo 0)"
        if [ "$start_ts" -eq 0 ] || [ $((now_ts - start_ts)) -le 6 ]; then
            [ "$(get_power_state)" != "active" ] && draw_image "$TMP_PNG" 0
        fi
    fi
}

run_sleep_suspend() {
    [ "$(get_power_state)" = "active" ] && return 0
    if active_img="$(pick_cached_image)"; then
        if [ -f "$SS_DRAWN_FLAG" ]; then
            draw_image "$active_img" 0
        else
            draw_image "$active_img" 1
            touch "$SS_DRAWN_FLAG"
        fi
    fi
}

run_desk_mode() {
    rm -f "$STOP_DESK_FLAG"
    log_eips "Entering Stand/Desk Mode..."
    sleep 1

    # Stop Kindle Java framework so UI won't overwrite the framebuffer
    if [ -x /etc/init.d/framework ]; then
        /etc/init.d/framework stop >/dev/null 2>&1 || true
    fi
    lipc-set-prop com.lab126.powerd preventScreenSaver 1 >/dev/null 2>&1 || true

    last_manual_wake=0
    while true; do
        if [ -f "$STOP_DESK_FLAG" ]; then
            rm -f "$STOP_DESK_FLAG"
            break
        fi

        ensure_wifi || true
        sync_and_maybe_draw 1 || true

        # Give WiFi/e-ink settle time before suspending
        sleep 4

        t_before="$(date +%s)"
        if command -v rtcwake >/dev/null 2>&1; then
            rtcwake -d /dev/rtc0 -m mem -s "$DESK_INTERVAL" >/dev/null 2>&1 || sleep "$DESK_INTERVAL"
        else
            sleep "$DESK_INTERVAL"
        fi
        t_after="$(date +%s)"
        elapsed=$((t_after - t_before))

        # If woken early (power button) twice within 20s, exit Desk Mode cleanly
        if [ "$elapsed" -lt $((DESK_INTERVAL - 15)) ]; then
            since_last=$((t_after - last_manual_wake))
            if [ "$last_manual_wake" -ne 0 ] && [ "$since_last" -le 20 ]; then
                break
            fi
            last_manual_wake="$t_after"
            eips 1 39 "Power pressed: refreshing (press again <20s to exit)" >/dev/null 2>&1 || true
        fi
    done

    lipc-set-prop com.lab126.powerd preventScreenSaver 0 >/dev/null 2>&1 || true
    if [ -x /etc/init.d/framework ]; then
        /etc/init.d/framework start >/dev/null 2>&1 || true
    fi
}

rotate_dashboard() {
    mode="${1:-cycle}"
    case "$mode" in
        0|90|180|270|cycle) ;;
        *) mode="cycle" ;;
    esac

    if fetch_dashboard 2 "${DASH_URL}?rotate=${mode}"; then
        state="$(get_power_state)"
        if [ -f "$SS_DRAWN_FLAG" ] || [ "$state" = "screenSaver" ] || [ "$state" = "suspended" ] || [ "$state" = "readyToSuspend" ]; then
            draw_image "$TMP_PNG" 1
        fi
        log_eips "Rotated (${mode}) & screensaver updated"
        return 0
    fi
    log_eips "Rotate failed (check ${HOST_IP}:${HOST_PORT})"
    return 1
}

case "${1:-now}" in
    now)
        sync_and_maybe_draw 0
        rc=$?
        if [ "$rc" -eq 0 ]; then
            log_eips "Synced & screensaver updated"
        elif [ "$rc" -eq 2 ]; then
            log_eips "Offline - using cached dashboard"
        else
            log_eips "Sync failed (check ${HOST_IP}:${HOST_PORT})"
        fi
        ;;
    preview)
        sync_and_maybe_draw 1
        rc=$?
        if [ "$rc" -ne 0 ] && [ "$rc" -ne 2 ]; then
            log_eips "Sync failed (check ${HOST_IP}:${HOST_PORT})"
        fi
        ;;
    rotate)
        rotate_dashboard "${2:-cycle}"
        ;;
    rotate\ *)
        rotate_dashboard "${1#rotate }"
        ;;
    sleep|sleep_going)
        run_sleep_going
        ;;
    sleep_suspend)
        run_sleep_suspend
        ;;
    cron)
        sync_and_maybe_draw 0 || true
        start_sleep_hook
        ;;
    enable_cron)
        enable_cron
        ;;
    disable_cron)
        disable_cron
        ;;
    desk_mode)
        run_desk_mode
        ;;
    *)
        echo "Usage: $0 {now|preview|rotate [0|90|180|270|cycle]|sleep|sleep_going|sleep_suspend|cron|enable_cron|disable_cron|desk_mode}" >&2
        exit 1
        ;;
esac
