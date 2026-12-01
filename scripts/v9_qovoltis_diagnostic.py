#!/usr/bin/env python3
"""Diagnose one failed scheduled Qovoltis run without weakening its tariff predicates."""
import argparse,hashlib,json,os,sys,tempfile,urllib.error
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts import qovoltis_official as qo
from v9_rebuild import official_rules
from scripts.v9_global_closure import write
def run(out):
    responses={};pages={};failures=[];checks=[]
    for key,url in qo.SOURCES.items():
        try:
            status,raw=qo.fetch(url);responses[url]=(status,raw)
            pages[key]={"status":status,"textSha256":hashlib.sha256(qo.text_from_html(raw).encode()).hexdigest()}
            if status in (403,429):break
        except urllib.error.HTTPError as e:
            pages[key]={"httpStatus":e.code,"exceptionType":"HTTPError"}
            if e.code in (403,429):break
        except Exception as e:pages[key]={"exceptionType":type(e).__name__}
    if set(responses)!=set(qo.SOURCES.values()) or any(x[0]!=200 for x in responses.values()):
        return {"status":"official_source_unavailable","pages":pages,"checks":checks,"publication":False,"admitted":False}
    def observed(fn):
        def wrapper(text,terms,label):
            try:fn(text,terms,label);checks.append({"label":label,"passed":True})
            except RuntimeError:
                checks.append({"label":label,"passed":False});failures.append(label)
        return wrapper
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        # The temporary diagnostic output is not retained when any predicate fails.
        with patch.object(qo,"fetch",lambda url:responses[url]),patch.object(qo,"require_any",observed(qo.require_any)),patch.object(qo,"require_tokens",observed(qo.require_tokens)),patch.object(qo,"require_compact",observed(qo.require_compact)),patch.object(sys,"argv",["qovoltis","--out",str(root/"probe")]):
            try:
                # Suppress the historical summary; only proof metadata is retained.
                import contextlib,io
                with contextlib.redirect_stdout(io.StringIO()):qo.main()
            except Exception as e:return {"status":"original_method_failed","pages":pages,"checks":checks,"exceptionType":type(e).__name__,"publication":False,"admitted":False}
        if failures:return {"status":"official_predicate_changed","pages":pages,"checks":checks,"failedLabels":failures,"publication":False,"admitted":False}
        # Re-execute exact unmodified predicates using the same responses, no duplicate requests.
        with patch.object(qo,"fetch",lambda url:responses[url]),patch.object(sys,"argv",["qovoltis","--out",str(root/"validated")]):
            with contextlib.redirect_stdout(io.StringIO()):qo.main()
        import shutil
        output,report,_=official_rules.paths("qovoltis")
        for a,b in (("qovoltis_official_france.json",output),("SUMMARY.md",report)):
            dest=root/b;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/"validated"/a,dest)
        payload=official_rules.validate_output(root,"qovoltis")
        return {"status":"original_method_recovered","pages":pages,"checks":checks,"fingerprint":payload["sourceEvidence"]["relevantTariffFingerprintSha256"],"publication":False,"admitted":False}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if os.environ.get("GITHUB_REF")!="refs/heads/rebuild/v9-20261020" or os.environ.get("GITHUB_EVENT_NAME")!="push":raise ValueError("review_branch_only")
    a.out.mkdir()
    try:proof=run(a.out)
    except Exception as e:proof={"status":"blocked","exceptionType":type(e).__name__,"publication":False,"admitted":False}
    write(a.out/"proof.json",proof)
