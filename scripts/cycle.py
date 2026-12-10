"""One serialized update: import once, then award at most one daily snapshot."""
import fcntl
from datetime import datetime,timezone
from common import ROOT,load,dump,iso
from daily_gate import should_run
from update import run


def run_cycle(root,now):
    print('STEP 1 — Synchronize wallet registrations',flush=True)
    run(root,now,mode='sync')
    controls=load(root/'data/control-health.json',{})
    if controls.get('registrationSyncStatus')!='SUCCESS':
        raise ValueError('Registration import failed. Daily calculation deferred; existing points and bans retained.')
    print('STEP 2 — Check whether a daily report is needed',flush=True)
    if not should_run(root,now):
        return 'No daily report needed: already published or launch not yet due. Registrations synchronized.'
    try:
        # Consume exactly the successful import above; do not make a second Sheets request.
        return run(root,now,recover=True,registrations_verified=True)
    except Exception:
        dump(root/'data/health.json',{'status':'FAILED','updatedAt':iso(now),
             'issues':['Daily snapshot failed after successful registration sync. Existing history retained.']})
        raise


def main():
    with (ROOT/'.update.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            print(run_cycle(ROOT,datetime.now(timezone.utc)),flush=True)
        except Exception as error:
            print('Update cycle failed safely: '+type(error).__name__,flush=True)
            raise SystemExit(1) from None


if __name__=='__main__':main()
