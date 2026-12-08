"""Isolated REVE handoff: validated generation to exact physical connector offers."""
import copy
import gzip
import json
from pathlib import Path
import tempfile

from scripts import scheduled_v9_reve_candidate as runner
from scripts.reve_exact_connector_guard import inspect_energy
from v9_rebuild.canonical import key, validate
from v9_rebuild.reve_stream import FILES, validate_checkpoint, validate_data


def prepare(run, job, *, approved_head, get, previous_run_id):
    """Only import a newly completed, original run from the named REVE job."""
    rid=run.get("id")
    if (type(rid) is not int or rid <= previous_run_id or run.get("head_sha") != approved_head
            or run.get("head_branch")!="main" or run.get("workflow_id")!=runner.WORKFLOW
            or run.get("repository",{}).get("full_name")!=runner.REPO
            or run.get("display_title")!=runner.TITLE or run.get("status")!="completed"
            or run.get("event") not in {"schedule","workflow_dispatch"} or run.get("run_attempt")!=1
            or job.get("name")!="reve" or job.get("status")!="completed" or job.get("conclusion")!="success"
            or job.get("run_id")!=rid or job.get("head_sha")!=approved_head):
        raise ValueError("Untrusted or stale REVE producer")
    with tempfile.TemporaryDirectory() as work:
        checkpoint=Path(work)/"generation"
        receipt=runner.restore(run,checkpoint,get=get)
        generation=validate_checkpoint(checkpoint)
        if generation is None or receipt["published"] is not False or receipt["state"]!="complete":
            raise ValueError("No newly completed REVE generation")
        anchor=receipt.get("lastComplete")
        if anchor!={"runId":rid,"generation":generation.name} or receipt.get("parentGeneration")==generation.name:
            raise ValueError("REVE old completion may not be re-admitted")
        validate_data(generation,require_complete=True)
        def rows(fname):
            with gzip.open(generation/fname,"rt",encoding="utf-8") as f:
                return json.load(f)
        return receipt,rows(FILES[1]),rows(FILES[2])


def stage(receipt, tariffs, statuses, canonical, *, source_contract_price_excludes_vat):
    """Construct a validated isolated envelope; leave unmatched offers and topology unchanged."""
    validate(canonical)
    if canonical["source"]["id"]!="ES:reve_static":
        raise ValueError("Wrong REVE reference scope")
    index={}
    ambiguous=set()
    evses={ev["id"]:ev for ev in canonical["evses"]}
    public_counts={}
    for ev in evses.values():
        p=ev.get("officialEvseId")
        public_counts[p]=public_counts.get(p,0)+1
    for plug in canonical["connectors"]:
        cid=plug.get("officialConnectorId")
        if not cid:
            continue
        if cid in index:
            ambiguous.add(cid)
        index[cid]=plug
    mapping={}
    for status in statuses.values():
        internal, public=status.get("id"), status.get("evse_id")
        if internal and public:
            mapping.setdefault(internal,set()).add(public)
    result=copy.deepcopy(canonical)
    offers={r["id"]:r for r in result["offers"]}
    reasons={}
    for cid,row in tariffs.items():
        plug=index.get(cid)
        if not plug or cid in ambiguous:
            reasons[cid]="no_unique_official_connector"
            continue
        ev=evses[plug["evseId"]]
        public=ev.get("officialEvseId")
        if not public or public_counts[public]!=1 or mapping.get(row["evse_id"])!={public}:
            reasons[cid]="connector_evse_unproven"
            continue
        reason,_=inspect_energy(row["tariffs"],source_contract_price_excludes_vat=source_contract_price_excludes_vat)
        reasons[cid]=reason
        if reason!="simple_energy_validated":
            continue
        oid=key("ES","ES:reve_stream","offer",[ev["stationId"],public,cid])
        offers[oid]={"id":oid,"channel":"Direct","scope":{"evseId":ev["id"],"connectorId":plug["id"]},
                     "calculationStatus":"not_evaluated","rawOffer":copy.deepcopy(row),
                     "sourceReceipt":{"id":"ES:reve_stream","runId":receipt["runId"],
                                      "generation":receipt["generation"]}}
    result["offers"]=sorted(offers.values(),key=lambda x:x["id"])
    validate(result)
    return result,reasons
