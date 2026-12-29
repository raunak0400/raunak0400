"""
Data collection for scripts/generate_dashboard.py — everything comes from the public GitHub REST API.

Kept separate from the renderer so the drawing code can be re-run from saved JSON without
spending API quota (see --from-json in generate_dashboard.py).

The last run's numbers are cached in assets/dashboard-data.json. Old months barely change, so each
run only asks for the newest two months plus two older ones in rotation (every month is re-read
about every 11 days). That is roughly 20 search calls a day instead of 100. Anything GitHub will
not answer keeps its cached value.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from github_api import ApiError, get, request, search, warn

MONTHS = 24
NEWEST = 2          # months re-read on every run
ROTATING = 2        # older months re-read on every run

# every key the renderer needs
REQUIRED = ("starred", "stars_earned", "contributed_to", "pull_requests", "lines_added",
            "lines_removed", "issues", "code_reviews", "languages")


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


def count(path: str, previous: int | None = None) -> int:
    res = search(path)
    n = res["total_count"]
    if res.get("incomplete_results") and previous is not None:
        return max(n, previous)         # GitHub cut the search short, so n may be too low
    return n


# --------------------------------------------------------------------------- #
# Each function below updates `data` in place. If it raises, data keeps the cached values.
# --------------------------------------------------------------------------- #
def add_repos(user: str, data: dict) -> None:
    repos, page = [], 1
    while True:
        chunk = get(f"/users/{user}/repos?per_page=100&type=owner&page={page}")
        repos += chunk
        if len(chunk) < 100:
            break
        page += 1
    data["stars_earned"] = sum(r["stargazers_count"] for r in repos if not r["fork"])

    langs: dict[str, int] = {}
    for r in repos:
        if r["fork"]:
            continue
        try:
            found = get(f"/repos/{user}/{r['name']}/languages")
        except ApiError as exc:
            if exc.status in (404, 451):        # repo vanished since it was listed
                continue
            raise
        for name, n in found.items():
            langs[name] = langs.get(name, 0) + n
    data["languages"] = langs


def add_starred(user: str, data: dict) -> None:
    # read the page count from the Link header of a 1-per-page request
    first, headers = request(f"/users/{user}/starred?per_page=1")
    m = re.search(r'[?&]page=(\d+)>; rel="last"', headers.get("Link", ""))
    data["starred"] = int(m.group(1)) if m else len(first)


def add_pull_requests(user: str, data: dict) -> None:
    prs, page = [], 1
    while True:
        res = search(f"/search/issues?q=author:{user}+type:pr&per_page=100&page={page}")
        prs += res["items"]
        if len(prs) >= res["total_count"] or len(res["items"]) < 100 or page >= 10:
            break
        page += 1
    data["pull_requests"] = res["total_count"]
    data["contributed_repos"] = sorted({
        repo for repo in (p["repository_url"].split("/repos/")[1] for p in prs)
        if not repo.lower().startswith(user.lower() + "/")})
    data["contributed_to"] = len(data["contributed_repos"])

    # lines changed by merged pull requests; a merged PR never changes, so each is read only once
    merged = [p["pull_request"]["url"] for p in prs if p.get("pull_request", {}).get("merged_at")]
    lines = dict(data.get("pr_lines", {}))
    data["pr_lines"] = lines                    # keeps whatever was read even if a later one fails
    for url in merged:
        if url not in lines:
            try:
                d = get(url)
                lines[url] = [d.get("additions", 0), d.get("deletions", 0)]
            except ApiError as exc:
                if exc.status not in (404, 410, 451):
                    raise
                lines[url] = [0, 0]             # gone for good
    data["merged_prs"] = len(merged)
    data["lines_added"] = sum(lines[url][0] for url in merged)
    data["lines_removed"] = sum(lines[url][1] for url in merged)


def add_issues(user: str, data: dict) -> None:
    data["issues"] = count(f"/search/issues?q=author:{user}+type:issue&per_page=1", data.get("issues"))


def add_reviews(user: str, data: dict) -> None:
    data["code_reviews"] = count(f"/search/issues?q=reviewed-by:{user}+type:pr+-author:{user}&per_page=1",
                                 data.get("code_reviews"))


def add_activity(user: str, data: dict, previous: dict) -> list[str]:
    """Monthly series for the chart. Returns the names of series that still have gaps."""
    queries = {
        "commits": "/search/commits?q=author:{u}+author-date:{r}",
        "pull_requests": "/search/issues?q=author:{u}+type:pr+created:{r}",
        "issues": "/search/issues?q=author:{u}+type:issue+created:{r}",
        "reviews": "/search/issues?q=reviewed-by:{u}+type:pr+-author:{u}+updated:{r}",
    }
    months = month_starts(MONTHS)
    keys = [m.isoformat() for m in months]

    cached = {name: {month: value
                     for month, value in zip(previous.get("months", []),
                                             previous.get("series", {}).get(name, []))
                     if value is not None}
              for name in queries}
    if data.get("code_reviews") == 0:
        cached["reviews"] = dict.fromkeys(keys, 0)

    older = months[:-NEWEST]
    turn = date.today().toordinal() * ROTATING
    due = set(months[-NEWEST:]) | {older[(turn + i) % len(older)] for i in range(ROTATING)}

    wanted = [(name, m) for name in queries for m in months
              if not (name == "reviews" and data.get("code_reviews") == 0)
              and (m in due or m.isoformat() not in cached[name])]
    wanted.sort(key=lambda item: item[1].isoformat() in cached[item[0]])    # fill gaps first

    failed = []
    for name, m in wanted:
        path = queries[name].format(u=user, r=month_range(m)) + "&per_page=1"
        try:
            cached[name][m.isoformat()] = count(path, cached[name].get(m.isoformat()))
        except ApiError as exc:
            failed.append(f"{name} {m:%b %Y}: {exc}")
    if failed:
        warn(f"{len(failed)} monthly values not refreshed, first one: {failed[0]}")

    data["months"] = keys
    data["series"] = {name: [cached[name].get(k) for k in keys] for name in queries}
    return [name for name, values in data["series"].items() if None in values]


def collect(user: str, previous: dict | None = None) -> tuple[dict, list[str]]:
    """Return (data, missing). `missing` lists values that have neither a fresh nor a cached number."""
    previous = previous or {}
    data = dict(previous)
    data["login"] = user

    for step in (add_repos, add_starred, add_pull_requests, add_issues, add_reviews):
        try:
            step(user, data)
        except ApiError as exc:
            warn(f"{step.__name__[4:]} not refreshed: {exc}")

    gaps = add_activity(user, data, previous)
    return data, [key for key in REQUIRED if key not in data] + gaps
