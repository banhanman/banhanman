#!/usr/bin/env python3
"""Renders the animated SVG cards of the profile README from profile.json and live GitHub data."""

import datetime
import hashlib
import json
import math
import os
import random
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "cards"
WIDTH = 840
PERIOD = 14
STEPS = 48
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"

THEMES = {
    "dark": {
        "bg": "#0d1117", "border": "#30363d", "empty": "#161b22",
        "text": "#e6edf3", "muted": "#7d8590",
        "levels": ["#3d2a0c", "#6e4a12", "#a8711a", "#e09b2d", "#ffc45c"],
    },
}

GLYPHS = {
    "A": ".###.|#...#|#...#|#####|#...#|#...#|#...#",
    "B": "####.|#...#|#...#|####.|#...#|#...#|####.",
    "C": ".###.|#...#|#....|#....|#....|#...#|.###.",
    "D": "####.|#...#|#...#|#...#|#...#|#...#|####.",
    "E": "#####|#....|#....|####.|#....|#....|#####",
    "F": "#####|#....|#....|####.|#....|#....|#....",
    "G": ".###.|#...#|#....|#.###|#...#|#...#|.####",
    "H": "#...#|#...#|#...#|#####|#...#|#...#|#...#",
    "I": "#####|..#..|..#..|..#..|..#..|..#..|#####",
    "J": "..###|...#.|...#.|...#.|#..#.|#..#.|.##..",
    "K": "#...#|#..#.|#.#..|##...|#.#..|#..#.|#...#",
    "L": "#....|#....|#....|#....|#....|#....|#####",
    "M": "#...#|##.##|#.#.#|#.#.#|#...#|#...#|#...#",
    "N": "#...#|##..#|#.#.#|#..##|#...#|#...#|#...#",
    "O": ".###.|#...#|#...#|#...#|#...#|#...#|.###.",
    "P": "####.|#...#|#...#|####.|#....|#....|#....",
    "Q": ".###.|#...#|#...#|#...#|#.#.#|#..#.|.##.#",
    "R": "####.|#...#|#...#|####.|#.#..|#..#.|#...#",
    "S": ".####|#....|#....|.###.|....#|....#|####.",
    "T": "#####|..#..|..#..|..#..|..#..|..#..|..#..",
    "U": "#...#|#...#|#...#|#...#|#...#|#...#|.###.",
    "V": "#...#|#...#|#...#|#...#|#...#|.#.#.|..#..",
    "W": "#...#|#...#|#...#|#.#.#|#.#.#|##.##|#...#",
    "X": "#...#|#...#|.#.#.|..#..|.#.#.|#...#|#...#",
    "Y": "#...#|#...#|.#.#.|..#..|..#..|..#..|..#..",
    "Z": "#####|....#|...#.|..#..|.#...|#....|#####",
    " ": ".....|.....|.....|.....|.....|.....|.....",
}


def step(t):
    """Maps a 0..1 position in the build order to the CSS class that lights up at that moment."""
    return f"s{max(0, min(STEPS - 1, round(t * (STEPS - 1))))}"


def animation_css():
    # Every element shares one loop: build in order, hold, clear in the same order, pause.
    # Delays can't be used for this because they only apply to the first iteration,
    # so each build step gets its own keyframes instead.
    rules = [
        "rect,text,line{transform-box:fill-box;transform-origin:center}",
    ]
    for i in range(STEPS):
        t = i / (STEPS - 1)
        on = 2 + t * 40
        off = 80 + t * 12
        rules.append(
            f"@keyframes k{i}{{0%,{on:.1f}%{{opacity:0;transform:scale(.4)}}"
            f"{on + 1.6:.1f}%,{off:.1f}%{{opacity:1;transform:scale(1)}}"
            f"{off + 1.6:.1f}%,100%{{opacity:0;transform:scale(.4)}}}}"
            f".s{i}{{animation:k{i} {PERIOD}s linear infinite}}"
        )
    return "".join(rules)


CSS = animation_css()


def svg(theme, height, body, title=None, command=None):
    th = THEMES[theme]
    head = ""
    if title:
        head = (
            f'<rect x="24" y="22" width="10" height="10" rx="2" fill="{th["levels"][3]}"/>'
            f'<text x="42" y="32" fill="{th["text"]}" font-size="15" font-weight="700">{escape(title)}</text>'
        )
        if command:
            head += (
                f'<text x="{48 + len(title) * 9.2:.0f}" y="32" fill="{th["muted"]}" font-size="13">'
                f"{escape(command)}</text>"
            )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" font-family="{FONT}">'
        f"<style>{CSS}</style>"
        f'<rect x=".5" y=".5" width="{WIDTH - 1}" height="{height - 1}" rx="10" '
        f'fill="{th["bg"]}" stroke="{th["border"]}"/>'
        f"{head}{body}</svg>"
    )


def square(x, y, size, fill, t=None, rx=2):
    cls = f' class="{step(t)}"' if t is not None else ""
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" rx="{rx}" fill="{fill}"{cls}/>'


def text(x, y, value, fill, t=None, size=13, weight=None, anchor=None):
    attrs = f' font-size="{size}"'
    if weight:
        attrs += f' font-weight="{weight}"'
    if anchor:
        attrs += f' text-anchor="{anchor}"'
    if t is not None:
        attrs += f' class="{step(t)}"'
    return f'<text x="{x:.1f}" y="{y:.1f}" fill="{fill}"{attrs}>{escape(str(value))}</text>'


def load_portrait():
    rows = (ROOT / "assets" / "portrait.txt").read_text().split()
    grid = [list(bytes.fromhex(row)) for row in rows]
    lo, hi = 20, 175
    return [[max(0.0, min(1.0, (v - lo) / (hi - lo))) ** 0.8 for v in row] for row in grid]


def header(theme, profile, portrait):
    th = THEMES[theme]
    parts = []
    size = len(portrait)
    cell = 264 / size
    ox, oy = 26, 22
    rng = random.Random(7)
    for y, row in enumerate(portrait):
        for x, v in enumerate(row):
            px, py = ox + x * cell, oy + y * cell
            if v < 0.06:
                parts.append(square(px, py, cell - 1.2, th["empty"], rx=1))
                continue
            level = min(4, int(v * 5))
            order = (y + rng.random() * 8) / (size + 8)
            parts.append(square(px, py, cell - 1.2, th["levels"][level], order * 0.75, rx=1))

    name = profile["name"].upper()
    cols = len(name) * 6 - 1
    ncell = min(13, 470 / cols)
    nx, ny = 330, 46
    for gi, ch in enumerate(name):
        rows = GLYPHS.get(ch, GLYPHS[" "]).split("|")
        for ry, line in enumerate(rows):
            for rx_, bit in enumerate(line):
                col = gi * 6 + rx_
                px, py = nx + col * ncell, ny + ry * ncell
                if bit == "#":
                    parts.append(square(px, py, ncell - 2, th["levels"][4 if ry < 5 else 3], 0.1 + col / cols * 0.6, rx=2))
                else:
                    parts.append(square(px, py, ncell - 2, th["empty"], rx=2))

    ty = ny + 7 * ncell + 34
    for li, line in enumerate(wrap(profile["tagline"], 54)):
        parts.append(text(nx, ty + li * 20, line, th["text"], 0.76 + li * 0.03, size=14))
        ty_last = ty + li * 20
    parts.append(square(nx, ty_last + 17, 10, th["levels"][3], 0.84))
    parts.append(text(nx + 18, ty_last + 27, profile["location"], th["muted"], 0.86, size=13))
    parts.append(text(nx, ty_last + 54, f"github.com/{profile['login']}", th["levels"][3], 0.9, size=13))
    return svg(theme, round(oy * 2 + size * cell), "".join(parts))


def about(theme, profile):
    th = THEMES[theme]
    items = profile["about"]
    parts = []
    top, row = 66, 34
    n = len(items)
    for i, item in enumerate(items):
        y = top + i * row
        t = i / max(1, n - 1) * 0.85
        if i < n - 1:
            parts.append(
                f'<rect x="38" y="{y + 6}" width="4" height="{row - 12}" rx="1" '
                f'fill="{th["levels"][1]}" class="{step(t + 0.04)}"/>'
            )
        parts.append(square(33, y - 7, 14, th["levels"][4 if i == 0 else 3], t, rx=3))
        sha = hashlib.sha1(item["msg"].encode()).hexdigest()[:7]
        x = 64
        parts.append(text(x, y + 4, sha, th["levels"][3], t, size=13))
        x += 8 * 8.2
        if i == 0:
            ref = "(HEAD -> main)"
            parts.append(text(x, y + 4, ref, th["levels"][4], t, size=13, weight=700))
            x += (len(ref) + 1) * 8.2
        parts.append(text(x, y + 4, item["msg"], th["text"], t + 0.02, size=13))
        parts.append(text(WIDTH - 28, y + 4, item["date"], th["muted"], t + 0.03, size=12, anchor="end"))
    return svg(theme, top + n * row + 6, "".join(parts), "about", "git log --graph --oneline")


def stack(theme, profile):
    th = THEMES[theme]
    items = profile["stack"]
    parts = []
    per_row = 10
    gap = (WIDTH - 48) / per_row
    for i, item in enumerate(items):
        col, line = i % per_row, i // per_row
        cx = 24 + gap * col + gap / 2
        y = 58 + line * 96
        t = i / max(1, len(items) - 1) * 0.85
        color = item["color"]
        parts.append(
            f'<rect x="{cx - 24:.1f}" y="{y}" width="48" height="48" rx="8" fill="{color}" '
            f'fill-opacity=".16" stroke="{color}" stroke-width="1.5" class="{step(t)}"/>'
        )
        parts.append(text(cx, y + 30, item["abbr"], color, t, size=17, weight=700, anchor="middle"))
        parts.append(text(cx, y + 68, item["label"], th["muted"], t + 0.02, size=11, anchor="middle"))
    lines = math.ceil(len(items) / per_row)
    return svg(theme, 58 + lines * 96, "".join(parts), "stack", "ls ~/stack | wc -l  " + str(len(items)))


def stats(theme, data):
    th = THEMES[theme]
    parts = []
    metrics = [
        ("contribs", data["contributions"]),
        ("commits", data["commits"]),
        ("repos", data["repos"]),
        ("stars", data["stars"]),
        ("followers", data["followers"]),
    ]
    peak = max(v for _, v in metrics) or 1
    base, unit, bar_w = 250, 13, 3
    for bi, (label, value) in enumerate(metrics):
        x0 = 40 + bi * 84
        height = 1 + round(13 * math.log1p(value) / math.log1p(peak)) if value else 0
        for h in range(height):
            level = min(4, h * 5 // 14)
            for c in range(bar_w):
                t = (bi + h / 14) / len(metrics) * 0.8
                parts.append(square(x0 + c * unit, base - (h + 1) * unit, unit - 2, th["levels"][level], t, rx=1))
        if not height:
            for c in range(bar_w):
                parts.append(square(x0 + c * unit, base - unit, unit - 2, th["empty"], rx=1))
        cx = x0 + bar_w * unit / 2 - 1
        top_y = base - max(1, height) * unit - 10
        parts.append(text(cx, top_y, f"{value:,}", th["text"], (bi + 1) / len(metrics) * 0.8, size=14, weight=700, anchor="middle"))
        parts.append(text(cx, base + 20, label, th["muted"], bi / len(metrics) * 0.8, size=11, anchor="middle"))

    parts.append(text(500, 66, "languages", th["muted"], 0.05, size=12))
    langs = data["languages"]
    total = sum(size for _, size in langs) or 1
    shares = [(name, size / total) for name, size in langs]
    cells = []
    for li, (_, share) in enumerate(shares):
        cells += [li] * round(share * 100)
    cells = (cells + [len(shares) - 1] * 100)[:100]
    wx, wy, wc = 500, 80, 16
    for k, li in enumerate(cells):
        r, c = divmod(k, 10)
        color = th["levels"][4 - min(li, 4)]
        parts.append(square(wx + c * wc, wy + r * wc, wc - 3, color, k / 100 * 0.85, rx=2))
    lx = wx + 10 * wc + 20
    for li, (name, share) in enumerate(shares):
        y = wy + 8 + li * 26
        t = 0.2 + li * 0.1
        parts.append(square(lx, y, 11, th["levels"][4 - min(li, 4)], t))
        parts.append(text(lx + 20, y + 10, name, th["text"], t, size=12))
        parts.append(text(WIDTH - 28, y + 10, f"{share * 100:.0f}%", th["muted"], t, size=12, anchor="end"))
    return svg(theme, 300, "".join(parts), "stats", "gh api user --jq .stats")


def streak_numbers(days):
    longest = run = 0
    for _, count in days:
        run = run + 1 if count else 0
        longest = max(longest, run)
    current = 0
    tail = days[:-1] if days and not days[-1][1] else days
    for _, count in reversed(tail):
        if not count:
            break
        current += 1
    active = sum(1 for _, c in days if c)
    return current, longest, active


def streak(theme, data):
    th = THEMES[theme]
    parts = []
    weeks = data["weeks"][-30:]
    counts = sorted(c for w in weeks for _, c in w if c)
    def level(c):
        if not c:
            return None
        if not counts:
            return 0
        rank = sum(1 for v in counts if v <= c) / len(counts)
        return min(4, int(rank * 4.999))
    gx, gy, cell = 28, 58, 15
    for wi, week in enumerate(weeks):
        for date, count in week:
            lv = level(count)
            r = (datetime.date.fromisoformat(date).weekday() + 1) % 7
            x, y = gx + wi * cell, gy + r * cell
            t = wi / len(weeks) * 0.85
            if lv is None:
                parts.append(square(x, y, cell - 3, th["empty"], rx=2))
            else:
                parts.append(square(x, y, cell - 3, th["levels"][lv], t, rx=2))

    current, longest, active = streak_numbers([d for w in data["weeks"] for d in w])
    blocks = [
        ("current streak", f"{current} d"),
        ("longest streak", f"{longest} d"),
        ("active days", str(active)),
        ("this year", str(data["contributions"])),
    ]
    bx = gx + 30 * cell + 34
    for i, (label, value) in enumerate(blocks):
        col, row = i % 2, i // 2
        x = bx + col * 165
        y = gy + 18 + row * 62
        t = 0.3 + i * 0.12
        parts.append(text(x, y + 10, value, th["levels"][4] if i == 0 else th["text"], t, size=24, weight=700))
        parts.append(text(x, y + 30, label, th["muted"], t, size=11))
    return svg(theme, gy + 7 * cell + 26, "".join(parts), "streak", "git log --since=1.year | wc -l")


def wrap(value, width, max_lines=2):
    lines, line = [], ""
    for word in value.split():
        if line and len(line) + len(word) + 1 > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        lines.append(line)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][: width - 1].rstrip(" ,.;:") + "…"
    return lines


def projects(theme, profile, data):
    th = THEMES[theme]
    parts = []
    box_w, box_h = (WIDTH - 48 - 16) / 2, 112
    for i, item in enumerate(profile["projects"]):
        repo = data["repos_by_name"].get(item["repo"], {})
        col, row = i % 2, i // 2
        x = 24 + col * (box_w + 16)
        y = 54 + row * (box_h + 16)
        t = i / len(profile["projects"]) * 0.8
        parts.append(
            f'<rect x="{x:.1f}" y="{y}" width="{box_w:.1f}" height="{box_h}" rx="8" fill="none" '
            f'stroke="{th["border"]}" class="{step(t)}"/>'
        )
        for k in range(12):
            parts.append(square(x + 16 + k * 9, y + 14, 6, th["levels"][min(4, k // 3 + 1)], t + k * 0.006, rx=1))
        parts.append(text(x + 16, y + 42, item["repo"], th["levels"][4], t + 0.03, size=14, weight=700))
        desc = item.get("description") or repo.get("description") or ""
        for li, line in enumerate(wrap(desc, 46)):
            parts.append(text(x + 16, y + 64 + li * 17, line, th["muted"], t + 0.05, size=12))
        meta = repo.get("language") or ""
        if repo.get("stars"):
            meta += f"   ★ {repo['stars']}"
        if meta:
            parts.append(text(x + box_w - 16, y + 27, meta, th["text"], t + 0.06, size=11, anchor="end"))
    rows = math.ceil(len(profile["projects"]) / 2)
    return svg(theme, 54 + rows * (box_h + 16) + 8, "".join(parts), "projects", "gh repo list --pinned")


def footer(theme, profile):
    th = THEMES[theme]
    parts = [text(28, 34, "$ git push origin main", th["text"], 0.0, size=14, weight=700)]
    n = 50
    for k in range(n):
        parts.append(square(28 + k * 15.6, 50, 12, th["levels"][min(4, k * 5 // n)], 0.05 + k / n * 0.7, rx=2))
    parts.append(text(28, 92, "Writing objects: 100% — thanks for stopping by.", th["muted"], 0.82, size=12))
    parts.append(text(WIDTH - 28, 92, f"github.com/{profile['login']}", th["levels"][3], 0.88, size=12, anchor="end"))
    return svg(theme, 112, "".join(parts))


QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false, first: 100) {
      totalCount
      nodes {
        name description stargazerCount
        primaryLanguage { name }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } }
      }
    }
    contributionsCollection {
      totalCommitContributions restrictedContributionsCount
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


def fetch(login):
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN is not set")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    if payload.get("errors"):
        raise SystemExit(payload["errors"])
    user = payload["data"]["user"]
    repos = user["repositories"]["nodes"]
    sizes = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            sizes[edge["node"]["name"]] = sizes.get(edge["node"]["name"], 0) + edge["size"]
    ranked = sorted(sizes.items(), key=lambda kv: -kv[1])
    languages = ranked[:4]
    rest = sum(size for _, size in ranked[4:])
    if rest:
        languages.append(("Other", rest))
    cc = user["contributionsCollection"]
    weeks = [
        [(d["date"], d["contributionCount"]) for d in w["contributionDays"]]
        for w in cc["contributionCalendar"]["weeks"]
    ]
    return {
        "contributions": cc["contributionCalendar"]["totalContributions"],
        "commits": cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        "repos": user["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "followers": user["followers"]["totalCount"],
        "languages": languages,
        "weeks": weeks,
        "repos_by_name": {
            r["name"]: {
                "description": r["description"],
                "stars": r["stargazerCount"],
                "language": (r["primaryLanguage"] or {}).get("name"),
            }
            for r in repos
        },
    }


def main():
    profile = json.loads((ROOT / "profile.json").read_text())
    data = fetch(profile["login"])
    portrait = load_portrait()
    OUT.mkdir(exist_ok=True)
    for theme in THEMES:
        cards = {
            "header": header(theme, profile, portrait),
            "about": about(theme, profile),
            "stack": stack(theme, profile),
            "stats": stats(theme, data),
            "streak": streak(theme, data),
            "projects": projects(theme, profile, data),
            "footer": footer(theme, profile),
        }
        for name, content in cards.items():
            (OUT / f"{name}-{theme}.svg").write_text(content)


if __name__ == "__main__":
    main()
