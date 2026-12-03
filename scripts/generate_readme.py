#!/usr/bin/env python3
"""Generate Fastfetch-colored Neofetch-style GitHub Profile SVGs and README.md."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
CONFIG_PATH = ROOT / "config.json"

ASCII_RAMP_FG = "#%*+WM8&$@"
MONO_FONT = "ui-monospace, 'SF Mono', Menlo, Monaco, Consolas, 'Liberation Mono', monospace"
SANS_FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

LANG_COLORS = {
    "C#": "#178600",
    "TypeScript": "#3178c6",
    "ShaderLab": "#a855f7",
    "JavaScript": "#f1e05a",
    "CSS": "#563d7c",
    "HTML": "#e34c26",
    "HLSL": "#aace60",
    "Python": "#3572A5",
    "Rust": "#dea584",
    "Go": "#00ADD8",
    "C++": "#f34b7d",
    "Java": "#b07219",
    "Wolfram Language": "#dd1100",
    "Shell": "#89e051",
}

THEMES = {
    "dark": {
        "bg": "#0d1117",
        "panel": "#161b22",
        "portrait_bg": "#120c1e",
        "portrait_border": "#2d1f47",
        "hero_border": "#58a6ff",
        "border": "#262c36",
        "text": "#e6edf3",
        "muted": "#8b949e",
        "dim": "#484f58",
        "prompt_user": "#3fb950",
        "prompt_cmd": "#79c0ff",
        "key": "#58a6ff",
        "accent": "#3fb950",
        "bar_track": "#21262d",
        "heat": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
        "palette_top": ["#30363d", "#f85149", "#3fb950", "#d29922", "#58a6ff", "#bc8cff", "#39c5cf", "#b1bac4"],
        "palette_bot": ["#6e7681", "#ff7b72", "#56d364", "#e3b341", "#79c0ff", "#d2a8ff", "#56d4dd", "#f0f6fc"],
    },
    "light": {
        "bg": "#ffffff",
        "panel": "#f6f8fa",
        "portrait_bg": "#140e22",
        "portrait_border": "#3b2860",
        "hero_border": "#0969da",
        "border": "#d0d7de",
        "text": "#1f2328",
        "muted": "#656d76",
        "dim": "#afb8c1",
        "prompt_user": "#1a7f37",
        "prompt_cmd": "#0969da",
        "key": "#0969da",
        "accent": "#1a7f37",
        "bar_track": "#eaeef2",
        "heat": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
        "palette_top": ["#24292f", "#cf222e", "#1a7f37", "#9a6700", "#0969da", "#8250df", "#1b7c83", "#6e7781"],
        "palette_bot": ["#57606a", "#fa4549", "#2da44e", "#bf8700", "#218bff", "#a475f9", "#3192aa", "#8c959f"],
    },
}


def http_get_bytes(url: str) -> bytes:
    headers = {"User-Agent": "fastfetch-github-readme/1.0"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def load_json_or_fetch(url: str, cache_path: Path, offline: bool) -> Any:
    if offline and cache_path.exists():
        return json.loads(cache_path.read_text(encoding="utf-8"))
    try:
        data = json.loads(http_get_bytes(url).decode("utf-8"))
        cache_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return data
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        if cache_path.exists():
            return json.loads(cache_path.read_text(encoding="utf-8"))
        raise


def fetch_avatar(avatar_url: str, cache_path: Path, offline: bool) -> Path:
    if offline and cache_path.exists():
        return cache_path
    try:
        raw = http_get_bytes(avatar_url)
        cache_path.write_bytes(raw)
        return cache_path
    except (urllib.error.URLError, TimeoutError):
        if cache_path.exists():
            return cache_path
        raise


def fetch_contributions(username: str, cache_path: Path, offline: bool) -> dict[str, Any]:
    url = f"https://github.com/users/{username}/contributions"
    raw_html = ""
    if not offline:
        try:
            raw_html = http_get_bytes(url).decode("utf-8", errors="replace")
            cache_path.write_text(raw_html, encoding="utf-8")
        except (urllib.error.URLError, TimeoutError):
            pass
    if not raw_html and cache_path.exists():
        raw_html = cache_path.read_text(encoding="utf-8", errors="replace")

    day_matches = re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"', raw_html)
    if not day_matches:
        day_matches = re.findall(r'data-level="(\d)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"', raw_html)
        day_matches = [(d, lvl) for lvl, d in day_matches]

    days_map: dict[str, int] = {}
    for d_str, lvl_str in day_matches:
        days_map[d_str] = int(lvl_str)

    sorted_days = sorted(days_map.items(), key=lambda x: x[0])

    total_match = re.search(r"([\d,]+)\s+contributions\s+in\s+the\s+last\s+year", raw_html)
    total_contribs = int(total_match.group(1).replace(",", "")) if total_match else 0

    active_days = sum(1 for _, lvl in sorted_days if lvl > 0)

    longest_streak = 0
    running = 0
    for _, lvl in sorted_days:
        if lvl > 0:
            running += 1
            longest_streak = max(longest_streak, running)
        else:
            running = 0

    current_streak = 0
    if sorted_days:
        idx = len(sorted_days) - 1
        if sorted_days[idx][1] == 0 and idx > 0:
            idx -= 1
        while idx >= 0 and sorted_days[idx][1] > 0:
            current_streak += 1
            idx -= 1

    last_26_weeks = sorted_days[-(26 * 7):] if sorted_days else []
    return {
        "total": total_contribs,
        "active_days": active_days,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "days": last_26_weeks,
    }


def compute_languages(repos: list[dict[str, Any]], cache_path: Path, offline: bool) -> list[tuple[str, int, float]]:
    if offline and cache_path.exists():
        totals = json.loads(cache_path.read_text(encoding="utf-8"))
    else:
        totals: dict[str, int] = {}
        try:
            for r in repos:
                if r.get("fork"):
                    continue
                langs = json.loads(http_get_bytes(r["languages_url"]).decode("utf-8"))
                for k, v in langs.items():
                    totals[k] = totals.get(k, 0) + int(v)
            cache_path.write_text(json.dumps(totals, indent=2), encoding="utf-8")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if cache_path.exists():
                totals = json.loads(cache_path.read_text(encoding="utf-8"))

    grand_total = sum(totals.values()) or 1
    ranked = sorted(totals.items(), key=lambda x: -x[1])
    return [(lang, b, (b * 100.0) / grand_total) for lang, b in ranked]


def format_uptime(created_at: str) -> str:
    created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    months = (now.year - created.year) * 12 + (now.month - created.month)
    if now.day < created.day:
        months -= 1
    years, rem_months = divmod(max(months, 0), 12)
    parts = []
    if years:
        parts.append(f"{years} year{'s' if years != 1 else ''}")
    if rem_months:
        parts.append(f"{rem_months} month{'s' if rem_months != 1 else ''}")
    return ", ".join(parts) + " on GitHub" if parts else "< 1 month on GitHub"


def quantize_hex(r: int, g: int, b: int, step: int = 12) -> str:
    qr = min(255, round(r / step) * step)
    qg = min(255, round(g / step) * step)
    qb = min(255, round(b / step) * step)
    return f"#{qr:02x}{qg:02x}{qb:02x}"


def boost_dark_outline(r: int, g: int, b: int, edge_strength: float) -> tuple[int, int, int]:
    """Ensure dark outlines/pupils remain crisp against a dark terminal viewport."""
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    if lum < 36:
        if edge_strength > 35:
            return (160, 70, 95)
        return (88, 36, 78)
    return (r, g, b)


def build_colored_ascii_rows(
    avatar_path: Path,
    cols: int = 50,
    rows: int = 26,
    style: str = "ascii-color",
) -> list[list[tuple[str, str]]]:
    """Convert avatar image into run-length encoded (color_hex, text) spans per row."""
    img = Image.open(avatar_path).convert("RGB")
    img = ImageEnhance.Color(img).enhance(1.35)
    img = ImageEnhance.Contrast(img).enhance(1.15)

    edges = img.convert("L").filter(ImageFilter.FIND_EDGES)
    resized = img.resize((cols, rows), Image.Resampling.LANCZOS)
    edge_resized = edges.resize((cols, rows), Image.Resampling.BILINEAR)

    px = resized.load()
    epx = edge_resized.load()

    output_rows: list[list[tuple[str, str]]] = []
    for y in range(rows):
        spans: list[tuple[str, str]] = []
        cur_color: str | None = None
        cur_chars: list[str] = []

        for x in range(cols):
            r, g, b = px[x, y]
            edge_val = float(epx[x, y])
            lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
            is_purple_bg = b > r * 1.15 and g < 45 and lum < 55

            if style == "blocks":
                ch = "█" if not is_purple_bg else "░"
                cr, cg, cb = boost_dark_outline(r, g, b, edge_val)
            else:
                if is_purple_bg:
                    ch = ":" if (x + y) % 2 == 0 else "."
                    cr, cg, cb = (76, 38, 118)
                elif lum < 42:
                    # Dark outlines, pupils, mouth, and bottom foreground shadow
                    ch = "@" if edge_val > 30 else "%"
                    cr, cg, cb = boost_dark_outline(r, g, b, edge_val)
                elif edge_val > 48:
                    ch = "#"
                    cr, cg, cb = (min(255, int(r * 1.08)), min(255, int(g * 1.05)), min(255, int(b * 1.05)))
                else:
                    # Dense fastfetch ASCII characters so true RGB colors stay bright & saturated
                    idx = int((lum / 255.0) * (len(ASCII_RAMP_FG) - 1))
                    idx = max(0, min(len(ASCII_RAMP_FG) - 1, idx))
                    ch = ASCII_RAMP_FG[idx]
                    cr, cg, cb = (min(255, int(r * 1.1)), min(255, int(g * 1.08)), min(255, int(b * 1.08)))

            color_hex = quantize_hex(cr, cg, cb, step=10)
            if color_hex == cur_color:
                cur_chars.append(ch)
            else:
                if cur_color is not None:
                    spans.append((cur_color, "".join(cur_chars)))
                cur_color = color_hex
                cur_chars = [ch]

        if cur_color is not None:
            spans.append((cur_color, "".join(cur_chars)))
        output_rows.append(spans)
    return output_rows


def svg_window_chrome(
    width: int,
    height: int,
    theme: dict[str, str],
    title: str,
    border_color: str | None = None,
    extra_css: str = "",
) -> list[str]:
    b_col = border_color or theme["border"]
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">',
        "<defs><style>",
        f"  .mono {{ font-family: {MONO_FONT}; }}",
        f"  .sans {{ font-family: {SANS_FONT}; }}",
        "  @keyframes blink { 0%, 49% { opacity: 1; } 50%, 100% { opacity: 0; } }",
        "  .cursor { animation: blink 1.1s step-end infinite; }",
        "  @keyframes grow { from { opacity: 0.75; } to { opacity: 1; } }",
        "  .bar-fill { animation: grow 0.8s ease-out both; }",
        extra_css,
        "</style></defs>",
        f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="12" fill="{theme["bg"]}" stroke="{b_col}" stroke-width="1.5"/>',
        '<circle cx="24" cy="23" r="5.5" fill="#ff5f56"/>',
        '<circle cx="42" cy="23" r="5.5" fill="#ffbd2e"/>',
        '<circle cx="60" cy="23" r="5.5" fill="#27c93f"/>',
        f'<text x="80" y="27" class="mono" font-size="11.5" fill="{theme["muted"]}">{html.escape(title)}</text>',
        f'<line x1="16" y1="39" x2="{width - 16}" y2="39" stroke="{theme["border"]}" stroke-width="1"/>',
    ]


def render_fastfetch_svg(
    theme_name: str,
    cfg: dict[str, Any],
    user: dict[str, Any],
    own_repos: list[dict[str, Any]],
    langs: list[tuple[str, int, float]],
    contribs: dict[str, Any],
    ascii_rows: list[list[tuple[str, str]]],
) -> str:
    t = THEMES[theme_name]
    width, height = 940, 488
    username = user.get("login", cfg["username"])
    uname_lower = username.lower()
    display_name = user.get("name") or cfg.get("display_name") or username
    location = user.get("location") or cfg.get("location") or "Earth"
    bio = cfg.get("bio") or user.get("bio") or ""
    role = cfg.get("role") or "Developer"
    uptime = format_uptime(user["created_at"])
    top_langs = ", ".join(
        ("JS" if l == "JavaScript" else "TS" if l == "TypeScript" else l)
        for l, _, _ in langs[:4]
    ) or "N/A"
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in own_repos)
    public_total = int(user.get("public_repos", len(own_repos)))

    lines = svg_window_chrome(
        width,
        height,
        t,
        f"{uname_lower}@github — fastfetch",
        border_color=t["hero_border"],
    )

    # Top prompt
    lines.append(
        f'<text x="24" y="64" class="mono" font-size="13" font-weight="600">'
        f'<tspan fill="{t["prompt_user"]}">{html.escape(uname_lower)}@github</tspan>'
        f'<tspan fill="{t["muted"]}">:~$</tspan> '
        f'<tspan fill="{t["prompt_cmd"]}">fastfetch --logo-type chafa</tspan>'
        f"</text>"
    )

    # Portrait viewport frame (keeps colored ASCII crisp in both light & dark themes)
    vx, vy, vw, vh = 24, 80, 326, 356
    lines.append(
        f'<rect x="{vx}" y="{vy}" width="{vw}" height="{vh}" rx="10" '
        f'fill="{t["portrait_bg"]}" stroke="{t["portrait_border"]}" stroke-width="1.2"/>'
    )

    # Colored Fastfetch ASCII rows
    art_x = vx + 12
    art_y = vy + 21
    line_h = 12.6
    for row_idx, spans in enumerate(ascii_rows):
        y_pos = art_y + row_idx * line_h
        tspan_xml = "".join(
            f'<tspan fill="{col}">{html.escape(txt)}</tspan>'
            for col, txt in spans
        )
        lines.append(
            f'<text x="{art_x}" y="{y_pos:.1f}" class="mono" font-size="10.0" xml:space="preserve">{tspan_xml}</text>'
        )

    # Right column system info
    rx = 374
    lines.append(
        f'<text x="{rx}" y="98" class="mono" font-size="14" font-weight="700" fill="{t["key"]}">'
        f'{html.escape(uname_lower)}@github</text>'
    )
    lines.append(
        f'<line x1="{rx}" y1="110" x2="{width - 24}" y2="110" stroke="{t["border"]}" stroke-width="1"/>'
    )

    def info_row(y: float, label: str, val: str, val_color: str | None = None) -> None:
        dots = "." * max(2, 16 - len(label))
        vc = val_color or t["text"]
        lines.append(
            f'<text x="{rx}" y="{y}" class="mono" font-size="12.5">'
            f'<tspan fill="{t["key"]}" font-weight="600">{html.escape(label)}</tspan>'
            f'<tspan fill="{t["dim"]}"> {dots} </tspan>'
            f'<tspan fill="{vc}">{html.escape(val)}</tspan>'
            f"</text>"
        )

    info_row(138, "Name", display_name)
    info_row(160, "Role", role)
    info_row(182, "Location", location)
    info_row(204, "Uptime", uptime)
    info_row(226, "Languages", top_langs)
    if bio:
        bio_short = bio if len(bio) <= 46 else bio[:43].rstrip() + "..."
        info_row(248, "Bio", bio_short)
    info_row(270, "GitHub", f"github.com/{username}", t["prompt_cmd"])

    # Stats block header
    lines.append(
        f'<text x="{rx}" y="302" class="mono" font-size="12.5" font-weight="700" fill="{t["accent"]}">'
        f'GitHub Stats</text>'
    )

    def dual_stat(y: float, k1: str, v1: str, k2: str, v2: str) -> None:
        d1 = "." * max(2, 14 - len(k1))
        d2 = "." * max(2, 14 - len(k2))
        lines.append(
            f'<text x="{rx}" y="{y}" class="mono" font-size="12.5">'
            f'<tspan fill="{t["key"]}" font-weight="600">{html.escape(k1)}</tspan>'
            f'<tspan fill="{t["dim"]}"> {d1} </tspan>'
            f'<tspan fill="{t["text"]}">{html.escape(v1)}</tspan>'
            f"</text>"
        )
        lines.append(
            f'<text x="{rx + 275}" y="{y}" class="mono" font-size="12.5">'
            f'<tspan fill="{t["key"]}" font-weight="600">{html.escape(k2)}</tspan>'
            f'<tspan fill="{t["dim"]}"> {d2} </tspan>'
            f'<tspan fill="{t["text"]}">{html.escape(v2)}</tspan>'
            f"</text>"
        )

    dual_stat(324, "Repos", f"{len(own_repos)} own ({public_total} total)", "Stars", str(total_stars))
    dual_stat(346, "Followers", str(user.get("followers", 0)), "Following", str(user.get("following", 0)))
    dual_stat(368, "Commits", f"{contribs['total']} (1y)", "Active days", str(contribs["active_days"]))
    dual_stat(390, "Streak", f"{contribs['current_streak']}d", "Best streak", f"{contribs['longest_streak']}d")

    # Fastfetch 16-color terminal palette blocks
    px_start, py_top, bw, bh = rx, 408, 28, 13
    for i, col in enumerate(t["palette_top"]):
        lines.append(f'<rect x="{px_start + i * bw}" y="{py_top}" width="{bw}" height="{bh}" fill="{col}"/>')
    for i, col in enumerate(t["palette_bot"]):
        lines.append(f'<rect x="{px_start + i * bw}" y="{py_top + bh}" width="{bw}" height="{bh}" fill="{col}"/>')

    # Bottom interactive prompt + blinking cursor
    lines.append(
        f'<text x="24" y="464" class="mono" font-size="13" font-weight="600">'
        f'<tspan fill="{t["prompt_user"]}">{html.escape(uname_lower)}@github</tspan>'
        f'<tspan fill="{t["muted"]}">:~$</tspan>'
        f"</text>"
    )
    cursor_x = 24 + (len(uname_lower) + 10) * 7.8 + 6
    lines.append(
        f'<rect x="{cursor_x:.1f}" y="452" width="8" height="14" rx="1.5" fill="{t["accent"]}" class="cursor"/>'
    )
    lines.append(
        f'<text x="{width - 24}" y="464" text-anchor="end" class="mono" font-size="11" fill="{t["dim"]}">'
        f'fastfetch · self-hosted svg</text>'
    )
    lines.append("</svg>")
    return "\n".join(lines)


def render_projects_svg(
    theme_name: str,
    username: str,
    featured: list[dict[str, Any]],
) -> str:
    t = THEMES[theme_name]
    row_h = 42
    width = 940
    height = 104 + len(featured) * row_h
    lines = svg_window_chrome(width, height, t, f"{username.lower()}@github — ~/projects")

    lines.append(
        f'<text x="24" y="66" class="mono" font-size="13" font-weight="600">'
        f'<tspan fill="{t["prompt_user"]}">$</tspan> '
        f'<tspan fill="{t["prompt_cmd"]}">ls -la ~/projects</tspan>'
        f"</text>"
    )

    y = 104
    for repo in featured:
        name = repo["name"]
        desc = (repo.get("description") or "No description provided").strip()
        if len(desc) > 54:
            desc = desc[:51].rstrip() + "..."
        lang = repo.get("language") or "Misc"
        lcol = LANG_COLORS.get(lang, t["muted"])
        stars = int(repo.get("stargazers_count", 0))

        lines.append(
            f'<text x="24" y="{y}" class="mono" font-size="12.5" fill="{t["accent"]}">drwxr-xr-x</text>'
        )
        lines.append(
            f'<text x="118" y="{y}" class="mono" font-size="13" font-weight="600" fill="{t["key"]}">{html.escape(name)}/</text>'
        )
        lines.append(
            f'<text x="344" y="{y}" class="sans" font-size="12.5" fill="{t["muted"]}">{html.escape(desc)}</text>'
        )
        lines.append(f'<circle cx="776" cy="{y - 4}" r="4.5" fill="{lcol}"/>')
        lines.append(
            f'<text x="788" y="{y}" class="mono" font-size="12" fill="{t["text"]}">{html.escape(lang)}</text>'
        )
        lines.append(
            f'<text x="{width - 24}" y="{y}" text-anchor="end" class="mono" font-size="12" fill="{t["muted"]}">★ {stars}</text>'
        )
        if repo != featured[-1]:
            lines.append(
                f'<line x1="24" y1="{y + 15}" x2="{width - 24}" y2="{y + 15}" stroke="{t["border"]}" stroke-width="0.7" stroke-dasharray="3 3"/>'
            )
        y += row_h

    lines.append("</svg>")
    return "\n".join(lines)


def render_languages_svg(
    theme_name: str,
    username: str,
    langs: list[tuple[str, int, float]],
) -> str:
    t = THEMES[theme_name]
    top = langs[:6]
    row_h = 36
    width = 940
    height = 100 + len(top) * row_h
    lines = svg_window_chrome(width, height, t, f"{username.lower()}@github — languages.txt")

    lines.append(
        f'<text x="24" y="66" class="mono" font-size="13" font-weight="600">'
        f'<tspan fill="{t["prompt_user"]}">$</tspan> '
        f'<tspan fill="{t["prompt_cmd"]}">cat languages.txt</tspan>'
        f"</text>"
    )

    bar_x = 200
    bar_w = 640
    y = 104
    for idx, (lang, _, pct) in enumerate(top):
        lcol = LANG_COLORS.get(lang, t["key"])
        fill_w = max(8.0, (pct / 100.0) * bar_w)
        lines.append(f'<rect x="24" y="{y - 11}" width="12" height="12" rx="3" fill="{lcol}"/>')
        lines.append(
            f'<text x="44" y="{y}" class="mono" font-size="13" font-weight="600" fill="{t["text"]}">{html.escape(lang)}</text>'
        )
        lines.append(
            f'<rect x="{bar_x}" y="{y - 11}" width="{bar_w}" height="12" rx="6" fill="{t["bar_track"]}"/>'
        )
        lines.append(
            f'<rect x="{bar_x}" y="{y - 11}" width="{fill_w:.1f}" height="12" rx="6" fill="{lcol}" '
            f'class="bar-fill" style="animation-delay: {idx * 0.08:.2f}s"/>'
        )
        lines.append(
            f'<text x="{width - 24}" y="{y}" text-anchor="end" class="mono" font-size="12.5" fill="{t["muted"]}">{pct:.1f}%</text>'
        )
        y += row_h

    lines.append("</svg>")
    return "\n".join(lines)


def render_log_svg(
    theme_name: str,
    username: str,
    contribs: dict[str, Any],
) -> str:
    t = THEMES[theme_name]
    width, height = 940, 260
    lines = svg_window_chrome(width, height, t, f"{username.lower()}@github — git log")

    lines.append(
        f'<text x="24" y="66" class="mono" font-size="13" font-weight="600">'
        f'<tspan fill="{t["prompt_user"]}">$</tspan> '
        f'<tspan fill="{t["prompt_cmd"]}">git log --since=26.weeks --stat</tspan>'
        f"</text>"
    )

    days = contribs["days"]
    cell = 15
    gap = 4
    step = cell + gap
    grid_x = 28
    grid_y = 98

    last_month = ""
    for i, (d_str, lvl) in enumerate(days):
        col = i // 7
        row = i % 7
        cx = grid_x + col * step
        cy = grid_y + row * step
        if row == 0:
            month_lbl = datetime.strptime(d_str, "%Y-%m-%d").strftime("%b")
            if month_lbl != last_month:
                lines.append(
                    f'<text x="{cx}" y="{grid_y - 9}" class="mono" font-size="10.5" fill="{t["muted"]}">{month_lbl}</text>'
                )
                last_month = month_lbl
        fill = t["heat"][min(max(lvl, 0), 4)]
        lines.append(f'<rect x="{cx}" y="{cy}" width="{cell}" height="{cell}" rx="3" fill="{fill}"/>')

    # Right summary panel
    sx = 560
    lines.append(
        f'<rect x="{sx - 20}" y="86" width="376" height="146" rx="10" fill="{t["panel"]}" stroke="{t["border"]}" stroke-width="1"/>'
    )

    def metric(mx: int, my: int, label: str, val: str, col: str) -> None:
        lines.append(f'<text x="{mx}" y="{my}" class="mono" font-size="11" fill="{t["muted"]}">{label}</text>')
        lines.append(f'<text x="{mx}" y="{my + 24}" class="mono" font-size="22" font-weight="700" fill="{col}">{val}</text>')

    metric(sx, 114, "CURRENT STREAK", f"{contribs['current_streak']} days", t["accent"])
    metric(sx + 185, 114, "LONGEST STREAK", f"{contribs['longest_streak']} days", t["key"])
    metric(sx, 178, "COMMITS (1 YEAR)", str(contribs["total"]), t["text"])
    metric(sx + 185, 178, "ACTIVE DAYS", f"{contribs['active_days']} days", t["prompt_cmd"])

    lines.append("</svg>")
    return "\n".join(lines)


def render_readme_md(cfg: dict[str, Any], user: dict[str, Any], featured: list[dict[str, Any]]) -> str:
    username = user.get("login", cfg["username"])
    display_name = user.get("name") or cfg.get("display_name") or username
    repo_links = " · ".join(
        f'<a href="{html.escape(r["html_url"])}">{html.escape(r["name"])}</a>'
        for r in featured
    )
    footer_links = " &nbsp; ".join(
        f'<a href="{html.escape(link["url"])}">{html.escape(link["label"])}</a>'
        for link in cfg.get("links", [{"label": "GitHub", "url": f"https://github.com/{username}"}])
    )

    return f"""<div align="center">
<picture>
  <source media="(prefers-color-scheme: light)" srcset="./assets/fastfetch-light.svg" />
  <img width="100%" alt="{html.escape(display_name)}: Fastfetch-style GitHub profile card" src="./assets/fastfetch-dark.svg" />
</picture>
</div>

<picture>
  <source media="(prefers-color-scheme: light)" srcset="./assets/term-projects-light.svg" />
  <img width="100%" alt="{html.escape(display_name)}'s projects" src="./assets/term-projects-dark.svg" />
</picture>

<p align="center">{repo_links}</p>

<picture>
  <source media="(prefers-color-scheme: light)" srcset="./assets/term-languages-light.svg" />
  <img width="100%" alt="Top programming languages" src="./assets/term-languages-dark.svg" />
</picture>

<picture>
  <source media="(prefers-color-scheme: light)" srcset="./assets/term-log-light.svg" />
  <img width="100%" alt="26-week GitHub contribution log and streak" src="./assets/term-log-dark.svg" />
</picture>

<p align="center"><code>~/links</code> &nbsp; {footer_links}</p>
"""


def select_featured_repos(own_repos: list[dict[str, Any]], names: list[str]) -> list[dict[str, Any]]:
    by_name = {r["name"].lower(): r for r in own_repos}
    picked: list[dict[str, Any]] = []
    seen: set[str] = set()
    for n in names:
        r = by_name.get(n.lower())
        if r and r["name"].lower() not in seen:
            picked.append(r)
            seen.add(r["name"].lower())
    for r in sorted(own_repos, key=lambda x: (int(x.get("stargazers_count", 0)), x.get("updated_at", "")), reverse=True):
        if len(picked) >= 6:
            break
        if r["name"].lower() not in seen and r["name"].lower() != "udinganteng256":
            picked.append(r)
            seen.add(r["name"].lower())
    return picked[:6]


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Fastfetch GitHub Profile README and SVGs.")
    parser.add_argument("--offline", action="store_true", help="Use cached JSON/avatar files in assets/ when available.")
    parser.add_argument("--style", choices=["ascii-color", "blocks"], default=None, help="Override logo_style in config.json.")
    args = parser.parse_args()

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    username = cfg["username"]
    style = args.style or cfg.get("logo_style", "ascii-color")

    user = load_json_or_fetch(
        f"https://api.github.com/users/{username}",
        ASSETS_DIR / "user.json",
        args.offline,
    )
    repos = load_json_or_fetch(
        f"https://api.github.com/users/{username}/repos?per_page=100&sort=updated",
        ASSETS_DIR / "repos.json",
        args.offline,
    )
    own_repos = [r for r in repos if not r.get("fork")]
    avatar_path = fetch_avatar(user["avatar_url"], ASSETS_DIR / "avatar.png", args.offline)
    contribs = fetch_contributions(username, ASSETS_DIR / "contributions.html", args.offline)
    langs = compute_languages(own_repos, ASSETS_DIR / "languages.json", args.offline)
    featured = select_featured_repos(own_repos, cfg.get("featured_repos", []))
    ascii_rows = build_colored_ascii_rows(avatar_path, cols=50, rows=26, style=style)

    for theme_name in ("dark", "light"):
        (ASSETS_DIR / f"fastfetch-{theme_name}.svg").write_text(
            render_fastfetch_svg(theme_name, cfg, user, own_repos, langs, contribs, ascii_rows),
            encoding="utf-8",
        )
        (ASSETS_DIR / f"term-projects-{theme_name}.svg").write_text(
            render_projects_svg(theme_name, username, featured),
            encoding="utf-8",
        )
        (ASSETS_DIR / f"term-languages-{theme_name}.svg").write_text(
            render_languages_svg(theme_name, username, langs),
            encoding="utf-8",
        )
        (ASSETS_DIR / f"term-log-{theme_name}.svg").write_text(
            render_log_svg(theme_name, username, contribs),
            encoding="utf-8",
        )

    (ROOT / "README.md").write_text(render_readme_md(cfg, user, featured), encoding="utf-8")
    print(f"Generated README.md and 8 SVG assets for @{username} (style={style}).")


if __name__ == "__main__":
    main()
