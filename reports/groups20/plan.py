"""Plan only. Consume already authenticated, complete group descriptors."""
def pending(events,receipts,base):
    todo={}
    for e in events:
        if e['state']!='complete':continue
        key=(e['cycle'],e['offset'],base)
        digest=e['group_sha256']
        if len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest):raise ValueError('digest')
        if receipts.get(key,digest)!=digest or todo.get(key,digest)!=digest:raise ValueError('conflict')
        if key not in receipts:todo[key]=digest
    return sorted(todo.items())

if __name__=='__main__':
    a=dict(cycle='A',offset=0,group_sha256='a'*64,state='complete')
    b=dict(a,offset=6000)
    c=dict(a,offset=12000,state='pending')
    events=[b,c,a,b]
    first=dict(pending(events,{},'base'))
    assert len(first)==2 and not pending(events,first,'base')
    assert len(pending(events,first,'newbase'))==2
    assert len(pending(events,dict(list(first.items())[:1]),'base'))==1
    try:pending([dict(a,group_sha256='b'*64)],first,'base')
    except ValueError:pass
    else:raise AssertionError
    print('PASS')
