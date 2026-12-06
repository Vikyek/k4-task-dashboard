# Kindle 4 Taskwarrior Dashboard (`k4-task-dashboard`)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Platform: Linux](https://img.shields.io/badge/Platform-Linux-blue.svg)]()
[![Hardware: Kindle 4](https://img.shields.io/badge/Hardware-Kindle%204%20(FW%204.1.x)-lightgrey.svg)]()

A complete, self-contained Taskwarrior and Timewarrior status dashboard tailored for the **Kindle 4 Non-Touch (FW 4.1.x)** e-ink reader. Transforms the Kindle into a low-power, zero-distraction desktop dashboard or smart ambient screensaver displaying active timers, pending tasks sorted by urgency, due dates, project tags, and daily time tracking.

Tuned specifically for the Kindle 4's 600×800 167 PPI Pearl E-Ink display (`8-bit grayscale` non-interlaced PNG mode), ensuring instantaneous rendering via `eips -g` without conversion overhead on Kindle hardware.

---

## Architecture

```mermaid
flowchart TD
    subgraph Desktop ["Desktop Client (Vinux)"]
        TW_Local["Taskwarrior + Timewarrior"] -->|Mutations| Hook["Taskwarrior Hook\n(~/.task/hooks/on-exit-k4-dashboard.py)"]
        Hook -->|Background Sync| TWSyncLocal["task sync"]
        Hook -->|HTTP Ping /render| HTTPServer
        
        CTL["CLI Controller\n(k4-task-dashboard-ctl)"] -->|HTTP API /status /render /rotate| HTTPServer
        CTL -->|SSH Control on/off| Systemd
        
        Caelestia["Quickshell / Caelestia\n(modules/bar/components/KindleStore.qml)"] -->|status --json| CTL
    end

    subgraph Server ["Server Host (MG314 Raspberry Pi)"]
        TCS["TaskChampion Sync Server\n(Podman container :10222)"] <-->|Sync Protocol| TWSyncLocal
        TCS <-->|Sync Protocol :10222| TWSyncServer["task sync (local)"]
        
        TWSyncServer --> TW_Server["Taskwarrior DB (~/.task)"]
        TW_Server --> Renderer["Dashboard Renderer\n(host/render_dashboard.py)"]
        Renderer -->|Outputs 600x800 L-mode| Img["dashboard.png"]
        
        Systemd["systemd user service\n(k4-task-dashboard.service)"] -->|Runs --serve --port 8765| HTTPServer["HTTP Daemon :8765\n(render_dashboard.py)"]
        HTTPServer -.->|Reads / Refreshes| Img
        HTTPServer -->|Triggers| Renderer
        Renderer --> State["host/state.json"]
    end

    subgraph Kindle ["Kindle 4 Non-Touch (FW 4.1.x)"]
        WGET["BusyBox wget"] -->|HTTP GET /dashboard.png| HTTPServer
        WGET --> Cache["/tmp/dash.png\n/mnt/us/extensions/taskdash/cache"]
        
        KUAL["KUAL Menu\n(TaskDash)"] --> SyncDash["bin/sync_dash.sh"]
        SyncDash -->|Screensaver bind-mount| NativeSS["/opt/amazon/screen_saver/600x800\n/mnt/us/linkss/screensavers"]
        SyncDash -->|Direct Render| EIPS["eips -f -g"]
        
        Cron["Cron Job\n(/etc/crontab/root)"] -->|Every 15 min| SyncDash
        LIPC["lipc-wait-event\n(bin/sleep_hook.sh)"] -->|goingToScreenSaver| EIPS
        RTC["Desk Mode\n(rtcwake loop)"] -->|WiFi Sync & Mem Suspend| SyncDash
    end
```

---

## Features

- **Pixel-Perfect E-Ink Layout**: Tailored 600×800 resolution with crisp typography (Noto Sans / DejaVu Sans), high-contrast headers, project badges, overdue warnings, and relative due dates.
- **Orientation Control**: Persisted rotation (0°, 90°, 180°, 270°, or cycling) configured from host CLI or Kindle KUAL menu.
- **Automatic Event-Driven Rerendering**: Taskwarrior on-exit hook regenerates the dashboard asynchronously on every task add, done, modify, or sync without blocking the terminal.
- **Zero-Distraction Timewarrior Integration**: Displays active tracking interval, task duration, and total tracked time for the day.
- **Kindle KUAL Extension (`TaskDash`)**:
  - **Manual Refresh**: Fetch and draw fullscreen immediately.
  - **Periodic Screensaver Sync**: Background cron job and native Kindle screensaver RAM bind-mount with `lipc-wait-event` trigger on sleep.
  - **Stand / Desk Mode**: Shuts down standard Amazon reader framework, connects over WiFi on schedule, refreshes display, and suspends via `rtcwake -d /dev/rtc0 -m mem` for multi-day battery life on a desk stand.
- **Native Desktop Integration**: Includes Quickshell / Caelestia bar widget and popout controls.

---

## Directory Layout

```text
k4-task-dashboard/
├── bin/
│   └── k4-task-dashboard-ctl       # Host CLI controller script
├── host/
│   ├── render_dashboard.py         # Pillow renderer, HTTP daemon, and hook installer
│   └── state.json                  # Persisted runtime state (rotation)
├── hooks/
│   └── on-exit-k4-dashboard.py     # Taskwarrior on-exit hook
├── systemd/
│   └── k4-task-dashboard.service   # Systemd user service unit
├── integrations/
│   └── quickshell/
│       └── caelestia/              # Caelestia / Quickshell bar widget and popout QML
│           ├── KindleStore.qml
│           ├── KindleTaskDash.qml
│           └── Kindle.qml
├── kindle/
│   └── extensions/
│       └── taskdash/               # Kindle KUAL extension directory
│           ├── config.xml          # KUAL extension manifest
│           ├── menu.json           # KUAL menu hierarchy and actions
│           ├── config.sh           # Kindle-side host IP and port configuration
│           └── bin/
│               ├── sync_dash.sh    # Core sync, draw, cron, and RTC wake script
│               └── sleep_hook.sh   # LIPC listener for sleep/wake events
├── assets/
│   └── dashboard-sample.png        # Sample dashboard screenshot
├── install.sh                      # Automated installer / symlinker script
├── .gitignore
├── GEMINI.md                       # Project agent rules
├── LICENSE                         # MIT License
└── README.md                       # Documentation
```

---

## Host Setup & Installation

### Requirements

- **Python 3.10+**
- **Pillow** (`python-pillow`)
- **Taskwarrior** (`task`)
- **Timewarrior** (`timew`, optional but recommended)
- **systemd** (user session)

On Arch / Vinux:
```bash
paru -S task timew python-pillow
```

### Automated Installation

Run the provided installation script:

```bash
git clone https://github.com/Vikyek/k4-task-dashboard.git ~/Projects/k4-task-dashboard
cd ~/Projects/k4-task-dashboard
./install.sh
```

This will:
1. Symlink `k4-task-dashboard-ctl` into `~/.local/bin/`.
2. Symlink `k4-task-dashboard.service` into `~/.config/systemd/user/` and reload systemd daemon.
3. Symlink `on-exit-k4-dashboard.py` into `~/.task/hooks/`.
4. Synchronize Caelestia QML files if `~/.config/quickshell/caelestia` is present.

### Manual Installation

If you prefer installing components manually:

1. **Install CLI Controller**:
   ```bash
   ln -sf ~/Projects/k4-task-dashboard/bin/k4-task-dashboard-ctl ~/.local/bin/k4-task-dashboard-ctl
   chmod +x ~/.local/bin/k4-task-dashboard-ctl
   ```

2. **Install Systemd User Service**:
   ```bash
   mkdir -p ~/.config/systemd/user
   ln -sf ~/Projects/k4-task-dashboard/systemd/k4-task-dashboard.service ~/.config/systemd/user/k4-task-dashboard.service
   systemctl --user daemon-reload
   ```

3. **Install Taskwarrior On-Exit Hook**:
   ```bash
   mkdir -p ~/.task/hooks
   ln -sf ~/Projects/k4-task-dashboard/hooks/on-exit-k4-dashboard.py ~/.task/hooks/on-exit-k4-dashboard.py
   chmod +x ~/.task/hooks/on-exit-k4-dashboard.py
   ```

---

## Host CLI Usage (`k4-task-dashboard-ctl`)

The `k4-task-dashboard-ctl` utility manages the HTTP daemon, rotation, and task operations:

```bash
# Check service status, rotation, and task summary
k4-task-dashboard-ctl status

# Output status in JSON format (used by Quickshell/Caelestia)
k4-task-dashboard-ctl status --json

# Start / stop / toggle the background HTTP service
k4-task-dashboard-ctl start
k4-task-dashboard-ctl stop
k4-task-dashboard-ctl toggle

# Force immediate dashboard re-render
k4-task-dashboard-ctl render

# Rotate orientation (0, 90, 180, 270, or cycle)
k4-task-dashboard-ctl rotate 90
k4-task-dashboard-ctl rotate cycle

# Preview current render in desktop image viewer
k4-task-dashboard-ctl preview

# Quick task management helpers
k4-task-dashboard-ctl add "Write documentation +k4 priority:H due:tomorrow"
k4-task-dashboard-ctl done 14
k4-task-dashboard-ctl start-task 14
k4-task-dashboard-ctl stop-task 14
k4-task-dashboard-ctl quick-add
k4-task-dashboard-ctl tui
```

---

## Kindle 4 Setup (FW 4.1.x)

### Prerequisites on Kindle 4

1. **Jailbreak**: Standard Kindle 4 Non-Touch jailbreak applied.
2. **KUAL**: Kindle Unified Application Launcher installed (`KUAL-KDK-1.0.azw2` inside `/mnt/us/documents`).
3. **MKK**: MobileRead Kindlet Kit installed.

### Installing Extension

1. Connect the Kindle 4 via USB to your host.
2. Copy `kindle/extensions/taskdash` to `/mnt/us/extensions/taskdash` on the Kindle partition:
   ```bash
   cp -r ~/Projects/k4-task-dashboard/kindle/extensions/taskdash /run/media/$USER/Kindle/extensions/
   ```
3. Edit `/mnt/us/extensions/taskdash/config.sh` to match MG314's LAN IP address:
   ```bash
   HOST_IP="192.168.48.137"   # Set to MG314 Raspberry Pi IP (or your host IP)
   HOST_PORT="8765"
   ```
4. Eject the Kindle USB volume.

### Operating TaskDash on Kindle

Open **KUAL** on the Kindle and navigate to **TaskDash (Taskwarrior)**:

- **Update Dashboard Now**: Immediately downloads `dashboard.png`, updates local RAM cache, and refreshes the display via `eips -f -g`.
- **Preview Dashboard Fullscreen**: Downloads and draws full 600×800 image immediately.
- **Rotate Dashboard**: Toggle 0°, 90°, 180°, or 270° directly from the Kindle menu.
- **Enable Periodic Screensaver Sync**:
  - Adds a cron job to `/etc/crontab/root` (default every 15 min).
  - Starts `lipc-wait-event` sleep listener (`sleep_hook.sh`) so the latest cached task screen is displayed immediately when you press the power button or when the reader goes to sleep.
- **Enter Stand / Desk Mode (RTC Loop)**:
  - Shuts down the Amazon UI framework (`/etc/init.d/framework stop`).
  - Periodically wakes every 15 minutes (`DESK_INTERVAL="900"`), brings up WiFi, fetches the updated dashboard, updates the e-ink screen, and puts the hardware into low-power memory suspend (`rtcwake`).
  - **To exit Desk Mode**: Press the Kindle power button twice within 20 seconds, or connect over SSH and run `touch /mnt/us/extensions/taskdash/STOP_DESK`.

---

## Desktop Integration (Caelestia / Quickshell)

Native widgets for Caelestia / Quickshell are included in `integrations/quickshell/caelestia/`:
- `KindleStore.qml`: Singleton store communicating with `k4-task-dashboard-ctl status --json`.
- `KindleTaskDash.qml`: Status bar widget with active/idle indicator, pending task count, and toggle action.
- `Kindle.qml`: Popout panel allowing service start/stop, rotation selection, direct task completion/tracking, quick add modal trigger, and render preview.

---

## License

This project is open-source software licensed under the [MIT License](LICENSE).  
Copyright (c) 2026 Vikyek <vika.jedr@gmail.com>.
