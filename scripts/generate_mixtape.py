#!/usr/bin/env python3
"""Generate a dependency-free GitHub profile mixtape from official APIs."""
import argparse
import collections
import datetime
import html
import json
import os
from pathlib import Path
import sys
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_STATS = ROOT / "assets/private-stats.json"
API = "https://api.github.com"
START = "<!-- MIXTAPE:START -->"
END = "<!-- MIXTAPE:END -->"
LANG_COLORS = {"Java": "#e9ab53", "Python": "#6eb4e7", "C++": "#ed759a",
               "C": "#a7adb9", "TypeScript": "#83c6e7", "JavaScript": "#f4ce66",
               "HTML": "#f69173", "CSS": "#bd9ce9", "Go": "#75d7cf"}


def api_request(path, token, body=None):
    """Use only the official GitHub API; never expose tokens in errors."""
    req = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + token,
                 "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json",
                 "User-Agent": "github-profile-mixtape"})
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)


def collect(username, token):
    owner = urllib.parse.quote(username, safe="")
    user = api_request("/users/" + owner, token)
    repos = []
    for page in range(1, 10001):
        batch = api_request(
            f"/users/{owner}/repos?type=owner&sort=pushed&per_page=100&page={page}", token)
        repos += [r for r in batch if not r.get("private") and
                  r.get("owner", {}).get("login", "").lower() == username.lower()]
        if len(batch) < 100:
            break

    query = """query Mixtape($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            weeks { contributionDays { contributionCount date } }
          }
        }
      }
    }"""
    weekly = None
    try:
        g = api_request("/graphql", token, {"query": query, "variables": {"login": username}})
        if g.get("errors"):
            raise ValueError("GraphQL contribution query was not permitted")
        weeks = g["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
        weekly = [sum(day["contributionCount"] for day in w["contributionDays"])
                  for w in weeks][-52:]
        weekly = [0] * (52 - len(weekly)) + weekly
    except (OSError, KeyError, TypeError, ValueError):
        print("::warning::Contribution data unavailable. See SETUP.md for MIXTAPE_TOKEN.",
              file=sys.stderr)

    return {"username": username, "followers": user["followers"],
            "repo_count": user["public_repos"],
            "stars": sum(r.get("stargazers_count", 0) for r in repos),
            "repos": repos, "weekly": weekly, "preview": False}


def collect_private_stats(username, token):
    """Return only aggregates for the owner's private repositories; never persist names."""
    identity = api_request("/user", token)
    if not identity.get("login") or identity["login"].lower() != username.lower():
        raise ValueError("Private metadata token must belong to the profile owner")
    count = stars = 0
    for page in range(1, 10001):
        batch = api_request(
            f"/user/repos?visibility=private&affiliation=owner&per_page=100&page={page}", token)
        if not isinstance(batch, list):
            raise ValueError("Invalid repository listing")
        for r in batch:
            if r.get("private") is not True:
                continue
            if r.get("owner", {}).get("login", "").lower() != username.lower():
                continue
            n = r["stargazers_count"]
            if type(n) is not int or n < 0:
                raise ValueError("Invalid star count")
            count += 1
            stars += n
        if len(batch) < 100:
            break
    else:
        raise ValueError("Private repository pagination did not finish")
    return {"count": count, "stars": stars,
            "as_of": datetime.datetime.now(datetime.timezone.utc).date().isoformat()}


def load_private_snapshot():
    """Only three deliberately public aggregate fields may leave private API data."""
    try:
        d = json.loads(PRIVATE_STATS.read_text(encoding="utf-8"))
        if set(d) != {"count", "stars", "as_of"}:
            return None
        if any(type(d[key]) is not int or d[key] < 0 for key in ("count", "stars")):
            return None
        if datetime.date.fromisoformat(d["as_of"]).isoformat() != d["as_of"]:
            return None
        return d
    except (OSError, ValueError, TypeError, KeyError):
        return None


def refresh_private_stats(username, token):
    """Use a separate read-only token; retain the dated snapshot if unavailable."""
    cached = load_private_snapshot()
    if not token:
        return cached, False
    try:
        refreshed = collect_private_stats(username, token)
    except (OSError, KeyError, TypeError, ValueError):
        print("::warning::Private metadata refresh unavailable; retaining last verified snapshot.",
              file=sys.stderr)
        return cached, False
    PRIVATE_STATS.write_text(json.dumps(refreshed, indent=2) + "\n", encoding="utf-8")
    return refreshed, True


def pick_tracks(repos, username, preferred):
    candidates = [r for r in repos if not r.get("archived") and
                  not r.get("fork") and r["name"].lower() != username.lower()]
    by_name = {r["name"].lower(): r for r in candidates}
    selected = []
    for name in preferred:
        r = by_name.get(name.lower())
        if r and r not in selected:
            selected.append(r)
    for r in sorted(candidates, key=lambda x: (x.get("pushed_at") or "", x["name"]),
                    reverse=True):
        if r not in selected:
            selected.append(r)
    return selected[:5]


def ellipsize(value, maxlen):
    value = str(value)
    return value if len(value) <= maxlen else value[:maxlen-1] + "…"


def safe(value):
    return html.escape(str(value), quote=True)


def svg_text(x, y, value, size=14, color="#eae5d8", weight=400,
             mono=False, anchor="start", spacing=None):
    font = "ui-monospace, SFMono-Regular, Consolas, monospace" if mono else "Arial, Helvetica, sans-serif"
    space = f' letter-spacing="{spacing}"' if spacing is not None else ""
    return (f'<text x="{x}" y="{y}" fill="{color}" font-family="{font}" '
            f'font-size="{size}" font-weight="{weight}" text-anchor="{anchor}"{space}>'
            f'{safe(value)}</text>')


def rect(x, y, w, h, fill, rx=0, stroke=None):
    s = f' stroke="{stroke}"' if stroke else ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"{s}/>'


def circle(cx, cy, r, fill, stroke=None):
    s = f' stroke="{stroke}"' if stroke else ""
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}"{s}/>'


def reel(cx, cy):
    items = [circle(cx, cy, 31, "#292925", "#51483c"),
             circle(cx, cy, 22, "#1a1b1b", "#d0a765")]
    # Animate the spokes, not the reel housing, with a static fallback.
    items.append(f'<g class="reel-spin" style="transform-origin:{cx}px {cy}px;'
                 f'animation-duration:{9 if cx < 250 else 7}s">')
    for k in range(6):
        items.append(f'<rect x="{cx-3}" y="{cy-18}" width="6" height="9" rx="1.5" '
                     f'fill="#e1cfad" transform="rotate({60*k} {cx} {cy})"/>')
    items.append("</g>")
    items.append(circle(cx, cy, 7, "#b28243"))
    return "".join(items)


def display_number(n):
    return "—" if n is None else f"{n:,}"


def build_svg(cfg, data):
    tracks = pick_tracks(data["repos"], data["username"], cfg["featured_repositories"])
    languages = collections.Counter(r.get("language") for r in data["repos"]
                                     if r.get("language") and not r.get("fork"))
    main_lang = languages.most_common(1)[0][0] if languages else "MULTI-LANGUAGE"
    name = ellipsize(cfg["display_name"], 25)
    title = ellipsize(cfg["album_title"], 33)
    top = tracks[0] if tracks else None
    weekly = data["weekly"]
    total = sum(weekly) if weekly is not None else None
    private = data.get("private_stats")
    private_count = private["count"] if private is not None else None
    combined_count = data["repo_count"] + private_count if private_count is not None and data["repo_count"] is not None else None
    combined_stars = data["stars"] + private["stars"] if private is not None and data["stars"] is not None else None
    T = svg_text
    R = rect
    C = circle
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="762" '
             'viewBox="0 0 1000 762" role="img" aria-labelledby="title description">',
             '<title id="title">GitHub Mixtape</title>',
             '<desc id="description">Cassette-inspired profile, public repositories, stars, '
             'followers, and contribution activity over 52 weeks.</desc>',
             """<style>
               @keyframes spin { to { transform:rotate(360deg); } }
               @keyframes glow { 0%,100% { opacity:1; } 50% { opacity:.55; } }
               @keyframes vumeter { 0%,100% { transform:scaleY(.5); } 50% { transform:scaleY(1); } }
               @keyframes tape { 0% { transform:translateX(-22px); opacity:0; } 20%,80% { opacity:.7; } 100% { transform:translateX(118px); opacity:0; } }
               .reel-spin { transform-box:view-box; animation:spin 9s linear infinite; }
               .pulse { animation:glow 2.9s ease-in-out infinite; }
               .vu { transform-box:fill-box; transform-origin:center bottom; animation:vumeter 1.8s ease-in-out infinite; }
               .tape-shine { animation:tape 3.8s linear infinite; }
               .weekly-live { animation:glow 4.8s ease-in-out infinite; }
               @media (prefers-reduced-motion: reduce) {
                 .reel-spin,.pulse,.vu,.tape-shine,.weekly-live { animation:none !important; }
               }
             </style>""",
             R(0,0,1000,762,"#101617",22),
             R(1,1,998,760,"none",22,"#394344")]
    # Header and visual framing
    parts += [T(36,43,"GITHUB / MIXTAPE",13,"#e4ad55",700,True,spacing=2),
              T(964,43,"DEMO PREVIEW" if data.get("preview") else "SIDE A + SIDE B",12,
                "#9aa9a5",700,True,"end",1.4),
              R(36,58,928,1,"#303a3a")]

    # Large cassette in a custom, warm analogue style
    parts += [R(36,81,471,264,"#222a2e",20,"#3d4749"),
              R(47,92,449,242,"#171c20",15,"#465051"),
              R(65,110,413,136,"#f3e5ca",11),
              R(65,110,413,31,"#ae7124",9),
              R(65,132,413,9,"#ae7124"),
              T(81,131,"A  /  "+ellipsize(main_lang.upper(),20),11,"#fff4dc",700,True,spacing=1.5),
              T(462,131,"STEREO",10,"#fff4dc",700,True,"end",1),
              T(81,177,name,29,"#242b2c",700),
              T(82,199,title,12,"#73532d",700,True,spacing=1.6),
              R(79,211,385,6,"#d1b987",3),
              R(79,221,385,3,"#bd822f",1.5),
              R(120,236,300,65,"#101517",32,"#4a4941"),
              R(151,251,238,30,"#3a3124",15),
              reel(164,269), reel(376,269),
              R(202,257,136,18,"#51402c",5),
              R(210,260,120,12,"#be9152",4),
              '<clipPath id="tape-window"><rect x="210" y="260" width="120" height="12" rx="4"/></clipPath>',
              '<g clip-path="url(#tape-window)"><rect class="tape-shine" x="211" y="260" width="18" height="12" rx="4" fill="#f3e5ca" opacity=".35"/></g>',
              f'<path d="M92 334 L116 312 H427 L451 334" fill="#222a2e" stroke="#424c50"/>',
              C(56,102,3,"#727b7a"), C(487,102,3,"#727b7a"),
              C(56,324,3,"#727b7a"), C(487,324,3,"#727b7a"),
              C(134,325,5,"#101617"), C(409,325,5,"#101617"),
              C(183,325,3,"#101617"), C(360,325,3,"#101617")]

    # Repository tracklist
    parts += [T(532,100,"IN ROTATION",12,"#e4ad55",700,True,spacing=2),
              T(964,100,"STARS",10,"#9aa9a5",700,True,"end",1)]
    for i in range(5):
        y = 113+i*43
        if i >= len(tracks):
            if i == 0:
                parts += [T(532,y+26,"Waiting for repository data",15,"#9aa9a5")]
            else:
                parts += [R(532,y+20,432,1,"#252f2e")]
            continue
        r = tracks[i]
        lang = r.get("language") or "Other"
        if i == 0:
            parts.append(R(523,y,441,40,"#26322e",7))
        parts += [T(535,y+25,f"{i+1:02d}",12,"#e4ad55" if i==0 else "#849390",700,True),
                  C(575,y+17,5,LANG_COLORS.get(lang,"#a4b7aa")),
                  T(588,y+21,ellipsize(r["name"],29),17,"#f1ece0",700),
                  T(588,y+34,ellipsize(lang,26),10,"#a6b1a9",400,True),
                  T(954,y+24,display_number(r.get("stargazers_count",0)),13,"#e4ad55",700,True,"end")]
    # Playback-inspired status, no fictional time or audio.
    parts += [R(36,357,928,45,"#25332d",9),
              '<path class="pulse" d="M54 371 L54 388 L67 379.5 Z" fill="#b9d796"/>',
              T(80,383,"NOW IN ROTATION",11,"#b9d796",700,True,spacing=1.3),
              T(242,384,ellipsize(top["name"],43) if top else "Awaiting first sync",17,"#f3e5ca",700),
              T(946,383,"TOP TRACK",10,"#a6b1a9",700,True,"end",1)]
    # Decorative VU meter is separate from the factual contribution graph.
    if top:
        for i,h in enumerate([8,15,11,20,13]):
            parts.append(f'<rect class="vu" x="{808+i*9}" y="{389-h}" width="5" height="{h}" rx="1.5" fill="#b9d796" style="animation-delay:{-i*.27:.2f}s"/>')
    # Frequency display, values correspond to weekly contributions.
    parts += [T(36,434,"CONTRIBUTION FREQUENCIES",13,"#e4ad55",700,True,spacing=1.4),
              T(964,434,display_number(total)+" CONTRIBUTIONS / 52 WEEKS",11,"#9aa9a5",
                700,True,"end"),
              R(36,447,928,91,"#151f1f",9)]
    if weekly is not None:
        max_count = max(weekly + [1])
        for i,v in enumerate(weekly):
            bar = (v/max_count)*65
            x = 48+i*17.6
            height = max(2,bar)
            fill = "#e0a84c" if v > 0 else "#45534a"
            # Only brightness changes; the real contribution bar heights stay fixed.
            if v > 0:
                parts.append(f'<rect class="weekly-live" x="{x:.2f}" y="{524-height:.2f}" width="12" height="{height:.2f}" fill="{fill}" rx="2" style="animation-delay:{-i*.12:.2f}s"/>')
            else:
                parts.append(R(f"{x:.2f}",f"{524-height:.2f}",12,f"{height:.2f}",fill,2))
    else:
        parts.append(T(500,499,"Contribution data not yet available",15,"#8a9b97",anchor="middle"))
    parts += [T(36,554,"52 WEEKS AGO",10,"#849390",400,True),
              T(964,554,"THIS WEEK",10,"#849390",400,True,"end")]

    # Mix proportions reflect the primary languages of the displayed tracks.
    parts += [T(36,585,"TRACK LANGUAGE MIX",13,"#e4ad55",700,True,spacing=1.4),
              T(964,585,f"{len(tracks)} TRACKS / PRIMARY LANGUAGES",11,"#9aa9a5",700,True,"end"),
              R(36,599,928,12,"#25332d",6)]
    counts = collections.Counter(r.get("language") or "Other" for r in tracks)
    if counts:
        offset = 36
        parts += ['<clipPath id="language-mix"><rect x="36" y="599" width="928" height="12" rx="6"/></clipPath>',
                  '<g clip-path="url(#language-mix)">']
        for lang,count in counts.most_common():
            w = 928*count/len(tracks)
            parts.append(R(f"{offset:.3f}",599,f"{w:.3f}",12,LANG_COLORS.get(lang,"#a4b7aa")))
            offset += w
        parts.append("</g>")
        for i,(lang,count) in enumerate(counts.most_common()):
            x=36+i*(928/len(counts))
            parts += [C(x+5,632,5,LANG_COLORS.get(lang,"#a4b7aa")),
                      T(x+17,636,f"{ellipsize(lang,15)} · {count}",12,"#eae5d8",700,True)]
    else:
        parts.append(T(36,636,"Waiting for repository language data",12,"#9aa9a5",400,True))

    # Footer: public + private aggregate counts only; private tracks stay hidden.
    stats = ([
        ("TOTAL REPOS", combined_count, display_number(data["repo_count"]) + " PUBLIC"),
        ("PRIVATE REPOS", private_count, "INCLUDED"),
        ("ALL STARS", combined_stars, ""),
        ("FOLLOWERS", data["followers"], ""),
    ] if private else [
        ("PUBLIC REPOS", data["repo_count"], ""),
        ("PRIVATE REPOS", None, "UNAVAILABLE"),
        ("PUBLIC STARS", data["stars"], ""),
        ("FOLLOWERS", data["followers"], ""),
    ])
    for i,(label,n,sub) in enumerate(stats):
        x = 36+i*235
        parts += [R(x,665,223,51,"#ede0c5",8),
                  T(x+13,685,label,10,"#6e5637",700,True,spacing=.7),
                  T(x+210,700,display_number(n),26,"#242b2c",700,False,"end")]
        if sub:
            parts.append(T(x+13,705,sub,9,"#6e5637",700,True))
    if private is not None:
        status = "PRIVATE METADATA REFRESHED" if data.get("private_live") else "PRIVATE TOTALS: LAST VERIFIED SNAPSHOT"
        parts.append(T(36,741,f"{status} / {private['as_of']} UTC",11,"#9aa9a5",700,True))
    else:
        parts.append(T(36,741,"PRIVATE REPOSITORY METADATA NOT CONNECTED",11,"#9aa9a5",700,True))
    parts.append(T(964,741,"PUBLIC TRACKS ONLY",10,"#849390",700,True,"end"))
    parts.append("</svg>")
    return "\n".join(parts)+"\n", tracks


def update_credits(readme, tracks):
    if readme.count(START) != 1 or readme.count(END) != 1:
        raise ValueError("README must contain exactly one pair of mixtape markers")
    before, remainder = readme.split(START)
    _, after = remainder.split(END)
    lines = []
    for r in tracks:
        url = r["html_url"]
        lang = r.get("language") or "Other"
        # GitHub repository names cannot contain Markdown delimiters.
        lines.append(f'- [{r["name"]}]({url}) — {lang} · ★ {r.get("stargazers_count", 0):,}')
    if not lines:
        lines = ["*No public original repositories to display yet.*"]
    return before + START + "\n" + "\n".join(lines) + "\n" + END + after


def placeholder_data():
    return {"username": "", "repos": [], "weekly": None, "repo_count": None,
            "stars": None, "followers": None, "preview": False}


def demo_data():
    demo = placeholder_data()
    demo.update(username="demo", preview=True, repo_count=5, stars=12, followers=8,
                weekly=[2,1,2,2,3,2,3,2,1,4,8,2,1,3,2,6,3,4,2,3,3,7,3,2,2,8,
                        13,10,19,4,3,2,3,12,16,2,3,6,4,5,4,25,11,8,4,18,11,20,12,25,6,18])
    demo["repos"] = [
        {"name": name, "language": lang, "stargazers_count": stars,
         "pushed_at": f"2026-12-{25-i:02d}", "html_url": f"https://github.com/demo/{name}"}
        for i,(name,lang,stars) in enumerate([("Cafe-Finder","Java",4),
              ("CityRide_lite","Java",3),("Wordquest","Python",2),
              ("StudyRoomBooking","C++",2),("Sudoku","Java",1)])]
    return demo


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--placeholder", action="store_true", help="Generate an honest initial image")
    modes.add_argument("--preview", type=Path, help="Write demo art to a separate file")
    args = parser.parse_args()
    cfg = json.loads((ROOT/"config.json").read_text())
    if args.preview:
        svg, _ = build_svg(cfg,demo_data())
        args.preview.write_text(svg,encoding="utf-8")
        return
    if args.placeholder:
        svg, _ = build_svg(cfg,placeholder_data())
        (ROOT/"assets/mixtape.svg").write_text(svg,encoding="utf-8")
        return
    token = os.environ.get("GH_TOKEN")
    username = os.environ.get("GITHUB_USERNAME") or os.environ.get("GITHUB_REPOSITORY_OWNER")
    if not token or not username:
        sys.exit("Set GH_TOKEN and GITHUB_USERNAME, or run the included GitHub Actions workflow.")
    data = collect(username,token)
    data["private_stats"], data["private_live"] = refresh_private_stats(
        username, os.environ.get("MIXTAPE_PRIVATE_TOKEN"))
    svg, tracks = build_svg(cfg,data)
    new_readme = update_credits((ROOT/"README.md").read_text(encoding="utf-8"),tracks)
    (ROOT/"assets/mixtape.svg").write_text(svg,encoding="utf-8")
    (ROOT/"README.md").write_text(new_readme,encoding="utf-8")
    print(f"Generated mixtape for {username} ({len(tracks)} tracks).")


if __name__ == "__main__":
    main()
