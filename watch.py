#!/usr/bin/env python3
"""Release watchers for the Delphi Evidence agent. Python 3 standard library only (plus `pdftotext` for PDFs).

Each run watches one source and exits as soon as it changes, so whoever started it (a shell, a scheduler, an
agent session) wakes up on the exit. The snapshot of what changed is saved under watch-out/ next to this file.

  watch.py markets --start <ISO> --until <ISO> --interval <s>   new markets in competition markets.json
  watch.py f1      --start <ISO> --until <ISO> --interval <s>   Norris or Russell points change on formula1.com
  watch.py abares  --start <ISO> --until <ISO> --interval <s>   ABARES Australian Crop Report December 2026 is out
  watch.py mof     --start <ISO> --until <ISO> --interval <s>   MOF corporate statistics Jul-Sep 2026 PDF is out
  watch.py ito     --start <ISO> --until <ISO> --interval <s>   ITO Istanbul CPI bulletin for November 2026 is out
  watch.py adp     --start <ISO> --until <ISO> --interval <s>   ADP National Employment Report for November 2026 is out
  watch.py k8s     --start <ISO> --until <ISO> --interval <s>   git tag v1.37.4 appears in kubernetes/kubernetes
  watch.py bun     --start <ISO> --until <ISO> --interval <s>   git tag bun-v1.4.6 or later appears in oven-sh/bun
  watch.py go      --start <ISO> --until <ISO> --interval <s>   git tag go1.27.5 appears in the Go repository
  watch.py hvo     --start <ISO> --until <ISO> --interval <s>   a new HVO notice for Kilauea (daily update or alert)
  watch.py wcc     --start <ISO> --until <ISO> --interval <s>   a game of the 2026 world chess title match ends (Lichess)
  watch.py kaub    --start <ISO> --until <ISO> --interval <s>   a new BfG forecast run for the Rhine gauge Kaub (PEGELONLINE WV)
  watch.py k8src   --start <ISO> --until <ISO> --interval <s>   git tag v1.38.0-rc.1 appears in kubernetes/kubernetes
  watch.py knesset --start <ISO> --until <ISO> --interval <s>   the status of one Knesset bill changes
  watch.py senado  --start <ISO> --until <ISO> --interval <s>   the record of one Brazilian Senate bill changes
  watch.py ots-spkmg --start <ISO> --until <ISO> --interval <s> a new press release on one Austrian bill (ots.at)
  watch.py stl|vck --start <ISO> --until <ISO> --interval <s>   a new NWS forecast issuance for St. Louis (EADM7) or Vicksburg (VCKM6)

Output (stdout, one line): `EVENT <watcher> <summary> | <snapshot path>` and exit 0; `DEADLINE <watcher>` and exit 3
when --until passes; `FAILING <watcher> <error>` and exit 4 after too many consecutive fetch errors.
Fetch errors below that limit go to stderr and the watch goes on.
"""
import argparse
import dataclasses
import datetime
import html
import http.client
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
OUT = HERE / "watch-out"
MAX_ERRORS = 30
BROWSER = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-AU,en;q=0.9",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Upgrade-Insecure-Requests": "1",
}
MARKETS_URL = "https://competition.delphi.fyi/markets.json"
F1_URL = "https://www.formula1.com/en/results/2026/drivers"
ABARES_URL = "https://www.agriculture.gov.au/abares/research-topics/agricultural-outlook/australian-crop-report/december-2026"
MOF_URL = "https://www.mof.go.jp/pri/reference/ssc/results/r8.7-9.pdf"
ITO_URL = "https://ististatistik.ito.org.tr/public/files/bulten.pdf"
ADP_URL = "https://mediacenter.adp.com/press-releases"
ADP_RELEASE = re.compile(
    r'href="(https://mediacenter\.adp\.com/2026-12-0\d-ADP-National-Employment-Report-(?!Preliminary)[^"]+)"'
)
K8S_REPO = "https://github.com/kubernetes/kubernetes"
BUN_REPO = "https://github.com/oven-sh/bun"
GO_REPO = "https://go.googlesource.com/go"
BUN_TAG = re.compile(r"refs/tags/bun-v(\d+)\.(\d+)\.(\d+)$")
BUN_LAST = (1, 4, 5)
HVO_RECENT_URL = "https://volcanoes.usgs.gov/hans-public/api/notice/recent/hvo/2"
HVO_NOTICE_URL = "https://volcanoes.usgs.gov/hans-public/api/notice/getNotice/"
KILAUEA = "hi3"
WCC_TOUR_URL = "https://lichess.org/api/broadcast/qfkdt8mn"
WCC_ROUND_URL = "https://lichess.org/api/broadcast/-/-/"
NWPS_FORECAST_URL = "https://api.water.noaa.gov/nwps/v1/gauges/{gauge}/stageflow/forecast"
KAUB_WV_URL = (
    "https://pegelonline.wsv.de/webservices/rest-api/v2/stations/1d26e504-7f9e-480a-b52c-5932be6549ab/WV/measurements.json"
)


@dataclasses.dataclass(frozen=True)
class Response:
    status: int
    headers: dict[str, str]
    body: bytes


@dataclasses.dataclass(frozen=True)
class Event:
    summary: str
    snapshot: Path


class FetchError(Exception):
    """A source could not be read or did not look as expected."""


def fetch(url: str, method: str) -> Response:
    req = urllib.request.Request(url, headers=BROWSER, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return Response(r.status, {k.lower(): v for k, v in r.headers.items()}, r.read())
    except urllib.error.HTTPError as e:
        return Response(e.code, {k.lower(): v for k, v in e.headers.items()}, e.read())
    except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
        raise FetchError(f"{method} {url}: {e!r}") from e


def fetch_ok(url: str) -> Response:
    r = fetch(url, "GET")
    if r.status != 200:
        raise FetchError(f"GET {url}: HTTP {r.status}, body {r.body[:200]!r}")
    return r


def text_of(page: bytes) -> str:
    s = page.decode("utf-8", errors="replace")
    s = re.sub(r"<(script|style).*?</\1>", " ", s, flags=re.S)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)))


def pdf_text(path: Path) -> str:
    run = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, check=False)
    if run.returncode != 0:
        raise FetchError(f"pdftotext {path}: exit {run.returncode}, {run.stderr[:300]}")
    return run.stdout


def save(name: str, suffix: str, data: bytes) -> Path:
    OUT.mkdir(exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = OUT / f"{name}-{stamp}{suffix}"
    path.write_bytes(data)
    return path


def market_addresses(body: bytes) -> set[str]:
    data = json.loads(body)
    if not isinstance(data, list) or not data:
        raise FetchError(f"markets.json is not a non-empty list: {body[:200]!r}")
    return {m["address"].lower() for m in data}


def f1_points(page: bytes) -> dict[str, int]:
    """Points per three-letter driver code from the formula1.com standings table."""
    s = page.decode("utf-8", errors="replace")
    start = s.find("<table")
    if start < 0:
        raise FetchError("formula1.com standings: no <table>")
    table = s[start:s.find("</table>", start)]
    points: dict[str, int] = {}
    for row in re.findall(r"<tr.*?</tr>", table, re.S):
        cells = [html.unescape(re.sub(r"<[^>]+>", " ", c)).split() for c in re.findall(r"<td.*?</td>", row, re.S)]
        if len(cells) >= 5 and cells[1] and cells[4] and cells[4][0].isdigit():
            points[cells[1][-1]] = int(cells[4][0])
    if "NOR" not in points or "RUS" not in points:
        raise FetchError(f"formula1.com standings: NOR or RUS missing in {sorted(points)}")
    return points


def watch_markets() -> Callable[[], Event | None]:
    baseline = market_addresses(fetch_ok(MARKETS_URL).body)

    def poll() -> Event | None:
        body = fetch_ok(MARKETS_URL).body
        new = market_addresses(body) - baseline
        if not new:
            return None
        markets = [m for m in json.loads(body) if m["address"].lower() in new]
        path = save("markets-new", ".json", json.dumps(markets, ensure_ascii=False, indent=1).encode())
        waves = sorted({m["wave"] for m in markets})
        return Event(f"{len(markets)} new markets, wave {waves}", path)

    return poll


def watch_f1() -> Callable[[], Event | None]:
    baseline = f1_points(fetch_ok(F1_URL).body)

    def poll() -> Event | None:
        body = fetch_ok(F1_URL).body
        current = f1_points(body)
        if (current["NOR"], current["RUS"]) == (baseline["NOR"], baseline["RUS"]):
            return None
        path = save("f1-standings", ".html", body)
        return Event(f"NOR {baseline['NOR']}->{current['NOR']}, RUS {baseline['RUS']}->{current['RUS']}", path)

    return poll


def watch_abares() -> Callable[[], Event | None]:
    """The edition page answers 403 until it is published (checked 29 Nov 2026), then 200 with the forecasts."""

    def poll() -> Event | None:
        r = fetch(ABARES_URL, "GET")
        if r.status in (403, 404):
            return None
        if r.status != 200:
            raise FetchError(f"ABARES December page: HTTP {r.status}, body {r.body[:200]!r}")
        text = text_of(r.body)
        if "heat production" not in text:
            raise FetchError(f"ABARES December page without wheat production: {text[:200]!r}")
        path = save("abares-december-2026", ".html", r.body)
        found = re.search(r"Wheat production[^.]{0,200}\.", text)
        return Event(f"ABARES December 2026 out: {found.group(0) if found else 'see page'}", path)

    return poll


def watch_mof() -> Callable[[], Event | None]:
    def poll() -> Event | None:
        r = fetch(MOF_URL, "GET")
        if r.status == 404:
            return None
        if r.status != 200 or not r.body.startswith(b"%PDF"):
            raise FetchError(f"MOF PDF: HTTP {r.status}, type {r.headers.get('content-type')}, body {r.body[:100]!r}")
        path = save("mof-r8.7-9", ".pdf", r.body)
        return Event(f"MOF Jul-Sep 2026 PDF out, {len(r.body)} bytes", path)

    return poll


def watch_ito() -> Callable[[], Event | None]:
    first = fetch(ITO_URL, "HEAD")
    if first.status != 200:
        raise FetchError(f"ITO HEAD: HTTP {first.status}")
    seen = {(first.headers.get("etag"), first.headers.get("last-modified"))}

    def poll() -> Event | None:
        head = fetch(ITO_URL, "HEAD")
        if head.status != 200:
            raise FetchError(f"ITO HEAD: HTTP {head.status}")
        version = (head.headers.get("etag"), head.headers.get("last-modified"))
        if version in seen:
            return None
        path = save("ito-bulten", ".pdf", fetch_ok(ITO_URL).body)
        text = pdf_text(path)
        if not re.search(r"2026\s+KASIM", text, re.I):
            month = re.search(r"2026\s+\w+", text)
            print(f"{utcnow().isoformat()} ito: file changed, still {month.group(0) if month else '?'}",
                  file=sys.stderr, flush=True)
            seen.add(version)
            return None
        return Event(f"ITO November 2026 bulletin, Last-Modified {head.headers.get('last-modified')}", path)

    return poll


def watch_adp() -> Callable[[], Event | None]:
    def poll() -> Event | None:
        body = fetch_ok(ADP_URL).body
        found = ADP_RELEASE.search(body.decode("utf-8", errors="replace"))
        if not found:
            return None
        path = save("adp-release", ".html", fetch_ok(found.group(1)).body)
        return Event(f"ADP release {found.group(1)}", path)

    return poll


def git_tags(repo: str, pattern: str) -> list[str]:
    """Tag refs of a remote repository matching a git ls-remote pattern (peeled `^{}` refs dropped)."""
    try:
        run = subprocess.run(["git", "ls-remote", "--tags", repo, pattern], capture_output=True, text=True,
                             timeout=120, check=False)
    except subprocess.TimeoutExpired as e:
        raise FetchError(f"git ls-remote {repo} {pattern}: timeout") from e
    if run.returncode != 0:
        raise FetchError(f"git ls-remote {repo} {pattern}: exit {run.returncode}, {run.stderr[:300]}")
    return [line.split("\t")[1] for line in run.stdout.splitlines() if not line.endswith("^{}")]


def tag_snapshot(name: str, repo: str, tags: list[str]) -> Path:
    return save(name, ".txt", f"{utcnow().isoformat()} {repo}\n{chr(10).join(tags)}\n".encode())


def watch_exact_tag(repo: str, tag: str, name: str) -> Callable[[], Callable[[], Event | None]]:
    def start() -> Callable[[], Event | None]:
        if f"refs/tags/{tag}" in git_tags(repo, tag):
            raise FetchError(f"{repo} already has {tag}, nothing to watch")

        def poll() -> Event | None:
            refs = git_tags(repo, tag)
            if f"refs/tags/{tag}" not in refs:
                return None
            return Event(f"tag {tag} is in {repo}", tag_snapshot(name, repo, refs))

        return poll

    return start


def bun_tags_after_last(refs: list[str]) -> list[str]:
    found = [m for m in map(BUN_TAG.match, refs) if m]
    return [m.group(0) for m in found if tuple(int(x) for x in m.groups()) > BUN_LAST]


def watch_bun() -> Callable[[], Event | None]:
    if bun_tags_after_last(git_tags(BUN_REPO, "bun-v*")):
        raise FetchError("oven-sh/bun already has a tag after bun-v1.4.5, nothing to watch")

    def poll() -> Event | None:
        tags = bun_tags_after_last(git_tags(BUN_REPO, "bun-v*"))
        if not tags:
            return None
        return Event(f"bun tags after 1.4.5: {', '.join(tags)}", tag_snapshot("bun-tag", BUN_REPO, tags))

    return poll


def hvo_kilauea_ids() -> set[str]:
    notices = json.loads(fetch_ok(HVO_RECENT_URL).body)
    if not isinstance(notices, list):
        raise FetchError(f"HVO recent notices is not a list: {str(notices)[:200]}")
    return {n["notice_identifier"] for n in notices if KILAUEA in n["volcano_cds_csv"].split(",")}


def watch_hvo() -> Callable[[], Event | None]:
    baseline = hvo_kilauea_ids()

    def poll() -> Event | None:
        new = sorted(hvo_kilauea_ids() - baseline)
        if not new:
            return None
        body = fetch_ok(HVO_NOTICE_URL + urllib.request.quote(new[-1], safe="")).body
        return Event(f"new Kilauea notice {new[-1]} ({len(new)} new)", save("hvo-kilauea", ".json", body))

    return poll


def wcc_rounds() -> list[dict[str, str | int | bool | None]]:
    return json.loads(fetch_ok(WCC_TOUR_URL).body)["rounds"]


def watch_wcc() -> Callable[[], Event | None]:
    """Waits for the first started round that was not finished at start to show a result on Lichess.

    Lichess marks a one-game round finished together with the result, so rounds finished after the
    watcher started still count.
    """
    finished_at_start = {r["id"] for r in wcc_rounds() if r.get("finished")}

    def poll() -> Event | None:
        now_ms = utcnow().timestamp() * 1000
        started = [r for r in wcc_rounds() if r["id"] not in finished_at_start and r["startsAt"] <= now_ms]
        if not started:
            return None
        current = json.loads(fetch_ok(WCC_ROUND_URL + str(started[0]["id"])).body)
        game = current["games"][0]
        if game.get("status") not in ("1-0", "0-1", "½-½"):
            return None
        path = save("wcc-" + str(started[0]["id"]), ".json", json.dumps(current, ensure_ascii=False, indent=1).encode())
        names = " - ".join(p["name"] for p in game["players"])
        return Event(f"{started[0]['name']}: {names} {game['status']}", path)

    return poll


def kaub_run_start() -> tuple[str, bytes]:
    body = fetch_ok(KAUB_WV_URL).body
    rows = json.loads(body)
    if not rows:
        raise FetchError("Kaub WV series is empty")
    return str(rows[0]["initialized"]), body


def watch_kaub() -> Callable[[], Event | None]:
    """Waits for the BfG forecast run for Kaub to be replaced by a newer one."""
    baseline, _ = kaub_run_start()

    def poll() -> Event | None:
        run, body = kaub_run_start()
        if run == baseline:
            return None
        return Event(f"new BfG Kaub run initialized {run}", save("kaub-wv", ".json", body))

    return poll


def nwps_issued(gauge: str) -> tuple[str, bytes]:
    body = fetch_ok(NWPS_FORECAST_URL.format(gauge=gauge)).body
    issued = json.loads(body).get("issuedTime")
    if not issued:
        raise FetchError(f"NWPS forecast for {gauge} has no issuedTime: {body[:200]!r}")
    return str(issued), body


def watch_nwps_issue(gauge: str) -> Callable[[], Callable[[], Event | None]]:
    """Factory: waits for a new official NWS forecast issuance for one NWPS gauge."""

    def make() -> Callable[[], Event | None]:
        baseline, _ = nwps_issued(gauge)

        def poll() -> Event | None:
            issued, body = nwps_issued(gauge)
            if issued == baseline:
                return None
            return Event(f"new NWS forecast for {gauge} issued {issued}", save(f"nwps-{gauge}", ".json", body))

        return poll

    return make


JsonPath = tuple[str | int, ...]


def json_value(body: bytes, path: JsonPath) -> str:
    node = json.loads(body)
    for key in path:
        node = node[key]
    return json.dumps(node, ensure_ascii=False)


def watch_json_value(make_url: Callable[[], str], path: JsonPath, name: str) -> Callable[[], Callable[[], Event | None]]:
    """Factory: waits for the JSON value at `path` to change from its value at start.

    `make_url` is called on every poll, so it can add a cache-busting parameter for edge-cached APIs.
    """

    def make() -> Callable[[], Event | None]:
        baseline = json_value(fetch_ok(make_url()).body, path)

        def poll() -> Event | None:
            body = fetch_ok(make_url()).body
            current = json_value(body, path)
            if current == baseline:
                return None
            return Event(f"{name}: {path} {baseline} -> {current}", save(name, ".json", body))

        return poll

    return make


def ots_ids(page: bytes) -> set[str]:
    return set(re.findall(r"OTS_\d{8}_OTS\d{4}", page.decode("utf-8", errors="replace")))


def watch_ots_query(query: str, name: str) -> Callable[[], Callable[[], Event | None]]:
    """Factory: waits for a new press release on ots.at matching a search query."""
    url = f"https://www.ots.at/suche?query={urllib.parse.quote(query)}"

    def make() -> Callable[[], Event | None]:
        baseline = ots_ids(fetch_ok(url).body)
        if not baseline:
            raise FetchError(f"GET {url}: no OTS ids found, the page layout may have changed")

        def poll() -> Event | None:
            body = fetch_ok(url).body
            new = ots_ids(body) - baseline
            if not new:
                return None
            return Event(f"{name}: new OTS releases {sorted(new)}", save(name, ".html", body))

        return poll

    return make


KNESSET_BILL_URL = "https://knesset.gov.il/OdataV4/ParliamentInfo/KNS_Bill(2245672)?$select=Id,StatusID,LastUpdatedDate"
SENADO_PROCESSO_URL = "https://legis.senado.leg.br/dadosabertos/processo.json?codigoMateria=171663"


def senado_processo_url() -> str:
    """The Senate open-data edge cache keeps answers up to 30 min; an unknown parameter bypasses it."""
    return f"{SENADO_PROCESSO_URL}&x={int(time.time())}"


WATCHERS: dict[str, Callable[[], Callable[[], Event | None]]] = {
    "markets": watch_markets,
    "knesset": watch_json_value(lambda: KNESSET_BILL_URL, ("StatusID",), "knesset-bill"),
    "senado": watch_json_value(senado_processo_url, (0, "dataUltimaAtualizacao"), "senado-171663"),
    "ots-spkmg": watch_ots_query("Strompreiskrisenmechanismus", "ots-spkmg"),
    "f1": watch_f1,
    "abares": watch_abares,
    "mof": watch_mof,
    "ito": watch_ito,
    "adp": watch_adp,
    "k8s": watch_exact_tag(K8S_REPO, "v1.37.4", "k8s-tag"),
    "k8src": watch_exact_tag(K8S_REPO, "v1.38.0-rc.1", "k8src-tag"),
    "bun": watch_bun,
    "go": watch_exact_tag(GO_REPO, "go1.27.5", "go-tag"),
    "hvo": watch_hvo,
    "wcc": watch_wcc,
    "kaub": watch_kaub,
    "stl": watch_nwps_issue("EADM7"),
    "vck": watch_nwps_issue("VCKM6"),
}


def utc(value: str) -> datetime.datetime:
    t = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise argparse.ArgumentTypeError(f"time needs a zone: {value}")
    return t


def utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def run(name: str, start: datetime.datetime, until: datetime.datetime, interval_s: int) -> int:
    while utcnow() < start:
        time.sleep(min(60.0, (start - utcnow()).total_seconds()))
    errors = 0
    poll: Callable[[], Event | None] | None = None
    while utcnow() < until:
        try:
            if poll is None:
                poll = WATCHERS[name]()
            event = poll()
            errors = 0
        except (FetchError, json.JSONDecodeError, KeyError) as e:
            errors += 1
            print(f"{utcnow().isoformat()} {name} error {errors}/{MAX_ERRORS}: {e}", file=sys.stderr, flush=True)
            if errors >= MAX_ERRORS:
                print(f"FAILING {name} {e}", flush=True)
                return 4
            event = None
        if event:
            print(f"EVENT {name} {event.summary} | {event.snapshot}", flush=True)
            return 0
        time.sleep(interval_s)
    print(f"DEADLINE {name}", flush=True)
    return 3


def main() -> int:
    p = argparse.ArgumentParser(description="Watch one release source and exit when it changes.")
    p.add_argument("watcher", choices=sorted(WATCHERS))
    p.add_argument("--start", type=utc, required=True, help="ISO time with zone to start polling")
    p.add_argument("--until", type=utc, required=True, help="ISO time with zone to give up")
    p.add_argument("--interval", type=int, required=True, help="seconds between polls")
    a = p.parse_args()
    return run(a.watcher, a.start, a.until, a.interval)


if __name__ == "__main__":
    sys.exit(main())
