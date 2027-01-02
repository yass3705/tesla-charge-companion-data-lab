"""Read-only Data Lab candidates. No TCC publication or tariff transfer."""
import collections, csv, datetime, gzip, hashlib, io, json, os, re, sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

out = Path("result")
out.mkdir(exist_ok=True)
sha = lambda b: hashlib.sha256(b).hexdigest()


def select(e):
    if e.get("publicationStatus") != "PUBLISHED":
        return "pending"
    if e.get("sourceStatus") not in ("AVAILABLE", "CHARGING", "RESERVED"):
        return "not_active_or_unknown"
    if not e.get("coordinatesWithinItalyBounds"):
        return "coordinates"
    from build_italy_pun_v9_tiles_candidate import compact_row
    return "active" if compact_row({"evses": [e]})[8] else "connector_or_power"


def retry_missing(records, ids, request, limit):
    missing = set(ids) - {str(r.get("evse_id") or "").strip() for r in records}
    retry = sorted(missing)[:limit]
    if retry:
        extra = request(retry)
        if any(r.get("evse_id") not in retry for r in extra):
            raise ValueError("unexpected recovery identity")
        records.extend(extra)
    return len(retry)


def recovery_response(request, batch, meta):
    try:
        return request(batch)
    except Exception as exc:
        if getattr(getattr(exc, "response", None), "status_code", None) != 404:
            raise
        meta["retryStatus"] = 404
        return []  # Only a missing detail group, never evidence of removal.


class Page:
    """Ten short pages standing for a long one that the register cannot serve."""
    status_code = 200

    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload

    def raise_for_status(self):
        pass


def short_pages(ask, search, lost, parts=10, most=3):
    """One record the register cannot serve makes its whole page of 1,000 fail: that page is read again in ten.
    A first short page refused too is an outage: nothing more is asked. Never after a 401, 403 or 429."""
    def post(auth, path, payload, **options):
        response = ask(auth, path, payload, **options)
        if path != search or response.status_code != 500:
            return response
        page, size = payload["page"], payload["size"]
        print(f"register page {page} of {size}: HTTP 500 {response.text[:200]!r}", flush=True)
        content, end, failed = [], {}, 0
        for k in range(parts):
            part = ask(auth, path, {"page": page * parts + k, "size": size // parts}, attempts=2)
            if part.status_code != 200:
                print(f"short page {page * parts + k}: HTTP {part.status_code}", flush=True)
                failed += 1
                if part.status_code != 500 or k == 0 and not lost and page == 0 or len(lost) + failed > most:
                    return part
                continue
            end = part.json()
            content += end.get("content") or []
            if end.get("last", True):
                break
        if not end:
            return response
        lost.extend([page] * failed)
        total = end.get("totalElements")
        return Page({"content": content, "last": bool(end.get("last", True)), "totalElements": total,
                     "totalPages": None if total is None else -(-total // size)})
    return post


def italy():
    import pun_italy_national as pun
    expected, lost = set(), []
    pun.api_post = short_pages(pun.api_post, pun.MAP_SEARCH, lost)
    original = pun.fetch_details

    def fetch(auth, ids, workers):
        expected.update(ids)
        records, meta = original(auth, ids, workers)
        if not meta["failedBatchCount"]:
            meta["retriedIds"] = retry_missing(records, ids,
                lambda batch: recovery_response(lambda group: pun.fetch_group(auth, group), batch, meta), pun.GROUP_BATCH_SIZE)
        return records, meta

    pun.fetch_details = fetch
    raw = out / "national.json.gz"
    sys.argv = ["pun", "--out", str(raw), "--report", str(out / "quality.json")]
    try:
        pun.main()
    except SystemExit as exc:
        if str(exc) != "Quality gate failures: uniqueEvseAbove50000":
            raise
    data = json.load(gzip.open(raw))
    rows = data["evses"]
    keys = [e["evseId"] for e in rows]
    missing = sorted(expected - set(keys))
    if not expected or len(keys) != len(set(keys)) or set(keys) - expected:
        raise ValueError("incomplete identities")
    report = json.loads((out / "quality.json").read_bytes())
    if report["deduplication"]["duplicateConflictRows"]:
        raise ValueError("contradictory identities")
    reasons = collections.Counter(select(e) for e in rows)
    active = {e["evseId"]: e["sourceStatus"] for e in rows if select(e) == "active"}
    if not active:
        raise ValueError("no eligible EVSE")
    # Index into original source. Never copy an aggregate AVAILABLE flag onto an EVSE.
    (out / "active.json").write_text(json.dumps(active, sort_keys=True))
    (out / "missing.json").write_text(json.dumps(missing))
    mode = "partial" if missing or lost else "complete"
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:
            print("mode="+mode, file=f)
    return dict(sourceSha=sha(raw.read_bytes()), dispositions=reasons, mode=mode,
                expected=len(expected), missing=len(missing), retried=report["fetch"]["retriedIds"],
                removalsAllowed=False, lostShortPages=len(lost), retryStatus=report["fetch"].get("retryStatus"),
                activeStatuses=collections.Counter(active.values()), total=len(rows))


def germany():
    import requests
    from bs4 import BeautifulSoup
    url = "https://www.bundesnetzagentur.de/DE/Fachthemen/ElektrizitaetundGas/E-Mobilitaet/Ladesaeulenkarte/start.htm"
    page = requests.get(url, timeout=60)
    page.raise_for_status()
    links = {urljoin(page.url, a["href"]) for a in BeautifulSoup(page.content,"html.parser").select("a[href]")
             if "ladesaeulenregister" in a["href"].lower() and ".csv" in a["href"].lower()}
    link, = links
    if urlparse(link).scheme != "https" or urlparse(link).hostname != "data.bundesnetzagentur.de":
        raise ValueError("unverified register host")
    r = requests.get(link, timeout=150, allow_redirects=False)
    if r.status_code != 200:
        raise ValueError(r.status_code)
    digest = sha(r.content)
    date = datetime.date.fromisoformat(re.search(r"(\d{4}-\d{2}-\d{2})\.csv", link).group(1))
    previous = os.getenv("LAST") or "2026-12-08-99a321c3ae6014b97be267282f8d15a98333d47d9bf373b8fefd4248135ae43d"
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-[a-f0-9]{64}",previous):
        raise ValueError("invalid previous receipt")
    if previous and str(date) < previous[:10]:
        raise ValueError("older register")
    lines = io.StringIO(r.content.decode("utf-8-sig"))
    header = next(l for l in lines if "Ladeeinrichtungs-ID" in l and "Anzahl Ladepunkte" in l)
    rows = csv.DictReader(lines, fieldnames=next(csv.reader([header], delimiter=";")), delimiter=";")
    unique, conflicts, duplicates = {}, set(), 0
    for row in rows:
        key = row["Ladeeinrichtungs-ID"]
        if not key or None in row or None in row.values() or not row["Betreiber"]:
            raise ValueError("malformed register")
        if key in unique:
            duplicates += 1
            if unique[key] != row:
                conflicts.add(key)
        unique[key] = row
    for key in conflicts:
        unique.pop(key)
    if not unique:
        raise ValueError("empty register")
    (out / "register.csv").write_bytes(r.content)
    (out / "index.json").write_text(json.dumps(dict(ids=sorted(unique), conflicts=sorted(conflicts))))
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        print("version="+str(date)+"-"+digest, file=f)
    return dict(sourceSha=digest, registerDate=str(date), source=link, previous=previous,
                unchanged=previous.endswith(digest) if previous else None, duplicates=duplicates,
                conflicts=len(conflicts), facilities=len(unique), operators=len({r["Betreiber"] for r in unique.values()}),
                points=sum(int(r["Anzahl Ladepunkte"]) for r in unique.values()))


if __name__ == "__main__":
    country = sys.argv[1]
    if country == "test":
        e = dict(publicationStatus="PUBLISHED", coordinatesWithinItalyBounds=True,
                 evseId="IT1", connectors=[dict(standard="IEC_62196_T2",maxPowerKw=22)])
        for status in ("CHARGING","RESERVED","AVAILABLE","BLOCKED","OUTOFORDER","UNKNOWN","REMOVED"):
            assert (select(dict(e,sourceStatus=status))=="active") == (status in ("AVAILABLE","RESERVED","CHARGING"))
        e.update(sourceStatus="CHARGING")
        assert select(dict(e,connectors=[])) != "active"
        assert select(dict(e,publicationStatus="WAITING_VALIDATION_DATA")) != "active"
        rows = [{"evse_id":"A"}]
        assert retry_missing(rows, ["A","B"], lambda ids:[{"evse_id":ids[0]}], 100)==1
        assert retry_missing(rows, ["A","B"], None, 100)==0
        assert retry_missing(rows, ["A","B","C"], lambda ids:[], 100)==1
        assert len(rows)==2
        def fail(code):
            err = RuntimeError()
            err.response = type("Response", (), {"status_code":code})
            raise err
        meta = {}
        assert recovery_response(fail, 404, meta)==[] and meta["retryStatus"]==404
        for code in (401,403,429,500):
            try:
                recovery_response(fail, code, {})
            except RuntimeError:
                continue
            raise AssertionError(code)
        # 2,345 identities, one of which the register cannot serve.
        def register(bad, code=500, asked=None):
            def ask(auth, path, payload, **options):
                asked is None or asked.append(payload["size"])
                start = payload["page"] * payload["size"]
                block = range(start, min(start + payload["size"], 2345))
                reply = Page({"content": list(block), "last": block.stop >= 2345, "totalElements": 2345})
                reply.status_code, reply.text = (code if bad in block else 200), ""
                return reply
            return ask
        lost, asked = [], []
        post = short_pages(register(1234, asked=asked), "map", lost)
        seen = [x for page in range(3) for x in post(None, "map", dict(page=page, size=1000)).json()["content"]]
        assert lost == [1] and sorted(seen) == [x for x in range(2345) if x // 100 != 12] and asked == [1000, 1000] + [100] * 10 + [1000]
        for code in (401, 403, 429, 503):
            asked = []
            assert short_pages(register(5, code, asked), "map", [])(None, "map", dict(page=0, size=1000)).status_code == code and asked == [1000]
        asked = []  # an outage: one short page, then nothing more
        assert short_pages(register(5, 500, asked), "map", [])(None, "map", dict(page=0, size=1000)).status_code == 500 and asked == [1000, 100]
        sys.exit()
    result = {"IT":italy,"DE":germany}[country]()
    result.update(country=country, run=os.getenv("GITHUB_RUN_ID"), code=os.getenv("GITHUB_SHA"),
                  extractor=os.getenv("EXTRACTOR"), checkedAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  publication=False, tariffUpdates=0, files={p.name:sha(p.read_bytes()) for p in out.iterdir()})
    (out / "receipt.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
