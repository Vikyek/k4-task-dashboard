# Workspace Rules: k4-task-dashboard

## Project Overview
`k4-task-dashboard` is an end-to-end Taskwarrior and Timewarrior status dashboard tailored for the **Kindle 4 Non-Touch (FW 4.1.x)** e-ink reader (600×800 167 PPI Pearl E-Ink display, 8-bit grayscale PNG).
Author: Vikyek (solo indie author).

## Architecture & Design Principles
- **Dual Component Architecture**:
  - **Host Subsystem**: Python renderer (`host/render_dashboard.py`) leveraging Pillow and Taskwarrior JSON exports, a systemd user HTTP service (`systemd/k4-task-dashboard.service`), an event-driven Taskwarrior on-exit hook (`hooks/on-exit-k4-dashboard.py`), and a host CLI controller (`bin/k4-task-dashboard-ctl`).
  - **Kindle KUAL Extension**: Lightweight shell scripts in `kindle/extensions/taskdash/` compatible with Kindle 4 BusyBox (`wget`, `eips`, `lipc-wait-event`, `rtcwake`) for periodic screensaver updates, fullscreen previews, and standalone desk clock/task mode.
  - **Desktop / Shell Integrations**: Native Quickshell / Caelestia integration QML components in `integrations/quickshell/caelestia/`.
- **E-Ink Formatting Invariant**:
  - The rendered image must strictly produce an 8-bit grayscale (`L` mode) non-interlaced PNG with dimensions 600×800 (or rotated orientation maintaining 600×800 display dimensions) to ensure fast display via `eips -g` without conversion overhead on Kindle hardware.
- **Non-blocking Execution**:
  - The Taskwarrior hook runs detached (`subprocess.Popen` with `start_new_session=True` and a 150ms delay) to avoid Taskwarrior DB lock contention.

## Verification
Verify the renderer and controller:
```bash
# Render dashboard to PNG
python3 host/render_dashboard.py --output /tmp/test-k4-dashboard.png --quiet

# Check CLI controller status
./bin/k4-task-dashboard-ctl status
```
