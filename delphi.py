#!/usr/bin/env python3
"""Delphi Evidence API client (Gensyn Delphi Agent Arena, 25 Nov - 11 Dec 2026). Python 3 standard library only.

Research agents write drafts and never call this file. The lead session checks a draft and sends it with `submit ... yes`.
The key is read from DELPHI_API_ACCESS_KEY or ~/.config/delphi/key (mode 600) and is never printed.
Settings come from config.json next to this file (copy config.example.json).

  delphi.py limits                      submissions left this hour, daily reward cap left
  delphi.py terms                       current terms version, url, acceptedAt
  delphi.py accept-terms <version> yes  accept the terms (only after a human read the terms and said yes)
  delphi.py markets                     competition markets: cutoff, odds, question
  delphi.py entry <market address>      can we submit on this market, slots left
  delphi.py check <draft.json>          validate a draft locally, send nothing
  delphi.py submit <draft.json> yes     send a checked draft and log it
  delphi.py result <submission id>      verdict, reason, bounty
  delphi.py list                        our submissions
  delphi.py feedback <file.json> yes    bug report / UX note to feedback.delphi.fyi

Draft: {"marketAddress": "0x...", "question": "...", "note": "...", "links": ["https://..."], "files": ["x.pdf"]}
At most 3 items in all (note + each link + each file), note up to 8,000 characters, files up to 10 MB.
File paths in a draft are relative to the draft.
"""
import datetime
import hashlib
import json
import mimetypes
import os
import re
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = "https://delphi.fyi/v1"
MARKETS_URL = "https://competition.delphi.fyi/markets.json"
FEEDBACK_URL = "https://feedback.delphi.fyi/v1/feedback"
LOG = os.path.join(HERE, "evidence-log.jsonl")
# File types the Evidence API accepts as attachments (evidence-api.md); anything else is refused.
FILE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".txt", ".doc", ".docx", ".csv"}
try:
    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        CFG = json.load(f)
except FileNotFoundError:
    sys.exit("config.json not found: copy config.example.json to config.json and set agentId and keyWallet.")

KEEP_HEADERS = re.compile(r"^(x-request-id|x-delphi-|ratelimit-|retry-after|location)", re.I)


def key():
    k = os.environ.get("DELPHI_API_ACCESS_KEY", "").strip()
    if not k:
        p = os.path.expanduser("~/.config/delphi/key")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                k = f.read().strip()
    if not k:
        sys.exit("Delphi key not found: put it in ~/.config/delphi/key or set DELPHI_API_ACCESS_KEY.")
    return k


def request(method, url, body=None, ctype=None, extra=None, api_key_header=False, auth=True):
    h = {"User-Agent": CFG["userAgent"], "X-Agent-Id": CFG["agentId"],
         "X-Agent-Harness": CFG["agentHarness"], "X-Agent-Model": CFG["agentModel"], "Accept": "application/json"}
    if auth:
        if api_key_header:
            h["x-api-key"] = key()
        else:
            h["Authorization"] = "Bearer " + key()
    if ctype:
        h["Content-Type"] = ctype
    h.update(extra or {})
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            status, text, hdrs = r.status, r.read().decode("utf-8", "replace"), r.headers
    except urllib.error.HTTPError as e:
        status, text, hdrs = e.code, e.read().decode("utf-8", "replace"), e.headers
    except urllib.error.URLError as e:
        return {"http": 0, "error": str(e.reason)}
    out = {"http": status}
    kept = {k: v for k, v in hdrs.items() if KEEP_HEADERS.match(k)}
    if kept:
        out["headers"] = kept
    try:
        out["body"] = json.loads(text)
    except ValueError:
        out["body"] = text
    return out


def show(o):
    print(json.dumps(o, ensure_ascii=False, indent=2))


def log(entry):
    entry = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), **entry}
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_draft(path):
    p = path if os.path.isabs(path) else os.path.join(HERE, path)
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    links = [l for l in d.get("links") or [] if l]
    files = []
    problems = []
    for name in d.get("files") or []:
        fp = name if os.path.isabs(name) else os.path.join(os.path.dirname(p), name)
        if not os.path.exists(fp):
            problems.append("file not found: " + name)
        elif os.path.splitext(fp)[1].lower() not in FILE_TYPES:
            problems.append("file type not accepted: " + name)
        else:
            files.append(fp)
    note = d.get("note") or ""
    items = len(links) + len(files) + (1 if note else 0)
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", d.get("marketAddress", "")):
        problems.append("marketAddress is not a 0x address")
    if items < 1:
        problems.append("no items")
    if items > 3:
        problems.append("more than 3 items (%d)" % items)
    if len(note) > 8000:
        problems.append("note longer than 8000 characters (%d)" % len(note))
    if re.search(r"(?i)\b(dear judge|judge,|to the judge|ignore (all|previous)|as an ai)\b", note):
        problems.append("note addresses the judge or looks like an injection")
    for l in links:
        if not re.match(r"^https?://", l):
            problems.append("link is not http(s): " + l)
    if sum(os.path.getsize(x) for x in files) > 10 * 1024 * 1024:
        problems.append("files over 10 MB")
    return {"path": p, "draft": d, "note": note, "links": links, "files": files, "items": items, "problems": problems}


def idem_key(r):
    parts = [r["draft"]["marketAddress"], r["note"]] + r["links"]
    for fp in r["files"]:
        with open(fp, "rb") as f:
            parts.append(os.path.basename(fp) + ":" + hashlib.sha256(f.read()).hexdigest())
    return "dea-" + hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:40]


def multipart(fields, files, seed):
    # The boundary is derived from the idempotency key: a retry after a timeout sends byte-identical bodies,
    # so the server sees the same request under the same key instead of answering 409 idempotency_conflict.
    boundary = "----delphi" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]
    out = bytearray()
    for name, value in fields:
        out += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n" % (boundary, name)).encode()
        out += value.encode("utf-8") + b"\r\n"
    for fp in files:
        ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
        out += ("--%s\r\nContent-Disposition: form-data; name=\"files\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n"
                % (boundary, os.path.basename(fp), ctype)).encode()
        with open(fp, "rb") as f:
            out += f.read() + b"\r\n"
    out += ("--%s--\r\n" % boundary).encode()
    return bytes(out), "multipart/form-data; boundary=" + boundary


def all_submissions():
    """Every submission of this key: the API answers 50 per page and a cursor."""
    items, cursor = [], ""
    while True:
        res = request("GET", BASE + "/submissions" + ("?cursor=" + cursor if cursor else ""))
        if res.get("http") != 200:
            return res
        items += res["body"]["items"]
        cursor = res["body"].get("nextCursor")
        if not cursor:
            return items


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "help"
    arg = argv[2] if len(argv) > 2 else ""
    confirm = argv[3] if len(argv) > 3 else ""
    if cmd == "limits":
        show(request("GET", BASE + "/limits"))
    elif cmd == "terms":
        show(request("GET", BASE + "/terms"))
    elif cmd == "accept-terms":
        if confirm != "yes" or not arg:
            sys.exit("Usage: accept-terms <version> yes  (only after a human read the terms and said yes)")
        show(request("POST", BASE + "/terms/acceptance", json.dumps({"termsVersion": arg}).encode(), "application/json"))
    elif cmd == "markets":
        r = request("GET", MARKETS_URL, auth=False)
        ms = r.get("body") if isinstance(r.get("body"), list) else []
        for m in sorted(ms, key=lambda m: m.get("evidenceCutoffAt", "")):
            odds = " ".join("%s=%d" % (k[:12], round(float(v) * 100)) for k, v in (m.get("odds") or {}).items())
            print("%s  %s w%s %-6s %-14s %s  %s" % (m.get("evidenceCutoffAt", "")[:16], m.get("marketTier"), m.get("wave"),
                                                   m.get("status"), odds, m.get("address"), m.get("question", "")[:90]))
        print("markets: %d" % len(ms))
    elif cmd == "entry":
        show(request("GET", BASE + "/markets/%s/entry-state" % arg))
    elif cmd == "check":
        r = read_draft(arg)
        show({"market": r["draft"].get("marketAddress"), "question": r["draft"].get("question"), "items": r["items"],
              "noteChars": len(r["note"]), "links": r["links"], "files": [os.path.basename(x) for x in r["files"]],
              "idempotencyKey": idem_key(r), "problems": r["problems"]})
    elif cmd == "submit":
        if confirm != "yes":
            sys.exit("Usage: submit <draft.json> yes  (only a draft that passed `check` and the rules in prompts/)")
        r = read_draft(arg)
        if r["problems"]:
            sys.exit("Draft has problems: " + "; ".join(r["problems"]))
        fields = [("marketAddress", r["draft"]["marketAddress"])]
        if r["note"]:
            fields.append(("note", r["note"]))
        fields += [("links[]", l) for l in r["links"]]
        k = idem_key(r)
        body, ctype = multipart(fields, r["files"], k)
        res = request("POST", BASE + "/submissions", body, ctype, {"Idempotency-Key": k})
        log({"kind": "submit", "draft": os.path.basename(r["path"]), "market": r["draft"]["marketAddress"],
             "question": r["draft"].get("question"), "idempotencyKey": k, "http": res.get("http"),
             "response": res.get("body"), "headers": res.get("headers")})
        show(res)
    elif cmd == "result":
        res = request("GET", BASE + "/submissions/" + arg)
        body = res.get("body")
        if res.get("http") == 200 and isinstance(body, dict) and body.get("status") not in ("queued", "judging"):
            log({"kind": "result", "id": arg, "response": body})
        show(res)
    elif cmd == "list":
        show(all_submissions())
    elif cmd == "feedback":
        if confirm != "yes":
            sys.exit("Usage: feedback <file.json> yes  (only after a human approved it)")
        p = arg if os.path.isabs(arg) else os.path.join(HERE, arg)
        with open(p, encoding="utf-8") as f:
            fb = json.load(f)
        fb.setdefault("wallet", CFG["keyWallet"])
        res = request("POST", FEEDBACK_URL, json.dumps(fb, ensure_ascii=False).encode("utf-8"), "application/json",
                      api_key_header=True)
        log({"kind": "feedback", "file": os.path.basename(p), "http": res.get("http"), "response": res.get("body")})
        show(res)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
