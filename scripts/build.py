#!/usr/bin/env python3
"""Build the profile README and its SVG plates from profile.yml.

    python3 scripts/build.py            # live data from GitHub
    python3 scripts/build.py --offline  # no network, uses fallbacks

Needs PyYAML. A token is read from GITHUB_TOKEN, else from `gh auth token`.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
OFFLINE = "--offline" in sys.argv

# ---------------------------------------------------------------------------
# palette: ink and paper, with one Utah-red accent. Dark first, light in @media
# ---------------------------------------------------------------------------
DARK = dict(bg="#16181c", raise_="#20232a", text="#e8e4da", soft="#b3b0a8",
            muted="#8a8c92", rule="#30333a", faint="#4b4e55", accent="#e2574c")
LIGHT = dict(bg="#eeebe4", raise_="#e2ded5", text="#17181a", soft="#4c4d50",
             muted="#66686d", rule="#d5d0c6", faint="#a7a59f", accent="#b3332b")

SERIF = "Newsreader, Georgia, 'Times New Roman', serif"
MONO = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace"
SANS = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"


def esc(s: str) -> str:
    return html.escape(str(s), quote=True)


def style(rules: dict[str, tuple[str, str]], extra: str = "") -> str:
    """rules: class -> (dark css, light css). Light-only diffs go in the media query."""
    dark = "".join(f".{k} {{ {v[0]} }}" for k, v in rules.items())
    light = "".join(f".{k} {{ {v[1]} }}" for k, v in rules.items() if v[1])
    return (f"<defs><style>{dark}{extra}"
            f"@media (prefers-color-scheme: light) {{{light}}}</style></defs>")


def c(key: str) -> tuple[str, str]:
    return DARK[key], LIGHT[key]


def fill(key: str, rest: str = "") -> tuple[str, str]:
    return f"fill: {DARK[key]}; {rest}", f"fill: {LIGHT[key]};"


def svg(w: int, h: int, body: str, label: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
            f'width="{w}" height="{h}" role="img" aria-label="{esc(label)}">\n{body}\n</svg>\n')


def write(name: str, content: str) -> None:
    path = ASSETS / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


# rough text widths, good enough for sizing pills and bubbles
def w_mono(s: str, size: float) -> float:
    return len(s) * size * 0.61


def w_sans(s: str, size: float) -> float:
    return len(s) * size * 0.53


def w_serif(s: str, size: float) -> float:
    return len(s) * size * 0.47


def fmt(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------------------
# GitHub access
# ---------------------------------------------------------------------------
def token() -> str | None:
    if os.environ.get("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"]
    try:
        return subprocess.run(["gh", "auth", "token"], capture_output=True,
                              text=True, check=True).stdout.strip() or None
    except Exception:
        return None


TOKEN = None if OFFLINE else token()


def gh(path: str, body: dict | None = None):
    if OFFLINE:
        return None
    url = path if path.startswith("http") else f"https://api.github.com/{path.lstrip('/')}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method="POST" if body else "GET")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "profile-readme-build")
    if TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except Exception as e:
        # macOS python.org builds often lack CA certs; the gh CLI does not care
        if shutil.which("gh"):
            args = ["gh", "api", path.lstrip("/")]
            if body:
                args += ["--input", "-"]
            p = subprocess.run(args, input=json.dumps(body) if body else None,
                               capture_output=True, text=True)
            if p.returncode == 0:
                return json.loads(p.stdout)
        print(f"  ! {path}: {e}", file=sys.stderr)  # keep building with fallbacks
        return None


_repo_cache: dict[str, dict] = {}


def repo_info(full: str) -> dict:
    if full not in _repo_cache:
        _repo_cache[full] = gh(f"repos/{full}") or {}
    return _repo_cache[full]


def age(iso: str | None) -> str:
    if not iso:
        return ""
    then = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    days = (dt.datetime.now(dt.timezone.utc) - then).days
    if days < 1:
        return "today"
    if days < 30:
        return f"{days} d"
    if days < 365:
        return f"{days // 30} mo"
    return f"{days // 365} yr"


# ---------------------------------------------------------------------------
# plate 1: hero, a slowly turning sphere of dots with skills riding on it
# ---------------------------------------------------------------------------
def render_hero(cfg: dict) -> None:
    hero, skills = cfg["hero"], cfg["skills"]
    W, H, CX, CY, R = 760, 470, 380, 212, 118
    FRAMES, DUR, TILT = 30, "40s", 0.38

    n = 110
    pts = []
    golden = math.pi * (3 - math.sqrt(5))
    for i in range(n):
        y = 1 - 2 * (i + 0.5) / n
        r = math.sqrt(1 - y * y)
        pts.append((math.cos(golden * i) * r, y, math.sin(golden * i) * r))

    def project(p, f):
        th = 2 * math.pi * f / FRAMES
        x, y, z = p
        x1 = x * math.cos(th) + z * math.sin(th)
        z1 = -x * math.sin(th) + z * math.cos(th)
        y2 = y * math.cos(TILT) - z1 * math.sin(TILT)
        z2 = y * math.sin(TILT) + z1 * math.cos(TILT)
        return CX + R * x1, CY + R * y2, z2

    def anim(attr, vals):
        return (f'<animate attributeName="{attr}" values="{";".join(vals)}" '
                f'dur="{DUR}" repeatCount="indefinite"/>')

    dots = []
    for p in pts:
        fr = [project(p, f) for f in range(FRAMES + 1)]
        op = [fmt(0.18 + 0.72 * (z + 1) / 2) for _, _, z in fr]
        dots.append(
            f'<circle cx="{fmt(fr[0][0])}" cy="{fmt(fr[0][1])}" r="1.6" class="dot" opacity="{op[0]}">'
            + anim("cx", [fmt(a) for a, _, _ in fr]) + anim("cy", [fmt(b) for _, b, _ in fr])
            + anim("opacity", op) + "</circle>")

    # spread skill labels evenly over the sphere
    labels = []
    step = n / len(skills)
    for k, skill in enumerate(skills):
        p = pts[int(k * step + step / 2) % n]
        fr = [project(p, f) for f in range(FRAMES + 1)]
        op = [fmt(max(0.0, min(1.0, (z - 0.15) * 1.6))) for _, _, z in fr]
        labels.append(
            f'<text x="{fmt(fr[0][0])}" y="{fmt(fr[0][1] - 6)}" text-anchor="middle" class="skill" opacity="{op[0]}">'
            + anim("x", [fmt(a) for a, _, _ in fr]) + anim("y", [fmt(b - 6) for _, b, _ in fr])
            + anim("opacity", op) + esc(skill) + "</text>")

    st = style({
        "bg": fill("bg"),
        "meta": (f"fill: {DARK['muted']}; font-family: {MONO}; font-size: 12px;", f"fill: {LIGHT['muted']};"),
        "name": (f"fill: {DARK['soft']}; font-family: {SERIF}; font-style: italic; font-size: 44px;", f"fill: {LIGHT['soft']};"),
        "dot": fill("text"),
        "skill": (f"fill: {DARK['text']}; font-family: {SERIF}; font-style: italic; font-size: 14px;", f"fill: {LIGHT['text']};"),
        "tag": (f"fill: {DARK['text']}; font-family: {SERIF}; font-size: 29px;", f"fill: {LIGHT['text']};"),
        "sub": (f"fill: {DARK['muted']}; font-family: {SERIF}; font-style: italic; font-size: 17px;", f"fill: {LIGHT['muted']};"),
        "acc": fill("accent"),
    })
    body = "\n".join([
        st,
        f'<rect width="{W}" height="{H}" rx="14" class="bg"/>',
        f'<text x="28" y="36" class="meta">{esc(hero["meta_left"])}</text>',
        f'<text x="{W - 28}" y="36" text-anchor="end" class="meta">{esc(hero["meta_right"])}</text>',
        f'<circle cx="{W // 2}" cy="31" r="3" class="acc"/>',
        f'<text x="30" y="228" class="name">{esc(hero["first"])}</text>',
        f'<text x="{W - 30}" y="228" text-anchor="end" class="name">{esc(hero["last"])}</text>',
        "<g>", *dots, *labels, "</g>",
        f'<text x="{W // 2}" y="398" text-anchor="middle" class="tag">{esc(hero["tagline"])}</text>',
        f'<text x="{W // 2}" y="430" text-anchor="middle" class="sub">{esc(hero["subline"])}</text>',
    ])
    label = (f'{hero["first"]} {hero["last"]}. {hero["tagline"]} {hero["subline"]} '
             f'A turning sphere of dots labelled with: {", ".join(skills)}.')
    write("hero.svg", svg(W, H, body, label))


# ---------------------------------------------------------------------------
# plate 2: a chat card that answers one question per audience, on a loop
# ---------------------------------------------------------------------------
def render_card(cfg: dict) -> None:
    scenes, initials = cfg["card"], cfg["hero"]["initials"]
    W, H, DUR = 760, 250, 6 * len(scenes)
    k = len(scenes)
    part = 1 / k

    def kt(*xs):
        return ";".join(f"{min(1, max(0, x)):.3f}" for x in xs)

    groups = []
    for i, s in enumerate(scenes):
        a = i * part
        b = a + part
        if i == 0:
            op_vals, op_kt = "1;1;0;0", kt(0, b - 0.03, b, 1)
        else:
            op_vals, op_kt = "0;0;1;1;0;0", kt(0, a, a + 0.03, b - 0.03, b, 1)
        type_kt = kt(0, a + 0.04, a + 0.11, 1)
        tag_kt = kt(0, a + 0.11, a + 0.14, 1)

        q = s["question"]
        qw = w_sans(q, 16) + 38
        qx = W - 32 - qw

        bars = "".join(
            f'<rect x="{W - 32 - (k - j) * 24 + 6}" y="33" width="18" height="2" '
            f'class="{"bar-on" if j == i else "bar"}"/>' for j in range(k))

        tags, tx = [], 84
        for t in s["tags"]:
            tw = w_mono(t, 12) + 28
            tags.append(f'<rect x="{fmt(tx)}" y="194" width="{fmt(tw)}" height="28" rx="14" class="pill"/>'
                        f'<text x="{fmt(tx + tw / 2)}" y="212" text-anchor="middle" class="pill-t">{esc(t)}</text>')
            tx += tw + 8

        groups.append(
            f'<clipPath id="type{i}"><rect x="84" y="136" width="0" height="44">'
            f'<animate attributeName="width" values="0;0;660;660" keyTimes="{type_kt}" dur="{DUR}s" repeatCount="indefinite"/>'
            f'</rect></clipPath>'
            f'<g opacity="{1 if i == 0 else 0}"><animate attributeName="opacity" values="{op_vals}" keyTimes="{op_kt}" dur="{DUR}s" repeatCount="indefinite"/>'
            f'<text x="32" y="38" class="muted">{esc(s["audience"])}</text>{bars}'
            f'<text x="{W - 32}" y="72" text-anchor="end" class="muted small">you</text>'
            f'<rect x="{fmt(qx)}" y="82" width="{fmt(qw)}" height="40" rx="20" class="bubble"/>'
            f'<text x="{fmt(qx + 19)}" y="108" class="q">{esc(q)}</text>'
            f'<circle cx="52" cy="160" r="18" class="av"/>'
            f'<text x="52" y="165" text-anchor="middle" class="av-t">{esc(initials)}</text>'
            f'<g clip-path="url(#type{i})"><text x="84" y="168" class="ans">{esc(s["answer"])}</text></g>'
            f'<g opacity="0"><animate attributeName="opacity" values="0;0;1;1" keyTimes="{tag_kt}" dur="{DUR}s" repeatCount="indefinite"/>'
            + "".join(tags) + "</g></g>")

    st = style({
        "bg": fill("bg"),
        "muted": (f"fill: {DARK['muted']}; font-family: {MONO}; font-size: 12px;", f"fill: {LIGHT['muted']};"),
        "small": ("font-size: 11px;", ""),
        "bubble": (f"fill: {DARK['raise_']}; stroke: {DARK['rule']};", f"fill: {LIGHT['raise_']}; stroke: {LIGHT['rule']};"),
        "q": (f"fill: {DARK['text']}; font-family: {SANS}; font-size: 16px;", f"fill: {LIGHT['text']};"),
        "av": fill("accent"),
        "av-t": (f"fill: #fff; font-family: {SERIF}; font-size: 14px; font-weight: 600;", ""),
        "ans": (f"fill: {DARK['text']}; font-family: {SERIF}; font-size: 23px;", f"fill: {LIGHT['text']};"),
        "pill": (f"fill: none; stroke: {DARK['rule']};", f"stroke: {LIGHT['rule']};"),
        "pill-t": (f"fill: {DARK['soft']}; font-family: {MONO}; font-size: 12px;", f"fill: {LIGHT['soft']};"),
        "bar": fill("rule"),
        "bar-on": fill("text"),
    })
    body = st + f'\n<rect width="{W}" height="{H}" rx="14" class="bg"/>\n' + "\n".join(groups)
    label = "A card cycling through one answer per audience. " + " ".join(
        f'{s["audience"]}, "{s["question"]}": {s["answer"]} ({", ".join(s["tags"])}).' for s in scenes)
    write("card.svg", svg(W, H, body, label))


# ---------------------------------------------------------------------------
# plate 3: contribution calendar
# ---------------------------------------------------------------------------
LEVEL = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}


ACTIVITY_Q = """query($u:String!){user(login:$u){contributionsCollection{
  totalCommitContributions totalPullRequestContributions
  totalPullRequestReviewContributions totalIssueContributions
  commitContributionsByRepository(maxRepositories: 25){
    repository{ nameWithOwner isPrivate isFork owner{login} } contributions{ totalCount } }
  contributionCalendar{ totalContributions
    weeks{ contributionDays{ date contributionCount contributionLevel } } } }}}"""


def fetch_activity(cfg: dict) -> dict | None:
    res = gh("graphql", {"query": ACTIVITY_Q, "variables": {"u": cfg["owner"]}})
    try:
        return res["data"]["user"]["contributionsCollection"]
    except (TypeError, KeyError):
        print("  ! no activity data, keeping the last activity plates", file=sys.stderr)
        return None


def render_contributions(coll: dict) -> None:
    cal = coll["contributionCalendar"]
    W, H, X0, Y0, CELL, GAP = 760, 172, 34, 62, 10, 3
    total = cal["totalContributions"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    busiest = max(days, key=lambda d: d["contributionCount"], default=None)
    active = sum(1 for d in days if d["contributionCount"])

    cells, months, last_month, last_x = [], [], None, -99
    for wi, week in enumerate(cal["weeks"]):
        x = X0 + wi * (CELL + GAP)
        for d in week["contributionDays"]:
            day = dt.date.fromisoformat(d["date"])
            y = Y0 + ((day.weekday() + 1) % 7) * (CELL + GAP)
            cells.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" '
                         f'class="l{LEVEL.get(d["contributionLevel"], 0)}"/>')
        first = dt.date.fromisoformat(week["contributionDays"][0]["date"])
        if first.month != last_month:
            if x - last_x >= 28:  # skip a label that would collide with the previous one
                months.append(f'<text x="{x}" y="{Y0 - 8}" class="mo">{first.strftime("%b").lower()}</text>')
                last_x = x
            last_month = first.month

    sub = f"{active} active days"
    if busiest and busiest["contributionCount"]:
        b = dt.date.fromisoformat(busiest["date"])
        sub += f' · busiest {b.strftime("%b")} {b.day} ({busiest["contributionCount"]})'

    st = style({
        "bg": fill("bg"),
        "title": (f"fill: {DARK['text']}; font-family: {SERIF}; font-size: 18px;", f"fill: {LIGHT['text']};"),
        "sub": (f"fill: {DARK['muted']}; font-family: {MONO}; font-size: 11px;", f"fill: {LIGHT['muted']};"),
        "mo": (f"fill: {DARK['muted']}; font-family: {MONO}; font-size: 9.5px;", f"fill: {LIGHT['muted']};"),
        "l0": (f"fill: {DARK['raise_']};", f"fill: {LIGHT['raise_']};"),
        "l1": ("fill: #4a3533;", "fill: #e3b8b2;"),
        "l2": ("fill: #7d3e38;", "fill: #d4847a;"),
        "l3": ("fill: #b5493f;", "fill: #c2554a;"),
        "l4": (f"fill: {DARK['accent']};", f"fill: {LIGHT['accent']};"),
    })
    legend_x = W - 34 - 5 * (CELL + GAP) - 64
    legend = (f'<text x="{legend_x}" y="{H - 14}" class="mo">less</text>'
              + "".join(f'<rect x="{legend_x + 28 + i * (CELL + GAP)}" y="{H - 23}" width="{CELL}" height="{CELL}" rx="2" class="l{i}"/>'
                        for i in range(5))
              + f'<text x="{legend_x + 28 + 5 * (CELL + GAP) + 4}" y="{H - 14}" class="mo">more</text>')
    body = "\n".join([
        st,
        f'<rect width="{W}" height="{H}" rx="12" class="bg"/>',
        f'<text x="{X0}" y="34" class="title">{total:,} contributions in the last year</text>',
        f'<text x="{W - 34}" y="34" text-anchor="end" class="sub">{esc(sub)}</text>',
        *months, *cells, legend,
    ])
    write("contributions.svg", svg(W, H, body, f"GitHub contribution calendar: {total:,} contributions in the last year."))


# ---------------------------------------------------------------------------
# plate 4: open-source contribution rows
# ---------------------------------------------------------------------------
def parse_pr(ref: str) -> tuple[str, int]:
    m = re.fullmatch(r"([\w.-]+/[\w.-]+)#(\d+)", ref.strip())
    if not m:
        raise SystemExit(f"bad pr ref {ref!r}, want owner/repo#123")
    return m.group(1), int(m.group(2))


def render_oss(cfg: dict) -> list[dict]:
    out = []
    W, H = 760, 66
    st = style({
        "bg": fill("bg"),
        "org": (f"fill: {DARK['muted']}; font-family: {SERIF}; font-size: 19px;", f"fill: {LIGHT['muted']};"),
        "repo": (f"fill: {DARK['text']};", f"fill: {LIGHT['text']};"),
        "desc": (f"fill: {DARK['muted']}; font-family: {SANS}; font-size: 12.5px;", f"fill: {LIGHT['muted']};"),
        "num": (f"fill: {DARK['soft']}; font-family: {MONO}; font-size: 11px;", f"fill: {LIGHT['soft']};"),
        "add": ("fill: #7fb88a;", "fill: #2f7a3e;"),
        "del": (f"fill: {DARK['accent']};", f"fill: {LIGHT['accent']};"),
        "merged": (f"fill: {DARK['text']};", f"fill: {LIGHT['text']};"),
        "merged-t": (f"fill: {DARK['bg']}; font-family: {MONO}; font-size: 9.5px; letter-spacing: .06em;", f"fill: {LIGHT['bg']};"),
        "review": (f"fill: none; stroke: {DARK['text']}; stroke-dasharray: 3 2;", f"stroke: {LIGHT['text']};"),
        "review-t": (f"fill: {DARK['text']}; font-family: {MONO}; font-size: 9.5px; letter-spacing: .06em;", f"fill: {LIGHT['text']};"),
        "rule": (f"stroke: {DARK['accent']};", f"stroke: {LIGHT['accent']};"),
    })
    for item in cfg.get("open_source", []):
        full, num = parse_pr(item["pr"])
        pr = gh(f"repos/{full}/pulls/{num}") or {}
        merged = bool(pr.get("merged")) or item.get("merged", False)
        closed = pr.get("state") == "closed" and not merged
        if closed:
            print(f"  - {full}#{num} was closed without merging, leaving it off", file=sys.stderr)
            continue
        stars = (pr.get("base", {}).get("repo") or {}).get("stargazers_count")
        org, name = full.split("/")
        status, cls = ("MERGED", "merged") if merged else ("IN REVIEW", "review")
        sw = w_mono(status, 9.5) + 16
        adds, dels = pr.get("additions"), pr.get("deletions")
        diff = (f'<tspan class="add">+{adds}</tspan> <tspan class="del">−{dels}</tspan>'
                if adds is not None else "")
        star_txt = f"★ {stars / 1000:.1f}k · " if stars and stars >= 1000 else (f"★ {stars} · " if stars else "")
        slug = f"{org}-{name}-{num}".lower()
        body = "\n".join([
            st,
            f'<rect width="{W}" height="{H}" rx="10" class="bg"/>',
            f'<line x1="0.5" y1="14" x2="0.5" y2="{H - 14}" class="rule" stroke-width="3"/>',
            f'<text x="24" y="29" class="org">{esc(org)} / <tspan class="repo">{esc(name)}</tspan></text>',
            f'<text x="24" y="50" class="desc">{esc(item["line"])}</text>',
            f'<rect x="{fmt(W - 22 - sw)}" y="15" width="{fmt(sw)}" height="18" rx="3" class="{cls}"/>',
            f'<text x="{fmt(W - 22 - sw / 2)}" y="27.5" text-anchor="middle" class="{cls}-t">{status}</text>',
            f'<text x="{W - 22}" y="51" text-anchor="end" class="num">{star_txt}#{num} · {diff} ↗</text>',
        ])
        alt = f"{status.title()} pull request to {full} (#{num}): {item['line']}"
        write(f"oss/{slug}.svg", svg(W, H, body, alt))
        out.append({"file": f"assets/oss/{slug}.svg", "url": f"https://github.com/{full}/pull/{num}",
                    "alt": alt, "merged": merged})
    return out


# ---------------------------------------------------------------------------
# plate 5: flagship cards
# ---------------------------------------------------------------------------
def render_flagships(cfg: dict) -> list[dict]:
    W, H = 380, 260
    st = style({
        "bg": fill("bg"),
        "meta": (f"fill: {DARK['muted']}; font-family: {MONO}; font-size: 11px;", f"fill: {LIGHT['muted']};"),
        "acc": fill("accent"),
        "title": (f"fill: {DARK['text']}; font-family: {SERIF}; font-size: 36px;", f"fill: {LIGHT['text']};"),
        "dek": (f"fill: {DARK['soft']}; font-family: {SERIF}; font-style: italic; font-size: 17px;", f"fill: {LIGHT['soft']};"),
        "rule": (f"stroke: {DARK['rule']};", f"stroke: {LIGHT['rule']};"),
        "fl": (f"fill: {DARK['muted']}; font-family: {MONO}; font-size: 11px;", f"fill: {LIGHT['muted']};"),
        "fv": (f"fill: {DARK['text']}; font-family: {SANS}; font-size: 13px;", f"fill: {LIGHT['text']};"),
        "link": (f"fill: {DARK['text']}; font-family: {MONO}; font-size: 12px;", f"fill: {LIGHT['text']};"),
    })
    out = []
    for i, f in enumerate(cfg.get("flagships", []), start=1):
        url = f.get("url") or f"https://github.com/{f['repo']}"
        label = f.get("link_label") or "github.com ↗"
        slug = re.sub(r"[^a-z0-9]+", "-", f["title"].lower()).strip("-")
        facts = "".join(
            f'<text x="24" y="{170 + j * 23}" class="fl">{esc(k)}</text>'
            f'<text x="96" y="{170 + j * 23}" class="fv">{esc(v)}</text>' for j, (k, v) in enumerate(f["facts"]))
        body = "\n".join([
            st,
            f'<rect width="{W}" height="{H}" rx="14" class="bg"/>',
            f'<circle cx="27" cy="30" r="3" class="acc"/>',
            f'<text x="37" y="34" class="meta">{esc(f["tag"])}</text>',
            f'<text x="{W - 24}" y="34" text-anchor="end" class="meta">{i:02d}</text>',
            f'<text x="24" y="92" class="title">{esc(f["title"])}</text>',
            f'<text x="24" y="120" class="dek">{esc(f["dek"])}</text>',
            f'<line x1="24" y1="142" x2="{W - 24}" y2="142" class="rule"/>',
            facts,
            f'<text x="{W - 24}" y="240" text-anchor="end" class="link">{esc(label)}</text>',
        ])
        alt = f'{f["title"]}: {f["dek"]} ' + ", ".join(f"{k} {v}" for k, v in f["facts"]) + f'. {f["tag"]}.'
        write(f"flagship-{slug}.svg", svg(W, H, body, alt))
        out.append({"file": f"assets/flagship-{slug}.svg", "url": url, "alt": alt})
    return out


# ---------------------------------------------------------------------------
# plate 6: one row per repo
# ---------------------------------------------------------------------------
def render_rows(cfg: dict) -> list[dict]:
    W, H = 760, 60
    st = style({
        "bg": fill("bg"),
        "title": (f"fill: {DARK['text']}; font-family: {SERIF}; font-size: 19px;", f"fill: {LIGHT['text']};"),
        "desc": (f"fill: {DARK['muted']}; font-family: {SANS}; font-size: 12.5px;", f"fill: {LIGHT['muted']};"),
        "lang": (f"fill: {DARK['soft']}; font-family: {MONO}; font-size: 11px;", f"fill: {LIGHT['soft']};"),
        "age": (f"fill: {DARK['muted']}; font-family: {MONO}; font-size: 11px;", f"fill: {LIGHT['muted']};"),
        "chip": (f"fill: none; stroke: {DARK['faint']};", f"stroke: {LIGHT['faint']};"),
        "chip-t": (f"fill: {DARK['soft']}; font-family: {MONO}; font-size: 9.5px;", f"fill: {LIGHT['soft']};"),
    })
    groups = []
    for g in cfg.get("groups", []):
        rows = []
        for r in g["repos"]:
            info = repo_info(r["repo"])
            lang = info.get("language") or r.get("language") or ""
            lic = (info.get("license") or {}).get("spdx_id")
            if lic and lic != "NOASSERTION":
                lang = f"{lang} · {lic}" if lang else lic
            when = age(info.get("pushed_at"))

            chips = []
            cx = min(640, W - 20 - max(w_mono(lang, 11), w_mono(when + " ↗", 11)) - 18)
            for t in reversed(r.get("tags", [])):
                tw = w_mono(t, 9.5) + 14
                cx -= tw
                chips.append(f'<rect x="{fmt(cx)}" y="21" width="{fmt(tw)}" height="18" rx="3" class="chip"/>'
                             f'<text x="{fmt(cx + tw / 2)}" y="33.5" text-anchor="middle" class="chip-t">{esc(t)}</text>')
                cx -= 5
            max_chars = int((cx - 40) / (12.5 * 0.5))
            desc = r["line"] if len(r["line"]) <= max_chars else r["line"][: max_chars - 1].rstrip() + "…"

            slug = re.sub(r"[^a-z0-9]+", "-", r["title"].lower()).strip("-")
            body = "\n".join([
                st,
                f'<rect width="{W}" height="{H}" rx="10" class="bg"/>',
                f'<text x="22" y="27" class="title">{esc(r["title"])}</text>',
                f'<text x="22" y="46" class="desc">{esc(desc)}</text>',
                "".join(chips),
                f'<text x="{W - 20}" y="27" text-anchor="end" class="lang">{esc(lang)}</text>',
                f'<text x="{W - 20}" y="46" text-anchor="end" class="age">{esc(when)} ↗</text>',
            ])
            alt = f'{r["title"]}: {r["line"]} {lang}.'
            write(f"rows/{slug}.svg", svg(W, H, body, alt))
            rows.append({"file": f"assets/rows/{slug}.svg", "url": f"https://github.com/{r['repo']}", "alt": alt})
        groups.append({"name": g["name"], "rows": rows})
    return groups


# ---------------------------------------------------------------------------
# plate 7: activity in numbers and charts
# ---------------------------------------------------------------------------
def nice_step(v: float) -> int:
    if v <= 0:
        return 1
    mag = 10 ** math.floor(math.log10(v))
    for m in (1, 2, 5, 10):
        if v <= m * mag:
            return int(m * mag) or 1
    return int(10 * mag)


def bar_up(x: float, base: float, w: float, h: float, r: float = 4) -> str:
    """Vertical bar anchored to the baseline, rounded only at the data end."""
    if h <= 0:
        return ""
    r = min(r, h, w / 2)
    t = base - h
    return (f'M{fmt(x)},{fmt(base)} V{fmt(t + r)} Q{fmt(x)},{fmt(t)} {fmt(x + r)},{fmt(t)} '
            f'H{fmt(x + w - r)} Q{fmt(x + w)},{fmt(t)} {fmt(x + w)},{fmt(t + r)} V{fmt(base)} Z')


def bar_right(x: float, y: float, w: float, h: float, r: float = 4) -> str:
    if w <= 0:
        return ""
    r = min(r, w, h / 2)
    e = x + w
    return (f'M{fmt(x)},{fmt(y)} H{fmt(e - r)} Q{fmt(e)},{fmt(y)} {fmt(e)},{fmt(y + r)} '
            f'V{fmt(y + h - r)} Q{fmt(e)},{fmt(y + h)} {fmt(e - r)},{fmt(y + h)} H{fmt(x)} Z')


CHART_STYLE = {
    "bg": fill("bg"),
    "title": (f"fill: {DARK['text']}; font-family: {SERIF}; font-size: 18px;", f"fill: {LIGHT['text']};"),
    "meta": (f"fill: {DARK['muted']}; font-family: {MONO}; font-size: 11px;", f"fill: {LIGHT['muted']};"),
    "kpi": (f"fill: {DARK['text']}; font-family: {SERIF}; font-size: 30px;", f"fill: {LIGHT['text']};"),
    "kpi-l": (f"fill: {DARK['muted']}; font-family: {MONO}; font-size: 10px;", f"fill: {LIGHT['muted']};"),
    "sub": (f"fill: {DARK['soft']}; font-family: {MONO}; font-size: 10.5px;", f"fill: {LIGHT['soft']};"),
    "tick": (f"fill: {DARK['muted']}; font-family: {MONO}; font-size: 9.5px;", f"fill: {LIGHT['muted']};"),
    "val": (f"fill: {DARK['text']}; font-family: {MONO}; font-size: 10px;", f"fill: {LIGHT['text']};"),
    "lab": (f"fill: {DARK['text']}; font-family: {SANS}; font-size: 12px;", f"fill: {LIGHT['text']};"),
    "grid": (f"stroke: {DARK['rule']};", f"stroke: {LIGHT['rule']};"),
    "rule": (f"stroke: {DARK['rule']};", f"stroke: {LIGHT['rule']};"),
    "bar": fill("accent"),
    "track": (f"fill: {DARK['raise_']};", f"fill: {LIGHT['raise_']};"),
}


def streaks(days: list[dict]) -> tuple[int, int]:
    longest = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] else 0
        longest = max(longest, run)
    current = 0
    tail = list(days)
    if tail and not tail[-1]["contributionCount"]:
        tail.pop()  # today can still be empty without breaking the streak
    for d in reversed(tail):
        if not d["contributionCount"]:
            break
        current += 1
    return longest, current


def column_chart(x0: float, x1: float, top: float, base: float, labels: list[str],
                 values: list[int], highlight: set[int]) -> list[str]:
    out = []
    peak = max(values, default=0)
    step = nice_step(peak / 2) if peak else 1
    ymax = max(step * 2, step * math.ceil(peak / step))
    plot_x = x0 + 26
    for t in range(0, ymax + 1, step):
        y = base - (base - top) * t / ymax
        out.append(f'<line x1="{fmt(plot_x)}" y1="{fmt(y)}" x2="{fmt(x1)}" y2="{fmt(y)}" class="grid"/>')
        out.append(f'<text x="{fmt(plot_x - 6)}" y="{fmt(y + 3)}" text-anchor="end" class="tick">{t}</text>')
    slot = (x1 - plot_x) / max(1, len(values))
    bw = max(4, min(slot - 2, slot * 0.62))
    for i, (lab, v) in enumerate(zip(labels, values)):
        x = plot_x + i * slot + (slot - bw) / 2
        h = (base - top) * v / ymax
        if v:
            out.append(f'<path d="{bar_up(x, base, bw, h)}" class="bar"><title>{esc(lab)}: {v}</title></path>')
        out.append(f'<text x="{fmt(x + bw / 2)}" y="{fmt(base + 15)}" text-anchor="middle" class="tick">{esc(lab)}</text>')
        if i in highlight and v:
            out.append(f'<text x="{fmt(x + bw / 2)}" y="{fmt(base - h - 6)}" text-anchor="middle" class="val">{v}</text>')
    return out


def render_stats(coll: dict) -> dict:
    cal = coll["contributionCalendar"]
    days = sorted((d for w in cal["weeks"] for d in w["contributionDays"]), key=lambda d: d["date"])
    longest, current = streaks(days)
    active = sum(1 for d in days if d["contributionCount"])

    months: dict[str, int] = {}
    weekday = [0] * 7
    for d in days:
        day = dt.date.fromisoformat(d["date"])
        months[day.strftime("%Y-%m")] = months.get(day.strftime("%Y-%m"), 0) + d["contributionCount"]
        weekday[(day.weekday() + 1) % 7] += d["contributionCount"]
    keys = sorted(months)[-12:]
    m_vals = [months[k] for k in keys]
    m_labs = [dt.date.fromisoformat(k + "-01").strftime("%b").lower()[:3] for k in keys]

    W, H = 760, 352
    best = max(days, key=lambda d: d["contributionCount"], default={"contributionCount": 0})
    kinds = [(coll["totalCommitContributions"], "commits"),
             (coll["totalPullRequestContributions"], "pull requests"),
             (coll["totalPullRequestReviewContributions"], "reviews"),
             (coll["totalIssueContributions"], "issues")]
    kpis = [(f"{v:,}", lab) for v, lab in kinds if v]  # a zero tile says nothing
    kpis += [(f"{longest} d", "longest streak"), (f"{active}", "active days"),
             (f'{best["contributionCount"]}', "best day")]
    kpis = kpis[:6]
    tw = (W - 68) / len(kpis)
    parts = [style(CHART_STYLE), f'<rect width="{W}" height="{H}" rx="12" class="bg"/>',
             f'<text x="34" y="36" class="title">The year in numbers</text>',
             f'<text x="{W - 34}" y="36" text-anchor="end" class="meta">current streak {current} d</text>']
    for i, (v, lab) in enumerate(kpis):
        x = 34 + i * tw
        if i:
            parts.append(f'<line x1="{fmt(x - 12)}" y1="62" x2="{fmt(x - 12)}" y2="112" class="rule"/>')
        parts.append(f'<text x="{fmt(x)}" y="94" class="kpi">{esc(v)}</text>')
        parts.append(f'<text x="{fmt(x)}" y="112" class="kpi-l">{esc(lab)}</text>')
    parts.append(f'<line x1="34" y1="134" x2="{W - 34}" y2="134" class="rule"/>')

    top, base = 184, 312
    peak_m = max(range(len(m_vals)), key=lambda i: m_vals[i]) if m_vals else 0
    parts.append('<text x="34" y="160" class="sub">contributions per month</text>')
    parts += column_chart(34, 500, top, base, m_labs, m_vals, {peak_m, len(m_vals) - 1})
    peak_w = max(range(7), key=lambda i: weekday[i])
    parts.append('<text x="540" y="160" class="sub">by day of week</text>')
    parts += column_chart(540, W - 34, top, base, list("smtwtfs"), weekday, {peak_w})

    label = (f"Contribution stats for the last year: " + ", ".join(f"{v} {l}" for v, l in kpis)
             + f". Busiest month {m_labs[peak_m] if m_labs else ''}.")
    write("activity/stats.svg", svg(W, H, "\n".join(parts), label))
    return {"commits": coll["totalCommitContributions"]}


def public_languages(owner: str) -> list[tuple[str, int]]:
    repos = gh(f"users/{owner}/repos?per_page=100&type=owner") or []
    totals: dict[str, int] = {}
    for r in repos:
        if r.get("fork") or r.get("private"):
            continue
        for lang, n in (gh(f"repos/{r['full_name']}/languages") or {}).items():
            totals[lang] = totals.get(lang, 0) + n
    return sorted(totals.items(), key=lambda kv: -kv[1])


def hbar_column(x0: float, x1: float, y0: float, title: str, rows: list[tuple[str, int, str]]) -> list[str]:
    out = [f'<text x="{fmt(x0)}" y="{fmt(y0)}" class="sub">{esc(title)}</text>']
    label_w, val_w = 132, 46
    bx, bmax = x0 + label_w, (x1 - x0) - label_w - val_w
    peak = max((v for _, v, _ in rows), default=1) or 1
    for i, (lab, v, shown) in enumerate(rows):
        y = y0 + 22 + i * 28
        if len(lab) > 17:
            lab = lab[:16] + "…"
        out.append(f'<text x="{fmt(x0)}" y="{fmt(y + 9)}" class="lab">{esc(lab)}</text>')
        out.append(f'<path d="{bar_right(bx, y, bmax, 10)}" class="track"/>')
        out.append(f'<path d="{bar_right(bx, y, max(3, bmax * v / peak), 10)}" class="bar"><title>{esc(lab)}: {esc(shown)}</title></path>')
        out.append(f'<text x="{fmt(x1)}" y="{fmt(y + 9)}" text-anchor="end" class="val">{esc(shown)}</text>')
    return out


def render_mix(cfg: dict, coll: dict) -> None:
    owner = cfg["owner"]
    skip = {owner.lower(), *(r.lower() for r in cfg.get("activity_skip", []))}
    repos = []
    for item in coll.get("commitContributionsByRepository", []):
        rep = item["repository"]
        if rep["isPrivate"]:
            continue  # private work never appears on the public page
        if rep["nameWithOwner"].split("/", 1)[1].lower() in skip:
            continue
        name = rep["nameWithOwner"]
        short = name.split("/", 1)[1]  # the plate says these are repos; the owner adds noise
        repos.append((short, item["contributions"]["totalCount"], str(item["contributions"]["totalCount"])))
    repos = repos[:6]

    langs = public_languages(owner)
    total = sum(n for _, n in langs) or 1
    top = langs[:5]
    rest = sum(n for _, n in langs[5:])
    lang_rows = [(l, n, f"{100 * n / total:.0f}%") for l, n in top]
    if rest:
        lang_rows.append(("Other", rest, f"{100 * rest / total:.0f}%"))

    n = max(len(repos), len(lang_rows), 1)
    W, H = 760, 72 + n * 28 + 8
    parts = [style(CHART_STYLE), f'<rect width="{W}" height="{H}" rx="12" class="bg"/>',
             f'<text x="34" y="36" class="title">Where the work went</text>',
             f'<text x="{W - 34}" y="36" text-anchor="end" class="meta">public repos only</text>']
    parts += hbar_column(34, 360, 66, "commits by repo, last year", repos)
    parts += hbar_column(400, W - 34, 66, "languages by code size", lang_rows)
    label = ("Where the work went. Commits by repo: " + ", ".join(f"{a} {c}" for a, _, c in repos)
             + ". Languages: " + ", ".join(f"{a} {c}" for a, _, c in lang_rows) + ".")
    write("activity/mix.svg", svg(W, H, "\n".join(parts), label))


# ---------------------------------------------------------------------------
# plate 8: headers, lede, stack, links, colophon
# ---------------------------------------------------------------------------
TEXT_STYLE = {
    "bg": fill("bg"),
    "num": (f"fill: {DARK['accent']}; font-family: {MONO}; font-size: 12px;", f"fill: {LIGHT['accent']};"),
    "h": (f"fill: {DARK['text']}; font-family: {SERIF}; font-size: 26px;", f"fill: {LIGHT['text']};"),
    "meta": (f"fill: {DARK['muted']}; font-family: {MONO}; font-size: 11px;", f"fill: {LIGHT['muted']};"),
    "sh": (f"fill: {DARK['soft']}; font-family: {MONO}; font-size: 11px; letter-spacing: .12em;", f"fill: {LIGHT['soft']};"),
    "acc": fill("accent"),
    "accl": (f"stroke: {DARK['accent']};", f"stroke: {LIGHT['accent']};"),
    "lede": (f"fill: {DARK['soft']}; font-family: {SERIF}; font-style: italic; font-size: 18px;", f"fill: {LIGHT['soft']};"),
    "pill": (f"fill: none; stroke: {DARK['faint']};", f"stroke: {LIGHT['faint']};"),
    "pill-t": (f"fill: {DARK['text']}; font-family: {MONO}; font-size: 12px;", f"fill: {LIGHT['text']};"),
    "link": (f"fill: {DARK['text']}; font-family: {MONO}; font-size: 12.5px;", f"fill: {LIGHT['text']};"),
}


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def render_header(num: int, title: str, meta: str = "") -> str:
    W, H = 760, 60
    body = "\n".join([
        style(TEXT_STYLE), f'<rect width="{W}" height="{H}" rx="10" class="bg"/>',
        f'<text x="24" y="37" class="num">{num:02d}</text>',
        f'<line x1="50" y1="18" x2="50" y2="42" class="accl"/>',
        f'<text x="64" y="39" class="h">{esc(title)}</text>',
        f'<text x="{W - 24}" y="36" text-anchor="end" class="meta">{esc(meta)}</text>' if meta else "",
    ])
    name = f"head/{num:02d}-{slugify(title)}.svg"
    write(name, svg(W, H, body, f"{title}. {meta}".strip(". ")))
    return f"assets/{name}"


def render_subhead(text: str) -> str:
    W, H = 760, 34
    body = "\n".join([
        style(TEXT_STYLE), f'<rect width="{W}" height="{H}" rx="8" class="bg"/>',
        f'<rect x="22" y="16" width="12" height="2" class="acc"/>',
        f'<text x="44" y="21.5" class="sh">{esc(text.upper())}</text>',
    ])
    name = f"head/sub-{slugify(text)}.svg"
    write(name, svg(W, H, body, text))
    return f"assets/{name}"


def wrap(text: str, max_px: float, size: float) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        cand = f"{cur} {word}".strip()
        if w_serif(cand, size) > max_px and cur:
            lines.append(cur)
            cur = word
        else:
            cur = cand
    return lines + ([cur] if cur else [])


def render_lede(text: str) -> str:
    W = 760
    lines = wrap(text, W - 72, 18 * 0.95)
    H = 32 + len(lines) * 27
    body = [style(TEXT_STYLE), f'<rect width="{W}" height="{H}" rx="12" class="bg"/>',
            f'<line x1="24" y1="22" x2="24" y2="{H - 22}" class="accl" stroke-width="2"/>']
    for i, ln in enumerate(lines):
        body.append(f'<text x="40" y="{36 + i * 27}" class="lede">{esc(ln)}</text>')
    write("lede.svg", svg(W, H, "\n".join(body), text))
    return "assets/lede.svg"


def render_stack(items: list[str]) -> str:
    W, PAD, PH, GAP = 760, 24, 28, 8
    x, y, pills = PAD, PAD, []
    for t in items:
        pw = w_mono(t, 12) + 26
        if x + pw > W - PAD:
            x, y = PAD, y + PH + GAP
        pills.append(f'<rect x="{fmt(x)}" y="{y}" width="{fmt(pw)}" height="{PH}" rx="14" class="pill"/>'
                     f'<text x="{fmt(x + pw / 2)}" y="{y + 18}" text-anchor="middle" class="pill-t">{esc(t)}</text>')
        x += pw + GAP
    H = y + PH + PAD
    body = "\n".join([style(TEXT_STYLE), f'<rect width="{W}" height="{H}" rx="12" class="bg"/>', *pills])
    write("stack.svg", svg(W, H, body, "Tools: " + ", ".join(items)))
    return "assets/stack.svg"


def render_link(text: str) -> tuple[str, int]:
    W, H = int(w_mono(text + " ↗", 12.5) + 52), 40
    body = "\n".join([
        style(TEXT_STYLE), f'<rect width="{W}" height="{H}" rx="20" class="bg"/>',
        f'<circle cx="22" cy="20" r="3.5" class="acc"/>',
        f'<text x="34" y="24.5" class="link">{esc(text)} ↗</text>',
    ])
    name = f"links/{slugify(text)}.svg"
    write(name, svg(W, H, body, text))
    return f"assets/{name}", W


def render_colophon(text: str) -> str:
    W, H = 760, 44
    body = "\n".join([style(TEXT_STYLE), f'<rect width="{W}" height="{H}" rx="10" class="bg"/>',
                      f'<text x="{W // 2}" y="27" text-anchor="middle" class="meta">{esc(text)}</text>'])
    write("colophon.svg", svg(W, H, body, text))
    return "assets/colophon.svg"


# ---------------------------------------------------------------------------
# README
# ---------------------------------------------------------------------------
def img(file: str, alt: str, width: str = "100%") -> str:
    return f'<img src="{file}" width="{width}" alt="{esc(alt)}">'


def render_readme(cfg, oss, flags, groups, activity_total: int | None) -> None:
    hero = cfg["hero"]
    merged = sum(1 for o in oss if o["merged"])
    stack = [s.strip() for s in cfg["stack"].split("·") if s.strip()]
    n = 0

    def head(title, meta=""):
        nonlocal n
        n += 1
        return [img(render_header(n, title, meta), f"{title}. {meta}".strip(". ")), ""]

    def a_img(url, file, alt, width="100%"):
        return f'<a href="{url}">{img(file, alt, width)}</a>'

    act_meta = f"{activity_total:,} contributions · last 12 months" if activity_total is not None else "last 12 months"
    lines = [
        "<!-- Built by scripts/build.py from profile.yml. Edit those, not this file. -->",
        "",
        img("assets/hero.svg", f'{hero["first"]} {hero["last"]}. {hero["tagline"]} {hero["subline"]}'),
        "",
        img("assets/card.svg", "A card answering one question for each audience: hiring, hackathons, builders."),
        "",
        img(render_lede(cfg["intro"].strip()), cfg["intro"].strip()),
        "",
        *head("Activity", act_meta),
        img("assets/contributions.svg", "GitHub contribution calendar for the last year."),
        "",
        img("assets/activity/stats.svg", "Contribution stats: totals by type, streaks, per month and by weekday."),
        "",
        img("assets/activity/mix.svg", "Where the work went: commits by repo and languages by code size."),
        "",
        *head("Open source", f"{merged} merged · {len(oss) - merged} in review · checked nightly"),
    ]
    lines += [a_img(o["url"], o["file"], o["alt"]) + "<br>" for o in oss]
    lines += ["", *head("Flagships", f"{len(flags)} projects"), '<p align="center">']
    lines += [f'  {a_img(f["url"], f["file"], f["alt"], "49%")}' for f in flags]
    lines += ["</p>", "", *head("Work", "one row per repo")]
    for g in groups:
        lines.append(img(render_subhead(g["name"]), g["name"]) + "<br>")
        lines += [a_img(r["url"], r["file"], r["alt"]) + "<br>" for r in g["rows"]]
        lines.append("")
    lines += [*head("Set in", f"{len(stack)} tools"), img(render_stack(stack), "Tools: " + ", ".join(stack)), ""]
    lines += head("Correspondence")
    pills = []
    for text, url in cfg["links"]:
        file, w = render_link(text)
        pills.append(f'<a href="{url}"><img src="{file}" width="{w}" alt="{esc(text)}"></a>')
    lines += ["<p>" + " ".join(pills) + "</p>", ""]
    lines += [img(render_colophon("Plates are hand-rolled SVG, rebuilt nightly by GitHub Actions from profile.yml."),
                  "Colophon: plates are SVG, rebuilt nightly by GitHub Actions."), ""]
    (ROOT / "README.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    cfg = yaml.safe_load((ROOT / "profile.yml").read_text(encoding="utf-8"))
    print("hero"); render_hero(cfg)
    print("card"); render_card(cfg)
    print("activity")
    coll = fetch_activity(cfg)
    total = None
    if coll:
        render_contributions(coll)
        render_stats(coll)
        render_mix(cfg, coll)
        total = coll["contributionCalendar"]["totalContributions"]
    print("open source"); oss = render_oss(cfg)
    print("flagships"); flags = render_flagships(cfg)
    print("rows"); groups = render_rows(cfg)
    render_readme(cfg, oss, flags, groups, total)
    print("README.md written")


if __name__ == "__main__":
    main()
