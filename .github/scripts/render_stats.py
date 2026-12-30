"""Generate borderless dual-mode (light & dark) Code::Stats and Hackatime SVGs from raw API JSON.

Zero third-party dependencies — runs on standard-library Python 3.10+.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import html
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET

CST = timezone(timedelta(hours=8))
FONT_FAMILY = (
    '-apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif'
)
WIDTH = 840
HIDE_HACKATIME = {"other", "json", "yaml", "toml", "text"}

# Authentic Lucide 24x24 stroke icon geometry (ISC License)
ICONS = {
    "activity": (
        '<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0'
        'L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"/>'
    ),
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "zap": (
        '<path d="M15.914 4a1.5 1.5 0 0 0-2.474-1.561l-9 9A1.5 1.5 0 0 0 5.5 14'
        'h4.002a.5.5 0 0 1 .471.666L8.086 20a1.5 1.5 0 0 0 2.475 1.56l9-9'
        'A1.5 1.5 0 0 0 18.5 10h-3.997a.5.5 0 0 1-.472-.667z"/>'
    ),
    "trending-up": '<path d="M16 7h6v6"/><path d="m22 7-8.5 8.5-5-5L2 17"/>',
    "calendar": (
        '<path d="M8 2v3"/><path d="M16 2v3"/>'
        '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18"/>'
    ),
    "flame": (
        '<path d="M12 3q1 4 4 6.5t3 5.5a1 1 0 0 1-14 0 '
        '5 5 0 0 1 1-3 1 1 0 0 0 5 0c0-2-1.5-3-1.5-5q0-2 2.5-4"/>'
    ),
    "chart-column": (
        '<path d="M3 3v16a2 2 0 0 0 2 2h16"/>'
        '<path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>'
    ),
    "layers": (
        '<path d="M12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83'
        'l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83z"/>'
        '<path d="M2 12a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 12"/>'
        '<path d="M2 17a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 17"/>'
    ),
}

THEMES = {
    "dark": {
        "bg": "none",
        "divider": "#1d333f",
        "section_divider": "#304b5a",
        "grid": "#325567",
        "axis": "#4e7a90",
        "title": "#f8fafc",
        "subtitle": "#7d99a8",
        "icon_badge_bg": "#173444",
        "icon_badge_fg": "#38bdf8",
        "text": "#eef5f9",
        "value": "#dce9f0",
        "muted": "#8aa4b3",
        "heat_empty": "#223c4a",
        "heat_levels": ["#21637e", "#258eb5", "#38bdf8", "#a5f3fc"],
        "track": "#243f4d",
        "other_bar": "#647c8a",
        "chips": {
            "blue":   {"bg": "#153244", "fg": "#38bdf8", "label": "#93c5d9"},
            "green":  {"bg": "#12342c", "fg": "#34d399", "label": "#86cbb6"},
            "violet": {"bg": "#212945", "fg": "#a78bfa", "label": "#b7bce0"},
            "amber":  {"bg": "#362714", "fg": "#fbbf24", "label": "#dec48b"},
        },
        "series": [
            "#60a5fa",  # 0: Markdown - sky blue
            "#22d3ee",  # 1: C++ - bright cyan
            "#facc15",  # 2: Python - vivid yellow
            "#a78bfa",  # 3: TeX / Plain text - violet
            "#fb923c",  # 4: JavaScript / LaTeX - orange
            "#34d399",  # 5: Shell / Zsh - emerald
            "#c084fc",  # 6: C# / ssh_config - purple
            "#a3e635",  # 7: SQL / JSON - lime
            "#2dd4bf",  # 8: Go / Ignore - teal
            "#fb7185",  # 9: TypeScript / scminput - coral
        ],
    },
    "light": {
        "bg": "none",
        "divider": "#dce7ed",
        "section_divider": "#b8cad5",
        "grid": "#b4c8d4",
        "axis": "#6e8fa1",
        "title": "#0f172a",
        "subtitle": "#64748b",
        "icon_badge_bg": "#dff0f8",
        "icon_badge_fg": "#0284c7",
        "text": "#0f172a",
        "value": "#1e293b",
        "muted": "#64748b",
        "heat_empty": "#e3ecf1",
        "heat_levels": ["#bae6fd", "#38bdf8", "#0284c7", "#0c4a6e"],
        "track": "#e0e9ef",
        "other_bar": "#64748b",
        "chips": {
            "blue":   {"bg": "#e0f2fe", "fg": "#0369a1", "label": "#3b6e8c"},
            "green":  {"bg": "#dcfce7", "fg": "#15803d", "label": "#3b7653"},
            "violet": {"bg": "#ede9fe", "fg": "#6d28d9", "label": "#6b5598"},
            "amber":  {"bg": "#fef3c7", "fg": "#b45309", "label": "#8a602a"},
        },
        "series": [
            "#2563eb",  # 0: Markdown - royal blue
            "#0891b2",  # 1: C++ - ocean cyan
            "#ca8a04",  # 2: Python - goldenrod
            "#7c3aed",  # 3: TeX / Plain text - purple
            "#ea580c",  # 4: JavaScript / LaTeX - orange
            "#16a34a",  # 5: Shell / Zsh - emerald
            "#a21caf",  # 6: C# / ssh_config - magenta purple
            "#65a30d",  # 7: SQL / JSON - lime green
            "#0d9488",  # 8: Go / Ignore - deep teal
            "#e11d48",  # 9: TypeScript / scminput - crimson coral
        ],
    },
}

LANG_COLOR_INDEX = {
    "markdown": 0,
    "c++": 1,
    "python": 2,
    "tex": 3,
    "javascript": 4,
    "shell": 5,
    "terminal (zsh)": 5,
    "c#": 6,
    "sql": 7,
    "go": 8,
    "typescript": 9,
    "plain text": 3,
    "scminput": 9,
    "ssh_config": 6,
    "latex": 4,
    "json": 7,
    "gitignore": 8,
    "ignore": 8,
}


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def render_icon(name: str, x: float, y: float, size: float, color: str, stroke_width: float = 2.0) -> str:
    scale = size / 24.0
    return (
        f'<g transform="translate({x:.2f},{y:.2f}) scale({scale:.4f})" '
        f'fill="none" stroke="{color}" stroke-width="{stroke_width}" '
        f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</g>'
    )


def pick_lang_color(name: str, fallback_idx: int, theme: dict) -> str:
    if name == "Others":
        return theme["other_bar"]
    palette = theme["series"]
    key = name.strip().lower()
    if key in LANG_COLOR_INDEX:
        return palette[LANG_COLOR_INDEX[key] % len(palette)]
    return palette[fallback_idx % len(palette)]


def nice_ceil(value: int) -> int:
    if value <= 0:
        return 100
    exp = math.floor(math.log10(value))
    base = 10 ** exp
    frac = value / base
    if frac <= 1:
        step = 1
    elif frac <= 2:
        step = 2
    elif frac <= 4:
        step = 4
    elif frac <= 5:
        step = 5
    elif frac <= 6:
        step = 6
    elif frac <= 8:
        step = 8
    else:
        step = 10
    return int(step * base)


def format_duration(seconds: int | float) -> str:
    total_min = int(round(seconds / 60))
    hours, mins = divmod(total_min, 60)
    if hours > 0:
        return f"{hours:,}h {mins}m"
    return f"{mins}m"


def compute_heat_thresholds(values: list[int]) -> list[int]:
    pos = sorted(v for v in values if v > 0)
    if not pos:
        return [1, 100, 500, 1500]
    n = len(pos)
    return [
        pos[min(n - 1, int(n * 0.25))],
        pos[min(n - 1, int(n * 0.50))],
        pos[min(n - 1, int(n * 0.78))],
    ]


def heat_level(xp: int, thresholds: list[int]) -> int:
    if xp <= 0:
        return 0
    if xp <= thresholds[0]:
        return 1
    if xp <= thresholds[1]:
        return 2
    if xp <= thresholds[2]:
        return 3
    return 4


def estimate_text_width(text: str, font_size: float = 11.0, bold: bool = False) -> float:
    mul = 1.05 if bold else 1.0
    total = 0.0
    for ch in text:
        if ord(ch) > 127:
            total += font_size * 0.95
        elif ch in "iljtfrI.,:;!|()[] ":
            total += font_size * 0.30
        elif ch in "mwMW@%":
            total += font_size * 0.80
        elif ch.isupper():
            total += font_size * 0.64
        else:
            total += font_size * 0.53
    return total * mul


def validate_svg(svg: str, path: Path) -> None:
    root = ET.fromstring(svg)
    if not root.tag.endswith("svg"):
        raise ValueError(f"{path}: root element is not <svg>")


def render_chip(
    x_right: float,
    y: float,
    icon_name: str,
    value_text: str,
    label_text: str,
    tone: str,
    theme: dict,
) -> tuple[str, float]:
    chip = theme["chips"][tone]
    icon_sz = 12.0
    pad_l = 9.0
    pad_r = 10.0
    gap = 5.0
    val_w = estimate_text_width(value_text, 11.0, bold=True)
    lbl_w = estimate_text_width(label_text, 10.5, bold=False) if label_text else 0.0
    lbl_gap = 3.5 if label_text else 0.0
    cw = pad_l + icon_sz + gap + val_w + lbl_gap + lbl_w + pad_r
    x = x_right - cw
    text_x = x + pad_l + icon_sz + gap
    label_span = (
        f'<tspan dx="3.5" font-size="10.5" font-weight="500" fill="{chip["label"]}">'
        f'{esc(label_text)}</tspan>'
        if label_text
        else ""
    )
    markup = (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{cw:.1f}" height="24" rx="12" fill="{chip["bg"]}"/>'
        f'{render_icon(icon_name, x + pad_l, y + (24 - icon_sz) / 2, icon_sz, chip["fg"], stroke_width=2.2)}'
        f'<text x="{text_x:.1f}" y="{y + 15.8:.1f}" font-size="11">'
        f'<tspan font-weight="700" fill="{chip["fg"]}">{esc(value_text)}</tspan>'
        f'{label_span}</text>'
    )
    return markup, x - 8.0


def render_header_badge(x: float, y: float, icon_name: str, theme: dict) -> str:
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="28" height="28" rx="8" fill="{theme["icon_badge_bg"]}"/>'
        f'{render_icon(icon_name, x + 6, y + 6, 16, theme["icon_badge_fg"], stroke_width=2.1)}'
    )


def render_codestats_svg(
    user_data: dict,
    gql_data: dict,
    theme: dict,
    today: date,
    history_days: int = 30,
    max_languages: int = 8,
) -> str:
    height = 398
    pad_x = 26

    raw_dates: dict[str, int] = {
        k: int(v) for k, v in (user_data.get("dates") or {}).items()
    }
    total_xp = int(user_data.get("total_xp") or 0)

    # 53-week Monday-first heatmap
    monday_this_week = today - timedelta(days=today.weekday())
    grid_start = monday_this_week - timedelta(weeks=52)
    heat_values: list[int] = []
    active_days_365 = 0
    year_cutoff = today - timedelta(days=364)
    for offset in range(53 * 7):
        d = grid_start + timedelta(days=offset)
        if d > today:
            continue
        xp = raw_dates.get(d.isoformat(), 0)
        if d >= year_cutoff:
            heat_values.append(xp)
            if xp > 0:
                active_days_365 += 1
    thresholds = compute_heat_thresholds(heat_values)

    # 30-day per-language XP
    rows = (
        gql_data.get("data", {})
        .get("profile", {})
        .get("dayLanguageXps", [])
        or []
    )
    bar_dates = [today - timedelta(days=history_days - 1 - i) for i in range(history_days)]
    date_index = {d.isoformat(): i for i, d in enumerate(bar_dates)}
    lang_totals: dict[str, list[int]] = {}
    for row in rows:
        idx = date_index.get(row.get("date", ""))
        if idx is None:
            continue
        lang = str(row.get("language") or "Other")
        xp = int(row.get("xp") or 0)
        if xp <= 0:
            continue
        lang_totals.setdefault(lang, [0] * history_days)[idx] += xp

    xp_30d = sum(sum(vals) for vals in lang_totals.values())
    ranked = sorted(lang_totals.items(), key=lambda kv: sum(kv[1]), reverse=True)
    if len(ranked) > max_languages:
        others = [
            sum(vals[i] for _, vals in ranked[max_languages:])
            for i in range(history_days)
        ]
        series = ranked[:max_languages] + [("Others", others)]
    else:
        series = ranked

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" role="img" aria-label="Code::Stats activity">',
        f'<style>text {{ font-family: {FONT_FAMILY}; }}</style>',
    ]

    # Header with icon badge + semantic chips
    parts.append(render_header_badge(pad_x, 16, "activity", theme))
    parts.append(
        f'<text x="{pad_x + 37}" y="29" font-size="15.5" font-weight="700" '
        f'fill="{theme["title"]}">Code::Stats</text>'
        f'<text x="{pad_x + 37}" y="43" font-size="10.5" '
        f'fill="{theme["subtitle"]}">365-day activity · 30-day languages</text>'
    )
    cursor_x = float(WIDTH - pad_x)
    for icon_name, val, lbl, tone in (
        ("calendar", f"{active_days_365}", "active days", "violet"),
        ("trending-up", f"+{xp_30d:,}", "30d XP", "green"),
        ("zap", f"{total_xp:,}", "total XP", "blue"),
    ):
        markup, cursor_x = render_chip(cursor_x, 18, icon_name, val, lbl, tone, theme)
        parts.append(markup)

    # Heatmap section flush right with WIDTH - pad_x
    hm_label_w = 34
    gap = 2.8
    hm_x = float(pad_x + hm_label_w)
    avail_hm_w = float(WIDTH - pad_x) - hm_x
    cell = (avail_hm_w - 52 * gap) / 53.0
    step = cell + gap
    hm_y = 74

    # Month labels
    last_label_col = -4
    for col in range(53):
        col_date = grid_start + timedelta(days=col * 7)
        for day_off in range(7):
            d = col_date + timedelta(days=day_off)
            if d.day == 1 and d <= today and (col - last_label_col) >= 3:
                parts.append(
                    f'<text x="{hm_x + col * step:.1f}" y="{hm_y - 7}" '
                    f'font-size="10" font-weight="500" fill="{theme["muted"]}">{d.strftime("%b")}</text>'
                )
                last_label_col = col
                break

    # Weekday labels
    for row_idx, label in ((0, "Mon"), (2, "Wed"), (4, "Fri")):
        ly = hm_y + row_idx * step + cell * 0.80
        parts.append(
            f'<text x="{hm_x - 8:.1f}" y="{ly:.1f}" text-anchor="end" '
            f'font-size="9.5" fill="{theme["muted"]}">{label}</text>'
        )

    # Clean borderless heatmap cells
    for col in range(53):
        for row_idx in range(7):
            d = grid_start + timedelta(days=col * 7 + row_idx)
            if d > today:
                continue
            xp = raw_dates.get(d.isoformat(), 0)
            lvl = heat_level(xp, thresholds)
            fill = theme["heat_empty"] if lvl == 0 else theme["heat_levels"][lvl - 1]
            cx = hm_x + col * step
            cy = hm_y + row_idx * step
            parts.append(
                f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cell:.1f}" height="{cell:.1f}" '
                f'rx="2.4" fill="{fill}"><title>{d.isoformat()}: {xp:,} XP</title></rect>'
            )

    # Less/More legend flush right at WIDTH - pad_x
    lg_y = hm_y + 7 * step + 4
    more_x = float(WIDTH - pad_x)
    more_w = estimate_text_width("More", 9.5)
    swatches_end_x = more_x - more_w - 5.0
    lg_x = swatches_end_x - (5 * 10 + 4 * 3)
    parts.append(
        f'<text x="{lg_x - 5:.1f}" y="{lg_y + 8.5:.1f}" text-anchor="end" '
        f'font-size="9.5" fill="{theme["muted"]}">Less</text>'
    )
    for i, fill in enumerate([theme["heat_empty"], *theme["heat_levels"]]):
        parts.append(
            f'<rect x="{lg_x + i * 13:.1f}" y="{lg_y:.1f}" width="10" height="10" '
            f'rx="2.2" fill="{fill}"/>'
        )
    parts.append(
        f'<text x="{more_x:.1f}" y="{lg_y + 8.5:.1f}" text-anchor="end" '
        f'font-size="9.5" fill="{theme["muted"]}">More</text>'
    )

    # Subtle hairline divider
    parts.append(
        f'<line x1="{pad_x}" y1="193" x2="{WIDTH - pad_x}" y2="193" '
        f'stroke="{theme["divider"]}" stroke-width="1"/>'
    )

    # 30-day stacked bar section header with icon
    parts.append(
        render_icon("layers", pad_x, 203.5, 13, theme["icon_badge_fg"], stroke_width=2.1)
        + f'<text x="{pad_x + 19}" y="214" font-size="11.5" font-weight="600" '
        f'fill="{theme["text"]}">Last 30 days by language</text>'
    )

    chart_x = pad_x + 42
    chart_y = 225
    chart_w = WIDTH - pad_x - chart_x
    chart_h = 92

    day_sums = [
        sum(vals[i] for _, vals in series) for i in range(history_days)
    ] if series else [0] * history_days
    y_max = nice_ceil(max(day_sums, default=0))

    # Y value gridlines & ticks + bold horizontal X-axis and vertical Y-axis
    for frac in (0.0, 0.5, 1.0):
        gy = chart_y + chart_h * (1.0 - frac)
        val = int(round(y_max * frac))
        dash = ' stroke-dasharray="4 3"' if frac > 0 else ""
        line_col = theme["grid"] if frac > 0 else theme["axis"]
        line_w = "1.6" if frac > 0 else "2.0"
        parts.append(
            f'<line x1="{chart_x}" y1="{gy:.1f}" x2="{chart_x + chart_w}" y2="{gy:.1f}" '
            f'stroke="{line_col}" stroke-width="{line_w}"{dash}/>'
            f'<text x="{chart_x - 8}" y="{gy + 3.5:.1f}" text-anchor="end" '
            f'font-size="9.5" font-weight="600" fill="{theme["muted"]}">{val:,}</text>'
        )
    parts.append(
        f'<line x1="{chart_x}" y1="{chart_y}" x2="{chart_x}" y2="{chart_y + chart_h + 1}" '
        f'stroke="{theme["axis"]}" stroke-width="2.0" stroke-linecap="square"/>'
    )

    # Stacked bars
    slot_w = chart_w / history_days
    bar_w = max(4.0, slot_w * 0.68)
    bar_offset = (slot_w - bar_w) / 2

    for i in range(history_days):
        bx = chart_x + i * slot_w + bar_offset
        y_cursor = chart_y + chart_h
        active_segs = [(idx, name, vals[i]) for idx, (name, vals) in enumerate(series) if vals[i] > 0]
        for seg_pos, (idx, name, xp) in enumerate(active_segs):
            seg_h = (xp / y_max) * chart_h
            y_cursor -= seg_h
            color = pick_lang_color(name, idx, theme)
            if seg_pos == len(active_segs) - 1 and seg_h >= 2.5:
                r = min(2.5, bar_w / 2, seg_h)
                d_path = (
                    f"M{bx:.1f},{y_cursor + seg_h:.1f} "
                    f"L{bx:.1f},{y_cursor + r:.1f} "
                    f"Q{bx:.1f},{y_cursor:.1f} {bx + r:.1f},{y_cursor:.1f} "
                    f"L{bx + bar_w - r:.1f},{y_cursor:.1f} "
                    f"Q{bx + bar_w:.1f},{y_cursor:.1f} {bx + bar_w:.1f},{y_cursor + r:.1f} "
                    f"L{bx + bar_w:.1f},{y_cursor + seg_h:.1f} Z"
                )
                parts.append(
                    f'<path d="{d_path}" fill="{color}">'
                    f'<title>{bar_dates[i].isoformat()} · {esc(name)}: {xp:,} XP</title></path>'
                )
            else:
                parts.append(
                    f'<rect x="{bx:.1f}" y="{y_cursor:.1f}" width="{bar_w:.1f}" '
                    f'height="{max(seg_h, 0.5):.1f}" fill="{color}">'
                    f'<title>{bar_dates[i].isoformat()} · {esc(name)}: {xp:,} XP</title></rect>'
                )

    # X-axis ticks
    tick_indices = list(range(0, history_days, 5))
    if (history_days - 1) - tick_indices[-1] >= 3:
        tick_indices.append(history_days - 1)
    else:
        tick_indices[-1] = history_days - 1
    for i in tick_indices:
        tx = chart_x + i * slot_w + slot_w / 2
        label = bar_dates[i].strftime("%b %d").replace(" 0", " ")
        parts.append(
            f'<text x="{tx:.1f}" y="{chart_y + chart_h + 16}" text-anchor="middle" '
            f'font-size="9.5" font-weight="600" fill="{theme["muted"]}">{label}</text>'
        )

    # Legend strip
    leg_x = float(pad_x)
    leg_y = 353.0
    max_x = float(WIDTH - pad_x)
    for idx, (name, _) in enumerate(series):
        color = pick_lang_color(name, idx, theme)
        item_w = 10 + 5 + estimate_text_width(name, 10.5) + 16
        if leg_x + item_w > max_x and leg_x > pad_x:
            leg_x = float(pad_x)
            leg_y += 16.0
        parts.append(
            f'<circle cx="{leg_x + 4:.1f}" cy="{leg_y - 3.5:.1f}" r="4" fill="{color}"/>'
            f'<text x="{leg_x + 12:.1f}" y="{leg_y:.1f}" font-size="10.5" font-weight="500" '
            f'fill="{theme["value"]}">{esc(name)}</text>'
        )
        leg_x += item_w

    # Bold horizontal divider separating Code::Stats from Coding Time below
    div_y = leg_y + 26.0
    parts.append(
        f'<line x1="{pad_x}" y1="{div_y:.1f}" x2="{WIDTH - pad_x}" y2="{div_y:.1f}" '
        f'stroke="{theme["section_divider"]}" stroke-width="2.5" stroke-linecap="round"/>'
    )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def render_hackatime_svg(
    hackatime_data: dict,
    theme: dict,
    langs_count: int = 9,
) -> str:
    height = 222
    pad_x = 26
    inner_w = WIDTH - pad_x * 2  # 788

    data = hackatime_data.get("data") or hackatime_data
    total_seconds = float(data.get("total_seconds") or 0)
    daily_avg_sec = float(data.get("daily_average") or 0)
    streak = data.get("streak")
    all_langs = data.get("languages") or []
    filtered = [
        l for l in all_langs
        if str(l.get("name") or "").strip().lower() not in HIDE_HACKATIME
        and float(l.get("total_seconds") or 0) > 0
    ]
    filtered_total = sum(float(l.get("total_seconds") or 0) for l in filtered)
    top_langs = filtered[:langs_count]

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" role="img" aria-label="Hackatime coding time">',
        f'<style>text {{ font-family: {FONT_FAMILY}; }}</style>',
        f'<defs><clipPath id="ht-bar-clip">'
        f'<rect x="{pad_x}" y="60" width="{inner_w}" height="10" rx="5"/>'
        f'</clipPath></defs>',
    ]

    # Header with icon badge + semantic chips
    parts.append(render_header_badge(pad_x, 16, "clock", theme))
    parts.append(
        f'<text x="{pad_x + 37}" y="29" font-size="15.5" font-weight="700" '
        f'fill="{theme["title"]}">Coding Time</text>'
        f'<text x="{pad_x + 37}" y="43" font-size="10.5" '
        f'fill="{theme["subtitle"]}">Hackatime · All Time</text>'
    )
    chips = []
    if isinstance(streak, int) and streak > 0:
        chips.append(("flame", f"{streak}d", "streak", "amber"))
    if daily_avg_sec > 0:
        chips.append(("chart-column", format_duration(daily_avg_sec), "/ day", "green"))
    chips.append(("clock", format_duration(total_seconds), "total", "blue"))
    cursor_x = float(WIDTH - pad_x)
    for icon_name, val, lbl, tone in chips:
        markup, cursor_x = render_chip(cursor_x, 18, icon_name, val, lbl, tone, theme)
        parts.append(markup)

    # Borderless rounded stacked proportion bar
    parts.append(
        f'<rect x="{pad_x}" y="60" width="{inner_w}" height="10" rx="5" fill="{theme["track"]}"/>'
    )
    if filtered_total > 0:
        bar_parts = ['<g clip-path="url(#ht-bar-clip)">']
        bx = float(pad_x)
        for idx, lang in enumerate(top_langs):
            sec = float(lang.get("total_seconds") or 0)
            sw = (sec / filtered_total) * inner_w
            color = pick_lang_color(str(lang.get("name") or ""), idx, theme)
            bar_parts.append(
                f'<rect x="{bx:.2f}" y="60" width="{max(sw - 1.2, 0.5):.2f}" '
                f'height="10" fill="{color}">'
                f'<title>{esc(lang.get("name", ""))}: {format_duration(sec)}</title></rect>'
            )
            bx += sw
        remaining = pad_x + inner_w - bx
        if remaining > 0.5:
            bar_parts.append(
                f'<rect x="{bx:.2f}" y="60" width="{remaining:.2f}" '
                f'height="10" fill="{theme["other_bar"]}">'
                f'<title>Other languages</title></rect>'
            )
        bar_parts.append("</g>")
        parts.append("".join(bar_parts))

    # 3x3 language breakdown grid with strong text hierarchy (name / duration / percent)
    cols = 3
    col_gap = 28
    col_w = (inner_w - col_gap * (cols - 1)) / cols
    row_start_y = 99
    row_step_y = 39
    max_lang_sec = max((float(l.get("total_seconds") or 0) for l in top_langs), default=1.0)

    for idx, lang in enumerate(top_langs):
        c = idx % cols
        r = idx // cols
        x = pad_x + c * (col_w + col_gap)
        y = row_start_y + r * row_step_y
        name = str(lang.get("name") or "")
        sec = float(lang.get("total_seconds") or 0)
        pct = (sec / filtered_total * 100.0) if filtered_total > 0 else 0.0
        dur = format_duration(sec)
        color = pick_lang_color(name, idx, theme)
        mini_w = (sec / max_lang_sec) * col_w if max_lang_sec > 0 else 0.0

        parts.append(
            f'<circle cx="{x + 4:.1f}" cy="{y - 3.5:.1f}" r="4.2" fill="{color}"/>'
            f'<text x="{x + 14:.1f}" y="{y:.1f}" font-size="12" font-weight="600" '
            f'fill="{theme["text"]}">{esc(name)}</text>'
            f'<text x="{x + col_w:.1f}" y="{y:.1f}" text-anchor="end">'
            f'<tspan font-size="11" font-weight="600" fill="{theme["value"]}">{esc(dur)}</tspan>'
            f'<tspan dx="5" font-size="10" font-weight="500" fill="{theme["muted"]}">{pct:.1f}%</tspan>'
            f'</text>'
            f'<rect x="{x:.1f}" y="{y + 8:.1f}" width="{col_w:.1f}" height="5.5" '
            f'rx="2.75" fill="{theme["track"]}"/>'
            f'<rect x="{x:.1f}" y="{y + 8:.1f}" width="{max(mini_w, 3.0):.1f}" height="5.5" '
            f'rx="2.75" fill="{color}"/>'
        )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


UPDATED_START = "<!--START_SECTION:stats-updated-->"
UPDATED_END = "<!--END_SECTION:stats-updated-->"


def update_readme_timestamp(readme_path: Path, now_cst: datetime) -> None:
    content = readme_path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"({re.escape(UPDATED_START)})(.*?)({re.escape(UPDATED_END)})",
        flags=re.DOTALL,
    )
    if not pattern.search(content):
        print(f"Warning: timestamp markers not found in {readme_path}")
        return
    stamp = now_cst.strftime("%Y-%m-%d %H:%M")
    line = f"\n<sub>Last updated: {stamp} (UTC+8)</sub>\n"
    updated = pattern.sub(lambda m: f"{m.group(1)}{line}{m.group(3)}", content, count=1)
    if updated != content:
        readme_path.write_text(updated, encoding="utf-8")
        print(f"Updated stats timestamp in {readme_path}: {stamp} (UTC+8)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--codestats-user", type=Path, required=True)
    parser.add_argument("--codestats-graph", type=Path, required=True)
    parser.add_argument("--hackatime", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--readme", type=Path, default=None)
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    cs_user = json.loads(args.codestats_user.read_text(encoding="utf-8"))
    cs_graph = json.loads(args.codestats_graph.read_text(encoding="utf-8"))
    ht_data = json.loads(args.hackatime.read_text(encoding="utf-8"))
    now_cst = datetime.now(CST)
    today = now_cst.date()

    outputs: dict[str, str] = {}
    for mode, theme in THEMES.items():
        outputs[f"codestats-{mode}.svg"] = render_codestats_svg(cs_user, cs_graph, theme, today)
        outputs[f"hackatime-{mode}.svg"] = render_hackatime_svg(ht_data, theme)

    for filename, svg in outputs.items():
        out_path = args.out_dir / filename
        validate_svg(svg, out_path)
        out_path.write_text(svg, encoding="utf-8")
        print(f"Wrote {out_path} ({len(svg.encode('utf-8')):,} bytes)")

    if args.readme is not None:
        update_readme_timestamp(args.readme, now_cst)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
