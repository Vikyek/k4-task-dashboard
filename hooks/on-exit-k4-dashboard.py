#!/usr/bin/env python3
import os
import subprocess
import sys

MUTATING = ['add', 'annotate', 'append', 'delete', 'denotate', 'done', 'duplicate', 'edit', 'import', 'log', 'modify', 'prepend', 'purge', 'start', 'stop', 'sync', 'undo']

def main() -> int:
    stdin_data = sys.stdin.read().strip()
    cmd_name = ""
    for arg in sys.argv[1:]:
        if arg.startswith("command:"):
            cmd_name = arg.split(":", 1)[1].strip()
            break

    if stdin_data or cmd_name in MUTATING:
        # Run slightly deferred in a detached process so Taskwarrior releases its DB lock cleanly.
        # Syncs local changes with TaskChampion on mg314 and pings the mg314 HTTP renderer.
        subprocess.Popen(
            [
                sys.executable,
                "-c",
                (
                    "import time, subprocess, sys, urllib.request; "
                    "time.sleep(0.15); "
                    "subprocess.run(['task', 'rc.hooks=off', 'rc.verbose=nothing', 'sync'], check=False); "
                    "try:\n"
                    "    urllib.request.urlopen('http://mg314.local:8765/render', timeout=2)\n"
                    "except Exception:\n"
                    "    try:\n"
                    "        urllib.request.urlopen('http://192.168.48.137:8765/render', timeout=2)\n"
                    "    except Exception:\n"
                    "        subprocess.run([sys.executable, '/home/v/Projects/k4-task-dashboard/host/render_dashboard.py', "
                    "        '--output', '/home/v/Projects/k4-task-dashboard/dashboard.png', '--quiet'], check=False)"
                ),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
