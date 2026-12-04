import copy
import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path

from scripts.audit_electroverse_g5_real_matching import (
    apply_reviewed_nonexact, candidate_checks, read_reviewed_nonexact,
)


class ReviewedNonexactTest(unittest.TestCase):
    def setUp(self):
        self.src={"plug":"CCS","mode":"DC","kw":100,"pk":"200","connector":"2",
                  "price":True,"sig":"a"*64}
        self.dst={"plug":"CCS","mode":"DC","kw":100,"station":"National Station"}
        self.loc={"coords":(49,1),"address":"2 rue Test, 00000 Commune","country":"FR",
                  "foreign_be":False,"operator_id":"123","operator_name":"Example"}
        self.site={"coords":(49.00001,1),"address":self.loc["address"],"operator":"Example"}
        self.proof={"source":["158","200","2"],"target":["National Station","FRTESTEVSE","CCS"],
                    "method":"address","reviewStatus":"INDEPENDENT_CONNECTOR_SCOPE_REVIEW_APPROVED",
                    "reviewedDate":"2026-12-04","supplierRecordSha256":"b"*64,
                    "nationalRecordSha256":"c"*64,"tariffSignature":self.src["sig"]}
        self.approved={("123","EXAMPLE")}

    def evaluate(self, *, have_operator=True, alias=False, **kwargs):
        prior=candidate_checks(self.src,self.dst,self.loc,self.site,False,alias,True,True,1,
                               self.approved if have_operator else set(),"NOT_EVALUATED")
        options=dict(alias_confirmed=alias,close={self.dst["station"]},profiles=[self.dst],
                     siblings=[self.src],source_has_stronger_candidate=False,
                     target_has_exact=False,owner_unique=True,source_unique=True)
        return prior, apply_reviewed_nonexact(prior,self.proof,self.src,self.dst,self.loc,self.site,
                                              **(options|kwargs))

    def test_address_passes_only_with_real_scope_review_and_operator(self):
        self.site["coords"]=(50,2)
        prior, result=self.evaluate()
        self.assertEqual(prior["decision"],"UNRESOLVED_INSUFFICIENT_EVIDENCE")
        self.assertEqual(result["decision"],"MATCH_VALIDATED")
        self.assertEqual(result["method"],"address+operator")
        self.assertEqual(result["criteria"]["gps"],"NOT_APPLICABLE")
        self.assertEqual(result["reviewed_nonexact"]["supplierRecordSha256"],"b"*64)
        self.assertNotEqual(self.evaluate(have_operator=False)[1]["decision"],"MATCH_VALIDATED")

    def test_gps_positive_and_ten_metre_unrounded_limit(self):
        self.proof["method"]="gps"
        self.site["address"]=""
        _,result=self.evaluate()
        self.assertEqual((result["method"],result["decision"]),("gps+operator","MATCH_VALIDATED"))
        self.site["coords"]=(49+math.degrees(10.00025/6371000),1)
        prior,result=self.evaluate()
        self.assertEqual(prior["distance_m"],10.0)
        self.assertNotEqual(result["decision"],"MATCH_VALIDATED")
        self.assertFalse(result["reviewed_nonexact"]["guards"]["geographical_evidence"])

    def test_requires_existing_unique_alias_but_operator_may_be_missing(self):
        self.proof["method"]="validated_alias"
        self.assertNotEqual(self.evaluate()[1]["decision"],"MATCH_VALIDATED")
        _,result=self.evaluate(alias=True,have_operator=False)
        self.assertEqual(result["decision"],"MATCH_VALIDATED")
        self.assertEqual(result["criteria"]["operator"],"MISSING")
        self.assertEqual(result["method"],"validated_alias+operator_unverified")

    def test_competing_sites_evse_or_tariff_evidence_do_not_override(self):
        for extra in ({"close":{self.dst["station"],"competitor"}},
                      {"source_has_stronger_candidate":True},{"target_has_exact":True},
                      {"source_unique":False},{"owner_unique":False},
                      {"siblings":[self.src,self.src|{"connector":"3","kw":None}]},
                      {"profiles":[self.dst,self.dst|{"kw":None}]}):
            with self.subTest(extra=extra):
                self.assertNotEqual(self.evaluate(**extra)[1]["decision"],"MATCH_VALIDATED")
        self.proof["tariffSignature"]="e"*64
        self.assertFalse(self.evaluate()[1]["reviewed_nonexact"]["guards"]["reviewed_scope_identity"])

    def test_preserves_country_and_electrical_contradictions(self):
        self.loc["country"]="BE"
        self.src["kw"]=115
        prior,result=self.evaluate()
        for criterion in ("country:FAIL","power:FAIL"):
            self.assertIn(criterion,result["blocking"])
        self.assertEqual(prior["blocking"],result["blocking"])
        self.src["kw"]=100
        self.assertIn("country:FAIL",self.evaluate()[1]["blocking"])
        self.assertEqual(self.evaluate()[1]["decision"],"REJECTED_CONTRADICTION")

    def test_manifest_digest_pins_and_uniqueness(self):
        pins={"tariffManifestSha256":"1"*64}
        manifest={"schemaVersion":1,"country":"FR","pins":pins,"bindings":[self.proof]}
        with tempfile.TemporaryDirectory() as out:
            path=Path(out)/"proof.json"
            def write(doc):
                path.write_text(json.dumps(doc))
                return hashlib.sha256(path.read_bytes()).hexdigest()
            digest=write(manifest)
            self.assertEqual(len(read_reviewed_nonexact(path,digest,pins)),1)
            for wrong_sha,wrong_pins in (("9"*64,pins),(digest,{"tariffManifestSha256":"3"*64})):
                with self.assertRaises(ValueError):
                    read_reviewed_nonexact(path,wrong_sha,wrong_pins)
            duplicate=copy.deepcopy(self.proof)
            duplicate["source"][2]="3"
            manifest["bindings"].append(duplicate)
            with self.assertRaisesRegex(ValueError,"not one-to-one"):
                read_reviewed_nonexact(path,write(manifest),pins)

    def test_cli_writes_reviewed_single_connector_to_sqlite(self):
        import gzip
        import sqlite3
        import subprocess
        import sys
        from scripts import audit_electroverse_g5_real_matching as audit

        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def put(path, data):
                d=path if isinstance(path,Path) else root/path
                d.parent.mkdir(parents=True,exist_ok=True)
                payload=json.dumps(data).encode()
                d.write_bytes(gzip.compress(payload,mtime=0) if d.suffix==".gz" else payload)
                return audit.sha(d)
            addresses=["1 rue Exemple, TEST","2 rue Exemple, TEST","3 rue Exemple, TEST","4 rue Exemple, TEST"]
            stations=[[f"T{i}",f"Test {i}",addresses[i],49+i/100,1,"Example",None,None,
                      [[None,"CCS","DC",100,None,None,[f"FRTESTE{i}"]]]] for i in range(4)]
            base="data/national/france-irve-static-v9/"
            national=put(base+"all.json.gz",stations)
            put(base+"manifest.json",{"allFile":"all.json.gz","allSha256":national,
                "stationCount":4,"pdcCount":4,"sourceSha256":"a"*64})
            dynamic=put("data/national/france-irve-dynamic-status-v9.json.gz",
                {"schemaVersion":1,"country":"FR","generatedAt":"2026-12-04T00:00:00Z","sourceSha256":"b"*64,
                 "enServicePdcIds":[f"FRTESTE{i}" for i in range(4)],"records":[],"matchedPdc":4,
                 "displayExcludedPdc":0,"states":{"en_service":4,"hors_service":0,"inconnu":0}})
            put("national.json",{"nationalAllSha256":national,"nationalDynamicFileSha256":dynamic})
            put("reports/france/irve/irve-residual-crosswalk-latest.json",
                {"sources":{"static":{"sourceSha256":"a"*64},"dynamic":{"sha256":"b"*64}}})
            supplier={"pk":"9","standard":"CCS","kilowatts":100,"priceComponents":[{"value":1}]}
            sig=hashlib.sha256(audit.dump({k:supplier.get(k) for k in ("isChargingFree","priceComponents","complexPricingDetail")}).encode()).hexdigest()
            cache="data/electroverse/tariff_cache/"
            shard=put(cache+"one.json",{"stations":{str(i):{"electroverseLocationPk":str(i),
                "tariff":{"evses":[{"pk":"1","physicalReference":f"local{i}" if i<3 else "FRTESTE3","connectors":[supplier]}]}}
                for i in range(4)}})
            tariff=put(cache+"manifest.json",{"totalStations":4,"shards":[{"file":"one.json","count":4}]})
            m=put("data/electroverse/irve_location_mapping.json",{"mappings":[{"electroverseLocationPk":str(i),
                 "irveStationId":f"T{i}","electroverse":{"address":addresses[i] if i!=1 else None,
                 "lat":49+i/100,"lon":1,"operatorId":"123","country":"FR"}} for i in range(4)]})
            put("data/electroverse/live_statuses/manifest.json",{"ledger":"status.json.gz"})
            put("data/electroverse/live_statuses/status.json.gz",{})
            put("overlay/manifest.json",{"tiles":[],"statusGate":{"faultCheckedAt":"2026-12-04T00:00:00Z"}})
            review="data/platforms/electroverse/validated-mappings/"
            operator=put(review+"g5-operator-crosswalk-review.json",{"approvedPairs":[{"country":"FR",
                 "reviewStatus":"INDEPENDENT_REVIEW_APPROVED","supplierOperatorId":"123","nationalOperator":"Example",
                 "evidence":{"kind":"explicit_supplier_operator_to_cpo_link","sourceOperatorIdExplicit":True,
                 "nationalCpoIdentityExplicit":True,"supplierRecord":"fixture-e","nationalRecord":"fixture-n"}}]})
            names=("numeric-residual","s82-residual","mgp-residual","le2-residual","adp-structured-residual",
                   "p01-structured-residual","b-residual","sae-structured-residual","h01-structured-residual","generic-small-buckets")
            aliases={name+".json":put(review+name+".json",{"mappings":[{"electroverseLocationPk":"2",
                   "electroverseEvsePk":"1","physicalReference":"local2","targetPdc":"FRTESTE2",
                   "evidence":"fixture-reviewed"}] if name=="numeric-residual" else []}) for name in names}
            pins={"tariffManifestSha256":tariff,
                  "tariffShardSetSha256":hashlib.sha256(audit.dump({"one.json":shard}).encode()).hexdigest(),
                  "mappingSha256":m,"nationalAllSha256":national,"nationalDynamicSha256":dynamic,
                  "operatorRegistrySha256":operator,"aliasEvidenceSha256":aliases}
            proof=put("proof.json",{"schemaVersion":1,"country":"FR","pins":pins,"bindings":[
                  self.proof|{"source":[str(i),"1","9"],"target":[f"T{i}",f"FRTESTE{i}","CCS"],
                              "method":method,"tariffSignature":sig}
                  for i,method in enumerate(("address","gps","validated_alias"))]})
            base_args=[sys.executable,str(Path(audit.__file__).resolve()),"--checkout",tmp,"--workspace",tmp,
                       "--national-root",tmp,"--national-provenance",str(root/"national.json"),
                       "--overlay",str(root/"overlay")]
            def run(name, extra=()):
                out=root/name
                result=subprocess.run([*base_args,"--out",str(out),*extra],capture_output=True,text=True)
                self.assertEqual(result.returncode,0,result.stderr)
                with sqlite3.connect(out/"g5-matching.sqlite") as db:
                    return db.execute("SELECT n.station_id,c.method,c.decision FROM candidate c "
                        "JOIN national_connector n ON c.national_id=n.id ORDER BY n.station_id").fetchall()
            baseline=run("baseline")
            reviewed=run("reviewed",["--reviewed-nonexact",str(root/"proof.json"),"--reviewed-nonexact-sha",proof])
            self.assertEqual([x[2] for x in baseline].count("MATCH_VALIDATED"),1)
            self.assertEqual(reviewed,[
                ("T0","address+operator","MATCH_VALIDATED"),("T1","gps+operator","MATCH_VALIDATED"),
                ("T2","validated_alias+operator","MATCH_VALIDATED"),("T3","exact+operator","MATCH_VALIDATED")])
            self.assertEqual(baseline[-1],reviewed[-1])
