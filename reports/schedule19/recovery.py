"""Pure simulation. No API, supplier or dispatch. Only existing import receipts."""
def choose(batch,active,consumed):
    if batch['source'].lower().startswith(('es:reve','fr:electroverse')):return 'dedicated_controller'
    if batch['source'] in active:return 'busy'
    if not batch['verified'] or not batch['complete']:return 'hold'
    if batch['stage']!='failed_import':return 'no_retry'
    key=(batch['source'],batch['run'],batch['sha'])
    if key in consumed:return 'duplicate'
    consumed.add(key)
    return 'simulate_import_only'

if __name__=='__main__':
    b=dict(source='FR:irve_national',run=50462423422,sha='3fac2d253b4369df9b29d117420054880b73955e6903a78f69651fe29d7d430b',verified=True,complete=True,stage='failed_import')
    seen=set()
    assert choose(b,{b['source']},seen)=='busy'
    for k in ['verified','complete']:assert choose({**b,k:False},set(),seen)=='hold'
    for s in ['ES:reve_stream','FR:electroverse_full']:assert choose({**b,'source':s},set(),seen)=='dedicated_controller'
    assert choose({**b,'stage':'missing_schedule'},set(),seen)=='no_retry'
    assert choose(b,set(),seen)=='simulate_import_only'
    assert choose(b,set(),seen)=='duplicate'
    print('8 simulated recovery checks, zero dispatch')
