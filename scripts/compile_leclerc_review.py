"""Compile the reviewed transitions and check that all unrelated holds survive."""
import gzip,json
from pathlib import Path
from qualify_v9_france_refresh import qualify
base=Path('data')
new=base/'runtime/data/v9/france-static'
old=Path('historical/data/national/france-irve-static-v9')
platforms=base/'snapshot-inputs/FR/platforms'
for key,path in [('electra','electra/france'),('electroverse','electroverse/france-evse')]:
    dest=base/'platforms'/path
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.symlink_to((platforms/key).resolve())
review=platforms.parent/'irve-source-review.json.gz'
previous=json.load(gzip.open(review))
result=qualify(previous['candidateReceipt'],old,new,Path('.'))
for key,record in result['platforms'].items():
    original=previous['platforms'][key]
    moves=record['verifiedRenumberings']
    assert len(moves)==26 and len({r['offerId'] for r in moves})==26
    assert original['manifestSha256']==record['manifestSha256']
    assert len(original["review"])==len(record["review"])+26
    assert [r for r in original['review'] if r['offerId'] not in {m['offerId'] for m in moves}]==record['review']
    print('REVIEW',key,len(moves),len(record['review']))
with gzip.open(review,'wt') as out:json.dump(result,out)
