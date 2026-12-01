#!/usr/bin/env python3
"""Recurring Atlante unified and UK native candidates; no runtime admission."""
import argparse,gzip,json,os,shutil,sys,tempfile
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import write,sha,gh
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_next_residual import signed
from scripts.v9_residual_renewals import S
from scripts.v9_verified_renewal_inputs import seal,verified_state
from scripts.v9_uk_verified_price_scope import project
from scripts.atlante.extract_atlante import validate_unified
from v9_rebuild import atlante_fr_it,uk_open_feeds

ATL="FR:atlante_fr_it"
UK="UK:validated_open_feeds"
SLOTS={ATL:"17 6 * * 3",UK:"37 2 * * *"}
FILE=atlante_fr_it.UNIFIED_OUTPUT

def atlante_spec():
    # Explicit new output contract. Historical registry receipts remain unchanged.
    return dict(S[ATL],output_file=FILE.as_posix())

def atlante_seal(src,out):
    need(not out.exists(),"new_atlante_output")
    reports=validate_unified(json.loads(gzip.decompress(src.read_bytes())))
    need(set(reports)=={"FR","IT"},"atlante_country_scope")
    stage=out/"staged"
    dest=stage/FILE
    dest.parent.mkdir(parents=True)
    shutil.copy2(src,dest)
    spec=atlante_spec()
    row=seal(out,spec,stage,parent_sha=None)
    state=verified_state(out,spec)
    need({p.relative_to(state).as_posix() for p in state.rglob("*") if p.is_file()}=={FILE.as_posix()},"single_tariff_file")
    return {"artifactSetSha256":row["artifact_set_sha256"],"fileSha256":sha(src.read_bytes()),"countries":sorted(reports),"outputContract":FILE.as_posix()}

def execute(source,out):
    need(os.environ.get("GITHUB_REF")=="refs/heads/main" and os.environ.get("GITHUB_EVENT_NAME")=="schedule","scheduled_main_only")
    need(os.environ.get("SLOT")==SLOTS[source],"exact_schedule")
    need(not out.exists() and not out.resolve().is_relative_to(ROOT),"isolated_new_output")
    out.mkdir(parents=True)
    proof={"source":source,"status":"blocked","publication":False,"runtimeAdmission":False}
    try:
        if source==ATL:
            need(bool(os.environ.get("ATLANTE_API_SUBSCRIPTION_KEY")),"approved_runtime_bootstrap_required")
            atlante_fr_it.run_unified(out/"work")
            q=atlante_seal(out/"work"/FILE,out/"collection")
        else:
            uk_open_feeds.run(out/"work")
            # No implicit fresh confirmation of historical manual prices.
            # Existing last-good manual evidence is not replaced or erased.
            q=project(out/"work",out/"collection",confirmed=())
            verified_state(out/"collection",S[UK])
        proof.update(status="complete",**q)
    except Exception as e:
        proof.update(exceptionType=type(e).__name__)
    finally:
        if (out/"work").exists():shutil.rmtree(out/"work")
        if proof["status"]!="complete" and (out/"collection").exists():shutil.rmtree(out/"collection")
        write(out/"proof.json",proof)
    return 0 if proof["status"]=="complete" else 1

def candidate(base,head,sources):
    old=yaml.load(base,Loader=yaml.BaseLoader)
    def ex(s):return "$"+"{{ "+s+" }}"
    new=base.rstrip()+"\n"
    slots={x["cron"] for x in old["on"]["schedule"]}
    for sid in sources:
        slot=SLOTS[sid];need(slot in slots,"existing_slot")
        slug=sid.replace(":","_")
        job="atlante-unified-renewal" if sid==ATL else "uk-native-renewal"
        need(job not in old["jobs"] and sid not in base,"duplicate_route")
        lines=["",f"  {job}:",f"    if: github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.event.schedule == '{slot}'","    runs-on: ubuntu-24.04",f"    timeout-minutes: {120 if sid==ATL else 65}","    permissions:","      contents: read","    steps:","      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:",f"          ref: {head}","          persist-credentials: false","      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'","      - run: python -m pip install --disable-pip-version-check -q PyYAML defusedxml==0.7.1"]
        if sid==ATL:lines+=["      - name: Use preserved Atlante runtime bootstrap","        run: bash scripts/atlante/bootstrap_subscription_key.sh"]
        lines+=["      - name: Run isolated recurring collector","        id: collect","        env:","          SLOT: "+ex("github.event.schedule"),"        run: |","          set +e",f'          python scripts/v9_recurring_final_batch.py --source {sid} --out "$RUNNER_TEMP/renewal"',"          code=$?","          echo \"code=$code\" >> \"$GITHUB_OUTPUT\"",'          test -f "$RUNNER_TEMP/renewal/proof.json"',"      - name: Verify safe output","        id: safe","        if: always() && steps.collect.outcome == 'success'",'        run: python scripts/public_safety_check.py "$RUNNER_TEMP/renewal"',"      - name: Retain proof","        if: always() && steps.safe.outcome == 'success'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-renewal-proof-"+slug,"          path: "+ex("runner.temp")+"/renewal/proof.json","          if-no-files-found: error","          retention-days: 30","      - name: Retain validated collection","        if: steps.safe.outcome == 'success' && steps.collect.outputs.code == '0'","        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:","          name: tcc-v9-collection-"+slug,"          path: |","            "+ex("runner.temp")+"/renewal/collection/manifest.json","            "+ex("runner.temp")+"/renewal/collection/objects","          if-no-files-found: error","          retention-days: 30","      - name: Require complete generation","        if: always()","        run: test '"+ex("steps.collect.outputs.code")+"' = '0' && test '"+ex("steps.safe.outcome")+"' = 'success'"]
        new+="\n".join(lines)+"\n"
    after=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in old.items() if k!="jobs"}=={k:v for k,v in after.items() if k!="jobs"} and all(after["jobs"][k]==v for k,v in old["jobs"].items()),"existing_workflow_changed")
    need(len(after["jobs"])==len(old["jobs"])+len(sources),"candidate_count")
    return new

def audit(out,plan,git):
    a=plan["recurringFinalBatch"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"))
        need(old["installed"]==107 and old["publication"] is False,"prior_scope")
        rr=old["rows"]
        need(len(rr)==len({r["source"] for r in rr})==28,"prior_count")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rr),"prior_rows")
    active={r["source"] for r in rr if r["status"]!="preserved_disposition"}
    need(active==set(a["sources"]) and len(active)==20,"scope")
    rows={r["source"]:dict(r,newExecution=False) for r in rr}
    selected=[]
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        for sid in (ATL,UK):
            try:
                if sid==ATL:
                    p=plan["postBumpAudit"]
                    r=p["atlante"]
                    with archive(p["runId"],p["headSha"],r["artifactId"],r["sha256"],r["bytes"]) as z:
                        proof=json.loads(z.read("proof.json"))
                    need(proof["freshAcquisition"] is True and proof["status"]=="fresh_unified_payload_pass_cli_parity_pending","atlante_live_proof")
                    r=p["atlantePayload"]
                    with archive(p["runId"],p["headSha"],r["artifactId"],r["sha256"],r["bytes"]) as z:
                        need(z.namelist()==[FILE.name],"atlante_zip")
                        raw=z.read(FILE.name)
                    need(sha(raw)==proof["sha256"],"atlante_file_sha")
                    f=root/FILE.name;f.write_bytes(raw)
                    q=atlante_seal(f,root/"atlante")
                    bad=root/"bad.gz";bad.write_bytes(b"invalid")
                    try:atlante_seal(bad,root/"invalid")
                    except (ValueError,OSError):pass
                    else:raise ValueError("invalid_atlante_admitted")
                    need(not (root/"invalid/manifest.json").exists(),"invalid_manifest")
                    q.update(priorLiveArtifact=r["artifactId"],invalidPayloadRejected=True,cliParitySeparate=True)
                else:
                    source=root/"uk-signed";r=signed(UK,source)
                    q=project(source,root/"uk",confirmed=())
                    verified_state(root/"uk",S[UK])
                    need(q["inventoryPreserved"] and q["nativeTariffsPreserved"],"uk_native_scope")
                    q.update(signedArtifact=r["artifactId"],manualLastGoodRetainedSeparately=True)
                rows[sid]["finalRenewalBatch"]={"status":"recurring_candidate_pass","proof":q,"freshAcquisition":False}
                selected.append(sid)
            except Exception as e:
                rows[sid]["finalRenewalBatch"]={"status":"blocked","exceptionType":type(e).__name__}
            rows[sid]["newExecution"]=True
    for sid in active-{ATL,UK}:
        rows[sid]["finalRenewalBatch"]={"status":"archive_disposition_proposed" if sid in {"BE:final_gap_archive","GB:midhope_verified"} else "optional_nonblocking" if sid=="FR:electroverse_status" else "dependency_pending","priorGate":rows[sid].get("resolution",{}).get("gate"),"newAcquisition":False}
    if selected:
        base=git("show",plan["base"]+":.github/workflows/v9-scheduled.yml")
        head=git("rev-parse","HEAD").strip()
        new=candidate(base,head,selected)
        (out/"v9-scheduled-final-batch-reviewed.yml").write_text(new)
        write(out/"recurring-schedule-candidate.json",{"status":"PASS","sources":selected,"base":plan["base"],"checkout":head,"candidateSha256":sha(new.encode()),"newCronExpressions":0,"slots":{s:SLOTS[s] for s in selected},"installed":False,"supplierCalls":0})
    for sid,row in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),row)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":107,"supplierCalls":0,"publication":False,"carriedFromRun":a["runId"]})
    write(out/"summary.json",{"accounted":28,"active":20,"candidateSources":selected,"installed":107,"supplierCalls":0,"publication":False})

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--source",choices=SLOTS,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    raise SystemExit(execute(a.source,a.out))
