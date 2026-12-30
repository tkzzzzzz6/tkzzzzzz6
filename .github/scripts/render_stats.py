"""Generate dual-mode (light & dark) Code::Stats and Hackatime SVGs from raw API JSON.

Zero third-party dependencies — runs on standard-library Python 3.10+.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import html
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

CST = timezone(timedelta(hours=8))
FONT_FAMILY = (
    '-apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif'
)
WIDTH = 840
HIDE_HACKATIME = {"other", "json", "yaml", "toml", "text"}

THEMES = {
    "dark": {
        "bg": "#0d1c23",
        "border": "#366273",
        "divider": "#2c5364",
        "grid": "#244350",
        "axis": "#3b6677",
        "title": "#8ecae6",
        "text": "#eef6f9",
        "muted": "#9cb9c6",
        "pill_bg": "#152c36",
        "pill_border": "#366273",
        "heat_empty": "#162b35",
        "heat_empty_stroke": "#244452",
        "heat_levels": ["#1f5870", "#2282a6", "#38bdf8", "#a5f3fc"],
        "track": "#18313c",
        "track_stroke": "#2b4f5e",
        "other_bar": "#64748b",
        "series": [
            "#60a5fa",  # Markdown - sky blue
            "#22d3ee",  # C++ - bright cyan
            "#facc15",  # Python - vivid yellow
            "#a78bfa",  # TeX / Plain text - violet
            "#fb923c",  # JavaScript / LaTeX - orange
            "#4ade80",  # Shell / Zsh - mint green
            "#f472b6",  # C# / ssh_config - pink
            "#fbbf24",  # SQL / JSON - amber
            "#2dd4bf",  # Go / Ignore - teal
            "#fb7185",  # TypeScript / scminput - coral
        ],
    },
    "light": {
        "bg": "#f8fbfd",
        "border": "#8aa8b6",
        "divider": "#adc3ce",
        "grid": "#cad9e0",
        "axis": "#8aa8b6",
        "title": "#0e516b",
        "text": "#0f2027",
        "muted": "#455e6a",
        "pill_bg": "#e7f1f6",
        "pill_border": "#8aa8b6",
        "heat_empty": "#e7eff3",
        "heat_empty_stroke": "#c4d5de",
        "heat_levels": ["#bae6fd", "#38bdf8", "#0284c7", "#0c4a6e"],
        "track": "#e2ecf1",
        "track_stroke": "#b2c7d1",
        "other_bar": "#64748b",
        "series": [
            "#2563eb",  # Markdown - royal blue
            "#0891b2",  # C++ - ocean cyan
            "#ca8a04",  # Python - goldenrod
            "#7c3aed",  # TeX / Plain text - purple
            "#ea580c",  # JavaScript / LaTeX - orange
            "#16a34a",  # Shell / Zsh - green
            "#db2777",  # C# / ssh_config - rose
            "#d97706",  # SQL / JSON - amber
            "#0d9488",  # Go / Ignore - deep teal
            "#e11d48",  # TypeScript / scminput - crimson
        ],
    },
}


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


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


def estimate_text_width(text: str, font_size: float = 11.0) -> float:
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
    return total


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


def pick_lang_color(name: str, fallback_idx: int, theme: dict) -> str:
    if name == "Others":
        return theme["other_bar"]
    palette = theme["series"]
    key = name.strip().lower()
    if key in LANG_COLOR_INDEX:
        return palette[LANG_COLOR_INDEX[key] % len(palette)]
    return palette[fallback_idx % len(palette)]


def validate_svg(svg: str, path: Path) -> None:
    root = ET.fromstring(svg)
    if not root.tag.endswith("svg"):
        raise ValueError(f"{path}: root element is not <svg>")


def render_pill(x_right: float, y: float, text: str, theme: dict) -> tuple[str, float]:
    tw = estimate_text_width(text, 11.0)
    pw = tw + 18.0
    x = x_right - pw
    markup = (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{pw:.1f}" height="22" rx="11" '
        f'fill="{theme["pill_bg"]}" stroke="{theme["pill_border"]}" stroke-width="1.4"/>'
        f'<text x="{x + pw / 2:.1f}" y="{y + 15:.1f}" text-anchor="middle" '
        f'font-size="11" font-weight="600" fill="{theme["text"]}">{esc(text)}</text>'
    )
    return markup, x - 8.0


def render_codestats_svg(
    user_data: dict,
    gql_data: dict,
    theme: dict,
    today: date,
    history_days: int = 30,
    max_languages: int = 8,
) -> str:
    height = 368
    pad_x = 26
    inner_w = WIDTH - pad_x * 2  # 788

    # 365-day daily XP map
    raw_dates: dict[str, int] = {
        k: int(v) for k, v in (user_data.get("dates") or {}).items()
    }
    total_xp = int(user_data.get("total_xp") or 0)

    # Build 53-week Monday-first heatmap ending on today's week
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

    # 30-day per-language XP rows from GraphQL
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
        f'<rect x="1" y="1" width="{WIDTH - 2}" height="{height - 2}" rx="10" '
        f'fill="{theme["bg"]}" stroke="{theme["border"]}" stroke-width="2"/>',
    ]

    # Header
    parts.append(
        f'<text x="{pad_x}" y="31" font-size="16" font-weight="700" '
        f'fill="{theme["title"]}">Code::Stats</text>'
        f'<text x="{pad_x + 96}" y="31" font-size="11.5" '
        f'fill="{theme["muted"]}">365-day activity &amp; 30-day languages</text>'
    )
    cursor_x = float(WIDTH - pad_x)
    for pill_text in (
        f"{active_days_365} active days",
        f"30d +{xp_30d:,} XP",
        f"Total {total_xp:,} XP",
    ):
        markup, cursor_x = render_pill(cursor_x, 14, pill_text, theme)
        parts.append(markup)

    # Heatmap section (53 cols x 7 rows), flush right with WIDTH - pad_x
    hm_label_w = 34
    gap = 2.8
    hm_x = float(pad_x + hm_label_w)
    avail_hm_w = float(WIDTH - pad_x) - hm_x
    cell = (avail_hm_w - 52 * gap) / 53.0
    step = cell + gap
    hm_w = 53 * cell + 52 * gap
    hm_y = 66

    # Month labels above heatmap
    last_label_col = -4
    for col in range(53):
        col_date = grid_start + timedelta(days=col * 7)
        for day_off in range(7):
            d = col_date + timedelta(days=day_off)
            if d.day == 1 and d <= today and (col - last_label_col) >= 3:
                parts.append(
                    f'<text x="{hm_x + col * step:.1f}" y="{hm_y - 7}" '
                    f'font-size="10" fill="{theme["muted"]}">{d.strftime("%b")}</text>'
                )
                last_label_col = col
                break

    # Weekday labels (Mon, Wed, Fri)
    for row_idx, label in ((0, "Mon"), (2, "Wed"), (4, "Fri")):
        ly = hm_y + row_idx * step + cell * 0.80
        parts.append(
            f'<text x="{hm_x - 8:.1f}" y="{ly:.1f}" text-anchor="end" '
            f'font-size="9.5" fill="{theme["muted"]}">{label}</text>'
        )

    # Heatmap cells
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
            stroke_attr = f' stroke="{theme["heat_empty_stroke"]}" stroke-width="0.7"' if lvl == 0 else ""
            parts.append(
                f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cell:.1f}" height="{cell:.1f}" '
                f'rx="2.3" fill="{fill}"{stroke_attr}><title>{d.isoformat()}: {xp:,} XP</title></rect>'
            )

    # Subtle Less/More legend flush right at WIDTH - pad_x
    lg_y = hm_y + 7 * step + 4
    more_x = float(WIDTH - pad_x)
    more_w = estimate_text_width("More", 9.5)
    swatches_end_x = more_x - more_w - 5.0
    lg_x = swatches_end_x - (5 * 10 + 4 * 3)
    parts.append(
        f'<text x="{lg_x - 5:.1f}" y="{lg_y + 8.5:.1f}" text-anchor="end" '
        f'font-size="9.5" fill="{theme["muted"]}">Less</text>'
    )
    swatches = [theme["heat_empty"], *theme["heat_levels"]]
    for i, fill in enumerate(swatches):
        sw_stroke = f' stroke="{theme["heat_empty_stroke"]}" stroke-width="0.7"' if i == 0 else ""
        parts.append(
            f'<rect x="{lg_x + i * 13:.1f}" y="{lg_y:.1f}" width="10" height="10" '
            f'rx="2" fill="{fill}"{sw_stroke}/>'
        )
    parts.append(
        f'<text x="{more_x:.1f}" y="{lg_y + 8.5:.1f}" text-anchor="end" '
        f'font-size="9.5" fill="{theme["muted"]}">More</text>'
    )

    # Divider between heatmap and bar chart
    parts.append(
        f'<line x1="{pad_x}" y1="184" x2="{WIDTH - pad_x}" y2="184" '
        f'stroke="{theme["divider"]}" stroke-width="1.5"/>'
    )

    # 30-day stacked bar chart section
    parts.append(
        f'<text x="{pad_x}" y="204" font-size="11.5" font-weight="600" '
        f'fill="{theme["text"]}">Last 30 days by language</text>'
    )

    chart_x = pad_x + 42
    chart_y = 216
    chart_w = WIDTH - pad_x - chart_x
    chart_h = 92

    day_sums = [
        sum(vals[i] for _, vals in series) for i in range(history_days)
    ] if series else [0] * history_days
    y_max = nice_ceil(max(day_sums, default=0))

    # Y gridlines & ticks (0, 50%, 100%)
    for frac in (0.0, 0.5, 1.0):
        gy = chart_y + chart_h * (1.0 - frac)
        val = int(round(y_max * frac))
        label = f"{val:,}"
        dash = ' stroke-dasharray="3 3"' if frac > 0 else ""
        line_col = theme["grid"] if frac > 0 else theme["axis"]
        line_w = "1.1" if frac > 0 else "1.5"
        parts.append(
            f'<line x1="{chart_x}" y1="{gy:.1f}" x2="{chart_x + chart_w}" y2="{gy:.1f}" '
            f'stroke="{line_col}" stroke-width="{line_w}"{dash}/>'
            f'<text x="{chart_x - 7}" y="{gy + 3.5:.1f}" text-anchor="end" '
            f'font-size="9.5" font-weight="500" fill="{theme["muted"]}">{label}</text>'
        )

    # Stacked bars
    slot_w = chart_w / history_days
    bar_w = max(4.0, slot_w * 0.68)
    bar_offset = (slot_w - bar_w) / 2
    palette = theme["series"]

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

    # X-axis ticks (every 5 days + last day)
    tick_indices = list(range(0, history_days, 5))
    if (history_days - 1) - tick_indices[-1] >= 3:
        tick_indices.append(history_days - 1)
    else:
        tick_indices[-1] = history_days - 1
    for i in tick_indices:
        tx = chart_x + i * slot_w + slot_w / 2
        label = bar_dates[i].strftime("%b %d").replace(" 0", " ")
        parts.append(
            f'<text x="{tx:.1f}" y="{chart_y + chart_h + 15}" text-anchor="middle" '
            f'font-size="9.5" fill="{theme["muted"]}">{label}</text>'
        )

    # Horizontal wrapped legend strip at bottom
    leg_x = float(pad_x)
    leg_y = 344.0
    max_x = float(WIDTH - pad_x)
    for idx, (name, _) in enumerate(series):
        color = pick_lang_color(name, idx, theme)
        item_w = 10 + 5 + estimate_text_width(name, 10.5) + 16
        if leg_x + item_w > max_x and leg_x > pad_x:
            leg_x = float(pad_x)
            leg_y += 16.0
        parts.append(
            f'<circle cx="{leg_x + 4:.1f}" cy="{leg_y - 3.5:.1f}" r="4" fill="{color}"/>'
            f'<text x="{leg_x + 12:.1f}" y="{leg_y:.1f}" font-size="10.5" '
            f'fill="{theme["text"]}">{esc(name)}</text>'
        )
        leg_x += item_w

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def render_hackatime_svg(
    hackatime_data: dict,
    theme: dict,
    langs_count: int = 9,
) -> str:
    height = 214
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
    palette = theme["series"]

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" role="img" aria-label="Hackatime coding time">',
        f'<style>text {{ font-family: {FONT_FAMILY}; }}</style>',
        f'<defs><clipPath id="ht-bar-clip">'
        f'<rect x="{pad_x}" y="54" width="{inner_w}" height="10" rx="5"/>'
        f'</clipPath></defs>',
        f'<rect x="1" y="1" width="{WIDTH - 2}" height="{height - 2}" rx="10" '
        f'fill="{theme["bg"]}" stroke="{theme["border"]}" stroke-width="2"/>',
    ]

    # Header
    parts.append(
        f'<text x="{pad_x}" y="31" font-size="16" font-weight="700" '
        f'fill="{theme["title"]}">Coding Time</text>'
        f'<text x="{pad_x + 105}" y="31" font-size="11.5" '
        f'fill="{theme["muted"]}">Hackatime · All Time</text>'
    )
    pills = []
    if isinstance(streak, int) and streak > 0:
        pills.append(f"{streak}d streak")
    if daily_avg_sec > 0:
        pills.append(f"{format_duration(daily_avg_sec)} / day")
    pills.append(f"{format_duration(total_seconds)} total")
    cursor_x = float(WIDTH - pad_x)
    for pill_text in pills:
        markup, cursor_x = render_pill(cursor_x, 14, pill_text, theme)
        parts.append(markup)

    # Full-width rounded stacked proportion bar with crisp border
    parts.append(
        f'<rect x="{pad_x}" y="54" width="{inner_w}" height="10" rx="5" '
        f'fill="{theme["track"]}" stroke="{theme["track_stroke"]}" stroke-width="1"/>'
    )
    if filtered_total > 0:
        bar_parts = ['<g clip-path="url(#ht-bar-clip)">']
        bx = float(pad_x)
        for idx, lang in enumerate(top_langs):
            sec = float(lang.get("total_seconds") or 0)
            sw = (sec / filtered_total) * inner_w
            color = pick_lang_color(str(lang.get("name") or ""), idx, theme)
            bar_parts.append(
                f'<rect x="{bx:.2f}" y="54" width="{max(sw - 1.0, 0.5):.2f}" '
                f'height="10" fill="{color}">'
                f'<title>{esc(lang.get("name", ""))}: {format_duration(sec)}</title></rect>'
            )
            bx += sw
        remaining = pad_x + inner_w - bx
        if remaining > 0.5:
            bar_parts.append(
                f'<rect x="{bx:.2f}" y="54" width="{remaining:.2f}" '
                f'height="10" fill="{theme["other_bar"]}">'
                f'<title>Other languages</title></rect>'
            )
        bar_parts.append("</g>")
        parts.append("".join(bar_parts))

    # 3-column x 3-row language breakdown grid
    cols = 3
    col_gap = 28
    col_w = (inner_w - col_gap * (cols - 1)) / cols
    row_start_y = 92
    row_step_y = 38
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
            f'<circle cx="{x + 4:.1f}" cy="{y - 3.5:.1f}" r="4" fill="{color}"/>'
            f'<text x="{x + 14:.1f}" y="{y:.1f}" font-size="12" font-weight="600" '
            f'fill="{theme["text"]}">{esc(name)}</text>'
            f'<text x="{x + col_w:.1f}" y="{y:.1f}" text-anchor="end" font-size="11" '
            f'fill="{theme["muted"]}">{esc(dur)} · {pct:.1f}%</text>'
            f'<rect x="{x:.1f}" y="{y + 8:.1f}" width="{col_w:.1f}" height="6" '
            f'rx="3" fill="{theme["track"]}" stroke="{theme["track_stroke"]}" stroke-width="0.9"/>'
            f'<rect x="{x:.1f}" y="{y + 8:.1f}" width="{max(mini_w, 3.0):.1f}" height="6" '
            f'rx="3" fill="{color}"/>'
        )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--codestats-user", type=Path, required=True)
    parser.add_argument("--codestats-graph", type=Path, required=True)
    parser.add_argument("--hackatime", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    cs_user = json.loads(args.codestats_user.read_text(encoding="utf-8"))
    cs_graph = json.loads(args.codestats_graph.read_text(encoding="utf-8"))
    ht_data = json.loads(args.hackatime.read_text(encoding="utf-8"))
    today = datetime.now(CST).date()

    outputs: dict[str, str] = {}
    for mode, theme in THEMES.items():
        outputs[f"codestats-{mode}.svg"] = render_codestats_svg(cs_user, cs_graph, theme, today)
        outputs[f"hackatime-{mode}.svg"] = render_hackatime_svg(ht_data, theme)

    for filename, svg in outputs.items():
        out_path = args.out_dir / filename
        validate_svg(svg, out_path)
        out_path.write_text(svg, encoding="utf-8")
        print(f"Wrote {out_path} ({len(svg.encode('utf-8')):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
