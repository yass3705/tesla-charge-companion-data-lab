"""Generate a France-interior candidate plan, offline. Never dispatch or call a provider."""
import argparse
import collections
import hashlib
import json
import re
import zipfile
from pathlib import Path
import shapely
import shapely.geometry

SEED = 'bb40c7cb2638f23467d2f01fd0390a309602a1aa8b3438f2305b7e79d298a121'
FRANCE = '4e3312c895e02a5c72c8f73fe5e2b6136c7777c7df82883169b63da440e2ac9f'
INITIAL = ('ev-checkpoint-fr-sample.json', 'ev-checkpoint-fr-segment.json',
           'ev-checkpoint-fr-segment-002.json', 'ev-checkpoint-fr-segment-003.json',
           'ev-checkpoint-fr-segment-004.json')

def require(ok, label):
    if not ok:
        raise ValueError(label)

def data_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def from_zip(path, digest, member):
    require(data_sha(path) == digest, 'archive_hash')
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None and z.namelist().count(member) == 1, 'archive_integrity')
        return json.loads(z.read(member))

def all_planned(plan):
    return [*plan.get('siteIds', []), *plan.get('paged', []), *plan.get('resumeIds', []),
            *(site for chunk in plan.get('chunks', []) for site in chunk['siteIds'])]

def check_receipt(proof, last):
    req = proof['requested']
    require(req == len(set(all_planned(last))) == len(all_planned(last)) and 0 < req <= 200, 'parent_plan_mismatch')
    require(proof['halt'] is None and proof['resumeNotBeforeUtc'] is None and proof['publication'] is False,
            'parent_paused_or_published')
    require(proof['verified'] > 0 and req == proof['verified'] + proof['pending'], 'parent_nonprogress')
    attempts = proof['attempts']
    require(len(attempts) == proof['realCalls'] <= 40 and all(x['status'] == 200 and 0 < x['attempted'] <= 5 for x in attempts),
            'parent_transport_or_budget')
    require(sum(x['attempted'] for x in attempts) == req and sum(x['verified'] for x in attempts) == proof['verified'],
            'parent_batch_mismatch')

def next_plan(inventory, geography, config, proof, parent):
    paths = sorted(p for p in (config / 'ev-provider-plans').glob('*.json') if re.fullmatch(r'[0-9]{3}\.json', p.name))
    require(len(paths) >= 1 and [int(p.stem) for p in paths] == list(range(5, 5 + len(paths))), 'plan_history_gap')
    n = int(paths[-1].stem)
    last = json.loads(paths[-1].read_bytes())
    require(last['segmentId'] == f'{n:03}' and n < 999, 'parent_segment')
    check_receipt(proof, last)
    require(inventory.get('version') == 2 and inventory.get('tileCount') == 568 and
            len(inventory['tiles']) == 568 and len(inventory['allIds']) == len(set(inventory['allIds'])) == 168695,
            'seed_not_qualified')
    # Treat ALL historically attempted entries as unavailable for fresh selection,
    # including throttling/transport ambiguity and pagination. Never retry by default.
    previous = set(site for p in [*(config / s for s in INITIAL), *paths]
                   for site in all_planned(json.loads(p.read_bytes())))
    pilot = inventory['allIds'][37700:37800]
    require(len(pilot) == 100 and '2937266' in pilot, 'missing_pilot')
    previous.update(['2937266', *pilot[:6], *pilot[-5:], *[s for s in pilot if s != '2937266'][10:29]])
    france = shapely.union_all([shapely.geometry.shape(f['geometry']) for f in geography['features']])
    require(not france.is_empty and france.is_valid, 'france_geometry_invalid')
    interior = france.buffer(-0.015)
    observations = collections.defaultdict(list)
    for tile, entry in sorted(inventory['tiles'].items()):
        membership = set(entry['ids'])
        for site, lat, lon in entry['pointFeatures']:
            if site in membership and site not in previous and re.fullmatch(r'[0-9]{1,20}', site):
                observations[site].append((tile, lat, lon))
    usable = [(site, rows) for site, rows in observations.items() if all(
        isinstance(lat, (int, float)) and isinstance(lon, (int, float)) for _, lat, lon in rows)]
    flat = [(s, tile, lat, lon) for s, rows in usable for tile, lat, lon in rows]
    consistent = [(s, min(rows)[0]) for s, rows in usable
                  if len({(round(lat, 6), round(lon, 6)) for _, lat, lon in rows}) == 1]

    def strictly_inside(shape):
        flags = shapely.contains_xy(shape, [x[3] for x in flat], [x[2] for x in flat])
        excluded = {item[0] for item, good in zip(flat, flags) if not good}
        return [(site, tile) for site, tile in consistent if site not in excluded]

    # Exhaust the exact interior in its own lot before changing the scope.
    # The next phase includes previously unplanned, consistent points only if
    # every observation lies strictly inside the same pinned French geometry.
    candidates = strictly_inside(interior)
    if not candidates:
        candidates = strictly_inside(france)
    require(candidates, 'no_fresh_france_candidates')
    chunks = collections.defaultdict(list)
    for site, tile in sorted(candidates, key=lambda x: (x[1], int(x[0])))[:200]:
        chunks[tile].append(site)
    return {
        'schemaVersion': 2, 'scope': 'regional_fr_segment_before_irve', 'segmentId': f'{n+1:03}',
        'parent': {**parent, **{k: proof[k] for k in ('requested', 'verified', 'pending')}},
        'parentHistory': f'config/ev-provider-plans/{n:03}.json', 'paged': [], 'resumeIds': [],
        'chunks': [{'tile': tile, 'siteIds': sites} for tile, sites in chunks.items()],
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('inventory','geo','config','receipt','output'):
        parser.add_argument('--'+arg, required=True, type=Path)
    parser.add_argument('--artifact-id', required=True, type=int)
    parser.add_argument('--run-id', required=True, type=int)
    parser.add_argument('--head', required=True)
    parser.add_argument('--sha', required=True)
    a = parser.parse_args()
    require(a.artifact_id > 0 and a.run_id > 0 and re.fullmatch(r'[0-9a-f]{40}',a.head) and
            re.fullmatch(r'[0-9a-f]{64}',a.sha), 'parent_metadata_shape')
    require(data_sha(a.geo) == FRANCE, 'geometry_hash')
    plan = next_plan(from_zip(a.inventory,SEED,'inventory-v2.json'), json.loads(a.geo.read_bytes()), a.config,
                     from_zip(a.receipt,a.sha,'proof.json'), {'artifactId':a.artifact_id,'runId':a.run_id,
                                                             'headSha':a.head,'sha256':a.sha})
    with a.output.open('x') as out:
        out.write(json.dumps(plan,separators=(',',':'))+'\n')
    print(json.dumps({'segment':plan['segmentId'],'fresh':len(all_planned(plan)),'callsMax':40,'dispatched':False}))

if __name__ == '__main__':
    main()
