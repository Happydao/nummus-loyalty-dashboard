"""Independent read-only watchdog. Failure uses GitHub notifications, not Telegram."""
import json
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from common import ROOT,load,dt
from configuration import validate, scheduled
c=validate(load(ROOT/'config.json'))
now=datetime.now(timezone.utc)
due=scheduled(c,now.astimezone(ZoneInfo(c['snapshotTimezone'])).date())
if now<due+timedelta(hours=2): due=scheduled(c,(now-timedelta(days=1)).astimezone(ZoneInfo(c['snapshotTimezone'])).date())
state=load(ROOT/'data/program-state.json',{})
if not c.get('registrationStart'): print('Launch not activated'); raise SystemExit(0)
if due<dt(c['registrationStart']): print('First daily snapshot not yet due'); raise SystemExit(0)
if not state.get('lastSnapshotAt') or dt(state['lastSnapshotAt'])<due: raise SystemExit('Snapshot missing beyond 2-hour grace period')
url='https://happydao.github.io/nummus-loyalty-dashboard/data/health.json'
try:
    with urllib.request.urlopen(url,timeout=20) as r: health=json.load(r)
    if health.get('snapshotId')!=c['programId']+':'+state['lastSnapshotDate']: raise ValueError('Deployment stale')
    if health.get('status')=='FAILED': raise ValueError('Public update failed')
except Exception: raise SystemExit('Public Pages deployment unavailable, failed or stale')
print('Repository snapshot and public deployment are current.')
