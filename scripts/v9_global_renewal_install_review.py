#!/usr/bin/env python3
"""Review combined scheduled routes and actionable residual contracts; no supplier calls."""
import collections,json,re,subprocess,sys
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import write
from scripts.v9_g2_final_six_batch import archive,need
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
p=json.loads((D/"global-renewal-install-review.json").read_bytes())
registry={s["id"]:s for s in json.loads((ROOT/"v9_rebuild/sources.json").read_bytes())["sources"]}
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT,text=True,timeout=60)
def load(t):return yaml.load(t,Loader=yaml.BaseLoader)
def expr(t):return "$"+"{{ "+t+" }}"
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    a=p["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        doc=json.loads(z.read("resolution.json"));rows=doc["rows"];summary=json.loads(z.read("summary.json"));recipes=json.loads(z.read("common-direct-candidates.json"))
        need(len(rows)==len({r["source"] for r in rows})==80 and summary["accounted"]==80 and summary["supplierCalls"]==0,"prior_scope")
        need(set(z.namelist())=={"resolution.json","summary.json","common-direct-candidates.json"}|{"individual/"+r["source"].replace(":","_")+".json" for r in rows},"prior_entries")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in rows),"prior_individual_equality")
    need(recipes["base"]==p["base"] and recipes["candidates"]==p["sources"],"exact_recipe")
    base=load(git("show",p["base"]+":.github/workflows/v9-scheduled.yml"))
    cand=load((D/"v9-scheduled-global-six.yml.reviewed").read_text())
    need(set(cand)==set(base) and all(cand[k]==base[k] for k in base if k not in ("on","jobs")),"global_settings")
    need({k:v for k,v in cand["on"].items() if k!="schedule"}=={k:v for k,v in base["on"].items() if k!="schedule"},"triggers")
    old=[x["cron"] for x in base["on"]["schedule"]];new=[x["cron"] for x in cand["on"]["schedule"]]
    crons=list(dict.fromkeys(r["cronUtc"][0] for r in p["sources"]))
    need(new==old+[c for c in crons if c not in old] and len(new)==len(set(new)),"cron")
    need(set(cand["jobs"])==set(base["jobs"])|{"global-qualified-renewal"} and all(cand["jobs"][k]==v for k,v in base["jobs"].items()),"existing_jobs")
    j=cand["jobs"]["global-qualified-renewal"]
    need(j["if"]=="github.ref == 'refs/heads/main' && github.event_name == 'schedule' && contains(fromJSON('"+json.dumps(crons,separators=(",",":"))+"'), github.event.schedule)","schedule_guard")
    need(j["strategy"]["fail-fast"]=="false" and j["strategy"]["max-parallel"]=="2","parallel")
    pairs=re.findall(r"\(github\.event\.schedule == '([^']+)' && '(\[.*?\])'\)",j["strategy"]["matrix"]["include"])
    need([c for c,_ in pairs]==crons,"matrix_crons")
    actual=[(cron,x) for cron,raw in pairs for x in json.loads(raw)]
    expected=[(r["cronUtc"][0],{"source":r["source"],"slug":r["source"].replace(":","_"),"ref":r["ref"],"runner":r["runner"],"timeout":int(r["timeoutMinutes"]),"node":r["node"] or ""}) for c in crons for r in p["sources"] if r["cronUtc"][0]==c]
    need(actual==expected,"matrix_exact")
    steps=j["steps"];collect=next(s for s in steps if s.get("name")=="Renew exact historical method once")
    need(collect["run"]=='python -m v9_rebuild.orchestrator --source "$SOURCE_ID" --out "$RUNNER_TEMP/v9" --workers 1 --attempts 1',"command")
    env={"SOURCE_ID":expr("matrix.source")}
    routing={k:v for r in p["sources"] for k,v in r["credentialRoutingNames"].items()}
    for k,v in routing.items():
        src=" || ".join("matrix.source == '"+r["source"]+"'" for r in p["sources"] if r["credentialRoutingNames"].get(k)==v)
        env[k]=expr("("+src+") && secrets."+v+" || ''")
    need(collect["env"]==env,"credential_scope")
    need(j["runs-on"]==expr("matrix.runner") and j["timeout-minutes"]==expr("matrix.timeout"),"runner")
    need(steps[0]["with"]=={"ref":expr("matrix.ref"),"persist-credentials":"false"} and steps[1]["with"]=={"python-version":"3.11"} and steps[2]["if"]=="matrix.node == '22'" and steps[2]["with"]=={"node-version":"22"},"runtime")
    need(base["concurrency"]==cand["concurrency"] and cand["concurrency"]["cancel-in-progress"]=="false","concurrency")
    need(all(r["source"] not in json.dumps(base["jobs"]) for r in p["sources"]),"duplicate_source")
    need(all(r["source"] in registry for r in p["sources"]),"registry")
    write(out/"installation-review.json",{"status":"PASS","base":p["base"],"sources":p["sources"],"preservedCrons":len(old),"newCrons":len(new)-len(old),"preservedJobs":len(base["jobs"]),"installed":False,"supplierCalls":0})
    pending=[r for r in rows if r["source"] not in {s["source"] for s in p["sources"]}]
    need(len(pending)==74,"residual_scope")
    results=[]
    for r in pending:
        sid=r["source"];s=registry[sid];module=s["module"]
        x={"source":sid,"priorStatus":r["status"],"module":module,"supplierCalls":0,"priorBlockers":r.get("priorBlockers",[])}
        path=ROOT/"v9_rebuild"/(module+".py")
        receipt=ROOT/s["evidence"] if s.get("evidence") else None
        docs=[]
        for f in (path,receipt):
            if f and f.is_file() and f.stat().st_size<5_000_000:docs.append(f.read_text(errors="replace"))
        literal=sorted({v for t in docs for v in re.findall(r"\b[A-Z]{2}:[a-z0-9_]+\b",t) if v in registry and v!=sid})
        parents=sorted(set(literal)|set(p["parentHypotheses"].get(sid,[])))
        x["parentCandidates"]=[{"source":v,"module":registry[v]["module"],"receipt":registry[v].get("evidence"),"literalEvidence":v in literal} for v in parents if v in registry]
        x["overlapCandidates"]=p["overlapReview"].get(sid,[])
        x["contractSignals"]={k:any(re.search(pattern,t,re.I) for t in docs) for k,pattern in {"checkpoint":"checkpoint","lastGood":"last.good|previous_state","offlineReplay":"archived|offline|pinned","parentValidation":"validated_dependency|input_dependencies","historicalSeed":"seed|baseline","rateLimit":"rate.limit|backoff|429"}.items()}
        if r["status"].startswith("preserve_"):x["action"]="preserve_disposition"
        elif r["status"]=="cadence_policy_required":
            recipe=r.get("runtime",{}).get("recipe")
            x["action"]="propose_cadence_after_overlap_review" if recipe else "restore_exact_runtime_before_cadence"
            x["proposedCadence"]="weekly_inventory" if "inventory" in sid else "daily_tariff"
            x["recipe"]=recipe
            if x["overlapCandidates"]:x["action"]="resolve_overlap_before_independent_schedule"
        elif r["status"]=="parent_contract_required":x["action"]="qualify_parent_manifest_and_rebuild_from_verified_generation" if parents else "recover_explicit_input_contract_from_module_and_receipt"
        else:x["action"]="qualify_special_contract";x["policyDisposition"]=r.get("policyDisposition")
        results.append(x)
    write(out/"residual-actions.json",{"rows":results,"count":74,"supplierCalls":0,"newCadencesInstalled":False})
    write(out/"summary.json",{"status":"PASS","candidateSources":6,"residualAccounted":74,"actions":dict(collections.Counter(x["action"] for x in results)),"supplierCalls":0,"publication":False})
if __name__=="__main__":main(Path(sys.argv[1]))
