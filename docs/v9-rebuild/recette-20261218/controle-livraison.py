"""Read-only preflight. Run from a Production checkout with gh and git."""
import hashlib
import json
import subprocess

REPO = 'yass3705/tesla-charge-companion-production'
TIP = '683c03380961ece3e0fe5e702b9945928a92d855'
REV = 'd58ae1f5eebfb8e95f6d308f70b70e8639315d1f'
BUILD = '5c6e1d540b22b8c2285acc78a57dc20a10993d3f'
ZIP = 'd78bb61e1a6153927959631c36515900ff66786edb6e325a7c5e3b1c33cfa501'
def check(ok, message):
    if not ok:
        raise SystemExit(message)
def get(*args):
    return subprocess.check_output(args)
def api(path):
    return json.loads(get('gh','api','repos/'+REPO+'/'+path))
def same_tip():
    check(api('branches/v9-public-data')['commit']['sha']==TIP,
          'Pointeur modifié. Reconstruire depuis la dernière révision et rejouer la recette.')
def file(commit,path):
    return get('git','show',commit+':'+path)
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
same_tip()
p=json.loads(file(TIP,'current.json'))
raw=file(REV,'data-manifest.json')
check(p['revision']==REV and sha(raw)==p['manifestSha256'],'Révision de données incohérente')
manifest=json.loads(raw)
check(manifest['reveOverlay']['runId']==50375589833,'Lot REVE divergent')
for path,h in manifest['files'].items():
    if path.startswith(('runtime/data/v9/spain-reve-offers/','runtime/data/v9/spain-static/')):
        check(sha(file(REV,path))==h,'Empreinte Espagne divergente')
build=api('actions/runs/50384162886')
check(build['head_sha']==BUILD and build['conclusion']=='success','Construction non confirmée')
artifact=api('actions/artifacts/17266015546')
check(not artifact['expired'] and artifact['digest']=='sha256:'+ZIP and
      artifact['workflow_run']['id']==build['id'],'Archive expirée ou divergente')
check(api('deployments?environment=github-pages&per_page=1')[0]['id']==8666061515,
      'Le déploiement Pages a changé. Requalifier le shell.')
same_tip()
print('Base et artefact de recette concordants. Aucune autorisation de publication.')
