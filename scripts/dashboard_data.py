"""
Data collection for scripts/generate_dashboard.py — everything comes from the public GitHub REST API.

Kept separate from the renderer so the drawing code can be re-run from saved JSON without
spending API quota (see --from-json in generate_dashboard.py).

Search API quota is 30 requests/minute with a token and 10/minute without one, so search calls
are throttled to stay under it.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import date, timedelta

API = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN")
SEARCH_PAUSE = 2.2 if TOKEN else 6.6      # seconds between search calls
MONTHS = 24


def _request(path: str):
    headers = {"User-Agent": "profile-dashboard", "Accept": "application/vnd.github+json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(path if path.startswith("http") else API + path, headers=headers)
    try:
        return urllib.request.urlopen(req, timeout=40)
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"GitHub API error {exc.code} for {path}: {exc.read()[:200]!r}")
    except Exception as exc:
        raise SystemExit(f"GitHub API request failed for {path}: {exc}")


def get(path: str):
    with _request(path) as r:
        return json.load(r)


_last_search = 0.0


def search(path: str):
    """Search API call, throttled to the per-minute quota."""
    global _last_search
    wait = SEARCH_PAUSE - (time.time() - _last_search)
    if wait > 0:
        time.sleep(wait)
    _last_search = time.time()
    return get(path)


def month_starts(n: int) -> list[date]:
    """First day of each of the last n months, oldest first, ending with the current month."""
    today = date.today().replace(day=1)
    out = []
    y, m = today.year, today.month
    for _ in range(n):
        out.append(date(y, m, 1))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))


def month_range(start: date) -> str:
    nxt = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    return f"{start.isoformat()}..{(nxt - timedelta(days=1)).isoformat()}"


def collect(user: str) -> dict:
    profile = get(f"/users/{user}")

    repos, page = [], 1
    while True:
        chunk = get(f"/users/{user}/repos?per_page=100&type=owner&page={page}")
        repos += chunk
        if len(chunk) < 100:
            break
        page += 1
    own = [r for r in repos if not r["fork"]]

    # starred repos: read the page count from the Link header of a 1-per-page request
    with _request(f"/users/{user}/starred?per_page=1") as r:
        link = r.headers.get("Link", "")
        first = json.load(r)
    m = re.search(r'[?&]page=(\d+)>; rel="last"', link)
    starred = int(m.group(1)) if m else len(first)

    langs: dict[str, int] = {}
    for r in own:
        for name, n in get(f"/repos/{user}/{r['name']}/languages").items():
            langs[name] = langs.get(name, 0) + n

    # pull requests authored by the user (public), with the repo each went to
    prs, page = [], 1
    while True:
        res = search(f"/search/issues?q=author:{user}+type:pr&per_page=100&page={page}")
        prs += res["items"]
        if len(prs) >= res["total_count"] or len(res["items"]) < 100 or page >= 10:
            break
        page += 1
    pr_total = res["total_count"]

    issues_total = search(f"/search/issues?q=author:{user}+type:issue&per_page=1")["total_count"]
    reviews_total = search(f"/search/issues?q=reviewed-by:{user}+type:pr+-author:{user}&per_page=1")["total_count"]

    contributed = sorted({p["repository_url"].split("/repos/")[1] for p in prs
                          if not p["repository_url"].split("/repos/")[1].lower().startswith(user.lower() + "/")})

    # lines changed by merged pull requests
    added = removed = merged = 0
    for p in prs:
        if p.get("pull_request", {}).get("merged_at"):
            d = get(p["pull_request"]["url"])
            added += d.get("additions", 0)
            removed += d.get("deletions", 0)
            merged += 1

    # monthly activity for the chart
    months = month_starts(MONTHS)
    series = {"commits": [], "pull_requests": [], "issues": [], "reviews": []}
    for start in months:
        rng = month_range(start)
        series["commits"].append(search(f"/search/commits?q=author:{user}+author-date:{rng}&per_page=1")["total_count"])
        series["pull_requests"].append(search(f"/search/issues?q=author:{user}+type:pr+created:{rng}&per_page=1")["total_count"])
        series["issues"].append(search(f"/search/issues?q=author:{user}+type:issue+created:{rng}&per_page=1")["total_count"])
        series["reviews"].append(0 if reviews_total == 0 else
                                 search(f"/search/issues?q=reviewed-by:{user}+type:pr+-author:{user}+updated:{rng}&per_page=1")["total_count"])

    return {
        "login": user,
        "starred": starred,
        "stars_earned": sum(r["stargazers_count"] for r in own),
        "contributed_to": len(contributed),
        "contributed_repos": contributed,
        "pull_requests": pr_total,
        "merged_prs": merged,
        "lines_added": added,
        "lines_removed": removed,
        "issues": issues_total,
        "code_reviews": reviews_total,
        "languages": langs,
        "months": [m.isoformat() for m in months],
        "series": series,
        "created_at": profile["created_at"],
    }
