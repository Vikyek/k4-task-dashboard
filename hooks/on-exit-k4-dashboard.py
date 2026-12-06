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
        subprocess.Popen(
            [
                sys.executable,
                "-c",
                (
                    "import time, subprocess, sys; "
                    "time.sleep(0.15); "
                    "subprocess.run([sys.executable, '/home/v/Projects/k4-task-dashboard/host/render_dashboard.py', "
                    "'--output', '/home/v/Projects/k4-task-dashboard/dashboard.png', '--quiet'], check=False)"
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
