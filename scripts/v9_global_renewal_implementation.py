#!/usr/bin/env python3
"""Actual offline repairs and common candidate review; preserve all residual dispositions."""
import collections,hashlib,io,json,os,re,runpy,subprocess,sys,tempfile,traceback
from pathlib import Path
from unittest.mock import patch
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts"),str(ROOT/"tests")]
from scripts.v9_global_closure import write,gh,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_g2_operator_unification import restore_receipt
from v9_rebuild import france_fixed_core,spain_fixed_core,cwd_script
from scripts.swiss_national_input import validate,operator_records
import test_v9_france_fixed_core as frtest
import test_v9_spain_fixed_core as estest
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
p=json.loads((D/"global-renewal-implementation.json").read_bytes())
registry={s["id"]:s for s in json.loads((ROOT/"v9_rebuild/sources.json").read_bytes())["sources"]}
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT,text=True,timeout=60)
def load(t):return yaml.load(t,Loader=yaml.BaseLoader)
def expr(t):return "$"+"{{ "+t+" }}"
def fixed(sid,module,test,base):
    stage=base/"signed";stage.mkdir()
    r=restore_receipt(registry[sid]["evidence"],stage)
    need(r["sourceId"]==sid and r["technicalValidation"]=="PASS","parent_receipt")
    module.validate_output(stage)
    fixture=base/"fixture";fixture.mkdir()
    _,pages=test.seeds_and_pages(fixture)
    if sid.startswith("FR:"):
        pages["stations-e.com"]=pages["stations-e.com"].replace("0,54","0,59")
    seeds={f:stage/f for f in module.DATA}
    second=base/"continued"
    module.run(second,seeds=seeds,runner=test.runner_for(pages))
    report=module.validate_output(second,seeds)
    need(all(row["status"]=="unchanged" for row in report["results"]),"unchanged")
    need(not (second/"data/tariff_history").exists() or not list((second/"data/tariff_history").iterdir()),"no_duplicate_history")
    # Verify a subsequent unreviewed mutation remains rejected.
    target=second/module.DATA[0]
    doc=json.loads(target.read_bytes());doc["unexpected_unreviewed_field"]=1;target.write_text(json.dumps(doc))
    try:module.validate_output(second,seeds)
    except ValueError:pass
    else:raise ValueError("unreviewed_mutation_accepted")
    return {"status":"signed_parent_continuation_pass","parentArtifactId":r["artifactId"],"parentArtifactSetSha256":r["artifactSetSha256"],"unchangedRows":len(report["results"]),"newHistoryEntries":0,"unexpectedMutationRejected":True,"recurringParentSelectionStillRequired":True}
def swiss_parent(base):
    a=p["swiss"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        need(set(z.namelist())=={"national.json","manifest.json"},"national_entries")
        raw=z.read("national.json");m=json.loads(z.read("manifest.json"))
        need(sha(raw)==a["nationalSha"]==m["sha256"] and len(raw)==m["bytes"] and str(m["runId"])==str(a["runId"]),"national_parent")
    validate(raw);path=base/"national.json";path.write_bytes(raw)
    return path,json.loads(raw),m
def swiss_project(sid,method,prefix,parent,base):
    path,national,manifest=parent
    records,repeated=operator_records(national["EVSEData"],prefix)
    need(not repeated,"national_ambiguous")
    records={k:v for k,v in records.items() if k.startswith(prefix+"*E")}
    need(bool(records),"national_empty")
    def runner(command,**kwargs):
        old=Path.cwd()
        try:
            os.chdir(kwargs["cwd"])
            with patch.dict(os.environ,TCC_CH_OICP_FILE=str(path),TCC_CH_OICP_SHA256=manifest["sha256"]),patch("urllib.request.urlopen",side_effect=AssertionError("network forbidden")):
                runpy.run_path(command[1],run_name="__main__")
            return subprocess.CompletedProcess(command,0,stdout="",stderr="")
        finally:os.chdir(old)
    cwd_script.run(base,method,runner=runner)
    doc=cwd_script.validate_output(base,method)
    need({r["evseId"] for r in doc["evses"]}==set(records),"national_identity")
    return {"status":"shared_national_projection_pass","nationalSha256":manifest["sha256"],"nationalRetrievedAt":manifest["retrievedAt"],"evseCount":len(records),"tariffPriceFreshnessProven":False,"recurringSharedParentRequired":True}
def direct_candidate(rows,out):
    base_text=git("show",p["base"]+":.github/workflows/v9-scheduled.yml")
    need(base_text==(D/"v9-scheduled-global-six.yml.reviewed").read_text(),"main_workflow")
    baseline=load(base_text);job=baseline["jobs"]["global-qualified-renewal"]
    crons=[x["cron"] for x in baseline["on"]["schedule"]]
    selected=[]
    for sid,cron in p["cadenceCandidates"].items():
        r=rows[sid];rec=r["recipe"]
        need(r["action"]=="propose_cadence_after_overlap_review" and rec["source"]==sid and not rec["cronUtc"] and not rec["credentialRoutingNames"] and not r["overlapCandidates"],"recipe")
        need(cron not in crons and sid not in json.dumps(baseline["jobs"]),"duplicate")
        with tempfile.TemporaryDirectory() as t:
            proof=restore_receipt(registry[sid]["evidence"],Path(t))
            need(proof["artifactId"]==rec["artifactId"] and proof["runHeadSha"]==rec["ref"] and proof["acquisitionKind"]=="source_execution","exact_source")
        selected.append(dict(rec,cronUtc=[cron]))
    new_crons=[r["cronUtc"][0] for r in selected]
    new=base_text.replace("  workflow_dispatch:\n","".join("    - cron: '"+c+"'\n" for c in new_crons)+"  workflow_dispatch:\n",1)
    old_if=job["if"]
    marker="contains(fromJSON('"
    start=old_if.index(marker)+len(marker);end=old_if.index("'), github.event.schedule)",start)
    jc=json.loads(old_if[start:end])
    new_if=old_if[:start]+json.dumps(jc+new_crons,separators=(",",":"))+old_if[end:]
    new=new.replace(old_if,new_if,1)
    old_matrix=job["strategy"]["matrix"]["include"]
    additions=[]
    for r in selected:
        obj={"source":r["source"],"slug":r["source"].replace(":","_"),"ref":r["ref"],"runner":r["runner"],"timeout":int(r["timeoutMinutes"]),"node":r["node"] or ""}
        additions.append("(github.event.schedule == '"+r["cronUtc"][0]+"' && '"+json.dumps([obj],separators=(",",":"))+"')")
    tail=" || '[]') }}"
    need(old_matrix.endswith(tail),"matrix_tail")
    matrix=old_matrix[:-len(tail)]+" || "+" || ".join(additions)+tail
    new=new.replace(old_matrix,matrix,1)
    after=load(new)
    need(all(after[k]==baseline[k] for k in baseline if k not in ("on","jobs")),"global")
    need([v["cron"] for v in after["on"]["schedule"]]==crons+new_crons,"schedule")
    need({k:v for k,v in after["on"].items() if k!="schedule"}=={k:v for k,v in baseline["on"].items() if k!="schedule"},"triggers")
    need(set(after["jobs"])==set(baseline["jobs"]) and all(after["jobs"][k]==v for k,v in baseline["jobs"].items() if k!="global-qualified-renewal"),"existing_jobs")
    aj=after["jobs"]["global-qualified-renewal"]
    need(all(aj[k]==job[k] for k in job if k not in ("if","strategy")) and aj["if"]==new_if,"job_changes")
    need(aj["strategy"]["matrix"]["include"]==matrix and all(aj["strategy"][k]==v for k,v in job["strategy"].items() if k!="matrix"),"matrix")
    need(matrix.startswith(old_matrix[:-len(tail)]),"old_matrix")
    candidate=out/"v9-scheduled-two-new-cadences.yml.reviewed";candidate.write_text(new)
    write(out/"cadence-candidate.json",{"status":"PASS","base":p["base"],"sources":selected,"candidateSha256":sha(candidate.read_bytes()),"installed":False,"preservedCrons":len(crons),"newCrons":len(new_crons),"supplierCalls":0})
    return selected
def failure(e):
    # Keep useful deterministic code locations, never raw subprocess output or credential-bearing exceptions.
    frames=[{"file":Path(t.filename).name,"line":t.lineno,"function":t.name} for t in traceback.extract_tb(e.__traceback__)[-8:]]
    msg=str(e)
    safe_code=msg if re.fullmatch(r"[a-z][a-z0-9_]{2,80}",msg) else None
    return {"exceptionType":type(e).__name__,"reasonCode":safe_code,"trace":frames}
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    a=p["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        need(set(z.namelist())=={"installation-review.json","residual-actions.json","summary.json"},"prior_entries")
        prior=json.loads(z.read("residual-actions.json"));need(json.loads(z.read("installation-review.json"))["status"]=="PASS","prior_pass")
    rows={r["source"]:r for r in prior["rows"]};need(len(rows)==len(prior["rows"])==74,"scope")
    result={k:{"source":k,"status":"still_open","previousAction":v["action"],"blockers":v["priorBlockers"],"parentCandidates":v["parentCandidates"],"overlapCandidates":v["overlapCandidates"]} for k,v in rows.items()}
    for sid,r in rows.items():
        if r["action"]=="preserve_disposition":result[sid]["status"]="preserved_disposition"
    result["FR:mobive"].update(status="overlap_identified",overlapCandidates=["FR:fixed_tariff_watch"],nextAction="Retain one Mobive collection contract; do not activate both.")
    def record(sid,action):
        try:result[sid].update(action())
        except Exception as e:result[sid].update(status="implementation_check_failed",**failure(e))
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        for sid,mod,test in (("FR:fixed_tariff_core",france_fixed_core,frtest),("ES:fixed_tariff_core",spain_fixed_core,estest)):
            folder=base/sid.replace(":","_");folder.mkdir()
            record(sid,lambda sid=sid,mod=mod,test=test,folder=folder:fixed(sid,mod,test,folder))
        try:
            national=swiss_parent(base)
        except Exception as e:
            for sid in ("CH:ewd_official","CH:migrol_official"):result[sid].update(status="national_parent_restore_failed",**failure(e))
        else:
            for sid,method,prefix in (("CH:ewd_official","swiss_ewd","CH*EWD"),("CH:migrol_official","swiss_migrol","CH*MIG")):
                folder=base/sid.replace(":","_");folder.mkdir()
                record(sid,lambda sid=sid,method=method,prefix=prefix,folder=folder:swiss_project(sid,method,prefix,national,folder))
    try:
        selected=direct_candidate(rows,out)
        for r in selected:result[r["source"]].update(status="new_cadence_candidate_pass",cronUtc=r["cronUtc"])
    except Exception as e:
        for sid in p["cadenceCandidates"]:result[sid].update(status="candidate_review_failed",**failure(e))
    # Carry every remaining route without repeating already verified collection.
    ordered=[result[s] for s in sorted(result)]
    for row in ordered:
        write(out/"individual"/(row["source"].replace(":","_")+".json"),row)
    need(len(ordered)==74,"all_routes")
    write(out/"implementation-results.json",{"rows":ordered,"supplierCalls":0,"publication":False,"installed":61})
    write(out/"summary.json",{"status":"COMPLETE","outcomes":dict(collections.Counter(r["status"] for r in ordered)),"accounted":74,"supplierCalls":0,"publication":False})
if __name__=="__main__":main(Path(sys.argv[1]))
