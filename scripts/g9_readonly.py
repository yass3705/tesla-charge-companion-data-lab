"""Only GitHub receipts, no external data provider."""
from scripts.test_v9_import_reve_dual_checkout import HEAD,t
from pathlib import Path
import gzip,hashlib,io,json,subprocess,zipfile
for aid in [17299766639,17299955161,17302989602]:
    path=f'actions/artifacts/{aid}'
    meta=t.gh(path)
    raw=subprocess.check_output(['gh','api','repos/yass3705/tesla-charge-companion-data-lab/'+path+'/zip'])
    assert meta['digest']=='sha256:'+hashlib.sha256(raw).hexdigest()
    z=zipfile.ZipFile(io.BytesIO(raw))
    print('archive',aid,len(z.namelist()),[Path(k).name for k in z.namelist()][:6])
    for k in z.namelist():
        if not k.endswith(('.json','.json.gz')) or '/tiles/' in k:continue
        if aid==17299955161 and not k.endswith(('manifest.json','dynamic-status-v9.json.gz')):continue
        b=z.read(k)
        obj=json.loads(gzip.decompress(b) if k.endswith('.gz') else b)
        if not isinstance(obj,dict):continue
        keys='sourceLastModified sourceRetrievedAt generatedAt retrievedAt stationCount sourceRows matchedPdc displayExcludedPdc pdcCount status pageCount pagesCompleted collectionComplete complete cycleId parentRunId generation runId evseCount totalPages'.split()
        values={i:obj[i] for i in keys if i in obj and not isinstance(obj[i],(list,dict))}
        if 'EVSEData' in obj:values['EVSEData']=len(obj['EVSEData'])
        if values:print(Path(k).name,values)
q=t.prepare(50462423422,HEAD,Path('offline-inputs'))
assert not q['publication'] and not q['runtimeAdmission'] and q['supplierCalls']==0
for sid,r in q['rows'].items():print('CHECK',sid,r['status'],r.get('reason'))
assert q['rows']['FR:irve_national']['status']=='verified_import_input'
