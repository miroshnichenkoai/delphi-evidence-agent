#!/usr/bin/env python3
"""Hourly sample of English Wikipedia statistics (siteinfo API) for the article-count market.
The API response has no timestamp, so the fetch time (UTC) is recorded with each reading.

Cron (agent user): 7 * * * * /usr/bin/python3 ~/agent/samplers/wikipedia_stats.py >/dev/null 2>&1"""
import datetime, json, os, urllib.request

URL = "https://en.wikipedia.org/w/api.php?action=query&meta=siteinfo&siprop=statistics&format=json"
OUT = os.path.expanduser("~/data/wikipedia-stats.jsonl")
os.makedirs(os.path.dirname(OUT), exist_ok=True)
req = urllib.request.Request(URL, headers={"User-Agent": "delphi-evidence-agent/0.1 (hourly statistics sample)"})
at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        s = json.load(r)["query"]["statistics"]
    row = {"at": at, "articles": s["articles"], "pages": s["pages"], "edits": s["edits"]}
except Exception as e:  # keep the gap visible instead of failing silently
    row = {"at": at, "error": str(e)[:200]}
with open(OUT, "a", encoding="utf-8") as f:
    f.write(json.dumps(row) + "\n")
print(json.dumps(row))
