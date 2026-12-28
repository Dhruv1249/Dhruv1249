#!/usr/bin/env python3
"""
Unified Retro-CRT SVG Generator for @Dhruv1249.

Generates BOTH matching walnut wooden CRT widgets from ONE GraphQL fetch
so every stat and language percentage agrees 100%:
  1. profile/solar-system.svg  (Sun = @Dhruv1249, Planets = Languages, Moons = Flagship Repos)
  2. dist/retro-tv.svg         (4 cycling CRT channels: Stats, Languages, Spotlight, 26-wk Radar)

Fixes vs third-party CathodeRayStats:
  - No `FOLLOWERS` broadcast (shows PUBLIC REPOS instead)
  - No `STATUS: ARCHIVED`, no `RATING: 5.0 / 5.0`, no `0 STARS / 0 FORKS`
  - Identical language percentages across both widgets (excludes TeX/markup noise consistently)
  - Clean static fallback: CH 01 has opacity=1, CH 02-04 have opacity=0 (no stacked "green soup")

Pure Python stdlib — zero external dependencies.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import math
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "Dhruv1249")
SOLAR_OUT = Path(os.environ.get("SOLAR_OUTPUT_PATH", "profile/solar-system.svg"))
TV_OUT = Path(os.environ.get("TV_OUTPUT_PATH", "dist/retro-tv.svg"))

# Single source of truth for code languages across BOTH widgets
TRACKED_LANGS = ["TypeScript", "JavaScript", "Dart", "Go", "Python", "Rust"]

# Solar system planet specs (rx, ry, angle_deg, radius, speed_s, has_ring, moon)
PLANET_SPECS = [
    ("TypeScript", "TS", "#5eead4", "#ccfbf1", 132, 82,  212, 17, 46, False, "open-overleaf"),
    ("JavaScript", "JS", "#f2c14e", "#fef3c7", 196, 118, 326, 16, 62, False, "Pr-Tracker"),
    ("Dart",       "DT", "#4fd1c5", "#e6fffa", 256, 150,  46, 13, 76, False, None),
    ("Go",         "GO", "#6ee7b7", "#d1fae5", 316, 180, 146, 14, 92, False, "Job-cruiser"),
    ("Python",     "PY", "#a3e635", "#ecfccb", 374, 208, 250, 13, 108, False, "CALYX"),
    ("Rust",       "RS", "#d98f54", "#fde68a", 428, 234,  10, 15, 128, True,  "kernel-r"),
]

# Curated spotlight repo on TV Channel 03 (no hardcoded fake rating or archived badge!)
SPOTLIGHT = {
    "title": "KERNEL-R",
    "line1": "Bare-metal x86_64 kernel written in Rust.",
    "line2": "GRUB boot, paging, interrupts, Ring 3, VFS.",
    "footer_left": "TARGET: x86_64-unknown-none",
    "footer_right": "RUST · ASM · C",
}

MONO = "'SFMono-Regular', Consolas, 'Liberation Mono', 'DejaVu Sans Mono', monospace"


def make_stars(count: int = 96) -> list[tuple[int, int, float, float, str]]:
    stars = []
    seed = 1249

    def rand() -> float:
        nonlocal seed
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        return seed / 0x7FFFFFFF

    palette = ["#d1fae5", "#a7f3d0", "#fef3c7", "#86efac", "#6ee7b7"]
    for _ in range(count):
        x = int(42 + rand() * 916)
        y = int(42 + rand() * 476)
        r = round(0.7 + rand() * 1.4, 2)
        op = round(0.18 + rand() * 0.55, 2)
        col = palette[int(rand() * len(palette))]
        stars.append((x, y, r, op, col))
    return stars


def graphql_fetch(username: str, token: str) -> dict:
    query = """
    query($login: String!) {
      user(login: $login) {
        name
        login
        avatarUrl(size: 180)
        followers { totalCount }
        repositories(privacy: PUBLIC, isFork: false, first: 100) {
          totalCount
          nodes {
            name
            languages(first: 10, orderBy: { field: SIZE, direction: DESC }) {
              edges { size node { name } }
            }
          }
        }
        contributionsCollection {
          totalCommitContributions
          totalPullRequestContributions
          totalIssueContributions
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
      }
    }
    """
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "retro-crt-profile-generator",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]


def fetch_avatar_data_uri(url: str) -> str | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "retro-crt-profile-generator"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
            ctype = resp.headers.get("Content-Type", "image/png").split(";")[0]
            b64 = base64.b64encode(raw).decode("ascii")
            return f"data:{ctype};base64,{b64}"
    except Exception as exc:
        print(f"[WARN] Could not fetch avatar: {exc}", file=sys.stderr)
        return None


def compute_lang_shares(user: dict) -> dict[str, float]:
    """Single source of truth: share of total code bytes across all non-fork public repos,
    excluding TeX so both widgets display identical numbers."""
    sizes: dict[str, int] = {}
    for repo in user.get("repositories", {}).get("nodes", []):
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            if name in ("TeX", "Rich Text Format"):
                continue
            sizes[name] = sizes.get(name, 0) + int(edge["size"])
    total = sum(sizes.values()) or 1
    return {k: (v / total) * 100.0 for k, v in sizes.items()}


def generate_solar_svg(
    user: dict,
    shares: dict[str, float],
    avatar_uri: str | None = None,
    static: bool = False,
) -> str:
    login = html.escape(user.get("login", USERNAME))
    total_contrib = int(
        user.get("contributionsCollection", {})
        .get("contributionCalendar", {})
        .get("totalContributions", 0)
    )
    public_repos = int(user.get("repositories", {}).get("totalCount", 0))

    ist = timezone(timedelta(hours=5, minutes=30))
    now_str = datetime.now(ist).strftime("%d %b %Y · %H:%M IST")

    W, H = 1000, 560
    CX, CY = 500, 286

    stars_svg = []
    for i, (sx, sy, sr, sop, scol) in enumerate(make_stars(96)):
        cls = f' class="tw{(i % 3) + 1}"' if (not static and i % 4 == 0) else ""
        stars_svg.append(
            f'<circle cx="{sx}" cy="{sy}" r="{sr}" fill="{scol}" opacity="{sop}"{cls} />'
        )

    planet_defs = []
    orbit_rings = []
    planet_nodes = []

    for idx, (lang, code, color, highlight, rx, ry, angle_deg, radius, speed, has_ring, moon) in enumerate(PLANET_SPECS):
        pct = shares.get(lang, 0.0)
        pct_label = f"{pct:.1f}%"

        rad = math.radians(angle_deg)
        px = CX + rx * math.cos(rad)
        py = CY + ry * math.sin(rad)

        planet_defs.append(f"""
      <radialGradient id="pl-{idx}" cx="35%" cy="32%" r="70%">
        <stop offset="0%" stop-color="{highlight}" />
        <stop offset="45%" stop-color="{color}" />
        <stop offset="100%" stop-color="#0b1812" />
      </radialGradient>""")

        dash = ' stroke-dasharray="3 6"' if idx % 2 == 1 else ""
        orbit_rings.append(
            f'<ellipse cx="{CX}" cy="{CY}" rx="{rx}" ry="{ry}" fill="none" '
            f'stroke="#4ade80" stroke-opacity="{0.26 - idx * 0.022:.3f}" stroke-width="1.1"{dash} />'
        )

        ring_back = ""
        ring_front = ""
        if has_ring:
            ring_back = (
                f'<path d="M {px - radius * 1.9:.1f} {py:.1f} A {radius * 1.9:.1f} {radius * 0.58:.1f} '
                f'-18 0 1 {px + radius * 1.9:.1f} {py:.1f}" '
                f'fill="none" stroke="{highlight}" stroke-opacity="0.5" stroke-width="2.6" />'
            )
            ring_front = (
                f'<path d="M {px + radius * 1.9:.1f} {py:.1f} A {radius * 1.9:.1f} {radius * 0.58:.1f} '
                f'-18 0 1 {px - radius * 1.9:.1f} {py:.1f}" '
                f'fill="none" stroke="{highlight}" stroke-opacity="0.88" stroke-width="2.8" />'
            )

        moon_svg = ""
        if moon:
            if lang == "TypeScript":
                mx, my = px - 14, py - 19
                lx, ly, anchor = px - 24, py - 24, "end"
            elif lang == "JavaScript":
                mx, my = px + 24, py - 10
                lx, ly, anchor = mx + 7, my + 3, "start"
            elif lang == "Go":
                mx, my = px - 24, py + 12
                lx, ly, anchor = mx - 7, my + 3, "end"
            elif lang == "Python":
                mx, my = px + 22, py - 12
                lx, ly, anchor = mx + 7, my + 3, "start"
            elif lang == "Rust":
                mx, my = px - 4, py - 30
                lx, ly, anchor = mx, my - 7, "middle"
            else:
                mx, my = px + 22, py - 12
                lx, ly, anchor = mx + 7, my + 3, "start"

            moon_orbit_r = round(math.hypot(mx - px, my - py), 1)
            moon_label = html.escape(moon)
            moon_svg = f"""
        <circle cx="{px:.1f}" cy="{py:.1f}" r="{moon_orbit_r}" fill="none" stroke="{color}" stroke-opacity="0.24" stroke-width="0.8" stroke-dasharray="2 3" />
        <circle cx="{mx:.1f}" cy="{my:.1f}" r="3.4" fill="#e2fbe8" stroke="{color}" stroke-width="0.8" />
        <text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-family="{MONO}" font-size="11.5" font-weight="600" fill="#a7f3d0" opacity="0.95">{moon_label}</text>"""

        label_y = py + radius + (21 if lang == "Rust" else 16)
        pct_color = "#fcd34d" if lang == "Rust" else ("#5eead4" if lang == "TypeScript" else "#6ee7b7")
        label_svg = (
            f'<text x="{px:.1f}" y="{label_y:.1f}" text-anchor="middle" '
            f'font-family="{MONO}" font-size="11" font-weight="700" fill="{highlight}" letter-spacing="0.5">'
            f'{html.escape(lang)} <tspan fill="{pct_color}" font-weight="400">{pct_label}</tspan></text>'
        )

        glyph_svg = (
            f'<text x="{px:.1f}" y="{py + 3.8:.1f}" text-anchor="middle" '
            f'font-family="{MONO}" font-size="{9 if radius < 15 else 10}" font-weight="800" fill="#062016" opacity="0.9">{code}</text>'
        )

        bob_cls = f' class="planet-bob-{(idx % 3) + 1}"' if not static else ""
        bead_svg = ""
        if not static:
            path_d = (
                f"M {CX + rx} {CY} "
                f"A {rx} {ry} 0 1 0 {CX - rx} {CY} "
                f"A {rx} {ry} 0 1 0 {CX + rx} {CY}"
            )
            begin_offset = -round((angle_deg / 360.0) * speed, 1)
            bead_svg = (
                f'<circle r="2.1" fill="{highlight}" opacity="0.75">'
                f'<animateMotion dur="{speed}s" repeatCount="indefinite" begin="{begin_offset}s" path="{path_d}" />'
                f'</circle>'
            )

        planet_nodes.append(f"""
      <g{bob_cls}>
        {ring_back}
        <circle cx="{px:.1f}" cy="{py:.1f}" r="{radius + 4}" fill="{color}" opacity="0.14" />
        <circle cx="{px:.1f}" cy="{py:.1f}" r="{radius}" fill="url(#pl-{idx})" stroke="{highlight}" stroke-opacity="0.45" stroke-width="0.9" />
        {ring_front}
        {glyph_svg}
        {moon_svg}
        {label_svg}
      </g>
      {bead_svg}""")

    if avatar_uri:
        sun_center = f"""
      <clipPath id="sun-avatar-clip">
        <circle cx="{CX}" cy="{CY}" r="33" />
      </clipPath>
      <circle cx="{CX}" cy="{CY}" r="40" fill="#f59e0b" opacity="0.24" class="sun-pulse" />
      <circle cx="{CX}" cy="{CY}" r="36" fill="url(#sun-ring)" />
      <image href="{avatar_uri}" x="{CX - 33}" y="{CY - 33}" width="66" height="66" clip-path="url(#sun-avatar-clip)" preserveAspectRatio="xMidYMid slice" />
      <circle cx="{CX}" cy="{CY}" r="33.5" fill="none" stroke="#fde68a" stroke-width="1.8" stroke-opacity="0.9" />
      <text x="{CX}" y="{CY + 51}" text-anchor="middle" font-family="{MONO}" font-size="10.5" font-weight="700" fill="#fde68a" letter-spacing="1.4">@{login.upper()}</text>"""
    else:
        sun_center = f"""
      <circle cx="{CX}" cy="{CY}" r="40" fill="#f59e0b" opacity="0.26" class="sun-pulse" />
      <circle cx="{CX}" cy="{CY}" r="31" fill="url(#sun-ring)" stroke="#fef3c7" stroke-width="1.2" />
      <text x="{CX}" y="{CY + 4}" text-anchor="middle" font-family="{MONO}" font-size="11" font-weight="800" fill="#1a1206">@{login.upper()}</text>"""

    style_block = """
    <style>
      .tw1 { animation: twinkle 3.6s ease-in-out infinite; }
      .tw2 { animation: twinkle 4.8s ease-in-out 1.2s infinite; }
      .tw3 { animation: twinkle 5.4s ease-in-out 2.1s infinite; }
      .live-dot { animation: liveblink 1.8s ease-in-out infinite; }
      .sun-pulse { animation: sunpulse 4.5s ease-in-out infinite; transform-origin: 500px 286px; }
      .planet-bob-1 { animation: bob 5.5s ease-in-out infinite; }
      .planet-bob-2 { animation: bob 6.8s ease-in-out 1.4s infinite; }
      .planet-bob-3 { animation: bob 7.4s ease-in-out 2.6s infinite; }
      @keyframes twinkle { 0%, 100% { opacity: 0.16; } 50% { opacity: 0.92; } }
      @keyframes liveblink { 0%, 100% { opacity: 1; } 50% { opacity: 0.25; } }
      @keyframes sunpulse { 0%, 100% { opacity: 0.22; transform: scale(1); } 50% { opacity: 0.36; transform: scale(1.06); } }
      @keyframes bob { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-2.6px); } }
    </style>""" if not static else ""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Retro CRT Solar System for @{login}">
  <defs>
    <linearGradient id="walnut-frame" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#6b4428" />
      <stop offset="18%" stop-color="#5a3820" />
      <stop offset="85%" stop-color="#482c18" />
      <stop offset="100%" stop-color="#382212" />
    </linearGradient>
    <radialGradient id="crt-bg" cx="50%" cy="51%" r="62%">
      <stop offset="0%" stop-color="#102418" />
      <stop offset="45%" stop-color="#09150f" />
      <stop offset="100%" stop-color="#040907" />
    </radialGradient>
    <radialGradient id="sun-glow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#fbbf24" stop-opacity="0.34" />
      <stop offset="40%" stop-color="#d97706" stop-opacity="0.14" />
      <stop offset="100%" stop-color="#d97706" stop-opacity="0" />
    </radialGradient>
    <radialGradient id="sun-ring" cx="35%" cy="30%" r="70%">
      <stop offset="0%" stop-color="#fef3c7" />
      <stop offset="55%" stop-color="#f59e0b" />
      <stop offset="100%" stop-color="#b45309" />
    </radialGradient>
    <pattern id="scanlines" width="4" height="4" patternUnits="userSpaceOnUse">
      <rect width="4" height="1" fill="#000000" opacity="0.22" />
    </pattern>
    <linearGradient id="glass-sheen" x1="0" y1="0" x2="0.45" y2="0.65">
      <stop offset="0%" stop-color="#d1fae5" stop-opacity="0.065" />
      <stop offset="35%" stop-color="#d1fae5" stop-opacity="0.015" />
      <stop offset="100%" stop-color="#000000" stop-opacity="0" />
    </linearGradient>
    <clipPath id="screen-clip">
      <rect x="18" y="18" width="964" height="524" rx="22" ry="22" />
    </clipPath>
    {"".join(planet_defs)}
    {style_block}
  </defs>

  <rect x="0" y="0" width="{W}" height="{H}" rx="28" ry="28" fill="url(#walnut-frame)" />
  <rect x="2" y="2" width="{W - 4}" height="{H - 4}" rx="26" ry="26" fill="none" stroke="#8a5a36" stroke-opacity="0.45" stroke-width="1.5" />
  <rect x="12" y="12" width="976" height="536" rx="25" ry="25" fill="#120c08" />

  <g clip-path="url(#screen-clip)">
    <rect x="18" y="18" width="964" height="524" fill="url(#crt-bg)" />
    {"".join(stars_svg)}
    <line x1="{CX - 462}" y1="{CY}" x2="{CX - 48}" y2="{CY}" stroke="#4ade80" stroke-opacity="0.10" stroke-width="1" />
    <line x1="{CX + 48}" y1="{CY}" x2="{CX + 462}" y2="{CY}" stroke="#4ade80" stroke-opacity="0.10" stroke-width="1" />
    <line x1="{CX}" y1="{CY - 245}" x2="{CX}" y2="{CY - 48}" stroke="#4ade80" stroke-opacity="0.10" stroke-width="1" />
    <line x1="{CX}" y1="{CY + 48}" x2="{CX}" y2="{CY + 245}" stroke="#4ade80" stroke-opacity="0.10" stroke-width="1" />
    <circle cx="{CX}" cy="{CY}" r="145" fill="url(#sun-glow)" />
    {"".join(orbit_rings)}
    {sun_center}
    {"".join(planet_nodes)}
    <g stroke="#4ade80" stroke-opacity="0.42" stroke-width="1.5" fill="none">
      <path d="M 32 54 L 32 34 L 54 34" />
      <path d="M 968 54 L 968 34 L 946 34" />
      <path d="M 32 506 L 32 526 L 54 526" />
      <path d="M 968 506 L 968 526 L 946 526" />
    </g>
    <circle cx="44" cy="49" r="3.6" fill="#4ade80" class="live-dot" />
    <text x="54" y="53" font-family="{MONO}" font-size="11.5" font-weight="700" fill="#86efac" letter-spacing="1.4">SOLAR SYSTEM · @{login.upper()}</text>
    <text x="954" y="53" text-anchor="end" font-family="{MONO}" font-size="11" fill="#6ee7b7" letter-spacing="1">{total_contrib:,} CONTRIB/YR · {public_repos} REPOS</text>
    <text x="44" y="519" font-family="{MONO}" font-size="10.5" fill="#6ee7b7" opacity="0.82" letter-spacing="0.8">SUN = @{login.upper()}   ·   PLANETS = LANGUAGES   ·   MOONS = PROJECTS</text>
    <text x="954" y="519" text-anchor="end" font-family="{MONO}" font-size="10.2" fill="#4ade80" opacity="0.68" letter-spacing="0.6">{html.escape(now_str)}</text>
    <rect x="18" y="18" width="964" height="524" fill="url(#scanlines)" pointer-events="none" />
    <rect x="18" y="18" width="964" height="524" fill="url(#glass-sheen)" pointer-events="none" />
  </g>
</svg>
"""


def generate_tv_svg(
    user: dict,
    shares: dict[str, float],
    active_channel: int | None = None,
) -> str:
    """
    Generate a clean custom walnut CRT television SVG matching solar-system.svg.
    - active_channel=None: cycles CH 01 -> 04 via CSS @keyframes; static fallback displays CH 01 ONLY!
    - active_channel=1..4: freezes on that single channel (handy for previews).
    """
    login = html.escape(user.get("login", USERNAME))
    cc = user.get("contributionsCollection", {})
    total_contrib = int(cc.get("contributionCalendar", {}).get("totalContributions", 0))
    commits = int(cc.get("totalCommitContributions", 0))
    prs = int(cc.get("totalPullRequestContributions", 0))
    public_repos = int(user.get("repositories", {}).get("totalCount", 0))

    # Build 26-week radar cells
    weeks = cc.get("contributionCalendar", {}).get("weeks", [])[-26:]
    six_mo_total = sum(
        int(day.get("contributionCount", 0))
        for w in weeks
        for day in w.get("contributionDays", [])
    )
    radar_cells = []
    cell_x0, cell_y0 = 104, 152
    step = 18
    for wi, week in enumerate(weeks):
        days = week.get("contributionDays", [])
        for di, day in enumerate(days):
            cnt = int(day.get("contributionCount", 0))
            if cnt == 0:
                fill, op = "#13291c", 0.9
            elif cnt <= 2:
                fill, op = "#166534", 0.95
            elif cnt <= 5:
                fill, op = "#22c55e", 0.95
            elif cnt <= 10:
                fill, op = "#4ade80", 1.0
            else:
                fill, op = "#bef264", 1.0
            x = cell_x0 + wi * step
            y = cell_y0 + di * 20
            radar_cells.append(
                f'<rect x="{x}" y="{y}" width="13" height="14" rx="2.5" fill="{fill}" opacity="{op}" />'
            )

    # Top 6 languages — EXACT same source & percentages as Solar System!
    lang_rows = []
    for i, lang in enumerate(TRACKED_LANGS):
        pct = shares.get(lang, 0.0)
        y = 166 + i * 43
        filled = max(1, min(18, round((pct / 35.0) * 18))) if pct > 0 else 0
        bars = []
        for bi in range(18):
            bx = 224 + bi * 14
            if bi < filled:
                bars.append(f'<rect x="{bx}" y="{y - 14}" width="10" height="16" rx="1.5" fill="#4ade80" />')
            else:
                bars.append(f'<rect x="{bx}" y="{y - 14}" width="10" height="16" rx="1.5" fill="#163020" />')
        lang_rows.append(
            f'<text x="72" y="{y}" font-family="{MONO}" font-size="16" font-weight="700" fill="#86efac">{html.escape(lang.upper())}</text>'
            + "".join(bars)
            + f'<text x="548" y="{y}" text-anchor="end" font-family="{MONO}" font-size="16" font-weight="700" fill="#d1fae5">{pct:.1f}%</text>'
        )

    def ch_attr(num: int) -> str:
        if active_channel is not None:
            op = "1" if num == active_channel else "0"
            return f'opacity="{op}"'
        # Crucial fix: static renderers ignore CSS @keyframes, so CH 01 is explicitly opacity="1"
        # and CH 02-04 are opacity="0" -> ZERO "green soup" stacking!
        default_op = "1" if num == 1 else "0"
        return f'class="ch ch-{num}" opacity="{default_op}"'

    # CSS animations (16s total cycle = 4s per channel)
    if active_channel is None:
        style_css = """
    <style>
      .ch { animation-duration: 16s; animation-iteration-count: infinite; animation-timing-function: step-end; }
      .ch-1 { animation-name: show-ch1; }
      .ch-2 { animation-name: show-ch2; }
      .ch-3 { animation-name: show-ch3; }
      .ch-4 { animation-name: show-ch4; }
      .knob-dial { transform-origin: 696px 190px; animation: turn-knob 16s step-end infinite; }
      .live-dot { animation: blink 1.8s ease-in-out infinite; }
      @keyframes show-ch1 { 0%, 24.99% { opacity: 1; } 25%, 100% { opacity: 0; } }
      @keyframes show-ch2 { 0%, 24.99% { opacity: 0; } 25%, 49.99% { opacity: 1; } 50%, 100% { opacity: 0; } }
      @keyframes show-ch3 { 0%, 49.99% { opacity: 0; } 50%, 74.99% { opacity: 1; } 75%, 100% { opacity: 0; } }
      @keyframes show-ch4 { 0%, 74.99% { opacity: 0; } 75%, 100% { opacity: 1; } }
      @keyframes turn-knob {
        0%, 24.99% { transform: rotate(-42deg); }
        25%, 49.99% { transform: rotate(-14deg); }
        50%, 74.99% { transform: rotate(14deg); }
        75%, 100% { transform: rotate(42deg); }
      }
      @keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: 0.25; } }
    </style>"""
        knob_angle = -42
    else:
        knob_angle = {-1: 0, 1: -42, 2: -14, 3: 14, 4: 42}[active_channel]
        style_css = """
    <style>
      .knob-dial { transform-origin: 696px 190px; }
    </style>"""

    # TV dimensions: 820 x 520 (with rabbit-ear antennas at top!)
    W, H = 820, 520
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Retro CRT TV GitHub Stats for @{login}">
  <defs>
    <linearGradient id="tv-walnut" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#6b4428" />
      <stop offset="20%" stop-color="#5a3820" />
      <stop offset="85%" stop-color="#472b17" />
      <stop offset="100%" stop-color="#352010" />
    </linearGradient>
    <radialGradient id="tv-screen-bg" cx="48%" cy="46%" r="65%">
      <stop offset="0%" stop-color="#0f2517" />
      <stop offset="60%" stop-color="#07130c" />
      <stop offset="100%" stop-color="#030805" />
    </radialGradient>
    <radialGradient id="knob-grad" cx="35%" cy="30%" r="70%">
      <stop offset="0%" stop-color="#3b434f" />
      <stop offset="100%" stop-color="#11161d" />
    </radialGradient>
    <pattern id="tv-scan" width="4" height="4" patternUnits="userSpaceOnUse">
      <rect width="4" height="1" fill="#000000" opacity="0.24" />
    </pattern>
    <linearGradient id="tv-glass" x1="0" y1="0" x2="0.45" y2="0.7">
      <stop offset="0%" stop-color="#d1fae5" stop-opacity="0.075" />
      <stop offset="38%" stop-color="#d1fae5" stop-opacity="0.01" />
      <stop offset="100%" stop-color="#000000" stop-opacity="0" />
    </linearGradient>
    <clipPath id="tv-crt-clip">
      <rect x="44" y="96" width="538" height="366" rx="28" ry="28" />
    </clipPath>
    {style_css}
  </defs>

  <!-- Rabbit-Ear Antennas -->
  <line x1="274" y1="74" x2="178" y2="14" stroke="#94a3b8" stroke-width="4" stroke-linecap="round" />
  <line x1="274" y1="74" x2="370" y2="14" stroke="#94a3b8" stroke-width="4" stroke-linecap="round" />
  <circle cx="178" cy="14" r="5" fill="#cbd5e1" />
  <circle cx="370" cy="14" r="5" fill="#cbd5e1" />
  <ellipse cx="274" cy="78" rx="28" ry="11" fill="#3a2313" />
  <circle cx="274" cy="74" r="5.5" fill="#64748b" />

  <!-- TV Feet -->
  <polygon points="108,494 146,494 138,512 114,512" fill="#181c22" />
  <polygon points="674,494 712,494 706,512 682,512" fill="#181c22" />

  <!-- Walnut Cabinet -->
  <rect x="14" y="76" width="792" height="422" rx="30" ry="30" fill="url(#tv-walnut)" />
  <rect x="16" y="78" width="788" height="418" rx="28" ry="28" fill="none" stroke="#8a5a36" stroke-opacity="0.45" stroke-width="1.5" />
  <!-- Divider seam between screen and control panel -->
  <line x1="606" y1="92" x2="606" y2="482" stroke="#2d1a0d" stroke-width="2" />
  <line x1="608" y1="92" x2="608" y2="482" stroke="#7c4e2b" stroke-opacity="0.35" stroke-width="1" />

  <!-- Dark Recessed Screen Bezel -->
  <rect x="36" y="88" width="554" height="382" rx="32" ry="32" fill="#110b07" />

  <!-- CRT Glass -->
  <g clip-path="url(#tv-crt-clip)">
    <rect x="44" y="96" width="538" height="366" fill="url(#tv-screen-bg)" />

    <!-- CHANNEL 01: SYSTEM STATS (NO followers!) -->
    <g {ch_attr(1)}>
      <text x="72" y="136" font-family="{MONO}" font-size="22" font-weight="800" fill="#86efac" letter-spacing="1.4">SYSTEM STATS</text>
      <circle cx="542" cy="129" r="4" fill="#4ade80" class="live-dot" />
      <text x="530" y="134" text-anchor="end" font-family="{MONO}" font-size="12" fill="#6ee7b7" letter-spacing="1">CH 01</text>
      <line x1="72" y1="150" x2="548" y2="150" stroke="#22c55e" stroke-opacity="0.35" stroke-width="1.2" />

      <text x="72" y="210" font-family="{MONO}" font-size="19" font-weight="700" fill="#86efac">CONTRIBUTIONS</text>
      <line x1="258" y1="205" x2="430" y2="205" stroke="#22c55e" stroke-opacity="0.25" stroke-dasharray="3 5" />
      <text x="548" y="212" text-anchor="end" font-family="{MONO}" font-size="28" font-weight="800" fill="#d1fae5">{total_contrib:,}</text>

      <text x="72" y="270" font-family="{MONO}" font-size="19" font-weight="700" fill="#86efac">COMMITS</text>
      <line x1="184" y1="265" x2="430" y2="265" stroke="#22c55e" stroke-opacity="0.25" stroke-dasharray="3 5" />
      <text x="548" y="272" text-anchor="end" font-family="{MONO}" font-size="28" font-weight="800" fill="#d1fae5">{commits:,}</text>

      <text x="72" y="330" font-family="{MONO}" font-size="19" font-weight="700" fill="#86efac">PULL REQUESTS</text>
      <line x1="258" y1="325" x2="466" y2="325" stroke="#22c55e" stroke-opacity="0.25" stroke-dasharray="3 5" />
      <text x="548" y="332" text-anchor="end" font-family="{MONO}" font-size="28" font-weight="800" fill="#d1fae5">{prs:,}</text>

      <text x="72" y="390" font-family="{MONO}" font-size="19" font-weight="700" fill="#86efac">PUBLIC REPOS</text>
      <line x1="244" y1="385" x2="466" y2="385" stroke="#22c55e" stroke-opacity="0.25" stroke-dasharray="3 5" />
      <text x="548" y="392" text-anchor="end" font-family="{MONO}" font-size="28" font-weight="800" fill="#d1fae5">{public_repos:,}</text>

      <line x1="72" y1="418" x2="548" y2="418" stroke="#22c55e" stroke-opacity="0.28" stroke-width="1" />
      <text x="72" y="440" font-family="{MONO}" font-size="11.5" fill="#4ade80" letter-spacing="0.8">PAST 12 MONTHS</text>
      <text x="548" y="440" text-anchor="end" font-family="{MONO}" font-size="11.5" fill="#4ade80" letter-spacing="0.8">SIGNAL: LOCKED</text>
    </g>

    <!-- CHANNEL 02: TOP LANGUAGES (matches solar-system.svg 100%!) -->
    <g {ch_attr(2)}>
      <text x="72" y="136" font-family="{MONO}" font-size="22" font-weight="800" fill="#86efac" letter-spacing="1.4">TOP LANGUAGES</text>
      <text x="548" y="134" text-anchor="end" font-family="{MONO}" font-size="12" fill="#6ee7b7" letter-spacing="1">CH 02</text>
      <line x1="72" y1="146" x2="548" y2="146" stroke="#22c55e" stroke-opacity="0.35" stroke-width="1.2" />
      {"".join(lang_rows)}
      <line x1="72" y1="418" x2="548" y2="418" stroke="#22c55e" stroke-opacity="0.28" stroke-width="1" />
      <text x="72" y="440" font-family="{MONO}" font-size="11.5" fill="#4ade80" letter-spacing="0.8">SYNCED WITH SOLAR SYSTEM</text>
      <text x="548" y="440" text-anchor="end" font-family="{MONO}" font-size="11.5" fill="#4ade80" letter-spacing="0.8">CODE BYTES</text>
    </g>

    <!-- CHANNEL 03: SPOTLIGHT (NO archived / NO fake 5.0 rating / NO 0 stars!) -->
    <g {ch_attr(3)}>
      <text x="72" y="136" font-family="{MONO}" font-size="22" font-weight="800" fill="#86efac" letter-spacing="1.4">NOW SHOWING</text>
      <text x="548" y="134" text-anchor="end" font-family="{MONO}" font-size="12" fill="#6ee7b7" letter-spacing="1">CH 03</text>
      <line x1="72" y1="150" x2="548" y2="150" stroke="#22c55e" stroke-opacity="0.35" stroke-width="1.2" />

      <rect x="72" y="176" width="476" height="84" rx="10" fill="#0d2216" stroke="#22c55e" stroke-opacity="0.42" stroke-width="1.2" />
      <text x="94" y="204" font-family="{MONO}" font-size="12" font-weight="700" fill="#4ade80" letter-spacing="1.2">PINNED BUILD</text>
      <text x="94" y="242" font-family="{MONO}" font-size="34" font-weight="800" fill="#d1fae5" letter-spacing="2">{html.escape(SPOTLIGHT["title"])}</text>

      <text x="72" y="302" font-family="{MONO}" font-size="13" font-weight="700" fill="#4ade80" letter-spacing="1">SUMMARY</text>
      <text x="72" y="334" font-family="{MONO}" font-size="17" fill="#a7f3d0">{html.escape(SPOTLIGHT["line1"])}</text>
      <text x="72" y="362" font-family="{MONO}" font-size="17" fill="#a7f3d0">{html.escape(SPOTLIGHT["line2"])}</text>

      <line x1="72" y1="418" x2="548" y2="418" stroke="#22c55e" stroke-opacity="0.28" stroke-width="1" />
      <text x="72" y="440" font-family="{MONO}" font-size="11.5" fill="#4ade80" letter-spacing="0.8">{html.escape(SPOTLIGHT["footer_left"])}</text>
      <text x="548" y="440" text-anchor="end" font-family="{MONO}" font-size="11.5" fill="#86efac" letter-spacing="0.8">{html.escape(SPOTLIGHT["footer_right"])}</text>
    </g>

    <!-- CHANNEL 04: 26-WEEK ACTIVITY RADAR -->
    <g {ch_attr(4)}>
      <text x="72" y="136" font-family="{MONO}" font-size="22" font-weight="800" fill="#86efac" letter-spacing="1.4">ACTIVITY RADAR</text>
      <text x="548" y="134" text-anchor="end" font-family="{MONO}" font-size="12" fill="#6ee7b7" letter-spacing="1">CH 04</text>
      <text x="64" y="186" font-family="{MONO}" font-size="11" fill="#4ade80">MON</text>
      <text x="64" y="226" font-family="{MONO}" font-size="11" fill="#4ade80">WED</text>
      <text x="64" y="266" font-family="{MONO}" font-size="11" fill="#4ade80">FRI</text>
      {"".join(radar_cells)}
      <rect x="72" y="324" width="476" height="72" rx="10" fill="#0d2216" stroke="#22c55e" stroke-opacity="0.4" stroke-width="1.2" />
      <text x="310" y="349" text-anchor="middle" font-family="{MONO}" font-size="12" fill="#6ee7b7" letter-spacing="1.2">PAST 26 WEEKS</text>
      <text x="310" y="381" text-anchor="middle" font-family="{MONO}" font-size="26" font-weight="800" fill="#d1fae5">{six_mo_total:,} CONTRIBUTIONS</text>
      <line x1="72" y1="418" x2="548" y2="418" stroke="#22c55e" stroke-opacity="0.28" stroke-width="1" />
      <text x="72" y="440" font-family="{MONO}" font-size="11.5" fill="#4ade80" letter-spacing="0.8">LESS</text>
      <rect x="114" y="430" width="11" height="11" rx="2" fill="#13291c" />
      <rect x="129" y="430" width="11" height="11" rx="2" fill="#166534" />
      <rect x="144" y="430" width="11" height="11" rx="2" fill="#22c55e" />
      <rect x="159" y="430" width="11" height="11" rx="2" fill="#4ade80" />
      <rect x="174" y="430" width="11" height="11" rx="2" fill="#bef264" />
      <text x="195" y="440" font-family="{MONO}" font-size="11.5" fill="#4ade80" letter-spacing="0.8">MORE</text>
      <text x="548" y="440" text-anchor="end" font-family="{MONO}" font-size="11.5" fill="#4ade80" letter-spacing="0.8">STATUS: SYNCED</text>
    </g>

    <!-- Scanlines & glass reflection -->
    <rect x="44" y="96" width="538" height="366" fill="url(#tv-scan)" pointer-events="none" />
    <rect x="44" y="96" width="538" height="366" fill="url(#tv-glass)" pointer-events="none" />
  </g>

  <!-- Right Control Panel -->
  <!-- Tick marks around CH knob -->
  <g stroke="#c6a07c" stroke-width="2" stroke-linecap="round">
    <line x1="664" y1="154" x2="656" y2="144" />
    <line x1="684" y1="143" x2="680" y2="132" />
    <line x1="708" y1="143" x2="712" y2="132" />
    <line x1="728" y1="154" x2="736" y2="144" />
  </g>
  <circle cx="696" cy="190" r="38" fill="#18120c" />
  <circle cx="696" cy="190" r="32" fill="url(#knob-grad)" stroke="#0f141a" stroke-width="2" />
  <g class="knob-dial" transform="rotate({knob_angle} 696 190)">
    <line x1="696" y1="190" x2="696" y2="164" stroke="#4ade80" stroke-width="3.5" stroke-linecap="round" />
  </g>
  <text x="696" y="250" text-anchor="middle" font-family="{MONO}" font-size="13" font-weight="700" fill="#d8b795" letter-spacing="1.4">CH SELECT</text>

  <!-- Volume Knob -->
  <circle cx="696" cy="306" r="28" fill="#18120c" />
  <circle cx="696" cy="306" r="23" fill="url(#knob-grad)" stroke="#0f141a" stroke-width="2" />
  <line x1="696" y1="306" x2="708" y2="291" stroke="#4ade80" stroke-width="3" stroke-linecap="round" />
  <text x="696" y="354" text-anchor="middle" font-family="{MONO}" font-size="12" font-weight="700" fill="#d8b795" letter-spacing="1.2">VOLUME</text>

  <!-- Speaker Grille -->
  <g fill="#2e1b0e">
    <rect x="642" y="376" width="108" height="5" rx="2.5" />
    <rect x="642" y="388" width="108" height="5" rx="2.5" />
    <rect x="642" y="400" width="108" height="5" rx="2.5" />
    <rect x="642" y="412" width="108" height="5" rx="2.5" />
    <rect x="642" y="424" width="108" height="5" rx="2.5" />
  </g>

  <!-- Power LED -->
  <circle cx="696" cy="446" r="4.5" fill="#4ade80" stroke="#163020" stroke-width="1.5" />

  <!-- Bottom Nameplate -->
  <rect x="634" y="460" width="124" height="24" rx="5" fill="#2e1b0e" />
  <text x="696" y="476" text-anchor="middle" font-family="{MONO}" font-size="11.5" font-weight="700" fill="#d8b795" letter-spacing="1">@{login.upper()}</text>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate unified Retro CRT Solar System + TV SVGs")
    parser.add_argument("--data", help="Optional local JSON file containing GitHub GraphQL user object")
    parser.add_argument("--avatar", help="Optional local avatar image file to embed as base64")
    parser.add_argument("--solar-out", default=str(SOLAR_OUT), help="Output path for Solar System SVG")
    parser.add_argument("--tv-out", default=str(TV_OUT), help="Output path for CRT TV SVG")
    parser.add_argument("--tv-channel", type=int, choices=[1, 2, 3, 4], help="Freeze TV on a single channel")
    parser.add_argument("--static", action="store_true", help="Disable Solar System animations")
    args = parser.parse_args()

    if args.data:
        raw = json.loads(Path(args.data).read_text(encoding="utf-8"))
        user = raw.get("data", {}).get("user", raw)
    else:
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        if not token:
            raise SystemExit("GITHUB_TOKEN is required when --data is not provided.")
        user = graphql_fetch(USERNAME, token)

    avatar_uri = None
    if args.avatar and Path(args.avatar).exists():
        ext = Path(args.avatar).suffix.lower().lstrip(".")
        mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/png"
        b64 = base64.b64encode(Path(args.avatar).read_bytes()).decode("ascii")
        avatar_uri = f"data:{mime};base64,{b64}"
    elif user.get("avatarUrl") and not args.data:
        avatar_uri = fetch_avatar_data_uri(user["avatarUrl"])

    shares = compute_lang_shares(user)

    solar_svg = generate_solar_svg(user, shares, avatar_uri=avatar_uri, static=args.static)
    solar_path = Path(args.solar_out)
    solar_path.parent.mkdir(parents=True, exist_ok=True)
    solar_path.write_text(solar_svg, encoding="utf-8")
    print(f"[DONE] Wrote {solar_path} ({len(solar_svg) / 1024:.1f} KB)")

    tv_svg = generate_tv_svg(user, shares, active_channel=args.tv_channel)
    tv_path = Path(args.tv_out)
    tv_path.parent.mkdir(parents=True, exist_ok=True)
    tv_path.write_text(tv_svg, encoding="utf-8")
    print(f"[DONE] Wrote {tv_path} ({len(tv_svg) / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
