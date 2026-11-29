"""Remove only the non-business technical URL from SOC public tariff evidence."""
from copy import deepcopy

def project_soc_tariffs(rows):
    out=deepcopy(rows)
    for row in out:
        tariff=row.get("tariff")
        if isinstance(tariff,dict) and isinstance(tariff.get("attributes"),dict):
            tariff["attributes"].pop("url",None)
    return out
