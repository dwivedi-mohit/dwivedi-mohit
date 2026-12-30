#!/usr/bin/env python3
"""Self-contained builder for Mohit Dwivedi's seamless GitHub profile poster.

Fetches live GitHub REST API data + contribution calendar and renders the full
glowing solid-white editorial poster (2400px wide) to asset/profile-full.png
using headless Chromium via Playwright.
"""

from __future__ import annotations

import base64
import datetime as dt
import html
import json
import os
import urllib.request
from collections import Counter
from pathlib import Path

from playwright.sync_api import sync_playwright

USERNAME = os.environ.get("GITHUB_PROFILE_USER", "dwivedi-mohit")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
ROOT = Path(__file__).resolve().parents[1]
ASSET_DIR = ROOT / "asset"
ICON_DIR = ASSET_DIR / "icons"
OUT_PNG = ASSET_DIR / "profile-full.png"

BG = "#ffffff"
SURFACE = "#f6f5f4"
CARD = "#ffffff"
INK = "#111214"
MUTED = "#55524d"
DIM = "#8a857d"
RULE = "rgba(17, 18, 20, 0.08)"
ACCENT = "#ff3b1f"

FONTS = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link href="https://fonts.googleapis.com/css2?'
    'family=Archivo+Black&family=Instrument+Serif:ital@0;1&'
    'family=JetBrains+Mono:wght@400;500;600&family=Space+Grotesk:wght@400;500;600;700&display=swap" rel="stylesheet">'
)

LANG_COLORS = {
    "Python": "#d9381e",
    "TypeScript": "#1d4ed8",
    "HTML": "#be185d",
    "JavaScript": "#a16207",
    "Shell": "#15803d",
    "CSS": "#7e22ce",
}
LANG_ICONS = {
    "Python": "python",
    "TypeScript": "typescript",
    "HTML": "html5",
    "JavaScript": "javascript",
    "Shell": "bash",
    "CSS": "css3",
}


def b64(path: Path, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def icon(name: str) -> str:
    return b64(ICON_DIR / f"{name}.svg", "image/svg+xml")


def api_get(url: str):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-builder",
    }
    if TOKEN and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_data() -> dict:
    user = api_get(f"https://api.github.com/users/{USERNAME}")
    repos = api_get(f"https://api.github.com/users/{USERNAME}/repos?per_page=100&sort=pushed")
    own = [r for r in repos if not r.get("fork")]
    stars = sum(int(r.get("stargazers_count") or 0) for r in own)

    repo_map = {r.get("name", ""): r for r in own}

    lc: Counter[str] = Counter()
    for r in own:
        if r.get("language"):
            lc[r["language"]] += 1
    top_langs = lc.most_common(6)
    total_lang = sum(c for _, c in top_langs) or 1

    ignore = {USERNAME, "https-cvvfather.top-", "jailbreaks", "FREE-PC", "c", "md", "e-comm", "occur", "bhbn"}
    recent = []
    for r in own:
        name = r.get("name", "")
        if name in ignore:
            continue
        desc = (r.get("description") or "").strip()
        lang = r.get("language") or "docs"
        recent.append({
            "name": name,
            "lang": lang,
            "stars": int(r.get("stargazers_count") or 0),
            "desc": desc if desc else (f"public {lang} repository" if lang != "docs" else "public repository"),
            "pushed": (r.get("pushed_at") or "")[:10],
        })
        if len(recent) >= 5:
            break

    try:
        contrib = api_get(f"https://github-contributions-api.jogruber.de/v4/{USERNAME}?y=last")
        days = contrib.get("contributions", [])
        total_contrib = contrib.get("total", {}).get("lastYear", 0)
    except Exception:
        days, total_contrib = [], 0

    return {
        "public_repos": int(user.get("public_repos") or len(repos)),
        "own_repos": len(own),
        "stars": stars,
        "followers": int(user.get("followers") or 0),
        "following": int(user.get("following") or 0),
        "langs": [(l, c, c / total_lang) for l, c in top_langs],
        "recent": recent,
        "repo_map": repo_map,
        "days": days,
        "total_contrib": total_contrib,
        "year": dt.datetime.now(dt.timezone.utc).strftime("%Y"),
    }


def build_html(data: dict) -> str:
    av = b64(ASSET_DIR / "avatar.png", "image/png")

    # Hero bottom stack icons
    hero_strip = "".join(
        f'<img class="strip-icon" src="{icon(k)}" />'
        for k in ("python", "typescript", "react", "sap", "claude", "blender", "premierepro", "aftereffects", "docker", "aws", "github")
    )

    # Nav bar items
    nav_items = [
        ("web", "mohitdwivedi.in", "Website"),
        ("instagram", "@shippedbymohit", "Instagram"),
        ("linkedin", "dwivedi-mohit", "LinkedIn"),
        ("gmail", "Email Me", "Gmail"),
        ("github", "dwivedi-mohit", "GitHub"),
    ]
    nav_html = "".join(
        f'<div class="ntile"><img src="{icon(k)}" /><div><b>{l}</b><span>{s}</span></div></div>'
        for k, l, s in nav_items
    )

    # Stats cells
    stat_items = [
        ("PUBLIC REPOS", f'{data["public_repos"]:02d}', "visible on GitHub"),
        ("ORIGINAL BUILDS", f'{data["own_repos"]:02d}', "excluding forks"),
        ("STARS EARNED", f'{data["stars"]:02d}', "across owned repos"),
        ("FOLLOWERS", f'{data["followers"]:02d}', f'following {data["following"]}'),
    ]
    stats_html = "".join(
        f'<div class="cell"><div class="lbl">{l}</div><div class="val">{v}</div><div class="sub">{s}</div></div>'
        for l, v, s in stat_items
    )

    # Heatmap
    palette = ["#f1efee", "#ffcdc2", "#ff876b", "#ff3b1f", "#9e1400"]
    days = data["days"][-371:] if data["days"] else []
    hm_cells = "".join(
        f'<span style="background:{palette[min(4, max(0, int(d.get("level") or 0)))]}"></span>'
        for d in days
    )
    contrib_lbl = f'{data["total_contrib"]:,} CONTRIBUTIONS IN THE LAST YEAR' if data["total_contrib"] else "CONTRIBUTION CALENDAR"

    # Language bar
    segs, legend = "", ""
    for lang, count, ratio in data["langs"]:
        color = LANG_COLORS.get(lang, DIM)
        pct = ratio * 100
        ic = LANG_ICONS.get(lang)
        ic_html = f'<img src="{icon(ic)}" class="lic" />' if ic else f'<span class="sw" style="background:{color}"></span>'
        segs += f'<div class="seg" style="width:{pct:.2f}%;background:{color}"></div>'
        legend += f'<div class="leg">{ic_html}<b>{html.escape(lang)}</b> {round(pct)}% <i>({count})</i></div>'

    # Selected work cards (live star/fork counts!)
    rm = data["repo_map"]
    def stars_meta(repo_name: str, fallback: str) -> str:
        r = rm.get(repo_name)
        if not r:
            return fallback
        s = int(r.get("stargazers_count") or 0)
        f = int(r.get("forks_count") or 0)
        parts = []
        if s > 0:
            parts.append(f"★ {s}")
        if f > 0:
            parts.append(f"{f} FORK" if f == 1 else f"{f} FORKS")
        return "  ·  ".join(parts) if parts else fallback

    works = [
        ("01", "hackerrank-all-questions", "python", "PYTHON · ARCHIVE", stars_meta("hackerrank-all-questions", "ARCHIVE"),
         "Complete offline archive of 3,401 HackerRank coding problems across 13 domains in clean Markdown."),
        ("02", "stockandinventory", "python", "PYTHON · SYSTEM", stars_meta("stockandinventory", "PYTHON"),
         "Stock and inventory management application built in Python."),
        ("03", "promtwars", "typescript", "TYPESCRIPT · WEB", stars_meta("promtwars", "WEB APP"),
         "Interactive prompt-focused web app built with TypeScript."),
        ("04", "aws-script", "aws", "SHELL · CLOUD", stars_meta("aws-script", "AUTOMATION"),
         "Automation shell scripts for repeatable AWS infrastructure workflows."),
        ("05", "zieork", "typescript", "TYPESCRIPT · APP", stars_meta("zieork", "WEB APP"),
         "TypeScript web application paired with the zieork-data repository."),
        ("06", "zami-app-releases", "android", "ANDROID · RELEASES", "PUBLIC APK",
         "Public APK distribution channel for Zami.tv application updates."),
    ]
    works_html = "".join(
        f'''<div class="wcard">
          <div class="wtop"><span class="idx">NO. {num}</span><span class="open">VIEW ↗</span></div>
          <div class="wtrow"><img src="{icon(ic)}" /><div class="wtitle">{html.escape(repo)}</div></div>
          <div class="wdesc">{html.escape(desc)}</div>
          <div class="wfoot"><span class="tag">{html.escape(lang)}</span><span>{html.escape(meta)}</span></div>
        </div>'''
        for num, repo, ic, lang, meta, desc in works
    )

    # Toolkit
    groups = [
        ("01", "LANGUAGES & ERP", [("python", "Python"), ("typescript", "TypeScript"), ("javascript", "JavaScript"), ("bash", "Bash"), ("sap", "SAP ABAP"), ("html5", "HTML5")]),
        ("02", "WEB & APIS", [("react", "React"), ("nextjs", "Next.js"), ("nodejs", "Node.js"), ("fastapi", "FastAPI"), ("express", "Express"), ("tailwindcss", "Tailwind")]),
        ("03", "INFRA & RE", [("docker", "Docker"), ("aws", "AWS"), ("postgresql", "PostgreSQL"), ("mongodb", "MongoDB"), ("wireshark", "Wireshark"), ("reveng", "Rev. Eng.")]),
        ("04", "AI, 3D & MOTION", [("claude", "Claude"), ("openai", "OpenAI"), ("blender", "Blender"), ("premierepro", "Premiere"), ("aftereffects", "After FX"), ("vscode", "VS Code")]),
    ]
    tcards = "".join(
        f'<div class="tcard"><div class="thead"><span class="tnum">{num}</span><span class="ttitle">{title}</span></div>'
        f'<div class="tchips">' + "".join(f'<div class="tchip"><img src="{icon(k)}" /><span>{lbl}</span></div>' for k, lbl in items) + '</div></div>'
        for num, title, items in groups
    )
    daily_html = "".join(
        f'<span class="ditem"><img src="{icon(k)}" />{lbl}</span>'
        for k, lbl in [("git", "Git"), ("github", "GitHub Actions"), ("linux", "Linux"), ("postman", "Postman"), ("css3", "CSS3"), ("android", "Android")]
    )

    # Recent push log
    prows = ""
    for i, item in enumerate(data["recent"][:5]):
        color = LANG_COLORS.get(item["lang"], DIM)
        stars = f'★ {item["stars"]}' if item["stars"] else "—"
        bdr = f"border-top: 1px solid {RULE};" if i > 0 else ""
        prows += (
            f'<div class="prow" style="{bdr}">'
            f'<span class="pdot" style="background:{color}"></span>'
            f'<span class="prepo">{html.escape(item["name"])}</span>'
            f'<span class="pdesc">{html.escape(item["desc"][:58])}</span>'
            f'<span class="plang" style="color:{color}">{html.escape(item["lang"])}</span>'
            f'<span class="pstars">{stars}</span>'
            f'<span class="pdate">{item["pushed"]}</span>'
            f'</div>'
        )

    # Hackathons
    hackathons = [
        ("TrustProof", "python", "Python", "Verification & trust prototype"),
        ("nf-querygpt", "python", "Python", "LLM query interface experiment"),
        ("agentathon-by-mohit-dwivedi", "typescript", "TypeScript", "Agent hackathon build"),
        ("8x-hackathon", "typescript", "TypeScript", "Hackathon web build"),
        ("swytchcode-hackathon-build-by-mohit", "python", "Python", "Swytchcode hackathon entry"),
        ("trae-hackathon", "python", "Python", "Trae hackathon submission"),
        ("HK-GOA", "python", "Python", "Hackathon project"),
    ]
    hrows = ""
    for i, (name, ic, lang, focus) in enumerate(hackathons):
        bdr = f"border-top: 1px solid {RULE};" if i > 0 else ""
        color = "#ff3b1f" if lang == "Python" else "#1d4ed8"
        hrows += (
            f'<div class="hrow" style="{bdr}">'
            f'<span class="hnum">{i+1:02d}</span>'
            f'<span class="hname"><img src="{icon(ic)}" />{html.escape(name)}</span>'
            f'<span class="hfocus">{html.escape(focus)}</span>'
            f'<span class="hlang" style="color:{color}">{lang}</span>'
            f'</div>'
        )

    contacts = [
        ("instagram", "@shippedbymohit", "Instagram"),
        ("linkedin", "dwivedi-mohit", "LinkedIn"),
        ("gmail", "dwivedimohit461@gmail.com", "Gmail"),
        ("web", "mohitdwivedi.in", "Website"),
        ("github", "dwivedi-mohit", "GitHub"),
    ]
    contact_html = "".join(
        f'<div class="ctile"><img src="{icon(k)}" /><div><b>{l}</b><span>{s}</span></div></div>'
        for k, l, s in contacts
    )

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8" />{FONTS}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1200px; background: {BG}; color: {INK}; font-family: 'Space Grotesk', sans-serif; }}
  .page {{ position: relative; width: 1200px; background: {BG}; overflow: hidden; }}

  /* Hero */
  .hero {{ position: relative; width: 1200px; height: 620px; overflow: hidden; background: {BG}; }}
  .glow-main {{ position: absolute; top: 55px; left: 50%; transform: translateX(-46%); width: 640px; height: 500px; border-radius: 50%; background: radial-gradient(circle, rgba(255,59,31,0.48) 0%, rgba(255,112,67,0.28) 38%, rgba(255,179,128,0.12) 64%, rgba(255,255,255,0) 78%); filter: blur(28px); z-index: 2; }}
  .glow-left {{ position: absolute; bottom: -20px; left: 60px; width: 420px; height: 280px; border-radius: 50%; background: radial-gradient(circle, rgba(255,138,76,0.26) 0%, rgba(255,94,98,0.12) 50%, rgba(255,255,255,0) 76%); filter: blur(36px); z-index: 2; }}
  .glow-right {{ position: absolute; bottom: 20px; right: 20px; width: 500px; height: 320px; border-radius: 50%; background: radial-gradient(circle, rgba(255,59,31,0.34) 0%, rgba(255,120,80,0.16) 45%, rgba(255,255,255,0) 75%); filter: blur(32px); z-index: 2; }}
  .glow-cool {{ position: absolute; top: -40px; right: 120px; width: 380px; height: 260px; border-radius: 50%; background: radial-gradient(circle, rgba(99,102,241,0.18) 0%, rgba(56,189,248,0.10) 48%, rgba(255,255,255,0) 75%); filter: blur(38px); z-index: 2; }}
  .masthead {{ position: absolute; top: 34px; left: 56px; right: 56px; display: flex; justify-content: space-between; font-family: 'JetBrains Mono', monospace; font-size: 11px; letter-spacing: 0.14em; color: {MUTED}; text-transform: uppercase; z-index: 25; }}
  .masthead .dot {{ display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: {ACCENT}; margin-right: 9px; vertical-align: middle; }}
  .masthead b {{ color: {INK}; font-weight: 600; }}
  .watermark {{ position: absolute; top: 82px; left: 40px; right: 40px; font-family: 'Archivo Black', sans-serif; font-size: 248px; line-height: 0.84; letter-spacing: -0.04em; color: {INK}; text-align: center; z-index: 5; }}
  .accent-disc {{ position: absolute; top: 162px; left: 50%; transform: translateX(-44%); width: 248px; height: 248px; border-radius: 50%; background: radial-gradient(circle at 38% 35%, #ff6b4a 0%, #ff3b1f 55%, #e6260d 100%); box-shadow: 0 0 60px rgba(255,59,31,0.58), 0 0 130px rgba(255,92,51,0.36), 0 0 210px rgba(255,136,90,0.22); z-index: 6; }}
  .avatar-wrap {{ position: absolute; top: 128px; left: 50%; transform: translateX(-50%) rotate(-5deg); width: 432px; height: 432px; z-index: 15; }}
  .avatar-wrap img {{ width: 100%; height: 100%; object-fit: contain; filter: contrast(1.05) saturate(1.08) drop-shadow(0 0 22px rgba(255,255,255,0.78)) drop-shadow(0 22px 42px rgba(255,59,31,0.30)) drop-shadow(0 18px 26px rgba(17,18,20,0.20)); }}
  .surname {{ position: absolute; bottom: 92px; right: 56px; font-family: 'Instrument Serif', serif; font-style: italic; font-size: 162px; line-height: 0.80; letter-spacing: -0.025em; color: {ACCENT}; z-index: 22; text-shadow: 0 0 26px rgba(255,59,31,0.42), 0 0 68px rgba(255,102,56,0.26); }}
  .surname .period {{ color: {INK}; }}
  .manifesto {{ position: absolute; bottom: 98px; left: 56px; width: 395px; z-index: 25; }}
  .kicker {{ font-family: 'JetBrains Mono', monospace; font-size: 10px; font-weight: 600; letter-spacing: 0.14em; color: {ACCENT}; margin-bottom: 12px; }}
  .bio {{ font-size: 15.5px; line-height: 1.5; font-weight: 500; color: {INK}; margin-bottom: 12px; }}
  .bio span {{ color: {MUTED}; font-weight: 400; }}
  .stats-line {{ font-family: 'JetBrains Mono', monospace; font-size: 11px; letter-spacing: 0.08em; color: {MUTED}; }}
  .stats-line b {{ color: {INK}; }}
  .footer-rail {{ position: absolute; bottom: 26px; left: 56px; right: 56px; display: flex; align-items: center; justify-content: space-between; padding-top: 16px; border-top: 1px solid {RULE}; z-index: 30; }}
  .icons-wrap {{ display: flex; align-items: center; gap: 16px; }}
  .strip-icon {{ width: 22px; height: 22px; object-fit: contain; }}
  .url-badge {{ font-family: 'JetBrains Mono', monospace; font-size: 11.5px; font-weight: 500; letter-spacing: 0.06em; color: {MUTED}; }}

  /* Nav bar */
  .nav {{ display: grid; grid-template-columns: repeat(5, 1fr); border-top: 1px solid {RULE}; border-bottom: 1px solid {RULE}; background: {CARD}; }}
  .ntile {{ height: 74px; display: flex; align-items: center; justify-content: center; gap: 11px; border-left: 1px solid {RULE}; }}
  .ntile:first-child {{ border-left: none; }}
  .ntile img {{ width: 22px; height: 22px; object-fit: contain; }}
  .ntile b {{ display: block; font-size: 13px; font-weight: 700; color: {INK}; line-height: 1.18; }}
  .ntile span {{ display: block; font-family: 'JetBrains Mono', monospace; font-size: 9px; letter-spacing: 0.08em; color: {MUTED}; text-transform: uppercase; margin-top: 2px; }}

  /* Telemetry */
  .telemetry {{ padding: 40px 56px 32px; }}
  .cells {{ display: grid; grid-template-columns: repeat(4, 1fr); padding-bottom: 24px; }}
  .cell {{ padding-left: 28px; }} .cell:first-child {{ padding-left: 0; }}
  .lbl {{ font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: 0.14em; color: {MUTED}; margin-bottom: 6px; }}
  .val {{ font-family: 'Instrument Serif', serif; font-size: 62px; line-height: 0.9; color: {INK}; }}
  .cell:nth-child(3) .val {{ color: {ACCENT}; font-style: italic; }}
  .sub {{ font-family: 'JetBrains Mono', monospace; font-size: 10.5px; color: {DIM}; margin-top: 6px; }}
  .hm-head {{ display: flex; justify-content: space-between; font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: 0.12em; color: {MUTED}; margin: 4px 0 9px; }}
  .hm-leg {{ display: flex; align-items: center; gap: 4px; }}
  .hm-leg i {{ width: 10px; height: 10px; border-radius: 2px; display: inline-block; }}
  .heatmap {{ display: grid; grid-template-rows: repeat(7, 11px); grid-auto-flow: column; grid-auto-columns: 1fr; gap: 3px; padding: 12px 14px; background: {CARD}; border-radius: 12px; border: 1px solid rgba(255,59,31,0.14); box-shadow: 0 10px 34px rgba(255,59,31,0.10), 0 0 60px rgba(255,130,80,0.08); }}
  .heatmap span {{ display: block; border-radius: 2px; }}
  .bar {{ display: flex; height: 10px; border-radius: 999px; overflow: hidden; background: {SURFACE}; gap: 2px; margin-top: 22px; box-shadow: 0 0 22px rgba(255,59,31,0.24); }}
  .seg {{ height: 100%; }}
  .legend {{ display: flex; flex-wrap: wrap; gap: 26px; margin-top: 13px; font-family: 'JetBrains Mono', monospace; font-size: 11.5px; color: {MUTED}; }}
  .leg {{ display: flex; align-items: center; gap: 7px; }} .leg b {{ color: {INK}; }} .leg i {{ font-style: normal; color: {DIM}; }}
  .lic {{ width: 15px; height: 15px; object-fit: contain; }} .sw {{ width: 9px; height: 9px; border-radius: 50%; }}

  /* Section header */
  .shead {{ display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 20px; }}
  .shead h2 {{ font-family: 'Archivo Black', sans-serif; font-size: 34px; letter-spacing: -0.03em; line-height: 1; }}
  .shead h2 em {{ font-family: 'Instrument Serif', serif; font-style: italic; font-weight: 400; font-size: 42px; color: {ACCENT}; margin-left: 6px; }}
  .shead span {{ font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: 0.14em; color: {DIM}; }}

  /* Selected work */
  .work {{ padding: 34px 56px 36px; border-top: 1px solid {RULE}; }}
  .wgrid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px 24px; }}
  .wcard {{ position: relative; height: 162px; padding: 20px 24px; background: {CARD}; border: 1px solid rgba(255,59,31,0.14); border-radius: 14px; box-shadow: 0 10px 28px rgba(255,59,31,0.10), 0 2px 10px rgba(17,18,20,0.04); }}
  .wtop {{ display: flex; justify-content: space-between; margin-bottom: 10px; }}
  .idx {{ font-family: 'Instrument Serif', serif; font-style: italic; font-size: 22px; color: {ACCENT}; line-height: 1; }}
  .open {{ font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: 0.1em; color: {DIM}; }}
  .wtrow {{ display: flex; align-items: center; gap: 10px; margin-bottom: 7px; }}
  .wtrow img {{ width: 22px; height: 22px; object-fit: contain; }}
  .wtitle {{ font-size: 19px; font-weight: 700; letter-spacing: -0.02em; }}
  .wdesc {{ font-size: 13px; line-height: 1.42; color: {MUTED}; }}
  .wfoot {{ position: absolute; bottom: 16px; left: 24px; right: 24px; display: flex; justify-content: space-between; font-family: 'JetBrains Mono', monospace; font-size: 10px; color: {DIM}; }}
  .tag {{ color: {INK}; font-weight: 600; }}

  /* Toolkit */
  .toolkit {{ padding: 36px 56px 28px; border-top: 1px solid {RULE}; }}
  .tgrid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; }}
  .tcard {{ background: {CARD}; border: 1px solid rgba(255,59,31,0.13); border-radius: 14px; padding: 18px; box-shadow: 0 10px 30px rgba(255,59,31,0.09), 0 2px 10px rgba(17,18,20,0.04); }}
  .thead {{ display: flex; align-items: baseline; gap: 8px; margin-bottom: 14px; }}
  .tnum {{ font-family: 'Instrument Serif', serif; font-style: italic; font-size: 26px; color: {ACCENT}; line-height: 1; }}
  .ttitle {{ font-family: 'JetBrains Mono', monospace; font-size: 10.5px; font-weight: 600; letter-spacing: 0.1em; }}
  .tchips {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px 8px; }}
  .tchip {{ display: flex; align-items: center; gap: 8px; padding: 6px 4px; font-size: 12.2px; font-weight: 500; white-space: nowrap; }}
  .tchip img {{ width: 20px; height: 20px; object-fit: contain; }}
  .daily {{ margin-top: 20px; padding-top: 16px; border-top: 1px solid {RULE}; display: flex; justify-content: space-between; align-items: center; }}
  .dlbl {{ font-family: 'JetBrains Mono', monospace; font-size: 10px; font-weight: 600; letter-spacing: 0.14em; color: {DIM}; }}
  .dlist {{ display: flex; gap: 28px; }}
  .ditem {{ display: flex; align-items: center; gap: 8px; font-size: 12.5px; font-weight: 500; }}
  .ditem img {{ width: 18px; height: 18px; object-fit: contain; }}

  /* Push log */
  .push {{ padding: 34px 56px 28px; border-top: 1px solid {RULE}; }}
  .prow {{ display: grid; grid-template-columns: 16px 260px 1fr 110px 60px 104px; align-items: center; padding: 12px 0; font-size: 13px; }}
  .pdot {{ width: 7px; height: 7px; border-radius: 50%; }}
  .prepo {{ font-family: 'JetBrains Mono', monospace; font-weight: 600; font-size: 12.5px; }}
  .pdesc {{ color: {MUTED}; font-size: 12.5px; }}
  .plang {{ font-family: 'JetBrains Mono', monospace; font-size: 11.5px; font-weight: 600; }}
  .pstars, .pdate {{ font-family: 'JetBrains Mono', monospace; font-size: 11.5px; color: {DIM}; text-align: right; }}
  .pstars {{ padding-right: 14px; }}

  /* Hackathons + Footer */
  .footer-sec {{ position: relative; padding: 36px 56px 44px; border-top: 1px solid {RULE}; overflow: hidden; }}
  .glow-bot {{ position: absolute; bottom: -110px; left: 50%; transform: translateX(-50%); width: 820px; height: 300px; border-radius: 50%; background: radial-gradient(circle, rgba(255,59,31,0.22) 0%, rgba(255,120,76,0.12) 45%, rgba(255,255,255,0) 76%); filter: blur(36px); z-index: 0; }}
  .finner {{ position: relative; z-index: 5; }}
  .hcard {{ background: {CARD}; border: 1px solid rgba(255,59,31,0.13); border-radius: 14px; padding: 4px 24px; box-shadow: 0 10px 30px rgba(255,59,31,0.08), 0 2px 10px rgba(17,18,20,0.04); }}
  .hrow {{ display: grid; grid-template-columns: 44px 390px 1fr 110px; align-items: center; padding: 11px 0; font-size: 13px; }}
  .hnum {{ font-family: 'Instrument Serif', serif; font-style: italic; font-size: 18px; color: {ACCENT}; }}
  .hname {{ display: flex; align-items: center; gap: 10px; font-family: 'JetBrains Mono', monospace; font-weight: 600; font-size: 12.2px; }}
  .hname img {{ width: 17px; height: 17px; object-fit: contain; }}
  .hfocus {{ color: {MUTED}; font-size: 12.5px; }}
  .hlang {{ font-family: 'JetBrains Mono', monospace; font-size: 11.5px; font-weight: 600; text-align: right; }}
  .connect-wrap {{ margin-top: 34px; padding-top: 28px; border-top: 1px solid {RULE}; text-align: center; }}
  .cta {{ font-family: 'Instrument Serif', serif; font-style: italic; font-size: 38px; line-height: 1; margin-bottom: 22px; }}
  .cta span {{ color: {ACCENT}; text-shadow: 0 0 24px rgba(255,59,31,0.34); }}
  .contacts {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; }}
  .ctile {{ display: flex; align-items: center; justify-content: center; gap: 9px; background: {CARD}; border: 1px solid rgba(255,59,31,0.14); border-radius: 12px; padding: 13px 10px; box-shadow: 0 8px 22px rgba(255,59,31,0.08), 0 2px 6px rgba(17,18,20,0.03); text-align: left; }}
  .ctile img {{ width: 20px; height: 20px; object-fit: contain; }}
  .ctile b {{ display: block; font-size: 11.2px; font-weight: 700; line-height: 1.2; }}
  .ctile span {{ display: block; font-family: 'JetBrains Mono', monospace; font-size: 8.5px; letter-spacing: 0.08em; color: {DIM}; text-transform: uppercase; margin-top: 2px; }}
  .signoff {{ margin-top: 22px; font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: 0.14em; color: {DIM}; text-transform: uppercase; }}
</style></head><body>
<div class="page">
  <section class="hero">
    <div class="glow-main"></div><div class="glow-left"></div><div class="glow-right"></div><div class="glow-cool"></div>
    <div class="masthead"><div><span class="dot"></span><b>@DWIVEDI-MOHIT</b></div><div>NEW DELHI, INDIA &nbsp;&middot;&nbsp; HCL TECH</div><div><b>{data["year"]}</b></div></div>
    <div class="watermark">MOHIT</div>
    <div class="accent-disc"></div>
    <div class="avatar-wrap"><img src="{av}" /></div>
    <div class="surname">Dwivedi<span class="period">.</span></div>
    <div class="manifesto">
      <div class="kicker">ENGINEER &middot; CREATOR &middot; EXPLORER</div>
      <div class="bio">Building Python tools, full-stack apps, SAP solutions, 3D visuals &amp; AI workflows. <span>Shipped open.</span></div>
      <div class="stats-line"><b>{data["public_repos"]}</b> REPOS &nbsp;&middot;&nbsp; <b>{data["own_repos"]}</b> BUILDS &nbsp;&middot;&nbsp; <b>{data["stars"]}</b> STARS</div>
    </div>
    <div class="footer-rail"><div class="icons-wrap">{hero_strip}</div><div class="url-badge">28.6139&deg; N / 77.2090&deg; E</div></div>
  </section>
  <nav class="nav">{nav_html}</nav>
  <section class="telemetry">
    <div class="cells">{stats_html}</div>
    <div class="hm-head"><span>{contrib_lbl}</span><span class="hm-leg">LESS <i style="background:#f1efee"></i><i style="background:#ffcdc2"></i><i style="background:#ff876b"></i><i style="background:#ff3b1f"></i><i style="background:#9e1400"></i> MORE</span></div>
    <div class="heatmap">{hm_cells}</div>
    <div class="bar">{segs}</div>
    <div class="legend">{legend}</div>
  </section>
  <section class="work"><div class="shead"><h2>SELECTED <em>work.</em></h2><span>FEATURED REPOSITORIES</span></div><div class="wgrid">{works_html}</div></section>
  <section class="toolkit"><div class="shead"><h2>TOOLKIT <em>&amp; craft.</em></h2><span>30 ORIGINAL BRAND MARKS</span></div><div class="tgrid">{tcards}</div><div class="daily"><span class="dlbl">DAILY DRIVERS</span><div class="dlist">{daily_html}</div></div></section>
  <section class="push"><div class="shead"><h2>RECENT <em>push log.</em></h2><span>git log --sort=pushed -n 5</span></div>{prows}</section>
  <section class="footer-sec"><div class="glow-bot"></div><div class="finner">
    <div class="shead"><h2>HACKATHONS <em>&amp; experiments.</em></h2><span>07 RAPID PROTOTYPES &middot; AI, WEB &amp; PYTHON</span></div>
    <div class="hcard">{hrows}</div>
    <div class="connect-wrap">
      <div class="cta">Let&rsquo;s build something <span>unforgettable.</span></div>
      <div class="contacts">{contact_html}</div>
      <div class="signoff">MOHIT DWIVEDI &nbsp;&middot;&nbsp; NEW DELHI, INDIA &nbsp;&middot;&nbsp; HCL TECH &nbsp;&middot;&nbsp; {data["year"]}</div>
    </div>
  </div></section>
</div></body></html>"""


def main() -> None:
    data = fetch_data()
    page_html = build_html(data)
    tmp_html = ROOT / ".tmp_profile.html"
    tmp_html.write_text(page_html, encoding="utf-8")

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1200, "height": 800}, device_scale_factor=2)
            page.goto(tmp_html.resolve().as_uri(), wait_until="networkidle")
            page.evaluate("() => document.fonts.ready")
            page.wait_for_timeout(600)
            page.locator(".page").screenshot(path=str(OUT_PNG))
            browser.close()
    finally:
        tmp_html.unlink(missing_ok=True)

    print(
        f"OK {OUT_PNG} ({OUT_PNG.stat().st_size // 1024} KB) "
        f"[repos={data['public_repos']}, own={data['own_repos']}, stars={data['stars']}, contrib={data['total_contrib']}]"
    )


if __name__ == "__main__":
    main()
