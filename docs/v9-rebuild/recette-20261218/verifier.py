"""Lecture seule GitHub. Rejouer avec python verifier.py depuis ce dossier."""
import concurrent.futures
import csv
import datetime
import gzip
import hashlib
import json
import posixpath
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
PROD = 'yass3705/tesla-charge-companion-production'
LAB = 'yass3705/tesla-charge-companion-data-lab'
route = json.loads((BASE / 'parcours.json').read_text())
revisions = {v['dataRevision'] for v in route['viewports']}
assert len(revisions) == 1
rev = revisions.pop()
observed = set.intersection(*(set(v['searchFiles']) for v in route['viewports']))

def raw(path):
    return subprocess.check_output(["git","show",rev+":"+path])

def api(path):
    return json.loads(subprocess.check_output(['gh','api',path]))

manifest = json.loads(raw('data-manifest.json'))
def checked(path):
    blob = raw(path)
    if hashlib.sha256(blob).hexdigest() != manifest['files'][path]:
        raise ValueError(f'Empreinte divergente : {path}')
    return blob

assert hashlib.sha256(raw("data-manifest.json")).hexdigest()=="e0ff5e10b5f86321ff1995cfe04e889bf32a8ab636a7c60464c7531c732bf3b0"
for name in sorted(observed): checked(name)
print("Fichiers communs aux deux parcours contrôlés",len(observed))
reg = json.loads(checked('runtime/data/v9/source-registry.json'))
ledger = json.loads(checked('snapshot-inputs/source-renewals.json'))['sources']
lookup = {r['id']: r for r in ledger}
def examine(r):
    receipt = lookup[r['id']]
    served = receipt.get('served', {})
    paths = [r.get('path') or r.get('manifest')] if not r.get('paths') else list(r['paths'].values())
    paths.extend(r.get(k) for k in ("tileManifest","ionityPath","auditPath"))
    paths = [posixpath.normpath('runtime/'+p) for p in paths if p]
    verified = []
    dates = []
    for p in paths:
        if p not in manifest['files']:
            continue
        blob = checked(p)
        verified.append(p)
        if p.endswith('.gz'): blob=gzip.decompress(blob)
        try: data=json.loads(blob)
        except (ValueError,UnicodeError): continue
        if isinstance(data,dict):
            for key in ['sourceRetrievedAt','retrievedAt','fetchedAt','collectedAt','generatedAt','updatedAt','lastUpdate']:
                if isinstance(data.get(key),str): dates.append(key+'='+data[key])
    aid = served.get('artifactId')
    remote = {}
    newer = []
    if aid:
        art = api(f'repos/{LAB}/actions/artifacts/{aid}')
        remote={'name':art['name'],'expired':art['expired'],'digest':art['digest']}
        if art['digest'] != 'sha256:'+served['archiveSha256'] or art['workflow_run']['id'] != served['runId']:
            raise ValueError(f'Provenance divergente : {aid}')
        batch = api(f'repos/{LAB}/actions/artifacts?per_page=100&name='+urllib.parse.quote(art['name']))
        newer = [a['id'] for a in batch['artifacts'] if a['created_at']>art['created_at'] and not a['expired']]
        remote['saturatedNewerList'] = bool(len(newer)==100 and batch['total_count']>100)
    return {'id':r['id'],'pays':','.join(r['countries']),'actif':r.get('active'),'statut':receipt['disposition'],
        'date_source':served.get('sourceRetrievedAt'),'dates_fichier':';'.join(dates),
        'run_source':served.get('runId'),'artefact_source':aid,'sha_archive':served.get('archiveSha256'),
        'nouveaux_artefacts_homonymes_non_qualifies':','.join(map(str,newer)),
        'archive_expiree':remote.get('expired'),'liste_plus_recente_tronquee':remote.get('saturatedNewerList'),
        'fichiers_sha256_verifies':' '.join(verified),'chemins_declares_absents':' '.join(set(paths)-set(verified)),
        'chemins_observes_pc_et_mobile':' '.join(observed.intersection(paths)),
        'revision_site':rev,'motif':served.get('reason') or receipt.get('reason')}

with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    rows=list(pool.map(examine,reg['sources']))
with (BASE/'sources.csv').open('w') as f:
    writer=csv.DictWriter(f,fieldnames=rows[0].keys());writer.writeheader();writer.writerows(rows)
print('Sources',len(rows),'fichiers vérifiés',sum(bool(r['fichiers_sha256_verifies']) for r in rows),
      'artefacts vérifiés',sum(bool(r['artefact_source']) for r in rows),'UTC',datetime.datetime.now(datetime.timezone.utc))
