#!/usr/bin/env python3
"""
Taskwarrior -> Kindle 4 (600x800, 8-bit grayscale, non-interlaced PNG) dashboard renderer.

Features:
  - Queries Taskwarrior (`task export`) for pending and recently completed (24h) tasks
  - Queries Timewarrior (`timew export :day`) for daily tracked time & active timer status
  - Supports 0/90/180/270 rotation persisted in state.json while always emitting 600x800 L-mode PNG
  - Renders an 800x600 2-column landscape layout for 90/270 and 600x800 portrait for 0/180
  - Optional HTTP server (`--serve --port 8765`) for BusyBox `wget` on Kindle 4
  - Taskwarrior `on-exit` hook installer (`--install-hook`) for automatic updates
"""

from __future__ import annotations

import argparse
import datetime as dt
import http.server
import json
import os
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

OUTPUT_WIDTH = 600
OUTPUT_HEIGHT = 800
MARGIN_X = 24
VALID_ROTATIONS = (0, 90, 180, 270)

__version__ = "1.0.0"

DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "dashboard.png"
STATE_PATH = Path(__file__).resolve().parent / "state.json"

FONT_CANDIDATES_REGULAR = [
    "/usr/share/fonts/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Regular.ttf",
]
FONT_CANDIDATES_BOLD = [
    "/usr/share/fonts/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
]
FONT_CANDIDATES_MONO = [
    "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMonoNL-Bold.ttf",
    "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf",
    "/usr/share/fonts/TTF/JetBrainsMonoNerdFontPropo-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
]

MUTATING_COMMANDS = {
    "add",
    "annotate",
    "append",
    "delete",
    "denotate",
    "done",
    "duplicate",
    "edit",
    "import",
    "log",
    "modify",
    "prepend",
    "purge",
    "start",
    "stop",
    "sync",
    "undo",
}


def load_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {"rotation": 0}
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"rotation": 0}
    except (OSError, json.JSONDecodeError):
        return {"rotation": 0}

    rot = data.get("rotation", 0)
    if rot not in VALID_ROTATIONS:
        rot = 0
    data["rotation"] = rot
    return data


def save_state(state: dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = STATE_PATH.with_name(f".{STATE_PATH.name}.tmp.{os.getpid()}")
    tmp_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, STATE_PATH)


def get_rotation() -> int:
    return int(load_state().get("rotation", 0))


def parse_rotation_arg(raw: str | int, current: int) -> int:
    val = str(raw).strip().lower()
    if val == "cycle":
        idx = VALID_ROTATIONS.index(current) if current in VALID_ROTATIONS else 0
        return VALID_ROTATIONS[(idx + 1) % len(VALID_ROTATIONS)]
    try:
        deg = int(val)
    except ValueError as exc:
        raise ValueError(f"Invalid rotation '{raw}' (expected 0, 90, 180, 270, or cycle)") from exc
    if deg not in VALID_ROTATIONS:
        raise ValueError(f"Invalid rotation '{raw}' (expected 0, 90, 180, 270, or cycle)")
    return deg


def set_rotation(raw: str | int) -> int:
    state = load_state()
    current = int(state.get("rotation", 0))
    new_rot = parse_rotation_arg(raw, current)
    state["rotation"] = new_rot
    save_state(state)
    return new_rot


def load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


_last_sync_ts = [0.0]


def sync_taskwarrior(min_interval: float = 3.0, timeout: float = 5.0) -> bool:
    """Sync Taskwarrior with TaskChampion sync server if configured, debounced."""
    now = time.monotonic()
    if now - _last_sync_ts[0] < min_interval:
        return True
    try:
        res = subprocess.run(
            ["task", "rc.hooks=off", "rc.verbose=nothing", "sync"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        _last_sync_ts[0] = time.monotonic()
        return res.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def run_task_export(filter_args: list[str]) -> list[dict[str, Any]]:
    cmd = ["task", "rc.hooks=off", "rc.verbose=nothing", *filter_args, "export"]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"task export failed ({res.returncode}): {res.stderr.strip()}")
    raw = res.stdout.strip()
    if not raw:
        return []
    return json.loads(raw)


def parse_tw_timestamp(ts: str | None) -> dt.datetime | None:
    if not ts:
        return None
    try:
        parsed = dt.datetime.strptime(ts, "%Y%m%dT%H%M%SZ")
        return parsed.replace(tzinfo=dt.timezone.utc).astimezone()
    except ValueError:
        return None


def format_duration(total_seconds: int) -> str:
    mins = max(0, total_seconds // 60)
    hours, rem_mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}h {rem_mins:02d}m"
    return f"{rem_mins}m"


def get_timew_summary(now: dt.datetime) -> dict[str, Any]:
    """Return today's tracked Timewarrior seconds and active interval info, if initialized."""
    cfg_dir = Path("~/.config/timewarrior").expanduser()
    cache_path = STATE_PATH.parent / "timew_remote.json"

    if not cfg_dir.exists():
        if cache_path.exists():
            try:
                data = json.loads(cache_path.read_text(encoding="utf-8"))
                ts = float(data.get("ts", 0))
                cache_dt = dt.datetime.fromtimestamp(ts).astimezone()
                if cache_dt.date() == now.date():
                    act = bool(data.get("active", False))
                    elapsed = max(0, int((now - cache_dt).total_seconds())) if act else 0
                    return {
                        "available": True,
                        "today_seconds": int(data.get("today_seconds", 0)) + elapsed,
                        "active": act,
                        "active_label": str(data.get("active_label", "")),
                        "active_seconds": int(data.get("active_seconds", 0)) + elapsed,
                    }
            except Exception:
                pass
        return {"available": False, "today_seconds": 0, "active": False, "active_label": "", "active_seconds": 0}

    try:
        res = subprocess.run(
            ["timew", "export", ":day"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {"available": False, "today_seconds": 0, "active": False, "active_label": "", "active_seconds": 0}

    if res.returncode != 0 or not res.stdout.strip():
        return {"available": True, "today_seconds": 0, "active": False, "active_label": "", "active_seconds": 0}

    try:
        intervals = json.loads(res.stdout)
    except json.JSONDecodeError:
        return {"available": False, "today_seconds": 0, "active": False, "active_label": "", "active_seconds": 0}

    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_seconds = 0
    active = False
    active_label = ""
    active_seconds = 0

    for item in intervals:
        start_dt = parse_tw_timestamp(item.get("start"))
        if start_dt is None:
            continue
        end_dt = parse_tw_timestamp(item.get("end"))
        is_open = end_dt is None
        eff_end = now if is_open else end_dt
        eff_start = max(start_dt, day_start)
        if eff_end > eff_start:
            today_seconds += int((eff_end - eff_start).total_seconds())
        if is_open:
            active = True
            active_seconds = max(0, int((now - start_dt).total_seconds()))
            tags = item.get("tags") or []
            active_label = str(tags[0]) if tags else "tracking"

    return {
        "available": True,
        "today_seconds": today_seconds,
        "active": active,
        "active_label": active_label,
        "active_seconds": active_seconds,
    }


def wrap_text(
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
    max_lines: int = 2,
) -> list[str]:
    words = text.split()
    if not words:
        return [""]

    lines: list[str] = []
    current = ""
    idx = 0
    while idx < len(words):
        word = words[idx]
        candidate = f"{current} {word}".strip()
        if font.getlength(candidate) <= max_width:
            current = candidate
            idx += 1
        else:
            if not current:
                truncated = word
                while len(truncated) > 1 and font.getlength(truncated + "...") > max_width:
                    truncated = truncated[:-1]
                lines.append(truncated + "...")
                idx += 1
            else:
                lines.append(current)
                current = ""
            if len(lines) >= max_lines:
                break

    if current and len(lines) < max_lines:
        lines.append(current)

    if idx < len(words) and lines:
        last = lines[-1]
        while len(last) > 1 and font.getlength(last + "...") > max_width:
            last = last[:-1].rstrip()
        lines[-1] = last + "..."

    return lines[:max_lines]


def truncate_text(
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
) -> str:
    if font.getlength(text) <= max_width:
        return text
    trimmed = text
    while len(trimmed) > 1 and font.getlength(trimmed + "...") > max_width:
        trimmed = trimmed[:-1].rstrip()
    return trimmed + "..."


def format_due(due_dt: dt.datetime | None, now: dt.datetime) -> tuple[str | None, bool, bool]:
    """Return (label, is_overdue, is_due_today)."""
    if due_dt is None:
        return None, False, False

    today = now.date()
    due_date = due_dt.date()
    delta_days = (due_date - today).days

    if due_dt < now:
        if delta_days == 0:
            return f"OVERDUE {due_dt.strftime('%H:%M')}", True, True
        return f"OVERDUE {abs(delta_days)}d", True, False
    if delta_days == 0:
        return f"TODAY {due_dt.strftime('%H:%M')}", False, True
    if delta_days == 1:
        return "TOMORROW", False, False
    if delta_days < 7:
        return due_dt.strftime("%a %b %d").upper(), False, False
    return due_dt.strftime("%b %d").upper(), False, False


def draw_header_and_summary(
    draw: ImageDraw.ImageDraw,
    canvas_w: int,
    now: dt.datetime,
    pending_count: int,
    high_count: int,
    overdue_count: int,
    due_today_count: int,
    completed_count: int,
    timew_info: dict[str, Any],
    fonts: dict[str, Any],
) -> int:
    y = 18
    draw.text((MARGIN_X, y), "TASKS", font=fonts["title"], fill=0)

    date_str = now.strftime("%a, %b %d").upper()
    time_str = now.strftime("%H:%M")
    right_hdr = f"{date_str}  ·  {time_str}"
    rw = draw.textlength(right_hdr, font=fonts["sub"])
    draw.text((canvas_w - MARGIN_X - rw, y + 10), right_hdr, font=fonts["sub"], fill=60)

    y += 38
    draw.line([(MARGIN_X, y), (canvas_w - MARGIN_X, y)], fill=0, width=3)

    y += 9
    stats_parts = [
        f"{pending_count} PENDING",
        f"{high_count} HIGH",
        f"{overdue_count} OVERDUE" if overdue_count else f"{due_today_count} DUE TODAY",
        f"{completed_count} DONE (24H)",
    ]
    if canvas_w >= 700 and timew_info.get("available"):
        tw_txt = f"TIMEW {format_duration(int(timew_info['today_seconds']))}"
        if timew_info.get("active"):
            tw_txt += " (ACTIVE)"
        stats_parts.append(tw_txt)

    stats_line = truncate_text("   ·   ".join(stats_parts), fonts["stat"], canvas_w - 2 * MARGIN_X)
    draw.text((MARGIN_X, y), stats_line, font=fonts["stat"], fill=35)
    y += 24
    draw.line([(MARGIN_X, y), (canvas_w - MARGIN_X, y)], fill=160, width=1)
    return y + 10


def draw_pending_tasks(
    draw: ImageDraw.ImageDraw,
    x_start: int,
    col_w: int,
    y_start: int,
    bottom_limit: int,
    pending: list[dict[str, Any]],
    now: dt.datetime,
    fonts: dict[str, Any],
) -> int:
    badge_w = 46
    text_x = x_start + badge_w + 12
    text_w = col_w - badge_w - 12
    col_right = x_start + col_w
    y = y_start

    if not pending:
        msg = "All clear — no pending tasks."
        mw = draw.textlength(msg, font=fonts["desc"])
        draw.text((x_start + max(0.0, (col_w - mw) / 2), y + 60), msg, font=fonts["desc"], fill=90)
        return 0

    rendered = 0
    for task in pending:
        tid = task.get("id")
        desc = str(task.get("description", "")).strip() or "(no description)"
        pri = task.get("priority")
        active = "start" in task
        due_dt = parse_tw_timestamp(task.get("due"))
        due_label, is_overdue, is_today = format_due(due_dt, now)
        project = task.get("project")
        tags = [f"+{tg}" for tg in (task.get("tags") or [])[:3]]
        urg = float(task.get("urgency", 0.0))

        important = pri == "H" or is_overdue or active
        desc_font = fonts["desc_bold"] if important else fonts["desc"]
        lines = wrap_text(desc, desc_font, text_w, max_lines=2)

        row_h = len(lines) * 21 + 21 + 9
        reserve_more = 20 if rendered < len(pending) - 1 else 0
        if y + row_h + reserve_more > bottom_limit:
            remaining = len(pending) - rendered
            more_txt = f"+ {remaining} more pending task{'s' if remaining != 1 else ''}"
            draw.text((text_x, y + 2), more_txt, font=fonts["sub"], fill=90)
            break

        badge_h = 24
        badge_y = y + 2
        badge_label = f"#{tid}" if tid else "—"
        if important:
            draw.rectangle(
                [x_start, badge_y, x_start + badge_w, badge_y + badge_h],
                fill=0,
                outline=0,
            )
            badge_fg = 255
        elif pri == "M" or is_today:
            draw.rectangle(
                [x_start, badge_y, x_start + badge_w, badge_y + badge_h],
                fill=235,
                outline=40,
                width=2,
            )
            badge_fg = 0
        else:
            draw.rectangle(
                [x_start, badge_y, x_start + badge_w, badge_y + badge_h],
                fill=245,
                outline=160,
                width=1,
            )
            badge_fg = 40

        bw = draw.textlength(badge_label, font=fonts["badge"])
        draw.text(
            (x_start + (badge_w - bw) / 2, badge_y + 4),
            badge_label,
            font=fonts["badge"],
            fill=badge_fg,
        )

        line_y = y
        for line in lines:
            draw.text((text_x, line_y), line, font=desc_font, fill=0)
            line_y += 21

        meta_parts: list[str] = []
        if active:
            meta_parts.append("ACTIVE")
        if pri:
            meta_parts.append(f"PRI:{pri}")
        if due_label:
            meta_parts.append(due_label)
        if project:
            meta_parts.append(f"proj:{project}")
        if tags:
            meta_parts.append(" ".join(tags))
        if not meta_parts:
            meta_parts.append("inbox")

        meta_str = "  ·  ".join(meta_parts)
        urg_str = f"urg {urg:.1f}"
        urg_w = draw.textlength(urg_str, font=fonts["meta"])
        meta_str = truncate_text(meta_str, fonts["meta"], text_w - urg_w - 12)

        meta_color = 0 if is_overdue else 85
        draw.text((text_x, line_y + 2), meta_str, font=fonts["meta"], fill=meta_color)
        draw.text((col_right - urg_w, line_y + 2), urg_str, font=fonts["meta"], fill=110)

        y = line_y + 21
        draw.line([(x_start, y), (col_right, y)], fill=215, width=1)
        y += 8
        rendered += 1

    return rendered


def draw_completed_items(
    draw: ImageDraw.ImageDraw,
    x_start: int,
    col_w: int,
    y_start: int,
    completed_items: list[dict[str, Any]],
    fonts: dict[str, Any],
) -> int:
    y = y_start
    draw.text((x_start, y), "COMPLETED (LAST 24H)", font=fonts["sub"], fill=70)
    y += 22
    if not completed_items:
        draw.text((x_start, y), "None in last 24h", font=fonts["meta"], fill=120)
        return y + 20

    for task in completed_items:
        desc = str(task.get("description", "")).strip()
        end_dt = parse_tw_timestamp(task.get("end"))
        end_str = end_dt.strftime("%H:%M") if end_dt else ""
        ew = draw.textlength(end_str, font=fonts["meta"]) if end_str else 0
        label = wrap_text(f"[x] {desc}", fonts["done"], col_w - ew - 12, max_lines=1)[0]
        draw.text((x_start, y), label, font=fonts["done"], fill=75)
        if end_str:
            draw.text((x_start + col_w - ew, y + 1), end_str, font=fonts["meta"], fill=110)
        y += 24
    return y


def draw_footer(
    draw: ImageDraw.ImageDraw,
    canvas_w: int,
    footer_y: int,
    now: dt.datetime,
    timew_info: dict[str, Any],
    rotation: int,
    fonts: dict[str, Any],
) -> None:
    draw.line([(MARGIN_X, footer_y - 6), (canvas_w - MARGIN_X, footer_y - 6)], fill=0, width=1)
    left_parts = [f"Updated {now.strftime('%Y-%m-%d %H:%M:%S')}"]
    if canvas_w < 700 and timew_info.get("available"):
        tw_part = f"Timew {format_duration(int(timew_info['today_seconds']))}"
        if timew_info.get("active"):
            tw_part += f" (active {format_duration(int(timew_info['active_seconds']))})"
        left_parts.append(tw_part)

    draw.text((MARGIN_X, footer_y), "  ·  ".join(left_parts), font=fonts["footer"], fill=80)
    host_tag = f"{os.uname().nodename}  ·  {rotation}°"
    hw = draw.textlength(host_tag, font=fonts["footer"])
    draw.text((canvas_w - MARGIN_X - hw, footer_y), host_tag, font=fonts["footer"], fill=80)


def apply_rotation(img: Image.Image, rotation: int) -> Image.Image:
    """Rotate rendered canvas to physical Kindle 4 600x800 framebuffer coordinates."""
    if rotation == 90:
        return img.rotate(90, expand=True)
    if rotation == 180:
        return img.rotate(180)
    if rotation == 270:
        return img.rotate(270, expand=True)
    return img


def render_dashboard(
    output_path: Path,
    rotation: int | None = None,
    quiet: bool = False,
    auto_sync: bool = True,
) -> dict[str, int]:
    rot = get_rotation() if rotation is None else int(rotation)
    if rot not in VALID_ROTATIONS:
        raise ValueError(f"Unsupported rotation: {rot}")

    if auto_sync:
        sync_taskwarrior()

    now = dt.datetime.now().astimezone()
    pending = run_task_export(["status:pending"])
    completed_recent = run_task_export(["status:completed", "end.after:today-1d"])
    timew_info = get_timew_summary(now)

    pending.sort(key=lambda t: (-float(t.get("urgency", 0.0)), int(t.get("id") or 999999)))
    completed_recent.sort(key=lambda t: t.get("end", ""), reverse=True)

    overdue_count = 0
    due_today_count = 0
    high_count = 0
    for t in pending:
        due_dt = parse_tw_timestamp(t.get("due"))
        _, is_overdue, is_today = format_due(due_dt, now)
        if is_overdue:
            overdue_count += 1
        if is_today:
            due_today_count += 1
        if t.get("priority") == "H":
            high_count += 1

    is_landscape = rot in (90, 270)
    canvas_w, canvas_h = (800, 600) if is_landscape else (OUTPUT_WIDTH, OUTPUT_HEIGHT)

    img = Image.new("L", (canvas_w, canvas_h), 255)
    draw = ImageDraw.Draw(img)

    fonts = {
        "title": load_font(FONT_CANDIDATES_BOLD, 28),
        "sub": load_font(FONT_CANDIDATES_BOLD, 13),
        "stat": load_font(FONT_CANDIDATES_BOLD, 14),
        "desc_bold": load_font(FONT_CANDIDATES_BOLD, 17),
        "desc": load_font(FONT_CANDIDATES_REGULAR, 17),
        "meta": load_font(FONT_CANDIDATES_REGULAR, 13),
        "badge": load_font(FONT_CANDIDATES_MONO, 13),
        "done": load_font(FONT_CANDIDATES_REGULAR, 14),
        "footer": load_font(FONT_CANDIDATES_REGULAR, 12),
    }

    body_top = draw_header_and_summary(
        draw,
        canvas_w,
        now,
        len(pending),
        high_count,
        overdue_count,
        due_today_count,
        len(completed_recent),
        timew_info,
        fonts,
    )
    footer_y = canvas_h - 32

    if is_landscape:
        left_w = 486
        gutter = 14
        right_x = MARGIN_X + left_w + gutter * 2
        right_w = canvas_w - MARGIN_X - right_x
        div_x = MARGIN_X + left_w + gutter

        draw_pending_tasks(
            draw,
            MARGIN_X,
            left_w,
            body_top,
            footer_y - 12,
            pending,
            now,
            fonts,
        )

        draw.line([(div_x, body_top), (div_x, footer_y - 14)], fill=190, width=1)

        ry = body_top
        draw.text((right_x, ry), "TIME TRACKING", font=fonts["sub"], fill=70)
        ry += 20
        if timew_info.get("available"):
            today_str = format_duration(int(timew_info["today_seconds"]))
            draw.text((right_x, ry), f"Today: {today_str}", font=fonts["desc_bold"], fill=0)
            ry += 22
            if timew_info.get("active"):
                act_dur = format_duration(int(timew_info["active_seconds"]))
                act_lbl = truncate_text(
                    f"ACTIVE ({act_dur}): {timew_info['active_label']}",
                    fonts["meta"],
                    right_w,
                )
                draw.rectangle([right_x, ry, right_x + right_w, ry + 20], fill=0)
                draw.text((right_x + 6, ry + 2), act_lbl, font=fonts["meta"], fill=255)
                ry += 26
            else:
                draw.text((right_x, ry), "Timer idle", font=fonts["meta"], fill=100)
                ry += 20
        else:
            draw.text((right_x, ry), "Timewarrior unconfigured", font=fonts["meta"], fill=110)
            ry += 20

        ry += 6
        draw.line([(right_x, ry), (right_x + right_w, ry)], fill=180, width=1)
        ry += 10

        max_completed = max(1, (footer_y - 14 - (ry + 24)) // 24)
        draw_completed_items(
            draw,
            right_x,
            right_w,
            ry,
            completed_recent[:min(6, max_completed)],
            fonts,
        )
    else:
        content_w = canvas_w - 2 * MARGIN_X
        completed_to_show = completed_recent[:3]
        if completed_to_show:
            completed_block_h = 34 + len(completed_to_show) * 24 + 8
            pending_bottom_limit = footer_y - completed_block_h - 10
        else:
            pending_bottom_limit = footer_y - 14

        draw_pending_tasks(
            draw,
            MARGIN_X,
            content_w,
            body_top,
            pending_bottom_limit,
            pending,
            now,
            fonts,
        )

        if completed_to_show:
            cy = footer_y - (34 + len(completed_to_show) * 24 + 4)
            draw.line([(MARGIN_X, cy), (canvas_w - MARGIN_X, cy)], fill=120, width=2)
            draw_completed_items(draw, MARGIN_X, content_w, cy + 8, completed_to_show, fonts)

    draw_footer(draw, canvas_w, footer_y, now, timew_info, rot, fonts)

    final_img = apply_rotation(img, rot)
    if (final_img.width, final_img.height) != (OUTPUT_WIDTH, OUTPUT_HEIGHT) or final_img.mode != "L":
        raise RuntimeError(
            f"Unexpected output geometry/mode: {final_img.width}x{final_img.height} {final_img.mode}"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_name(f".{output_path.name}.tmp.{os.getpid()}")
    final_img.save(tmp_path, format="PNG", optimize=True)
    os.replace(tmp_path, output_path)

    if not quiet:
        print(
            f"Rendered {output_path} ({final_img.width}x{final_img.height}, rot={rot}, "
            f"mode={final_img.mode}, pending={len(pending)}, completed_24h={len(completed_recent)})"
        )
    return {
        "pending": len(pending),
        "completed_24h": len(completed_recent),
        "rotation": rot,
    }


def get_status_dict(
    port: int,
    output_path: Path,
    active: bool = True,
    state: str = "running",
) -> dict[str, Any]:
    now = dt.datetime.now().astimezone()
    rotation = get_rotation()
    png = Path(output_path)
    rendered_at = (
        dt.datetime.fromtimestamp(png.stat().st_mtime).strftime("%H:%M")
        if png.exists()
        else "never"
    )

    try:
        pending = run_task_export(["status:pending"])
    except Exception:
        pending = []

    pending.sort(key=lambda t: (-float(t.get("urgency", 0.0)), int(t.get("id") or 999999)))

    timew_info = get_timew_summary(now)
    today_str = format_duration(int(timew_info.get("today_seconds", 0)))
    if not timew_info.get("available"):
        timew_label = "Timewarrior unavailable"
    elif timew_info.get("active"):
        act_dur = format_duration(int(timew_info.get("active_seconds", 0)))
        lbl = str(timew_info.get("active_label", "tracking"))
        if len(lbl) > 28:
            lbl = lbl[:25].rstrip() + "..."
        timew_label = f"Tracking: {lbl} ({act_dur}) · Today {today_str}"
    else:
        timew_label = f"Idle · Today {today_str}"

    top_tasks = []
    for t in pending[:6]:
        due_dt = parse_tw_timestamp(t.get("due"))
        due_label, is_overdue, _ = format_due(due_dt, now)
        top_tasks.append({
            "id": int(t.get("id") or 0),
            "description": str(t.get("description", "")).strip(),
            "project": str(t.get("project") or ""),
            "priority": str(t.get("priority") or ""),
            "active": "start" in t,
            "urgency": round(float(t.get("urgency", 0.0)), 1),
            "due": due_label or "",
            "overdue": bool(is_overdue),
        })

    return {
        "status": "ok",
        "active": active,
        "state": state,
        "port": port,
        "pending": len(pending),
        "renderedAt": rendered_at,
        "rotation": rotation,
        "timew_active": timew_label,
        "top_tasks": top_tasks,
    }


def resolve_hooks_dir() -> Path:
    res = subprocess.run(
        ["task", "_get", "rc.hooks.location"],
        capture_output=True,
        text=True,
        check=False,
    )
    hooks_loc = res.stdout.strip()
    if hooks_loc:
        return Path(os.path.expanduser(hooks_loc))

    res_data = subprocess.run(
        ["task", "_get", "rc.data.location"],
        capture_output=True,
        text=True,
        check=False,
    )
    data_loc = res_data.stdout.strip() or "~/.task"
    return Path(os.path.expanduser(data_loc)) / "hooks"


def install_hook(output_path: Path, remote_host: str = "mg314.local:8765") -> None:
    hooks_dir = resolve_hooks_dir()
    hooks_dir.mkdir(parents=True, exist_ok=True)
    hook_path = hooks_dir / "on-exit-k4-dashboard.py"
    renderer_path = Path(__file__).resolve()

    hook_code = f"""#!/usr/bin/env python3
import os
import subprocess
import sys

MUTATING = {sorted(MUTATING_COMMANDS)!r}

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
                    "import time, subprocess, sys, urllib.request, urllib.parse, json, datetime as dt; "
                    "time.sleep(0.15); "
                    "subprocess.run(['task', 'rc.hooks=off', 'rc.verbose=nothing', 'sync'], check=False); "
                    "timew_qs = ''; "
                    "try:\\n"
                    "    tres = subprocess.run(['timew', 'export', ':day'], capture_output=True, text=True, check=False);\\n"
                    "    if tres.returncode == 0 and tres.stdout.strip():\\n"
                    "        intervals = json.loads(tres.stdout);\\n"
                    "        now = dt.datetime.now().astimezone();\\n"
                    "        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0);\\n"
                    "        today_s = 0; active = False; lbl = ''; act_s = 0;\\n"
                    "        for it in intervals:\\n"
                    "            s_raw = it.get('start', ''); e_raw = it.get('end');\\n"
                    "            if not s_raw: continue;\\n"
                    "            s_dt = dt.datetime.strptime(s_raw.rstrip('Z'), '%Y%m%dT%H%M%S').replace(tzinfo=dt.timezone.utc).astimezone();\\n"
                    "            e_dt = dt.datetime.strptime(e_raw.rstrip('Z'), '%Y%m%dT%H%M%S').replace(tzinfo=dt.timezone.utc).astimezone() if e_raw else None;\\n"
                    "            eff_e = now if e_dt is None else e_dt;\\n"
                    "            eff_s = max(s_dt, day_start);\\n"
                    "            if eff_e > eff_s: today_s += int((eff_e - eff_s).total_seconds());\\n"
                    "            if e_dt is None:\\n"
                    "                active = True; act_s = max(0, int((now - s_dt).total_seconds()));\\n"
                    "                tags = it.get('tags') or []; lbl = str(tags[0]) if tags else 'tracking';\\n"
                    "        timew_qs = '?' + urllib.parse.urlencode({{'today_seconds': today_s, 'timew_active': '1' if active else '0', 'active_label': lbl, 'active_seconds': act_s}});\\n"
                    "except Exception:\\n"
                    "    pass\\n"
                    "try:\\n"
                    "    urllib.request.urlopen(f'http://{remote_host}/render' + timew_qs, timeout=2)\\n"
                    "except Exception:\\n"
                    "    try:\\n"
                    "        urllib.request.urlopen(f'http://192.168.48.137:8765/render' + timew_qs, timeout=2)\\n"
                    "    except Exception:\\n"
                    "        subprocess.run([sys.executable, {str(renderer_path)!r}, "
                    "'--output', {str(output_path)!r}, '--quiet'], check=False)"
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
"""
    hook_path.write_text(hook_code, encoding="utf-8")
    os.chmod(hook_path, 0o755)
    print(f"Installed Taskwarrior on-exit hook at {hook_path}")


def uninstall_hook() -> None:
    hooks_dir = resolve_hooks_dir()
    hook_path = hooks_dir / "on-exit-k4-dashboard.py"
    if hook_path.exists():
        hook_path.unlink()
        print(f"Removed Taskwarrior hook {hook_path}")
    else:
        print(f"Hook not found at {hook_path}")


class DashboardHandler(http.server.BaseHTTPRequestHandler):
    output_path: Path
    render_lock: threading.Lock
    last_render_ts: list[float]
    last_rotation: list[int]

    server_port: int = 8765

    def log_message(self, format: str, *args: Any) -> None:
        ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        sys.stderr.write(f"[{ts}] {self.address_string()} - {format % args}\n")

    def _send_json(self, code: int, data: dict[str, Any]) -> None:
        payload = (json.dumps(data) + "\n").encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _send_text(self, code: int, text: str) -> None:
        msg = (text.rstrip("\n") + "\n").encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(msg)))
        self.end_headers()
        self.wfile.write(msg)

    def do_POST(self) -> None:
        self.do_GET()

    def do_HEAD(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        if path in ("/", "/dashboard.png"):
            if not self.output_path.exists():
                with self.render_lock:
                    render_dashboard(self.output_path, quiet=True)
            size = self.output_path.stat().st_size if self.output_path.exists() else 0
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(size))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        if path == "/health" or path in ("/status", "/api/status"):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        self.send_response(404)
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        params = urllib.parse.parse_qs(parsed.query)

        # Check and persist remote Timewarrior telemetry if passed
        timew_updated = False
        if "today_seconds" in params or "timew_active" in params:
            try:
                today_s = (params.get("today_seconds") or ["0"])[0]
                active_s = (params.get("timew_active") or params.get("active") or ["0"])[0]
                label_s = (params.get("active_label") or params.get("timew_label") or [""])[0]
                active_dur_s = (params.get("active_seconds") or ["0"])[0]
                cache_path = STATE_PATH.parent / "timew_remote.json"
                cache_data = {
                    "ts": time.time(),
                    "today_seconds": int(today_s or 0),
                    "active": active_s in ("1", "true", "True"),
                    "active_label": label_s or "",
                    "active_seconds": int(active_dur_s or 0),
                }
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                cache_path.write_text(json.dumps(cache_data), encoding="utf-8")
                timew_updated = True
            except Exception:
                pass

        if path in ("/timew", "/api/timew"):
            if timew_updated:
                with self.render_lock:
                    render_dashboard(self.output_path, quiet=True, auto_sync=False)
                    self.last_render_ts[0] = time.monotonic()
            cache_path = STATE_PATH.parent / "timew_remote.json"
            cached = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
            self._send_json(200, {"status": "ok", "timew": cached})
            return

        if path == "/health":
            self._send_json(200, {"status": "ok", "rotation": get_rotation()})
            return

        if path in ("/status", "/api/status"):
            with self.render_lock:
                status_data = get_status_dict(self.server_port, self.output_path, active=True, state="running")
            self._send_json(200, status_data)
            return

        if path == "/render":
            try:
                with self.render_lock:
                    sync_taskwarrior(min_interval=0.0)
                    res = render_dashboard(self.output_path, quiet=True, auto_sync=False)
                    self.last_render_ts[0] = time.monotonic()
                    self.last_rotation[0] = res["rotation"]
            except Exception as exc:
                self._send_json(500, {"status": "error", "error": str(exc)})
                return
            self._send_json(200, {"status": "ok", "rotation": res["rotation"]})
            return

        if path == "/task/sync":
            try:
                with self.render_lock:
                    sync_taskwarrior(min_interval=0.0)
                    res = render_dashboard(self.output_path, quiet=True, auto_sync=False)
                    self.last_render_ts[0] = time.monotonic()
                    self.last_rotation[0] = res["rotation"]
            except Exception as exc:
                self._send_json(500, {"status": "error", "error": str(exc)})
                return
            self._send_json(200, {"status": "ok", "rotation": res["rotation"]})
            return

        if path == "/task/add":
            text = (params.get("text") or params.get("desc") or [""])[0].strip()
            if not text:
                self._send_json(400, {"status": "error", "error": "Missing task text"})
                return
            try:
                import shlex
                tokens = shlex.split(text)
                subprocess.run(["task", *tokens], check=True, capture_output=True, text=True)
                with self.render_lock:
                    sync_taskwarrior(min_interval=0.0)
                    render_dashboard(self.output_path, quiet=True, auto_sync=False)
                    self.last_render_ts[0] = time.monotonic()
            except Exception as exc:
                self._send_json(500, {"status": "error", "error": str(exc)})
                return
            self._send_json(200, {"status": "ok", "task": text})
            return

        if path in ("/task/done", "/task/start", "/task/stop"):
            task_id = (params.get("id") or [""])[0].strip()
            if not task_id:
                self._send_json(400, {"status": "error", "error": "Missing task id"})
                return
            action = path.split("/")[-1]
            try:
                if action == "done":
                    subprocess.run(["task", "rc.confirmation=off", task_id, "done"], check=True, capture_output=True)
                else:
                    subprocess.run(["task", task_id, action], check=True, capture_output=True)
                with self.render_lock:
                    sync_taskwarrior(min_interval=0.0)
                    render_dashboard(self.output_path, quiet=True, auto_sync=False)
                    self.last_render_ts[0] = time.monotonic()
            except Exception as exc:
                self._send_json(500, {"status": "error", "error": str(exc)})
                return
            self._send_json(200, {"status": "ok", "action": action, "id": task_id})
            return

        if path == "/rotate":
            raw_deg = (params.get("deg") or params.get("rotate") or ["cycle"])[0]
            try:
                with self.render_lock:
                    new_rot = set_rotation(raw_deg)
                    render_dashboard(self.output_path, rotation=new_rot, quiet=True)
                    self.last_render_ts[0] = time.monotonic()
                    self.last_rotation[0] = new_rot
            except ValueError as exc:
                self._send_json(400, {"status": "error", "error": str(exc)})
                return
            except Exception as exc:
                self._send_json(500, {"status": "error", "error": str(exc)})
                return
            self._send_json(200, {"status": "ok", "rotation": new_rot})
            return

        if path in ("/", "/dashboard.png"):
            rotate_param = params.get("rotate", [None])[0]
            try:
                with self.render_lock:
                    force_render = False
                    if rotate_param is not None:
                        rot = set_rotation(rotate_param)
                        force_render = True
                    else:
                        rot = get_rotation()
                        if rot != self.last_rotation[0]:
                            force_render = True

                    now = time.monotonic()
                    if force_render or not self.output_path.exists() or (now - self.last_render_ts[0]) > 2.0:
                        render_dashboard(self.output_path, rotation=rot, quiet=True)
                        self.last_render_ts[0] = time.monotonic()
                        self.last_rotation[0] = rot
                    data = self.output_path.read_bytes()
            except ValueError as exc:
                self._send_text(400, f"Invalid parameter: {exc}")
                return
            except Exception as exc:
                self._send_text(500, f"Render error: {exc}")
                return

            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return

        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()


def serve(output_path: Path, bind: str, port: int) -> None:
    res = render_dashboard(output_path)
    lock = threading.Lock()
    last_ts = [time.monotonic()]
    last_rot = [int(res["rotation"])]

    class BoundHandler(DashboardHandler):
        pass

    BoundHandler.output_path = output_path
    BoundHandler.render_lock = lock
    BoundHandler.last_render_ts = last_ts
    BoundHandler.last_rotation = last_rot
    BoundHandler.server_port = port

    server = http.server.ThreadingHTTPServer((bind, port), BoundHandler)
    print(f"Serving Kindle 4 dashboard at http://{bind}:{port}/dashboard.png (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
    finally:
        server.server_close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Render Taskwarrior tasks to a 600x800 8-bit grayscale PNG for Kindle 4."
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Output PNG path (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--rotate",
        choices=["0", "90", "180", "270", "cycle"],
        help="Set dashboard rotation in degrees (0, 90, 180, 270) or 'cycle' and persist to state.json",
    )
    parser.add_argument(
        "--get-rotation",
        action="store_true",
        help="Print current rotation in degrees and exit",
    )
    parser.add_argument("--serve", action="store_true", help="Run HTTP server for Kindle wget")
    parser.add_argument("--bind", default="0.0.0.0", help="HTTP bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="HTTP port (default: 8765)")
    parser.add_argument(
        "--install-hook",
        action="store_true",
        help="Install Taskwarrior on-exit hook to regenerate dashboard on changes",
    )
    parser.add_argument(
        "--uninstall-hook",
        action="store_true",
        help="Remove the installed Taskwarrior on-exit hook",
    )
    parser.add_argument("-q", "--quiet", action="store_true", help="Suppress status output")
    args = parser.parse_args()

    if args.get_rotation:
        print(get_rotation())
        return 0

    if args.rotate is not None:
        set_rotation(args.rotate)

    if args.install_hook:
        install_hook(args.output.resolve())
        render_dashboard(args.output, quiet=args.quiet)
        return 0

    if args.uninstall_hook:
        uninstall_hook()
        return 0

    if args.serve:
        serve(args.output, args.bind, args.port)
        return 0

    render_dashboard(args.output, quiet=args.quiet)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
