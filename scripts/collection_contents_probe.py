"""Print what the newest collection archives really contain. Read only; no supplier call."""
import io, json, os, re, sys, urllib.request, zipfile
API = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/actions"

class NoAuthOnRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return urllib.request.Request(newurl)

def get(url):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"], "Accept": "application/vnd.github+json"})
    return urllib.request.build_opener(NoAuthOnRedirect).open(req, timeout=60).read()

def main(pattern, limit):
    for name in sorted(filter(None, pattern.split(","))):
        rows = json.loads(get(f"{API}/artifacts?name={name}&per_page=30"))["artifacts"]
        rows = [r for r in rows if not r["expired"] and r["workflow_run"]["head_branch"] == "main"]
        if not rows:
            print("@@", name, "NONE"); continue
        a = max(rows, key=lambda r: r["created_at"])
        z = zipfile.ZipFile(io.BytesIO(get(a["archive_download_url"])))
        print("@@", name, a["created_at"], a["workflow_run"]["id"], [(i.filename[-70:], i.file_size) for i in z.infolist()][:14])
        for i in z.infolist():
            if i.file_size > 3_000_000:
                continue
            raw = z.read(i)
            if raw[:2] == b"\x1f\x8b":
                import gzip; raw = gzip.decompress(raw)
            text = re.sub(r"\s+", " ", raw.decode("utf-8", "replace"))
            print("  --", i.filename[-60:], text[:700 if i.filename.endswith("manifest.json") else limit])

if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
