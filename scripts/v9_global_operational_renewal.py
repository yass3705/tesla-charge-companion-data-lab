#!/usr/bin/env python3
"""Operational renewal candidate plus precise residual routing; no supplier calls."""
import collections,json,os,subprocess,sys,tempfile
from pathlib import Path
from unittest.mock import patch
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import err
from scripts.v9_global_recurring_chains import national
from scripts.v9_g2_operator_unification import restore_receipt
from scripts.v9_swiss_shared_projection import project,ROUTES
from v9_rebuild.orchestrator import read_sources,validated_dependency,artifact_digest
from v9_rebuild.cwd_script import validate_output
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
P=json.loads((D/"global-operational-renewal-20261130.json").read_bytes())
S={s["id"]:s for s in read_sources()}
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT,text=True,timeout=60)
def expr(t):return "$"+"{{ "+t+" }}"
def normalized(doc):
    # Only volatile top-level generation timestamps, never tariff fields/identity.
    return {k:v for k,v in doc.items() if k not in ("generatedAt","updatedAt","retrievedAt")}
def receipt(sid):
    path=S.get(sid,{}).get("evidence")
    if not path:return None
    return json.loads((ROOT/path).read_bytes())
def filepaths(sid):
    r=receipt(sid) or {}
    return {x["path"] for x in r.get("files",r.get("sourceFiles",[]))}
def candidate(out,selected,base):
    cron=P["sharedSwiss"]["proposedCronUtc"]
    old=yaml.load(base,Loader=yaml.BaseLoader)
    need(cron in [x["cron"] for x in old["on"]["schedule"]],"shared_cron")
    need(all(sid not in json.dumps(old["jobs"]) for sid in selected),"duplicate_route")
    head=git("rev-parse","HEAD").strip()
    j=["  swiss-shared-projection:",
       "    if: github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.event.schedule == '"+cron+"'",
       "    runs-on: ubuntu-24.04","    timeout-minutes: 60","    steps:",
       "      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262","        with:","          ref: "+head,"          persist-credentials: false",
       "      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065","        with:","          python-version: '3.11'",
       "      - name: Acquire national inventory once and project independently","        id: collect","        run: |","          set +e",
       '          python scripts/v9_swiss_shared_projection.py --out "$RUNNER_TEMP/swiss" --routes '+" ".join(selected),
       "          code=$?","          echo \"code=$code\" >> \"$GITHUB_OUTPUT\"",'          test -f "$RUNNER_TEMP/swiss/projections/generation.json"',
       "      - name: Verify safe output","        id: safe","        if: always() && steps.collect.outcome == 'success'","        run: |",
       '          python scripts/public_safety_check.py "$RUNNER_TEMP/swiss"',
       "          python - <<'PY'","          import json,os","          from pathlib import Path",
       '          r=json.loads((Path(os.environ["RUNNER_TEMP"])/"swiss/projections/generation.json").read_text())',
       '          with open(os.environ["GITHUB_OUTPUT"],"a") as f:',
       '              for sid,row in r["rows"].items(): print(sid.replace(":","_")+"="+row["status"],file=f)',
       "          PY",
       "      - name: Preserve shared national generation","        if: always() && steps.safe.outcome == 'success'",
       "        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:",
       "          name: tcc-v9-swiss-national-generation","          path: |",
       "            "+expr("runner.temp")+"/swiss/national/national.json",
       "            "+expr("runner.temp")+"/swiss/national/manifest.json",
       "            "+expr("runner.temp")+"/swiss/projections/generation.json",
       "          if-no-files-found: error","          retention-days: 30"]
    for sid in selected:
        slug=sid.replace(":","_");path=expr("runner.temp")+"/swiss/projections/"+slug
        j += ["      - name: Retain projection "+sid,"        if: always() && steps.safe.outputs."+slug+" == 'ok'",
              "        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:",
              "          name: tcc-v9-collection-"+slug,"          path: |","            "+path+"/manifest.json","            "+path+"/objects",
              "          if-no-files-found: error","          retention-days: 30",
              "      - name: Retain sanitized failure "+sid,"        if: always() && steps.safe.outcome == 'success' && steps.safe.outputs."+slug+" != 'ok'",
              "        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02","        with:",
              "          name: tcc-v9-failure-"+slug,"          path: |","            "+path+"/manifest.json","            "+path+"/failures/*/attempt-*/process.json",
              "          if-no-files-found: warn","          retention-days: 30"]
    j += ["      - name: Require complete validated generation","        if: always()",
          "        run: test '"+expr("steps.collect.outputs.code")+"' = '0' && test '"+expr("steps.safe.outcome")+"' = 'success'"]
    new=base.rstrip()+"\n\n"+"\n".join(j)+"\n"
    after=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in after.items() if k!="jobs"}=={k:v for k,v in old.items() if k!="jobs"},"global_schedule")
    need(set(after["jobs"])-set(old["jobs"])=={"swiss-shared-projection"} and all(after["jobs"][k]==v for k,v in old["jobs"].items()),"existing_jobs")
    path=out/"v9-scheduled-swiss-projection.yml.reviewed";path.write_text(new)
    return {"status":"PASS","base":P["base"],"checkout":head,"candidateSha256":sha(path.read_bytes()),"sources":selected,"cronUtc":cron,"nationalAcquisitionsPerGeneration":1,"newCronExpressions":0,"scope":"national_projection_only","freshTariffProof":False,"installed":False}
ACTIONS={
 "swiss_ecarup_chain":"bind a recurring fresh eCarUp raw station inventory and one national pin before owner -> coordinate -> finalization, EWO and EBS; archived raw data is not a renewal",
 "swiss_move_chain":"bind the exact MOVE tariff evidence and the common national generation; do not make a new tariff from archived inputs",
 "swiss_parent_and_bundle":"bind all current verified national/overlay inputs; bundle and integration must share a generation; do not promote partial sets",
 "fixed_core_continuation":"implement latest verified last-good selection and preserve price-change guards; resolve FR fixed-watch/Mobive overlap before activating",
 "france_national_dependencies":"bind to installed IRVE generation and exact Electra parent where required; do not use checked-in historic data as current input",
 "electroverse_generation":"one checkpointed tariff generation, daily/full selection, status and overlay dependent on same validated input; preserve quotas and backoff",
 "waat_generation":"bind existing inventory parent, choose single public/sharded renewal and retain checkpoint diagnostics; no duplicate Monta calls",
 "multicountry_overlap":"resolve exact operator/country/channel output paths and CLI parity before retiring or activating duplicates; BUMP tariffs separate from inventory",
 "uk_scope":"maintain operator/app distinct scoped tariffs; bind official feeds and nonblocking exceptions without expanding coverage",
 "belgium_archive":"keep archive-only gap reconciliation distinct from live NAP; qualify a real recurring child only if its inputs can be renewed"
}
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    need(git("rev-parse",P["base"]+":.github/workflows/v9-scheduled.yml").strip()==P["mainWorkflowBlob"],"main_workflow_blob")
    base=git("show",P["base"]+":.github/workflows/v9-scheduled.yml")
    a=P["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        old=json.loads(z.read("global-results.json"))["rows"]
        need(len(old)==len({r["source"] for r in old})==62,"scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in old),"individual_equality")
    group={sid:k for k,ids in P["groups"].items() for sid in ids}
    need(sum(map(len,P["groups"].values()))==len(group)==54 and set(group)=={r["source"] for r in old if r["status"]!="preserved_disposition"},"route_groups")
    rows={r["source"]:{"source":r["source"],"priorEvidence":r,"status":"preserved_disposition" if r["source"] not in group else "contract_implementation_required","supplierCalls":0} for r in old}
    selected=[]
    with tempfile.TemporaryDirectory() as t:
        temp=Path(t);pin,m=national(temp)
        generation=project(temp/"projection",pin,m["sha256"],ROUTES)
        write(out/"swiss-projection-generation.json",generation)
        for sid in ROUTES:
            r=rows[sid];r["execution"]=generation["rows"][sid];r["status"]="projection_contract_blocked"
            if r["execution"]["status"]!="ok":continue
            try:
                spec=S[sid];stage=temp/(sid.replace(":","_")+"-signed");stage.mkdir()
                rec=restore_receipt(spec["evidence"],stage)
                need(rec["sourceId"]==sid and rec["technicalValidation"]=="PASS","source_receipt")
                with patch.dict(os.environ,TCC_CH_OICP_FILE=str(pin),TCC_CH_OICP_SHA256=m["sha256"]):
                    new=validated_dependency(temp/"projection"/sid.replace(":","_"),sid,spec["module"])
                    expected=validate_output(stage,spec["method"]);actual=validate_output(new,spec["method"])
                # Compare the actual tariff document, not only the validation report.
                f=spec["output_file"]
                need(normalized(json.loads((stage/f).read_bytes()))==normalized(json.loads((new/f).read_bytes())),"projection_semantic_parity")
                r.update(status="shared_national_projection_candidate_pass",historicalArtifactId=rec["artifactId"],nationalSha256=m["sha256"],freshTariffProof=False)
                selected.append(sid)
            except Exception as e:r.update(**err(e))
        if selected:
            try:write(out/"swiss-projection-candidate.json",candidate(out,selected,base))
            except Exception as e:
                for sid in selected:rows[sid].update(status="candidate_generation_blocked",**err(e))
    for sid,g in group.items():
        r=rows[sid];r["implementationGroup"]=g
        if sid in ROUTES:continue
        prior=r["priorEvidence"]
        r["nextImplementation"]=ACTIONS[g]
        r["registeredModule"]=S[sid]["module"]
        try:
            own=filepaths(sid)
            r["overlapProofs"]=[{"source":other,"commonArtifactPaths":sorted(own&filepaths(other)),
                                  "onlyThisSourcePaths":sorted(own-filepaths(other)),
                                  "otherAlreadyScheduled":other in base,
                                  "samePathsDoNotProveSemanticEquality":True}
                                 for other in prior.get("overlapCandidates",[])]
            r["parentContracts"]=[{"source":p["source"],"artifactSetSha256":p.get("artifactSetSha256"),"parentScheduled":p["source"] in base,"recurringSelectionRequired":True}
                                  for p in prior.get("parentProofs",[])]
            r["ownReceiptScope"]=(receipt(sid) or {}).get("acquisitionKind",(receipt(sid) or {}).get("acquisitionScope"))
            r["registeredLegacyDefinitions"]=S[sid].get("legacy_workflows",[])
        except Exception as e:r["contractEvidenceError"]=err(e)
    for sid,r in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),r)
    write(out/"global-results.json",{"rows":list(rows.values()),"installed":73,"supplierCalls":0,"publication":False})
    write(out/"summary.json",{"accounted":62,"projectionExecutions":len(ROUTES),"candidateSources":[s for s in selected if rows[s]["status"]=="shared_national_projection_candidate_pass"],"outcomes":dict(collections.Counter(r["status"] for r in rows.values())),"supplierCalls":0,"publication":False})
if __name__=="__main__":main(Path(sys.argv[1]))
