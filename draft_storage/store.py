"""Local Git plumbing only. No network, credentials, or production destination."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

FILES=('cycle.zip','phase.zip','admission.zip','issuer.zip','receipt.json','lot.json')
REF='refs/heads/fixture-only'
ZERO='0'*40


def require(value, msg):
    if not value:
        raise ValueError(msg)


def encode(value):
    return json.dumps(value,sort_keys=True,separators=(',',':')).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(path,*args,raw=None):
    return subprocess.check_output(['git','-C',str(path),*args],input=raw)


def root(path):
    require(not git(path,'remote') and git(path,'rev-parse','--is-bare-repository').strip()==b'true',
            'only a disposable bare store')
    return git(path,'rev-parse',REF).decode().strip() if git(path,'for-each-ref',REF) else ZERO


def inventory(blobs):
    require(set(blobs)==set(FILES) and all(blobs.values()),'missing input')
    return {name:sha(data) for name,data in blobs.items()}


def recover(repo, anchor):
    """Anchor must come from the trusted journal, never the latest mutable ref."""
    rev=anchor['commit']
    require(re.fullmatch('[0-9a-f]{40}',rev),'unsafe revision')
    def read(name):
        return git(repo,'show',rev+':'+name)
    raw=read('index.json')
    require(sha(raw)==anchor['index'],'index mismatch')
    index=json.loads(raw)
    require(index['schema']=='ev-private/1' and index['fixture'] is True,'unsupported store')
    parents=git(repo,'show','-s','--format=%P',rev).decode().strip()
    require((parents or ZERO)==index['parent'],'bad parent')
    blobs={name:read(name) for name in FILES}
    require(inventory(blobs)==index['digests'],'corrupt payload')
    require(index['batch']==anchor['batch']==sha(blobs['receipt.json']),'wrong batch')
    return blobs


def put(repo,blobs,expected,previous=ZERO):
    require(inventory(blobs)==expected,'unreviewed bytes')
    require(json.loads(blobs['lot.json'])['fixture'] is True,'fixtures only')
    current=root(repo)
    key=expected['receipt.json']
    if current!=ZERO:
        existing=git(repo,'show',current+':index.json')
        if json.loads(existing)['batch']==key:
            anchor=dict(commit=current,index=sha(existing),batch=key)
            require(recover(repo,anchor)==blobs,'conflicting replay')
            return anchor
    require(current==previous,'concurrent update')
    index=encode(dict(schema='ev-private/1',fixture=True,parent=previous,batch=key,digests=expected))
    entries=[]
    for name,data in sorted(dict(blobs,**{'index.json':index}).items()):
        oid=git(repo,'hash-object','-w','--stdin',raw=data).strip()
        entries.append(b'100644 blob '+oid+b'\t'+name.encode()+b'\n')
    tree=git(repo,'mktree',raw=b''.join(entries)).decode().strip()
    parent=[] if previous==ZERO else ['-p',previous]
    commit=git(repo,'-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
               'commit-tree',tree,*parent,raw=b'Fixture only').decode().strip()
    anchor=dict(commit=commit,index=sha(index),batch=key)
    require(recover(repo,anchor)==blobs,'readback failed')
    git(repo,'update-ref',REF,commit,previous)
    return anchor
