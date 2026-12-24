import gzip,hashlib,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from v9_rebuild.zewatt import DATA,retain_diagnostic
class Tests(unittest.TestCase):
 def test_partial(self):
  with tempfile.TemporaryDirectory() as td:
   d=Path(td);p=d/DATA;p.parent.mkdir(parents=True)
   doc={"schemaVersion":1,"country":"FR","network":"Ze-Watt","generatedAt":"2026-12-24T00:00:00Z","summary":{"uniqueSerials":3,"companyOk":1,"companyErrors":1,"companyNotAttempted":1,"providerStop":{"status":429,"retryAfterSeconds":3600},"companyErrorStatuses":{"429":1}},"stations":[{"serial":"ZW1","ok":True,"visitorStripe":True,"normalizedPrice":{"perKwhEurTtc":.4},"error":"should not retain"},{"serial":"ZW2","ok":False,"error":"private error body"}]}
   p.write_bytes(gzip.compress(json.dumps(doc).encode()));retain_diagnostic(d)
   r=json.loads((d/"zewatt-diagnostic.json").read_bytes());b=(d/"zewatt-partial-review.json.gz").read_bytes();s=json.loads(gzip.decompress(b))
   self.assertEqual(r["checkpointSha256"],hashlib.sha256(b).hexdigest());self.assertEqual(r["providerStop"]["status"],429)
   self.assertFalse(s["publication"]);self.assertFalse(s["complete"]);self.assertEqual([x["serial"] for x in s["stations"]],["ZW1"]);self.assertNotIn("error",s["stations"][0])
 def test_refusal_before_snapshot(self):
  with tempfile.TemporaryDirectory() as td:
   d=Path(td);retain_diagnostic(d,SimpleNamespace(stdout="TCC_ZEWATT_STOP=403:0\n"),"collector_exit_nonzero")
   r=json.loads((d/"zewatt-diagnostic.json").read_bytes())
   self.assertEqual(r["providerStop"]["status"],403);self.assertFalse((d/"zewatt-partial-review.json.gz").exists())
if __name__=="__main__":unittest.main()
