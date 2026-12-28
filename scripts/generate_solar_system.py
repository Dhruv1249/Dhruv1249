#!/usr/bin/env python3
"""
Generate a custom Retro-CRT × Solar System animated SVG for @Dhruv1249.

Cohesive aesthetic with CathodeRayStats (walnut wooden cabinet + emerald CRT phosphor
+ warm amber sun + clean curated language planets & flagship repo moons).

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
OUTPUT_PATH = Path(os.environ.get("OUTPUT_PATH", "profile/solar-system.svg"))

# Curated mapping: language -> (short code, planet color, rim highlight, orbit rx, ry, base angle deg, radius, speed sec, has_ring, moon label)
PLANET_SPECS = [
    ("TypeScript", "TS", "#5eead4", "#ccfbf1", 132, 82,  212, 17, 46, False, "open-overleaf"),
    ("JavaScript", "JS", "#f2c14e", "#fef3c7", 196, 118, 326, 16, 62, False, "Pr-Tracker"),
    ("Dart",       "DT", "#4fd1c5", "#e6fffa", 256, 150,  46, 13, 76, False, None),
    ("Go",         "GO", "#6ee7b7", "#d1fae5", 316, 180, 146, 14, 92, False, "Job-cruiser"),
    ("Python",     "PY", "#a3e635", "#ecfccb", 374, 208, 250, 13, 108, False, "CALYX"),
    ("Rust",       "RS", "#d98f54", "#fde68a", 428, 234,  10, 15, 128, True,  "kernel-r"),
]

# Deterministic starfield (no external randomness flakiness across commits)
def make_stars(count: int = 90) -> list[tuple[int, int, float, float, str]]:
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
            languages(first: 10, orderBy: { field: SIZE, direction: DESC }) {
              edges { size node { name } }
            }
          }
        }
        contributionsCollection {
          contributionCalendar { totalContributions }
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
            "User-Agent": "solar-system-readme-generator",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]


def fetch_avatar_data_uri(url: str) -> str | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "solar-system-readme-generator"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
            ctype = resp.headers.get("Content-Type", "image/png").split(";")[0]
            b64 = base64.b64encode(raw).decode("ascii")
            return f"data:{ctype};base64,{b64}"
    except Exception as exc:
        print(f"[WARN] Could not fetch avatar: {exc}", file=sys.stderr)
        return None


def compute_lang_shares(user: dict) -> dict[str, float]:
    sizes: dict[str, int] = {}
    for repo in user.get("repositories", {}).get("nodes", []):
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            sizes[name] = sizes.get(name, 0) + int(edge["size"])
    total = sum(sizes.values()) or 1
    return {k: (v / total) * 100.0 for k, v in sizes.items()}


def generate_svg(
    user: dict,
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
    shares = compute_lang_shares(user)

    ist = timezone(timedelta(hours=5, minutes=30))
    now_str = datetime.now(ist).strftime("%d %b %Y · %H:%M IST")

    W, H = 1000, 560
    CX, CY = 500, 286

    # Build starfield
    stars_svg = []
    for i, (sx, sy, sr, sop, scol) in enumerate(make_stars(96)):
        cls = f' class="tw{(i % 3) + 1}"' if (not static and i % 4 == 0) else ""
        stars_svg.append(
            f'<circle cx="{sx}" cy="{sy}" r="{sr}" fill="{scol}" opacity="{sop}"{cls} />'
        )

    # Build planet defs, orbit rings, and planets (with subtle CRT glow + curated moons)
    planet_defs = []
    orbit_rings = []
    planet_nodes = []

    for idx, (lang, code, color, highlight, rx, ry, angle_deg, radius, speed, has_ring, moon) in enumerate(PLANET_SPECS):
        pct = shares.get(lang, 0.0)
        pct_label = f"{pct:.1f}%" if pct >= 1 else f"{pct:.1f}%"

        rad = math.radians(angle_deg)
        px = CX + rx * math.cos(rad)
        py = CY + ry * math.sin(rad)

        # Planet radial shading gradient
        planet_defs.append(f"""
      <radialGradient id="pl-{idx}" cx="35%" cy="32%" r="70%">
        <stop offset="0%" stop-color="{highlight}" />
        <stop offset="45%" stop-color="{color}" />
        <stop offset="100%" stop-color="#0b1812" />
      </radialGradient>""")

        # Elliptical orbit ring
        dash = ' stroke-dasharray="3 6"' if idx % 2 == 1 else ""
        orbit_rings.append(
            f'<ellipse cx="{CX}" cy="{CY}" rx="{rx}" ry="{ry}" fill="none" '
            f'stroke="#4ade80" stroke-opacity="{0.26 - idx * 0.022:.3f}" stroke-width="1.1"{dash} />'
        )

        # Optional subtle orbital pulse motion via SVG animateMotion along the ellipse
        # NOTE: GitHub Camo supports CSS @keyframes reliably; for crisp elliptical paths AND
        # clean static fallback in rsvg-convert, we place each planet at its exact (px, py)
        # coordinate and animate a subtle vertical/radial float + moon orbit + star twinkle + radar sweep!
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

        # Curated moon orbiting its language planet
        moon_svg = ""
        if moon:
            # Place moon cleanly opposite the center direction so labels never collide with the sun
            out_dx = math.cos(rad)
            out_dy = math.sin(rad)
            m_dist = radius + 16
            mx = px + out_dx * m_dist
            my = py + out_dy * m_dist
            # Choose text anchor depending on side
            if mx >= CX:
                lx = mx + 7
                anchor = "start"
            else:
                lx = mx - 7
                anchor = "end"
            ly = my + 3

            # Fine-tune specific labels for balanced framing
            if lang == "TypeScript":
                lx, ly, anchor = px - 24, py - 24, "end"
                mx, my = px - 14, py - 19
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

            moon_orbit_r = round(math.hypot(mx - px, my - py), 1)
            moon_label = html.escape(moon)
            moon_svg = f"""
        <circle cx="{px:.1f}" cy="{py:.1f}" r="{moon_orbit_r}" fill="none" stroke="{color}" stroke-opacity="0.24" stroke-width="0.8" stroke-dasharray="2 3" />
        <g class="moon-pulse">
          <circle cx="{mx:.1f}" cy="{my:.1f}" r="3.4" fill="#e2fbe8" stroke="{color}" stroke-width="0.8" />
        </g>
        <text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', monospace" font-size="11.5" font-weight="600" fill="#a7f3d0" opacity="0.95">{moon_label}</text>"""

        # Planet label positioning (compact, legible, zero overlap)
        label_y = py + radius + 16
        label_svg = (
            f'<text x="{px:.1f}" y="{label_y:.1f}" text-anchor="middle" '
            f'font-family="\'SFMono-Regular\', Consolas, \'Liberation Mono\', monospace" '
            f'font-size="11" font-weight="700" fill="{highlight}" letter-spacing="0.5">'
            f'{html.escape(lang)} <tspan fill="#6ee7b7" font-weight="400">{pct_label}</tspan></text>'
        )
        # Keep Rust label slightly lower because of rings
        if lang == "Rust":
            label_svg = (
                f'<text x="{px:.1f}" y="{py + radius + 21:.1f}" text-anchor="middle" '
                f'font-family="\'SFMono-Regular\', Consolas, \'Liberation Mono\', monospace" '
                f'font-size="11" font-weight="700" fill="{highlight}" letter-spacing="0.5">'
                f'{html.escape(lang)} <tspan fill="#fcd34d" font-weight="400">{pct_label}</tspan></text>'
            )
        elif lang == "TypeScript":
            label_svg = (
                f'<text x="{px:.1f}" y="{py + radius + 16:.1f}" text-anchor="middle" '
                f'font-family="\'SFMono-Regular\', Consolas, \'Liberation Mono\', monospace" '
                f'font-size="11" font-weight="700" fill="{highlight}" letter-spacing="0.5">'
                f'{html.escape(lang)} <tspan fill="#5eead4" font-weight="400">{pct_label}</tspan></text>'
            )

        # Short code stamped cleanly on each planet
        glyph_svg = (
            f'<text x="{px:.1f}" y="{py + 3.8:.1f}" text-anchor="middle" '
            f'font-family="\'SFMono-Regular\', Consolas, \'Liberation Mono\', monospace" '
            f'font-size="{9 if radius < 15 else 10}" font-weight="800" fill="#062016" opacity="0.9">{code}</text>'
        )

        # Subtle floating animation per planet
        bob_cls = f' class="planet-bob-{(idx % 3) + 1}"' if not static else ""
        # Orbiting tracer bead along each orbit (animated via animateMotion in browsers, hidden cleanly behind planet dot)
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

    # Center sun: embedded real avatar if available, else crisp stylized vector sun emblem
    if avatar_uri:
        sun_center = f"""
      <clipPath id="sun-avatar-clip">
        <circle cx="{CX}" cy="{CY}" r="33" />
      </clipPath>
      <circle cx="{CX}" cy="{CY}" r="40" fill="#f59e0b" opacity="0.24" class="sun-pulse" />
      <circle cx="{CX}" cy="{CY}" r="36" fill="url(#sun-ring)" />
      <image href="{avatar_uri}" x="{CX - 33}" y="{CY - 33}" width="66" height="66" clip-path="url(#sun-avatar-clip)" preserveAspectRatio="xMidYMid slice" />
      <circle cx="{CX}" cy="{CY}" r="33.5" fill="none" stroke="#fde68a" stroke-width="1.8" stroke-opacity="0.9" />
      <text x="{CX}" y="{CY + 51}" text-anchor="middle" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', monospace" font-size="10.5" font-weight="700" fill="#fde68a" letter-spacing="1.4">@{login.upper()}</text>"""
    else:
        sun_center = f"""
      <circle cx="{CX}" cy="{CY}" r="40" fill="#f59e0b" opacity="0.26" class="sun-pulse" />
      <circle cx="{CX}" cy="{CY}" r="31" fill="url(#sun-ring)" stroke="#fef3c7" stroke-width="1.2" />
      <text x="{CX}" y="{CY + 4}" text-anchor="middle" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', monospace" font-size="11" font-weight="800" fill="#1a1206">@{login.upper()}</text>"""

    # Radar crosshair ticks (subtle retro CRT space scope feel)
    crosshair_svg = f"""
    <line x1="{CX - 462}" y1="{CY}" x2="{CX - 48}" y2="{CY}" stroke="#4ade80" stroke-opacity="0.10" stroke-width="1" />
    <line x1="{CX + 48}" y1="{CY}" x2="{CX + 462}" y2="{CY}" stroke="#4ade80" stroke-opacity="0.10" stroke-width="1" />
    <line x1="{CX}" y1="{CY - 245}" x2="{CX}" y2="{CY - 48}" stroke="#4ade80" stroke-opacity="0.10" stroke-width="1" />
    <line x1="{CX}" y1="{CY + 48}" x2="{CX}" y2="{CY + 245}" stroke="#4ade80" stroke-opacity="0.10" stroke-width="1" />"""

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
    <!-- Walnut wooden outer frame matching CathodeRayStats -->
    <linearGradient id="walnut-frame" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#6b4428" />
      <stop offset="18%" stop-color="#5a3820" />
      <stop offset="85%" stop-color="#482c18" />
      <stop offset="100%" stop-color="#382212" />
    </linearGradient>

    <!-- Recessed deep-space emerald CRT screen -->
    <radialGradient id="crt-bg" cx="50%" cy="51%" r="62%">
      <stop offset="0%" stop-color="#102418" />
      <stop offset="45%" stop-color="#09150f" />
      <stop offset="100%" stop-color="#040907" />
    </radialGradient>

    <!-- Warm amber sun halo -->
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

    <!-- Subtle CRT scanlines -->
    <pattern id="scanlines" width="4" height="4" patternUnits="userSpaceOnUse">
      <rect width="4" height="1" fill="#000000" opacity="0.22" />
    </pattern>

    <!-- Subtle glass reflection -->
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

  <!-- Outer Walnut Frame -->
  <rect x="0" y="0" width="{W}" height="{H}" rx="28" ry="28" fill="url(#walnut-frame)" />
  <rect x="2" y="2" width="{W - 4}" height="{H - 4}" rx="26" ry="26" fill="none" stroke="#8a5a36" stroke-opacity="0.45" stroke-width="1.5" />

  <!-- Dark Inner Bezel -->
  <rect x="12" y="12" width="976" height="536" rx="25" ry="25" fill="#120c08" />

  <!-- CRT Screen Contents -->
  <g clip-path="url(#screen-clip)">
    <rect x="18" y="18" width="964" height="524" fill="url(#crt-bg)" />

    <!-- Starfield -->
    {"".join(stars_svg)}

    <!-- Faint CRT radar crosshairs -->
    {crosshair_svg}

    <!-- Sun ambient corona -->
    <circle cx="{CX}" cy="{CY}" r="145" fill="url(#sun-glow)" />

    <!-- Orbital ellipses -->
    {"".join(orbit_rings)}

    <!-- Central Sun (@Dhruv1249) -->
    {sun_center}

    <!-- Language planets + curated flagship moons -->
    {"".join(planet_nodes)}

    <!-- Corner HUD Brackets -->
    <g stroke="#4ade80" stroke-opacity="0.42" stroke-width="1.5" fill="none">
      <path d="M 32 54 L 32 34 L 54 34" />
      <path d="M 968 54 L 968 34 L 946 34" />
      <path d="M 32 506 L 32 526 L 54 526" />
      <path d="M 968 506 L 968 526 L 946 526" />
    </g>

    <!-- Top Telemetry Bar -->
    <circle cx="44" cy="49" r="3.6" fill="#4ade80" class="live-dot" />
    <text x="54" y="53" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', monospace" font-size="11.5" font-weight="700" fill="#86efac" letter-spacing="1.4">CH 09 · SOLAR SYSTEM</text>
    <text x="954" y="53" text-anchor="end" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', monospace" font-size="11" fill="#6ee7b7" letter-spacing="1">{total_contrib:,} CONTRIB/YR · {public_repos} REPOS</text>

    <!-- Bottom Legend / Telemetry -->
    <text x="44" y="519" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', monospace" font-size="10.5" fill="#6ee7b7" opacity="0.82" letter-spacing="0.8">SUN = @{login.upper()}   ·   PLANETS = LANGUAGES   ·   MOONS = FLAGSHIP REPOS</text>
    <text x="954" y="519" text-anchor="end" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', monospace" font-size="10.2" fill="#4ade80" opacity="0.68" letter-spacing="0.6">{html.escape(now_str)}</text>

    <!-- Scanlines & glass sheen -->
    <rect x="18" y="18" width="964" height="524" fill="url(#scanlines)" pointer-events="none" />
    <rect x="18" y="18" width="964" height="524" fill="url(#glass-sheen)" pointer-events="none" />
  </g>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Retro CRT Solar System SVG")
    parser.add_argument("--data", help="Optional local JSON file containing GitHub GraphQL user object")
    parser.add_argument("--avatar", help="Optional local avatar image file to embed as base64")
    parser.add_argument("--out", default=str(OUTPUT_PATH), help="Output SVG path")
    parser.add_argument("--static", action="store_true", help="Disable CSS/SMIL animations")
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

    svg = generate_svg(user, avatar_uri=avatar_uri, static=args.static)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg, encoding="utf-8")
    print(f"[DONE] Wrote {out} ({len(svg) / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
