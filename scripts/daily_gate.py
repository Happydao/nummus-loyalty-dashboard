"""Cheap workflow preflight: no RPC, imports or reports after today's publication."""
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from common import ROOT, load, dt
from configuration import validate, snapshot_due


def should_run(root, now):
    state=load(root/'data/program-state.json',{})
    c=validate(load(root/'config.json'),state)
    if not c.get('registrationStart'): return False
    day=now.astimezone(ZoneInfo(c['snapshotTimezone'])).date()
    last=state.get('lastSnapshotDate')
    if last and datetime.fromisoformat(last).date()<day-timedelta(days=1): return True
    if now<snapshot_due(c,day): return False
    # Do not publish a pre-launch report on the launch date itself.
    if c.get('programStart') and day==dt(c['programStart']).astimezone(ZoneInfo(c['snapshotTimezone'])).date() and now<dt(c['programStart']): return False
    return not (root/'data/history'/c['programId']/str(day)/'snapshot.json').exists()


if __name__=='__main__':
    print('run='+str(should_run(ROOT,datetime.now(timezone.utc))).lower())
