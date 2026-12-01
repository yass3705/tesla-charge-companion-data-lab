#!/usr/bin/env python3
"""Use the existing WAAT job once; seal legacy output and keep separate partial evidence."""
import argparse,gzip,json,os,subprocess,sys,tempfile
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import sha,write
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_waat_narrow_evidence import export_map,detail_from_map,SCOPE
from scripts.v9_verified_renewal_inputs import verified_state
from v9_rebuild import waat_monta_sharded as ws
from v9_rebuild.orchestrator import artifact_digest,run_isolated_process,read_sources
from tests.test_v9_waat_inventory import FixtureRunner
from tests.test_v9_waat_monta_public import archived_fixture
from v9_rebuild.cwd_script import run as inventory_run
SID="FR:waat_monta_sharded"
PARENT="FR:waat_inventory"
ADAPTER="c7b88558d5118bebdb4a62ca355d7e6eb2d078529cf65eb87159755abc15cad1"
OLD="03b4b1cc31b68c442d38bb887c0761a106b4850f"
def capture_runner(map_path,execute=run_isolated_process):
    def runner(command,**kw):
        need(Path(command[1]).name=="waat_monta_sharded.py","collector_scope")
        env=dict(kw.pop("env"));env.pop("WAAT_SHARED_MAP",None);env["WAAT_RETAIN_NARROW_MAP"]="1"
        result=execute(command,env=env,**kw)
        if result.returncode:return result
        staged=Path(command[command.index("--out")+1])
        ws.validate_output(staged)
        try:
            export_map(staged,map_path)
        except Exception:
            map_path.unlink(missing_ok=True)
        # Remove sidecar fields before the established legacy adapter seals output.
        for i in range(ws.SHARD_COUNT):
            path=staged/ws.shard_path(i);v=ws.read_gzip(path)
            v.pop("sharedMapScope",None)
            for s in v["stations"]:s.pop("publicMap",None)
            path.write_bytes(gzip.compress(json.dumps(v,separators=(",",":")).encode(),mtime=0))
        ws.merge(staged);ws.validate_output(staged)
        return result
    return runner
def collect_detail(chain,out,fixture=None,*,check_environment=True):
    if check_environment:
        need(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="schedule","scheduled_main_only")
    need(not out.exists() and not out.resolve().is_relative_to(ROOT),"isolated_output")
    out.mkdir()
    report={"status":"blocked","publication":False,"admitted":False}
    try:
        p=json.loads((chain/"chain-result.json").read_bytes())
        need(p["mode"]=="waat" and p["publication"] is False and p["rows"][SID]["status"]=="ok","legacy_chain")
        if check_environment:
            need(str(p["parent"]["runId"])==os.environ["GITHUB_RUN_ID"] and p["parent"]["headSha"]==os.environ["GITHUB_SHA"],"same_run")
        specs={s["id"]:s for s in read_sources()}
        inventory=verified_state(chain/"parent",dict(specs[PARENT],manifest_sha256=ADAPTER))
        legacy=verified_state(chain/"collections"/SID.replace(":","_"),specs[SID])
        d=artifact_digest(legacy)[0]
        need(d==p["rows"][SID]["artifactSetSha256"],"legacy_digest")
        map_path=chain/"narrow-map.json";digest=sha(map_path.read_bytes())
        m=json.loads(map_path.read_bytes())
        need(m["scope"]==SCOPE and m["inventorySha256"]==sha((inventory/ws.INPUT).read_bytes())==sha((legacy/ws.INPUT).read_bytes()),"map_inventory")
        os.environ.pop("GH_TOKEN",None);os.environ.pop("GITHUB_TOKEN",None)
        q=detail_from_map(inventory,out/"detail",map_path,digest,fixture)
        need(artifact_digest(legacy)[0]==d and sha(map_path.read_bytes())==digest,"parent_modified")
        report.update(q,status="partial_narrow_evidence_only",legacyArtifactSetSha256=d,parent=p["parent"])
        write(out/"map.json",m)
    except Exception as e:
        report.update(exceptionType=type(e).__name__)
        # Never publish partially validated payload.
        import shutil
        shutil.rmtree(out/"detail",ignore_errors=True)
        (out/"map.json").unlink(missing_ok=True)
    write(out/"proof.json",report)
    return 0 if report["status"]=="partial_narrow_evidence_only" else 1
def test(root):
    inv=root/"inventory";inventory_run(inv,"waat_inventory",runner=FixtureRunner())
    f=archived_fixture(root);raw=json.loads(f.read_text())["map:48.85,2.35"]["data"]
    sf=root/"shard-fixture.json";write(sf,{"FRWA2P000001":{"status":200,"data":raw}})
    ws.run(root/"legacy",inv,fixture_map=sf)
    def execute(command,**kw):
        def run_node(cmd,**nodekw):
            env=dict(nodekw.pop("env"));env["WAAT_RETAIN_NARROW_MAP"]=kw["env"]["WAAT_RETAIN_NARROW_MAP"]
            return subprocess.run(cmd,env=env,**nodekw)
        ws.run(root/"staged",inv,fixture_map=sf,runner=run_node)
        return subprocess.CompletedProcess(command,0,stdout="",stderr="")
    mp=root/"narrow-map.json"
    capture_runner(mp,execute)(["python","waat_monta_sharded.py","--out",str(root/"staged")],env={})
    x=ws.validate_output(root/"legacy");y=ws.validate_output(root/"staged")
    need(x["stations"]==y["stations"] and x["counts"]==y["counts"],"legacy_projection")
    _,parts=ws.validate_shards(root/"staged")
    need(all("sharedMapScope" not in p and all("publicMap" not in s for s in p["stations"]) for p in parts),"legacy_shard_shape")
    before=artifact_digest(root/"staged")[0]
    data=json.loads(f.read_text());data["map:48.85,2.35"]={"status":429,"data":None}
    df=root/"detail-only.json";write(df,data)
    q=detail_from_map(inv,root/"detail",mp,sha(mp.read_bytes()),df)
    need(q["groups"]==1 and artifact_digest(root/"staged")[0]==before,"detail_parent")
    try:detail_from_map(inv,root/"bad",mp,"0"*64,df)
    except ValueError:pass
    else:raise ValueError("bad_digest_accepted")
    return dict(q,status="PASS",legacyShapePreserved=True,legacyDigestUnchanged=True,badMapDigestRejected=True,fixtureOnly=True)
def candidate(base,head):
    old=yaml.load(base,Loader=yaml.BaseLoader)
    start=base.index("  waat-same-run-chain:\n")
    import re
    end=start+1+re.search(r"(?m)^  [a-z][a-z0-9-]+:$",base[start+1:]).start()
    # Find the next job, not the current job's indented line.
    part=base[start:end]
    need("ref: "+OLD in part and "timeout-minutes: 90" in part,"legacy_pin")
    part=part.replace("ref: "+OLD,"ref: "+head,1).replace("timeout-minutes: 90","timeout-minutes: 130",1)
    part=part.replace("          GH_TOKEN: ","          WAAT_NARROW_EVIDENCE_CAPTURE: '1'\n          GH_TOKEN: ",1)
    def ex(s):return "$"+"{{ "+s+" }}"
    lines=["      - name: Collect supplemental partial WAAT evidence","        id: narrow_detail","        if: steps.safe.outcome == 'success' && steps.collect.outputs.code == '0'","        continue-on-error: true","        run: |",
    '          set +e',
    '          python scripts/v9_waat_scheduled_evidence.py --chain "$RUNNER_TEMP/chain" --out "$RUNNER_TEMP/narrow-evidence"',
    '          code=$?',
    '          test -f "$RUNNER_TEMP/narrow-evidence/proof.json" || exit 1',
    '          python scripts/public_safety_check.py "$RUNNER_TEMP/narrow-evidence" || exit 1',
    '          echo "code=$code" >> "$GITHUB_OUTPUT"',
    "      - name: Retain partial WAAT evidence or sanitized failure","        if: steps.narrow_detail.outcome == 'success'","        continue-on-error: true","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:",
    "          name: tcc-v9-waat-narrow-partial-evidence","          path: "+ex("runner.temp")+"/narrow-evidence","          if-no-files-found: error","          retention-days: 30"]
    new=base[:start]+part.rstrip()+"\n"+"\n".join(lines)+"\n\n"+base[end:]
    after=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in old.items() if k!="jobs"}=={k:v for k,v in after.items() if k!="jobs"} and set(old["jobs"])==set(after["jobs"]) and all(after["jobs"][k]==v for k,v in old["jobs"].items() if k!="waat-same-run-chain"),"unrelated_schedule_changed")
    o=old["jobs"]["waat-same-run-chain"];n=after["jobs"]["waat-same-run-chain"]
    need(o["if"]==n["if"] and o["needs"]==n["needs"] and n["steps"][-3]==o["steps"][-1],"legacy_gate")
    return new
def audit(out,plan,git):
    a=plan["waatScheduleCandidate"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"));rr=old["rows"]
        need(old["installed"]==110 and old["rawEvidenceRoutesInstalled"]==4 and old["publication"] is False and len(rr)==25,"prior_scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rr),"prior_rows")
    rows={r["source"]:dict(r,newExecution=False) for r in rr}
    need(rows["FR:waat_monta_public"]["narrowEvidenceQualification"]["status"]=="narrow_partial_candidate_fixture_pass","prior_waat")
    with tempfile.TemporaryDirectory() as t:proof=test(Path(t))
    head=git("rev-parse","HEAD").strip();new=candidate(git("show",plan["base"]+":.github/workflows/v9-scheduled.yml"),head)
    (out/"v9-scheduled-waat-reviewed.yml").write_text(new)
    ca={"status":"PASS","sources":["FR:waat_monta_public"],"candidateSha256":sha(new.encode()),"checkout":head,"newCronExpressions":0,"partialEvidenceOnly":True,"strictRenewalsQualified":0,"installed":False,"proof":proof}
    write(out/"recurring-schedule-candidate.json",ca)
    rows["FR:waat_monta_public"].update(newExecution=True,narrowScheduleCandidate=ca)
    for sid,row in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),row)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":110,"rawEvidenceRoutesInstalled":4,"publication":False,"supplierCalls":0,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":25,"active":17,"installed":110,"rawEvidenceRoutesInstalled":4,"waatScheduleCandidate":ca,"supplierCalls":0,"publication":False})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--chain",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    raise SystemExit(collect_detail(a.chain,a.out))
