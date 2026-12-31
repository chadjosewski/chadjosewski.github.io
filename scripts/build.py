"""Build the contributor activity page and the Overview images for a GitHub organization.

Reads every repository in the organization through the REST API, adds up weekly commits
from the contributor statistics endpoint, and writes site/data.json plus two SVG images
(light and dark) for the organization profile README.

Private repositories are counted but never named: their commits form one combined
series, and a contributor who appears only in private repositories is not listed.

Environment:
  GH_TOKEN  token with read access to the organization's repositories ("Metadata: read"
            is enough). Without access to private repositories only public ones count.
  ORG       organization login (default: chadjosewski)
"""

import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.github.com"
ORG = os.environ.get("ORG", "chadjosewski")
TOKEN = os.environ.get("GH_TOKEN", "")
SITE = Path(__file__).resolve().parent.parent / "site"
PRIVATE = "Private repositories"
OTHER = "Other public repositories"
TOP = 6  # public repositories shown by name in the Overview image
WEEK = 7 * 24 * 3600
# Repositories left out of the page and the images: a mirror of an outside project and a
# retired first attempt, neither of which is the organization's own ongoing work.
EXCLUDE = {"IfcOpenShell", "mp1-bonsai-help-chatbot"}


def request(url):
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": f"{ORG}-activity"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
        body = r.read()
        return r.status, (json.loads(body) if body else None), r.headers.get("Link", "")


def paged(path):
    url, items = f"{API}{path}", []
    while url:
        _, page, link = request(url)
        items.extend(page)
        match = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = match.group(1) if match else None
    return items


def contributor_stats(full_name):
    """Weekly commits per author on the default branch; [] when the repository is empty."""
    for attempt in range(10):
        try:
            status, data, _ = request(f"{API}/repos/{full_name}/stats/contributors")
        except urllib.error.HTTPError as err:
            if err.code in (204, 409, 422):
                return []
            raise
        if status == 200 and isinstance(data, list):
            return data
        if status == 204:
            return []
        time.sleep(3 + attempt * 2)  # 202: GitHub is still computing the statistics
    print(f"warning: statistics for {full_name} were not ready; left out", file=sys.stderr)
    return None


def main():
    repos = [r for r in paged(f"/orgs/{ORG}/repos?type=all&per_page=100")
             if not r["fork"] and r["name"] not in EXCLUDE]
    weekly = {}         # series name -> {week: commits}
    people = {}         # login -> {"public": n, "private": n, "bot": bool}
    meta = {}           # public repo name -> details
    skipped, counted_private = [], 0

    for repo in sorted(repos, key=lambda r: r["name"].lower()):
        stats = contributor_stats(repo["full_name"])
        if stats is None:
            skipped.append(repo["name"] if not repo["private"] else "a private repository")
            continue
        if not stats:
            continue
        series = PRIVATE if repo["private"] else repo["name"]
        if repo["private"]:
            counted_private += 1
        else:
            meta[repo["name"]] = {"url": repo["html_url"], "description": repo.get("description") or "",
                                  "language": repo.get("language") or ""}
        bucket = weekly.setdefault(series, {})
        for author in stats:
            login = (author.get("author") or {}).get("login") or "unknown"
            is_bot = (author.get("author") or {}).get("type") == "Bot" or login.endswith("[bot]")
            person = people.setdefault(login, {"public": 0, "private": 0, "bot": is_bot})
            for w in author["weeks"]:
                if w["c"]:
                    bucket[w["w"]] = bucket.get(w["w"], 0) + w["c"]
                    person["private" if repo["private"] else "public"] += w["c"]

    all_weeks = sorted({w for s in weekly.values() for w in s})
    if not all_weeks:
        sys.exit("no commit statistics found")
    start, end = all_weeks[0], max(all_weeks[-1], int(time.time()) // WEEK * WEEK - 3 * 24 * 3600)
    weeks = list(range(start, end + 1, WEEK))

    names = sorted(weekly, key=lambda n: (n == PRIVATE, -sum(weekly[n].values())))
    series = [{"name": n, "private": n == PRIVATE, **meta.get(n, {}),
               "commits": [weekly[n].get(w, 0) for w in weeks]} for n in names]

    shown = [p for p in people.items() if p[1]["public"]]
    hidden_private = sum(p["private"] for login, p in people.items() if not p["public"])
    contributors = sorted(({"login": login, "bot": p["bot"], "public": p["public"],
                            "private": p["private"]} for login, p in shown),
                          key=lambda c: -(c["public"] + c["private"]))

    data = {
        "org": ORG,
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "weeks": [dt.datetime.fromtimestamp(w, dt.timezone.utc).strftime("%Y-%m-%d") for w in weeks],
        "series": series,
        "contributors": contributors,
        "privateRepositories": counted_private,
        "privateCommitsByOthers": hidden_private,
        "skipped": skipped,
    }
    SITE.mkdir(exist_ok=True)
    (SITE / "data.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    for theme in ("light", "dark"):
        (SITE / f"activity-{theme}.svg").write_text(svg(data, theme), encoding="utf-8")
    stamp_assets()
    total = sum(sum(s["commits"]) for s in series)
    print(f"{len(series)} series, {len(weeks)} weeks, {total} commits, "
          f"{counted_private} private repositories combined, {len(skipped)} skipped")


def stamp_assets():
    """Version the page's script and stylesheet URLs so browsers fetch new copies.

    GitHub Pages serves files with a 10-minute cache, so after a deploy a browser can
    pair the new index.html with an old app.js. A per-build query string prevents that.
    """
    version = (os.environ.get("GITHUB_SHA") or dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S"))[:12]
    page = SITE / "index.html"
    html = page.read_text(encoding="utf-8")
    html = re.sub(r'(src|href)="(app\.js|style\.css)(\?v=[^"]*)?"', rf'\1="\2?v={version}"', html)
    page.write_text(html, encoding="utf-8")


PALETTE = {
    "light": {"bg": "#ffffff", "fg": "#1f2328", "muted": "#59636e", "grid": "#d1d9e0",
              "colors": ["#2563eb", "#0d9488", "#d97706", "#db2777", "#7c3aed", "#65a30d"],
              "other": "#9aa4af", "private": "#57606a"},
    "dark": {"bg": "#0d1117", "fg": "#f0f6fc", "muted": "#9198a1", "grid": "#30363d",
             "colors": ["#60a5fa", "#2dd4bf", "#fbbf24", "#f472b6", "#a78bfa", "#a3e635"],
             "other": "#6e7681", "private": "#8b949e"},
}


def esc(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def svg(data, theme):
    """Stacked weekly commits for the last 52 weeks, sized for a profile README."""
    p = PALETTE[theme]
    n = min(52, len(data["weeks"]))
    weeks = data["weeks"][-n:]
    span = "last 12 months" if n == 52 else f"since {dt.date.fromisoformat(weeks[0]).strftime('%B %Y')}"
    public = [s for s in data["series"] if not s["private"]]
    ranked = sorted(public, key=lambda s: -sum(s["commits"][-n:]))
    named = [s for s in ranked[:TOP] if sum(s["commits"][-n:])]
    rest = [s for s in public if s not in named]
    rows = [(s["name"], p["colors"][i], s["commits"][-n:]) for i, s in enumerate(named)]
    if rest:
        rows.append((OTHER, p["other"], [sum(s["commits"][-n:][i] for s in rest) for i in range(n)]))
    priv = [s for s in data["series"] if s["private"]]
    if priv:
        rows.append((PRIVATE, p["private"], priv[0]["commits"][-n:]))
    rows = [r for r in rows if sum(r[2])]

    width, height = 840, 300
    left, right, top, bottom = 44, 16, 56, 88
    plot_w, plot_h = width - left - right, height - top - bottom
    totals = [sum(r[2][i] for r in rows) for i in range(n)]
    peak = max(totals) or 1
    step = nice_step(peak)
    ymax = step * -(-peak // step)
    bar = plot_w / n
    total = sum(totals)

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="t d">',
           f'<title id="t">Commits per week across {esc(data["org"])} repositories</title>',
           f'<desc id="d">{total} commits, {span}, stacked by repository.</desc>',
           f'<rect width="{width}" height="{height}" rx="6" fill="{p["bg"]}"/>',
           '<style>text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}</style>',
           f'<text x="{left}" y="26" font-size="15" font-weight="600" fill="{p["fg"]}">Commits per week, {span}</text>',
           f'<text x="{left}" y="44" font-size="12" fill="{p["muted"]}">{total:,} commits across every repository · '
           f'updated {data["generated"][:10]}</text>']
    for k in range(0, ymax + 1, step):
        y = top + plot_h - plot_h * k / ymax
        out.append(f'<line x1="{left}" x2="{width - right}" y1="{y:.1f}" y2="{y:.1f}" stroke="{p["grid"]}" stroke-width="1"/>')
        out.append(f'<text x="{left - 8}" y="{y + 4:.1f}" font-size="11" text-anchor="end" fill="{p["muted"]}">{k}</text>')
    for i in range(n):
        y = top + plot_h
        for name, color, values in rows:
            v = values[i]
            if not v:
                continue
            h = plot_h * v / ymax
            y -= h
            out.append(f'<rect x="{left + i * bar + 1:.1f}" y="{y:.1f}" width="{max(bar - 2, 1):.1f}" '
                       f'height="{h:.1f}" fill="{color}"/>')
    for i, label in enumerate(weeks):
        if i % 13 == 0:
            month = dt.date.fromisoformat(label).strftime("%b %Y")
            out.append(f'<text x="{left + i * bar:.1f}" y="{top + plot_h + 16}" font-size="11" fill="{p["muted"]}">{month}</text>')
    x, y = left, top + plot_h + 42
    for name, color, values in rows:
        label = f"{name} ({sum(values)})"
        w = 22 + len(label) * 6.6
        if x + w > width - right:
            x, y = left, y + 18
        out.append(f'<rect x="{x}" y="{y - 9}" width="10" height="10" rx="2" fill="{color}"/>')
        out.append(f'<text x="{x + 15}" y="{y}" font-size="11" fill="{p["fg"]}">{esc(label)}</text>')
        x += w + 10
    out.append("</svg>")
    return "\n".join(out)


def nice_step(peak):
    for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000):
        if peak / s <= 5:
            return s
    return 2000


if __name__ == "__main__":
    main()
