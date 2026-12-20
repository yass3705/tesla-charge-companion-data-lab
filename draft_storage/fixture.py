"""Entirely synthetic. No provider requests or real object references."""
from datetime import datetime,timezone
from io import BytesIO
from zipfile import ZipFile
from pathlib import Path
import json
import subprocess
import sys
from store import encode,sha,inventory,put,root,require,recover
from ev_native_fr import admit

CLOCK=datetime(2026,1,3,tzinfo=timezone.utc)


def pack(files):
    stream=BytesIO()
    with ZipFile(stream,'w') as z:
        for name,value in files.items():
            z.writestr(name,encode(value))
    return stream.getvalue()


def make():
    ids=['fixture-a','fixture-b']
    times={k:'2026-01-02T08:00:00+00:00' for k in ids}
    rows={k:dict(tariffHash='fiction-'+k,tariff=dict(evses=[dict(pk=k,price=1+i)]))
          for i,k in enumerate(ids)}
    ledger=dict(mode='full',completed=[0],pending=None)
    lot=dict(fixture=True,ids=ids,ledger=ledger,checked=times,rows=rows)
    group=admit(0,ids,ledger,times,rows,CLOCK,2)
    cycle=dict(schemaVersion=1,baselineSetSha256=sha(b'fictional parent'),
               pending=dict(mode='full',artifactSetSha256=sha(encode(lot))))
    files={'cycle.zip':pack({'state.json':lot,'cycle.json':cycle}),
           'phase.zip':pack({'result.json':dict(state=cycle,status='checkpoint',phase='full',publication=False)}),
           'admission.zip':pack({'result/admission.json':dict(rows={},producerStatus='checkpoint',publication=False),
                                 'provenance.json':dict(producerRunId=1,producerArtifactId=2,proofArtifactId=3,
                                                        producerHeadSha='a'*40,rows={},publication=False)})}
    receipt=dict(schema='data-lab/ev-fr-batch/v1',country='FR',channel='Electroverse',
                 decision='admit-for-offline-qualification',publication=False,
                 issuerRun=4,issuerHead='b'*40,issuedAt=CLOCK.isoformat(),run=1,head='a'*40,
                 job=5,artifacts=[[i,'sha256:'+sha(files[name])] for i,name in
                                  [(2,'cycle.zip'),(3,'phase.zip')]],cycle=cycle,**group)
    files.update({'receipt.json':encode(receipt),'issuer.zip':pack({'0.json':receipt}),'lot.json':encode(lot)})
    return files


def seed(base):
    from tempfile import TemporaryDirectory
    repo=base/'archive.git'
    subprocess.run(['git','init','-q','--bare','--object-format=sha1',str(repo)],check=True)
    with TemporaryDirectory(dir=base) as temp:
        source=Path(temp)
        for k,v in make().items():
            (source/k).write_bytes(v)
        blobs={p.name:p.read_bytes() for p in source.iterdir()}
        trusted=inventory(blobs)
        anchor=put(repo,blobs,trusted)
        require(put(repo,blobs,trusted)==anchor,'duplicate')
        for bad in [dict(blobs,**{'cycle.zip':b'corrupt'}),dict(blobs,**{'receipt.json':b'{}'}),
                    {k:v for k,v in blobs.items() if k!='phase.zip'}]:
            try:
                put(repo,bad,trusted,anchor['commit'])
            except ValueError:
                pass
            else:
                raise AssertionError('accepted invalid batch')
        require(root(repo)==anchor['commit'],'lost previous valid batch')
        (base/'anchor.json').write_bytes(encode(anchor))
    require(not source.exists(),'temporary files still available')
    print('FIXTURE ONLY: duplicate, two corruptions and incomplete batch rejected; inputs removed',anchor)


if __name__=='__main__':
    base=Path(sys.argv[2])
    if sys.argv[1]=='seed':
        seed(base)
    else:
        anchor=json.loads((base/'anchor.json').read_bytes())
        files=recover(base/'archive.git',anchor)
        print('Restored from immutable commit',len(files),'objects')
