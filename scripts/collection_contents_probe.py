"""Print what the newest collection archives really contain. Read only; no supplier call."""
import io, json, os, re, sys, urllib.request, zipfile
API = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/actions"

class NoAuthOnRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return urllib.request.Request(newurl)

def get(url):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"], "Accept": "application/vnd.github+json"})
    return urllib.request.build_opener(NoAuthOnRedirect).open(req, timeout=60).read()

KEY = re.compile(r"eur|chf|price|kwh|fee|minute|tariff|rate|amount|threshold|valid|effective|status|generated|power|window|subscription", re.I)

def leaves(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from leaves(v, path + "." + k)
    elif isinstance(x, list):
        for n, v in enumerate(x[:40]):
            yield from leaves(v, f"{path}[{n}]")
    elif x is not None and (isinstance(x, (int, float)) and not isinstance(x, bool) and KEY.search(path) or
                            isinstance(x, str) and len(x) < 90 and KEY.search(path.rsplit(".", 1)[-1])):
        yield f"{path.lstrip('.')}={x}"

def main(pattern, limit):
    import gzip
    for name in sorted(filter(None, pattern.split(","))):
        rows = json.loads(get(f"{API}/artifacts?name={name}&per_page=30"))["artifacts"]
        rows = [r for r in rows if not r["expired"] and r["workflow_run"]["head_branch"] == "main"]
        if not rows:
            print("@@", name, "NONE"); continue
        a = max(rows, key=lambda r: r["created_at"])
        z = zipfile.ZipFile(io.BytesIO(get(a["archive_download_url"])))
        for i in z.infolist():
            base = i.filename.rsplit("/", 1)[-1]
            if ".json" not in base or base == "manifest.json":
                continue
            raw = z.read(i)
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            try:
                data = json.loads(raw)
            except ValueError:
                continue
            out = list(leaves(data))
            print("@@", name.removeprefix("tcc-v9-collection-"), base, a["created_at"], len(raw), "leaves", len(out))
            print("  " + " ; ".join(out)[:limit])

if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
