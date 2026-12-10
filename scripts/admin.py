"""Explicit cycle creation; archives are retained and program IDs cannot be reused."""
import argparse
import copy
import shutil
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from common import ROOT, load, dump, iso, dt
from configuration import validate, scheduled


def start_now(root,now=None):
    now=now or datetime.now(timezone.utc)
    c=load(root/'config.json');state=load(root/'data/program-state.json',{})
    validate(c,state)
    if state.get('effectiveStart'): raise ValueError('Program already started; immediate start cannot be repeated')
    if not c.get('programStart') or not c.get('registrationStart'): raise ValueError('Open the initial registration window first')
    if c['paused'] or any(dt(p['start'])<=now<dt(p['end']) for p in c.get('pauseIntervals',[])): raise ValueError('Program is paused')
    if c.get('programEnd') and now>=dt(c['programEnd']): raise ValueError('Program has ended')
    day=now.astimezone(ZoneInfo(c['snapshotTimezone'])).date()
    if (root/'data/history'/c['programId']/str(day)/'snapshot.json').exists():
        raise ValueError('Today already has an immutable report; start-now cannot replace it')
    if now<=dt(c['registrationStart']): raise ValueError('Start must follow registration opening')
    if not c.get('manualStart'):
        c['manualStart']={'requestedAt':iso(now),'previousProgramStart':c['programStart'],'reason':'ADMIN_START_NOW'}
        c['programStart']=iso(now)
        c['announcement']='BETA test started early by the administrator. Daily checks follow the configured schedule.'
        validate(c,state)
        dump(root/'config.json',c)
    from update import run
    return run(root,now,initial_override=True)


def start_cycle(root,program_id,days,end=None,first=False,now=None):
    now=now or datetime.now(timezone.utc)
    if not first and not program_id: raise ValueError('New program ID required')
    if not 1<=days<=90: raise ValueError('Countdown must be between 1 and 90 days')
    c=load(root/'config.json'); old=load(root/'data/program-state.json',{})
    if first:
        if c.get('registrationStart') or old.get('effectiveStart'): raise ValueError('Initial launch already activated')
        program_id=c['programId']
    else:
        if program_id==c['programId'] or (root/'data/history'/program_id).exists() or (root/'data/cycles'/program_id).exists(): raise ValueError('Use a new, never-used program ID')
        archive=root/'data/cycles'/c['programId']
        if archive.exists(): raise ValueError('Cycle already archived')
        # Archive only after validating the requested cycle below.
    if not first and not program_id: raise ValueError('New program ID required')
    c.update(programId=program_id,registrationsEnabled=True,registrationStart=iso(now),registrationEnd=None,
        programStart=iso(scheduled(c,now.astimezone(ZoneInfo(c['snapshotTimezone'])).date()+timedelta(days=days))),
        programEnd=end or None,paused=False,pauseIntervals=[],announcement='Registration is open. One daily check; actual check time may vary. Rewards are simulated.')
    c.pop('manualStart',None)
    validate(c)
    if not c.get('registrationEndpoint'): raise ValueError('Configure Apps Script before launch')
    if not first:
        archive.mkdir(parents=True)
        for p in (root/'data').glob('*.json'): shutil.copy2(p,archive/p.name)
        shutil.copy2(root/'config.json',archive/'config.json')
    dump(root/'config.json',c)
    dump(root/'data/expired-registrations.json',{'programId':program_id,'updatedAt':iso(now),'registrations':[]})
    for name,value in [('wallets',[]),('registrations',[]),('metrics',{}),('program-state',{'programId':program_id,'effectiveStart':None,'decimals':None}),('health',{'status':'SUCCESS','updatedAt':iso(now),'issues':[]})]: dump(root/'data'/(name+'.json'),value)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--program-id'); p.add_argument('--days',type=int,default=5); p.add_argument('--end'); p.add_argument('--first',action='store_true'); p.add_argument('--start-now',action='store_true'); p.add_argument('--confirm',required=True)
    a=p.parse_args()
    if a.start_now:
        if a.confirm!='START NOW': raise SystemExit('Explicit confirmation required: START NOW')
        print(start_now(ROOT))
    else:
        if a.confirm!='START NEW CYCLE': raise SystemExit('Explicit confirmation required: START NEW CYCLE')
        start_cycle(ROOT,a.program_id,a.days,a.end,a.first)
