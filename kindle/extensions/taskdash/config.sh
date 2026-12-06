# TaskDash configuration for Kindle 4 (FW 4.1.x)

# Host running `render_dashboard.py --serve` (MG314 Raspberry Pi)
HOST_IP="192.168.48.137"
HOST_PORT="8765"
DASH_URL="http://${HOST_IP}:${HOST_PORT}/dashboard.png"

# Cron interval (minutes) for Periodic Screensaver Sync
CRON_INTERVAL_MIN="15"

# RTC wake interval (seconds) for Dedicated Stand / Desk Mode (900 = 15 min)
DESK_INTERVAL="900"

# Paths on Kindle 4
EXT_DIR="/mnt/us/extensions/taskdash"
CACHE_DIR="${EXT_DIR}/cache"
CACHE_PNG="${CACHE_DIR}/dashboard.png"
TMP_PNG="/tmp/dash.png"
RAM_CACHE_PNG="/tmp/taskdash_cached.png"
SS_RAM_DIR="/tmp/taskdash_ss"
LINKSS_DIR="/mnt/us/linkss/screensavers"
LINKSS_PNG="${LINKSS_DIR}/00_dashboard.png"
HOOK_PID_FILE="/var/run/taskdash_hook.pid"
STOP_DESK_FLAG="${EXT_DIR}/STOP_DESK"
