"""One-shot reviewed REVE checkpoint recovery; no alternate supplier or credentials."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys

GOOD = 49447025633
FAILED = [49470334958, 49455514742]
ARTIFACT = 16837280148
ARCHIVE = '26b8c5f1550c643336d974a3a8887c15616564893b99f6d59b3727078f9d7e3e'
GENERATION = '697e68b7510f3f069ad939c32017ba187077351ee20299250f2d8fb972192bbd'
OLD_HEAD = '4cbd636282f30c5bb7247503d4b33c0125825b7b'

def verify_history(current, worker, now):
    if (current.get('event'), current.get('run_attempt')) != ('workflow_dispatch', 1):
        raise ValueError('Recovery requires a first-attempt manual dispatch')
    def get(path):
        return json.loads(worker.api(path))
    prefix = f"actions/workflows/{worker.WORKFLOW}/runs?branch=main"
    for status in ('requested','waiting','pending','queued','in_progress'):
        value = get(prefix + f"&status={status}&per_page=100")
        rows = value['workflow_runs']
        if value['total_count'] != len(rows) or any(
            row['id'] != current['id'] and row.get('display_title') in (None, '', worker.TITLE)
            for row in rows
        ):
            raise ValueError('Recovery queue cannot be proved clear')
    def run_rows(page):
        return get(prefix + f"&per_page=100&page={page}")['workflow_runs']
    recent = []
    for page in range(1, 11):
        rows = run_rows(page)
        recent.extend(row for row in rows if row['run_number'] < current['run_number']
                      and row.get('display_title') == worker.TITLE)
        if len(recent) >= 3 or len(rows) < 100:
            break
    if len(recent) < 3 or [r['id'] for r in recent[:3]] != [*FAILED, GOOD]:
        raise ValueError('Recovery reviewed history has changed; no rewind')
    for row, expected in zip(recent[:3], ('failure','failure','success')):
        if ((row.get('status'), row.get('conclusion'), row.get('head_sha'),
             row.get('head_branch'), row.get('workflow_id'), row.get('run_attempt'),
             row.get('repository',{}).get('full_name')) !=
            ('completed',expected,OLD_HEAD,'main',worker.WORKFLOW,1,worker.REPO)
            or row.get('event') not in ('schedule','workflow_dispatch')):
            raise ValueError('Recovery reviewed run identity differs')
        result = get(f"actions/runs/{row['id']}/artifacts?per_page=100")
        artifacts = result['artifacts']
        if result['total_count'] != len(artifacts):
            raise ValueError('Recovery artifact history incomplete')
        records = [a for a in artifacts if a.get('name') == worker.NAME]
        if expected == 'failure':
            finished = datetime.fromisoformat(row['updated_at'].replace('Z','+00:00'))
            if records or now < finished + timedelta(hours=1):
                raise ValueError('Recovery skipped run has a checkpoint or active quota window')
        elif len(records) != 1 or (records[0]['id'],records[0]['expired'],records[0]['digest']) != (ARTIFACT,False,'sha256:'+ARCHIVE):
            raise ValueError('Recovery last-known artifact does not match')
    return recent[2]

def verify_cursor(folder, worker, now):
    if folder is None or folder.name != GENERATION:
        raise ValueError('Recovery checkpoint generation differs')
    state = worker.read(folder / worker.FILES[0])
    if (state.get('complete') is not False or
        state.get('tariffPagesCollected') != list(range(1,462)) or
        state.get('statusPagesCollected') != list(range(1,449)) or
        tuple(state.get(k) for k in ('tariffTotalPages','statusTotalPages','nextTariffPage','nextStatusPage')) != (461,449,462,449)):
        raise ValueError('Recovery checkpoint is not the expected final status page')
    for field in ('quotaUntil','cooldownUntil'):
        ts = state.get(field)
        if ts and datetime.fromisoformat(ts.replace('Z','+00:00')) > now:
            raise ValueError('Recovery provider waiting window has not ended')

def main():
    if len(sys.argv) != 2:
        raise SystemExit('usage: reve_checked_recovery.py RUNNER_OUTPUT')
    sys.path.insert(0, str(Path.cwd() / 'scripts'))
    import scheduled_v9_reve as worker
    if (os.getenv('GITHUB_REPOSITORY'),os.getenv('GITHUB_REF'),os.getenv('GITHUB_EVENT_NAME')) != (worker.REPO,'refs/heads/main','workflow_dispatch'):
        raise ValueError('Recovery account, branch or trigger is not authorized')
    now = datetime.now(timezone.utc)
    original_restore = worker.restore
    worker.previous_run = lambda current: verify_history(current, worker, now)
    def restore(run, dest):
        rec = original_restore(run, dest)
        if rec.get('generation') != GENERATION or rec.get('state') != 'partial' or rec.get('published') is not False:
            raise ValueError('Recovery receipt does not match the reviewed partial checkpoint')
        verify_cursor(worker.validate_checkpoint(dest), worker, now)
        print('REVE: exact checkpoint verified; only status page 449 remains', flush=True)
        return rec
    worker.restore = restore
    worker.collect(Path(sys.argv[1]))

if __name__ == '__main__':
    main()
