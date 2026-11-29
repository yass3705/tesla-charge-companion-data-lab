#!/usr/bin/env python3
"""Archive-only shape audit; no raw values, no supplier requests."""
import argparse
import collections
import gzip
import json
from pathlib import Path
from v9_g2_bump_checkpoint_transport import ROOT, TARIFF_KEYS, NUMBERS, ident, text_value, finite

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    with gzip.open(ROOT/"data/national/bump_direct_tariffs_graphql_france.json.gz","rt") as f:
        graph=json.load(f)
    types={k:collections.Counter() for k in TARIFF_KEYS}
    rejected=collections.Counter()
    groups=graph.get("tariffGroups")
    assert isinstance(groups,dict)
    for group,tariff in groups.items():
        if not ident(group):rejected["tariff_group_id"]+=1
        if not isinstance(tariff,dict) or set(tariff)!=TARIFF_KEYS:
            rejected["tariff_schema"]+=1
        if not isinstance(tariff,dict):continue
        for k in TARIFF_KEYS:
            if k not in tariff:
                types[k]["missing"]+=1
                continue
            v=tariff[k]
            types[k][type(v).__name__]+=1
            if k in {"tariffId","currency"}:valid=ident(v)
            elif k in NUMBERS:valid=v is None or finite(v,0,10**9)
            elif k=="isTariffChangingInTime":valid=v is None or type(v) is bool
            else:valid=text_value(v)
            if not valid:rejected["field_"+k]+=1
    result={"schemaVersion":1,"archiveOnly":True,"supplierCalls":0,"tariffGroups":len(groups),
            "fieldTypes":{k:dict(v) for k,v in sorted(types.items())},"rejectedRules":dict(rejected),
            "rawValuesStored":False,"liveRootCauseConfirmed":False}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result))

if __name__=="__main__":main()
