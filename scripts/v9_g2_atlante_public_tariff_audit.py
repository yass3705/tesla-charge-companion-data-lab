#!/usr/bin/env python3
"""Read public QualiCharge tariff metadata and audit exact Atlante EVSE coverage.
No app credentials, source replacement, ranking, or publication.
"""
import argparse, csv, gzip, hashlib, io, json, os, re, sys, unicodedata, urllib.request, urllib.error
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.v9_global_closure import gh, check_zip, sha, write
P=json.loads((ROOT/"migration/v9/g2-atlante-public-tariff-audit-request.json").read_text())
HOSTS={"www.data.gouv.fr","data.gouv.fr","proxy.transport.data.gouv.fr","transport.data.gouv.fr","static.data.gouv.fr","files.data.gouv.fr","www.qualicharge.beta.gouv.fr","qualicharge.beta.gouv.fr"}
def allowed(url):
    p=urlparse(url)
    return p.scheme=="https" and p.hostname in HOSTS and not p.username and not p.password
class PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl):raise ValueError("unapproved_redirect_host")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def fetch(url,limit):
    if not allowed(url):raise ValueError("unapproved_public_host")
    req=urllib.request.Request(url,headers={"User-Agent":"TCC-public-data-audit/1.0","Accept":"application/json,text/csv,*/*"})
    with urllib.request.build_opener(PublicRedirect()).open(req,timeout=60) as f:
        if not allowed(f.geturl()) or f.status!=200:raise ValueError("public_http_scope")
        b=f.read(limit+1)
        if len(b)>limit:raise ValueError("resource_size_bound")
        return b
def norm(x):return re.sub(r"[^A-Z0-9]","",str(x or "").upper())
def key(x):return re.sub(r"[^a-z0-9]+","_",unicodedata.normalize("NFKD",x).encode("ascii","ignore").decode().lower()).strip("_")
def main(out):
    result={"sourceId":P["sourceId"],"runId":int(os.environ["GITHUB_RUN_ID"]),"mode":P["mode"],"status":"public_evidence_unresolved","publication":False,"renewalQualified":False,"appChannelEquivalenceProven":False}
    try:
        # Exact compatibility artifact already independently reviewed; GitHub only.
        raw=gh(f"actions/artifacts/{P['referenceArtifactId']}/zip",binary=True)
        with check_zip(raw,P["referenceZipSha256"]) as z:
            m=z.read("manifest.json")
            if sha(m)!=P["referenceManifestSha256"]:raise ValueError("reference_manifest_hash")
            row=json.loads(m)["sources"][0];b=z.read(row["artifact"])
            if sha(b)!=row["sha256"]:raise ValueError("reference_file_hash")
            ref=json.loads(gzip.decompress(b))
        ids={norm(c["evseId"]) for s in ref["locations"] for c in s["connectors"]}
        if not ids:raise ValueError("reference_empty")
        result["referenceDistinctEvse"]=len(ids)
        for k in ("GH_TOKEN","GITHUB_TOKEN"):os.environ.pop(k,None)
        meta=json.loads(fetch(P["datasetUrl"],8_000_000))
        if meta["id"]!=P["datasetId"] or meta["organization"]["slug"]!=P["publisherSlug"] or meta["license"]!="lov2" or meta.get("private"):raise ValueError("dataset_scope")
        rows=[x for x in meta["resources"] if str(x.get("title","")).strip().lower()==P["resourceTitle"]]
        result["datasetId"]=meta["id"]
        result["tariffResourceCount"]=len(rows)
        if len(rows)!=1:
            result["status"]="tariff_resource_absent_or_ambiguous";return
        resource=rows[0]
        result["resource"]={"id":resource["id"],"title":resource["title"],"lastModified":resource.get("last_modified"),"format":resource.get("format")}
        if str(resource.get("format","")).lower()!="csv":raise ValueError("resource_not_csv")
        data=fetch(resource["url"],30_000_000)
        result["resource"]["sha256"]=hashlib.sha256(data).hexdigest()
        result["resource"]["bytes"]=len(data)
        text=data.decode("utf-8-sig")
        dialect=csv.Sniffer().sniff(text[:16384],delimiters=",;\t")
        reader=csv.DictReader(io.StringIO(text),dialect=dialect)
        fields=reader.fieldnames or []
        if not fields or len(fields)>200 or len(set(fields))!=len(fields):raise ValueError("csv_headers")
        # Only sanitized field labels and aggregates; never export raw resource/rows.
        result["columns"]=[key(f)[:100] for f in fields]
        evse_columns=[f for f in fields if key(f) in {"id_pdc","id_pdc_itinerance","evse_id","evseid","id_evse","evse_uid","id_point_de_recharge","charging_point_id"}]
        op_columns=[f for f in fields if key(f) in {"operateur","nom_operateur","operator","operator_name","cpo","party_id","id_operateur","cpo_id","nom_amenageur","amenageur","country_code"}]
        result["recognizedEvseColumns"]=[key(f) for f in evse_columns]
        result["recognizedOperatorColumns"]=[key(f) for f in op_columns]
        seen=set();total=atl=exact=0;atl_fields=set()
        for row in reader:
            total+=1
            if None in row:raise ValueError("csv_row_width")
            exact_ids={norm(row.get(f)) for f in evse_columns}&ids
            exact+=bool(exact_ids);seen.update(exact_ids)
            cpo=any(norm(row.get(f)).startswith("FRATL") for f in evse_columns) or any("ATLANTE" in norm(row.get(f)) or norm(row.get(f)) in {"FRATL","ATL"} for f in op_columns)
            if cpo or exact_ids:
                atl+=1
                atl_fields.update(key(f) for f in fields if str(row.get(f) or "").strip())
        result.update(status="public_tariff_resource_audited",totalRows=total,atlanteCandidateRows=atl,exactReferenceEvseRows=exact,exactReferenceEvseCount=len(seen),populatedAtlanteFields=sorted(atl_fields),channelScope="ad_hoc_not_proven_equivalent_to_myAtlante_app")
    except urllib.error.HTTPError as e:
        result.update(status="public_http_blocked",httpStatus=e.code)
    except Exception as e:
        result.update(status="public_evidence_unresolved",exceptionType=type(e).__name__)
        if str(e) in {"reference_manifest_hash","reference_file_hash","reference_empty","dataset_scope","resource_not_csv","resource_size_bound","csv_headers","csv_row_width","unapproved_public_host","unapproved_redirect_host","public_http_scope"}:result["rule"]=str(e)
    finally:
        write(out/"result.json",result);print(json.dumps(result))
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,required=True);main(ap.parse_args().out)
