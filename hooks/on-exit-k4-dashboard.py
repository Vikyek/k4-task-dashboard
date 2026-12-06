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
                    "import time, subprocess, sys, urllib.request, urllib.parse, json, datetime as dt; "
                    "time.sleep(0.15); "
                    "subprocess.run(['task', 'rc.hooks=off', 'rc.verbose=nothing', 'sync'], check=False); "
                    "timew_qs = ''; "
                    "try:\n"
                    "    tres = subprocess.run(['timew', 'export', ':day'], capture_output=True, text=True, check=False)\n"
                    "    if tres.returncode == 0 and tres.stdout.strip():\n"
                    "        intervals = json.loads(tres.stdout)\n"
                    "        now = dt.datetime.now().astimezone()\n"
                    "        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)\n"
                    "        today_s = 0; active = False; lbl = ''; act_s = 0\n"
                    "        for it in intervals:\n"
                    "            s_raw = it.get('start', ''); e_raw = it.get('end')\n"
                    "            if not s_raw: continue\n"
                    "            s_dt = dt.datetime.strptime(s_raw.rstrip('Z'), '%Y%m%dT%H%M%S').replace(tzinfo=dt.timezone.utc).astimezone()\n"
                    "            e_dt = dt.datetime.strptime(e_raw.rstrip('Z'), '%Y%m%dT%H%M%S').replace(tzinfo=dt.timezone.utc).astimezone() if e_raw else None\n"
                    "            eff_e = now if e_dt is None else e_dt\n"
                    "            eff_s = max(s_dt, day_start)\n"
                    "            if eff_e > eff_s: today_s += int((eff_e - eff_s).total_seconds())\n"
                    "            if e_dt is None:\n"
                    "                active = True; act_s = max(0, int((now - s_dt).total_seconds()))\n"
                    "                tags = it.get('tags') or []; lbl = str(tags[0]) if tags else 'tracking'\n"
                    "        timew_qs = '?' + urllib.parse.urlencode({'today_seconds': today_s, 'timew_active': '1' if active else '0', 'active_label': lbl, 'active_seconds': act_s})\n"
                    "except Exception:\n"
                    "    pass\n"
                    "try:\n"
                    "    urllib.request.urlopen('http://mg314.local:8765/render' + timew_qs, timeout=2)\n"
                    "except Exception:\n"
                    "    try:\n"
                    "        urllib.request.urlopen('http://192.168.48.137:8765/render' + timew_qs, timeout=2)\n"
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
