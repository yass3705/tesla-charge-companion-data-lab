#!/usr/bin/env python3
"""Offline qualification of recurring chain and eCarUp exact national pin."""
import collections,json,os,re,subprocess,sys,tempfile
from pathlib import Path
from unittest.mock import patch
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from scripts.v9_global_closure import write,sha
from scripts.v9_g2_final_six_batch import archive,need
from scripts.v9_global_parent_chains import chain as dependency_chain,restore_parent,no_network_runner,err
from scripts.v9_kilowatt_chain import chain as kilowatt_chain,PARENT,CHILDREN
from scripts.swiss_national_input import validate
D=ROOT/"docs/v9-rebuild/evidence/renewal-20261128"
p=json.loads((D/"global-recurring-chains.json").read_bytes())
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT,text=True,timeout=60)
def expr(t):return "$"+"{{ "+t+" }}"
def national(root):
    a=p["swiss"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        need(set(z.namelist())=={"national.json","manifest.json"},"national_entries")
        raw=z.read("national.json");m=json.loads(z.read("manifest.json"))
        need(sha(raw)==a["nationalSha"]==m["sha256"] and len(raw)==m["bytes"] and str(m["runId"])==str(a["runId"]),"national_pin")
    validate(raw);path=root/"national.json";path.write_bytes(raw)
    return path,m
def candidate(out):
    base=git("show",p["base"]+":.github/workflows/v9-scheduled.yml")
    need(base==(D/"v9-scheduled-two-new-cadences.yml.reviewed").read_text(),"main_blob")
    head=git("rev-parse","HEAD").strip();need(re.fullmatch(r"[a-f0-9]{40}",head),"checkout_pin")
    j=[
      "  kilowatt-chain:",
      "    if: github.ref == 'refs/heads/main' && github.event_name == 'schedule' && github.event.schedule == '23 4 * * 5'",
      "    runs-on: ubuntu-24.04",
      "    timeout-minutes: 30",
      "    steps:",
      "      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262",
      "        with:",
      "          ref: "+head,
      "          persist-credentials: false",
      "      - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065",
      "        with:",
      "          python-version: '3.11'",
      "      - name: Renew one parent and two dependent routes",
      "        id: collect",
      "        run: |",
      "          set +e",
      '          python scripts/v9_kilowatt_chain.py --out "$RUNNER_TEMP/kilowatt"',
      "          code=$?",
      '          echo "code=$code" >> "$GITHUB_OUTPUT"',
      '          test -f "$RUNNER_TEMP/kilowatt/chain-result.json"',
      "      - name: Verify safe output and individual statuses",
      "        id: safe",
      "        if: always() && steps.collect.outcome == 'success'",
      "        run: |",
      '          python scripts/public_safety_check.py "$RUNNER_TEMP/kilowatt"',
      "          python - <<'PY'",
      "          import json,os",
      "          from pathlib import Path",
      '          r=json.loads((Path(os.environ["RUNNER_TEMP"])/"kilowatt/chain-result.json").read_text())',
      '          with open(os.environ["GITHUB_OUTPUT"],"a") as f:',
      '              for sid,row in r["rows"].items():',
      '                  print(sid.replace(":","_")+"="+row["status"],file=f)',
      "          PY",
    ]
    for sid in (PARENT,*CHILDREN):
        slug=sid.replace(":","_");path=expr("runner.temp")+"/kilowatt/"+slug
        j += ["      - name: Retain "+sid,
              "        if: always() && steps.safe.outputs."+slug+" == 'ok'",
              "        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02",
              "        with:",
              "          name: tcc-v9-collection-"+slug,
              "          path: |",
              "            "+path+"/manifest.json",
              "            "+path+"/objects",
              "          if-no-files-found: error",
              "          retention-days: 30",
              "      - name: Retain sanitized failure "+sid,
              "        if: always() && steps.safe.outcome == 'success' && steps.safe.outputs."+slug+" != 'ok'",
              "        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02",
              "        with:",
              "          name: tcc-v9-failure-"+slug,
              "          path: |",
              "            "+path+"/manifest.json",
              "            "+path+"/failures/*/attempt-*/process.json",
              "          if-no-files-found: warn",
              "          retention-days: 30"]
    j += ["      - name: Retain generation summary",
          "        if: always() && steps.safe.outcome == 'success'",
          "        uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02",
          "        with:",
          "          name: tcc-v9-kilowatt-chain-result",
          "          path: "+expr("runner.temp")+"/kilowatt/chain-result.json",
          "          if-no-files-found: error",
          "          retention-days: 30",
          "      - name: Require complete generation",
          "        if: always()",
          "        run: test '"+expr("steps.collect.outputs.code")+"' = '0' && test '"+expr("steps.safe.outcome")+"' = 'success'"]
    new=base.rstrip()+"\n\n"+"\n".join(j)+"\n"
    old=yaml.load(base,Loader=yaml.BaseLoader);after=yaml.load(new,Loader=yaml.BaseLoader)
    need({k:v for k,v in after.items() if k!="jobs"}=={k:v for k,v in old.items() if k!="jobs"},"global_schedule")
    need(set(after["jobs"])-set(old["jobs"])=={"kilowatt-chain"} and all(after["jobs"][k]==v for k,v in old["jobs"].items()),"old_jobs")
    need(p["kilowatt"]["cronUtc"] in [r["cron"] for r in old["on"]["schedule"]],"existing_cron")
    path=out/"v9-scheduled-kilowatt-chain.yml.reviewed";path.write_text(new)
    return {"status":"PASS","base":p["base"],"checkout":head,"candidateSha256":sha(path.read_bytes()),"sources":p["kilowatt"]["routes"],"cronUtc":p["kilowatt"]["cronUtc"],"newCronExpressions":0,"supplierCalls":0,"firstScheduledGeneration":False}
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    a=p["previous"]
    with archive(a["runId"],a["headSha"],a["artifactId"],a["artifactZipSha256"],a["artifactZipBytes"]) as z:
        prior=json.loads(z.read("chain-results.json"))["rows"]
        need(len(prior)==len({r["source"] for r in prior})==72,"scope")
        need(all(json.loads(z.read("individual/"+r["source"].replace(":","_")+".json"))==r for r in prior),"individual_equality")
    rows={r["source"]:dict(r) for r in prior}
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);guard=root/"offline";guard.mkdir()
        (guard/"sitecustomize.py").write_text("import socket\ndef denied(*a, **k): raise OSError('offline_network_forbidden')\nsocket.socket.connect=denied\nsocket.socket.connect_ex=denied\nsocket.create_connection=denied\nsocket.getaddrinfo=denied\n")
        try:
            path,m=national(root)
            with patch.dict(os.environ,TCC_CH_OICP_FILE=str(path),TCC_CH_OICP_SHA256=m["sha256"]):
                x=dependency_chain("CH:ecarup_finalization","CH:ecarup_coordinate",root,guard)
            rows["CH:ecarup_finalization"].update(x,nationalSha256=m["sha256"])
        except Exception as e:rows["CH:ecarup_finalization"].update(status="dependency_check_failed",**err(e))
        try:
            receipt,state=restore_parent(PARENT,root/"kilowatt-parent")
            with patch.dict(os.environ,TCC_OFFLINE_GUARD=str(guard)):
                r=kilowatt_chain(root/"kilowatt",root/"kilowatt-parent",runner=no_network_runner)
            need(r["status"]=="complete","kilowatt_chain_replay")
            for sid in CHILDREN:
                need(r["rows"][sid]["parentArtifactSetSha256"]==receipt["artifactSetSha256"],"kilowatt_same_parent")
                need(r["rows"][sid]["artifactSetSha256"]==rows[sid]["childArtifactSetSha256"],"kilowatt_child_reproducibility")
            proof=candidate(out);write(out/"kilowatt-candidate.json",proof)
            for sid in (PARENT,*CHILDREN):rows[sid].update(status="recurring_chain_candidate_pass",parentArtifactId=receipt["artifactId"],parentArtifactSetSha256=receipt["artifactSetSha256"],cronUtc=proof["cronUtc"],installed=False)
            write(out/"kilowatt-replay.json",r)
        except Exception as e:
            for sid in (PARENT,*CHILDREN):rows[sid].update(status="recurring_chain_candidate_failed",**err(e))
    for sid,row in sorted(rows.items()):write(out/"individual"/(sid.replace(":","_")+".json"),row)
    result=list(rows.values())
    write(out/"recurring-results.json",{"rows":result,"installed":63,"supplierCalls":0,"publication":False})
    write(out/"summary.json",{"accounted":72,"outcomes":dict(collections.Counter(r["status"] for r in result)),"supplierCalls":0,"publication":False})
if __name__=="__main__":main(Path(sys.argv[1]))
