"""One writer; immutable history is the recovery journal for public projections."""
import argparse
import copy
import fcntl
import json
import os
import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from common import ROOT, load, dump, dt, iso
from configuration import validate, phase, paused_at, scheduled, snapshot_due
from import_registrations import fetch_registrations, merge, merge_rows, save_expired_index
from engine import transition
from treasury_exception import exempt, apply as apply_treasury, annotate as annotate_treasury
from rpc_client import RPC
from metrics import calculate
from vault import fetch_vault
from generate_reports import generate
from transaction_evidence import collect


def project(root,snapshot):
    data=root/'data'
    for name,value in [('wallets',snapshot['wallets']),('metrics',snapshot['metrics']),('vault',snapshot['vault']),
        ('program-state',snapshot['state']),('health',{'status':snapshot['health'],'updatedAt':snapshot['createdAt'],
        'snapshotId':snapshot['snapshotId'],'issues':snapshot['issues']})]: dump(data/(name+'.json'),value)
    save_expired_index(root,snapshot['programId'],snapshot['wallets'],dt(snapshot['createdAt']))


def publish(root,snapshot):
    data=root/'data'; destination=data/'history'/snapshot['programId']/snapshot['date']
    if destination.exists(): raise ValueError('Snapshot already exists; immutable history')
    staging=Path(tempfile.mkdtemp(prefix='.staging-',dir=root))
    try:
        generate(staging,snapshot)
        destination.parent.mkdir(parents=True,exist_ok=True)
        os.replace(staging,destination)
        project(root,snapshot)
        rebuild_index(root)
    finally:
        if staging.exists(): shutil.rmtree(staging)


def rebuild_index(root):
    entries=[]
    for path in sorted((root/'data/history').glob('*/*/snapshot.json')):
        s=load(path)
        entries.append({'snapshotId':s['snapshotId'],'programId':s['programId'],'date':s['date'],
            'createdAt':s['createdAt'],'path':str(path.parent.relative_to(root)), 'health':s['health'],
            'metrics':s['metrics'],'vault':s['vault'],'decimals':s['decimals']})
    dump(root/'data/history-index.json',entries)


def run(root,now,mode='daily',recover=False,initial_override=False,registrations_verified=False):
    data=root/'data'; data.mkdir(exist_ok=True)
    state=load(data/'program-state.json',{})
    c=validate(load(root/'config.json'),state)
    local_day=now.astimezone(ZoneInfo(c['snapshotTimezone'])).date()
    due=snapshot_due(c,local_day)
    if initial_override:
        if mode!='daily' or not c.get('manualStart') or state.get('effectiveStart'):
            raise ValueError('Immediate run is restricted to the explicitly requested first snapshot')
        due=dt(c['programStart'])
    before_due=mode=='daily' and now<due
    last=state.get('lastSnapshotDate')
    if before_due and not (recover and last and datetime.fromisoformat(last).date()<local_day-timedelta(days=1)):
        return 'Not due'
    # Repair projections if a prior process died after committing its history directory.
    history=sorted((data/'history'/c['programId']).glob('*/snapshot.json'))
    if history:
        latest=load(history[-1])
        if state.get('lastSnapshotDate') != latest['date']:
            project(root,latest); rebuild_index(root)
        state=latest['state']
        c=validate(c,state)
    wallets=copy.deepcopy(latest['wallets']) if history else load(data/'wallets.json',[])
    registrations=load(data/'registrations.json',[])
    issues=[]
    merge(wallets,registrations)
    journal=load(data/'config-journal.json',[])
    if not journal or journal[-1]['config'] != c:
        journal.append({'observedAt':iso(now),'config':copy.deepcopy(c)})
        dump(data/'config-journal.json',journal)
    if not registrations_verified:
        try:
            new=fetch_registrations(c,now,expired_count=sum(w['status']=='EXPIRED' for w in wallets))
            registrations=merge_rows(registrations,new,wallets)
            merge(wallets,registrations)
        except Exception:
            if mode=='daily':
                raise ValueError('Registration import failed; daily snapshot deferred without changing points or bans.') from None
            issues.append('Registration import failed. Existing wallets retained; daily snapshot deferred.')
    dump(data/'registrations.json',registrations)
    if mode=='sync':
        vault=fetch_vault(c['vault'],load(data/'vault.json',{}),now)
        if vault.get('stale') or vault.get('error'):
            issues.append(vault.get('error') or 'NAV source stale')
        dump(data/'vault.json',vault)
        dump(data/'wallets.json',wallets)
        save_expired_index(root,c['programId'],wallets,now)
        dump(data/'metrics.json',calculate(wallets,vault,state.get('decimals'),c['defaultDistributionPercentage']))
        # config validation is independent of daily points; keep observed controls public.
        previous_sync=load(data/'control-health.json',{})
        import_failed=any('Registration import' in issue for issue in issues)
        last_success=previous_sync.get('lastSuccessfulRegistrationSyncAt')
        if not last_success and previous_sync.get('status')=='SUCCESS': last_success=previous_sync.get('updatedAt')
        dump(data/'control-health.json',{'updatedAt':iso(now),'programId':c['programId'],
            'issues':issues,'status':'DEGRADED' if issues else 'SUCCESS',
            'registrationSyncStatus':'FAILED' if import_failed else 'SUCCESS',
            'lastSuccessfulRegistrationSyncAt':last_success if import_failed else iso(now)})
        return 'Registrations synchronized' if not issues else 'Registration sync degraded'
    destination=data/'history'/c['programId']/str(local_day)
    if destination.exists(): return 'Already published; no points or bans changed'
    # Missing days are replayed from the last published state BEFORE present reads.
    if state.get('lastSnapshotDate'):
        missing=datetime.fromisoformat(state['lastSnapshotDate']).date()+timedelta(days=1)
        if missing<local_day and not recover:
            raise ValueError('Missing daily reports: run Recover missing days before this update')
        while missing<local_day:
            reference=scheduled(c,missing)
            historic=copy.deepcopy(state.get('config') or c)
            for change in journal:
                if dt(change['observedAt']) <= reference and change['config']['programId']==c['programId']:
                    historic=copy.deepcopy(change['config'])
            # Explicit pause intervals apply to their dates. They cannot be backdated after publishing.
            historic['pauseIntervals']=c.get('pauseIntervals',[])
            active=bool(historic.get('programStart') and reference>=dt(historic['programStart']) and
                         (not historic.get('programEnd') or reference<dt(historic['programEnd'])) and not paused_at(historic,reference))
            adjustments=apply_treasury(root,wallets,c,reference,state.get('decimals')) if active else []
            if adjustments or any(exempt(c,w['address'],reference) for w in wallets):
                historic['treasuryException']=copy.deepcopy(c['treasuryException'])
            recovered=[]
            future=[w for w in wallets if dt(w['registeredAt'])>reference]
            for w in wallets:
                if dt(w['registeredAt'])>reference: continue
                admitted=bool(w.get('admittedAt') and dt(w['admittedAt'])<=reference)
                recovered.append(transition(w,None,reference,award=active and admitted,
                    checks_enabled=active and admitted,error='Missed execution. Historical balance was not observed.',
                    ban_exempt=exempt(c,w['address'],reference)))
            wallets=recovered
            annotate_treasury(wallets,adjustments)
            vault=load(data/'vault.json',{})
            vault={**vault,'stale':True,'error':'Recovery uses previously published valuation, not a historical observation'}
            snapshot=make_snapshot(historic,state,wallets,vault,reference,reference,True,['Recovered missed execution'],now,adjustments)
            publish(root,snapshot); state=snapshot['state']
            wallets += future
            missing+=timedelta(days=1)
    if before_due: return 'Missing previous days recovered; today is not due'
    operational=phase(c,state,now)
    active=operational in ('INITIALIZING','PROGRAM ACTIVE')
    adjustments=apply_treasury(root,wallets,c,now,state.get('decimals')) if active else []
    rpc=RPC(c['rpc'])
    decimals=state.get('decimals')
    if active:
        try:
            observed_decimals=rpc.decimals()
            if decimals is not None and observed_decimals!=decimals: raise ValueError('Mint decimals changed')
            decimals=observed_decimals
        except Exception:
            issues.append('Mint metadata unavailable; all wallet reads deferred to fallback')
            active_rpc=False
        else: active_rpc=True
    else: active_rpc=False
    state['decimals']=decimals
    result=[]
    for w in wallets:
        before=len(rpc.attempts); observation=None; error=None
        # All registrations submitted before actual execution can participate; no retroactive balance.
        check=active and w['status']!='EXPIRED' and dt(w['registeredAt'])<=now
        if check and active_rpc:
            try:
                observation=rpc.verified_balance(w['address'],decimals,
                    w['lastVerifiedRaw'] if w['status']=='ELIGIBLE' and not exempt(c,w['address'],now) else None,w.get('lastVerifiedSlot',0),w.get('tokenAccounts',[]))
            except Exception: error='Balance could not be verified consistently after bounded attempts.'
        elif check: error='Mint metadata or RPC unavailable.'
        # Incomplete import must not announce initial activation or award initial points.
        if operational=='INITIALIZING' and issues and any('Registration import' in i for i in issues): check=False
        updated=transition(w,observation,now,award=check,checks_enabled=check,error=error,attempts=rpc.attempts[before:],
            ban_exempt=exempt(c,w['address'],now),pending_expiry_days=c.get('pendingRegistrationExpiryDays'))
        result.append(updated)
    if c['reports']['transactionEvidence']:
        for old,updated in zip(wallets,result):
            if updated.get('dailyResult')=='NEWLY BANNED': collect(rpc,updated,old.get('tokenAccounts',[]))
    wallets=result
    annotate_treasury(wallets,adjustments)
    if active and not state.get('effectiveStart') and not any('Registration import' in i for i in issues):
        if not wallets or any(w['status']=='ELIGIBLE' for w in wallets):
            state['effectiveStart']=iso(now); state['scheduledStart']=c['programStart']
    vault=fetch_vault(c['vault'],load(data/'vault.json',{}),now)
    if vault.get('stale') or vault.get('error'): issues.append(vault.get('error') or 'NAV source stale')
    snapshot=make_snapshot(c,state,wallets,vault,now,due,False,issues,now,adjustments)
    publish(root,snapshot)
    return snapshot['snapshotId']+' '+snapshot['health']


def make_snapshot(c,state,wallets,vault,when,due,recovered,issues,created,adjustments=None):
    state=copy.deepcopy(state)
    state.update(programId=c['programId'],lastSnapshotDate=str(due.astimezone(ZoneInfo(c['snapshotTimezone'])).date()),
                 lastSnapshotAt=iso(when),config=c,phase=phase(c,state,when))
    metrics=calculate(wallets,vault,state.get('decimals'),c['defaultDistributionPercentage'])
    unresolved=[w for w in wallets if w.get('verification') in ('FALLBACK','UNVERIFIED')]
    health='DEGRADED' if issues or unresolved else 'SUCCESS'
    return {'schemaVersion':1,'snapshotId':c['programId']+':'+state['lastSnapshotDate'],
        'programId':c['programId'],'date':state['lastSnapshotDate'],'createdAt':iso(created),'scheduledAt':iso(due),
        'adjustments':adjustments or [],'phase':state['phase'],'health':health,'issues':issues,'recovered':recovered,'decimals':state.get('decimals'),
        'config':c,'state':state,'vault':vault,'metrics':metrics,'wallets':wallets}


def main():
    p=argparse.ArgumentParser(); p.add_argument('--mode',choices=['daily','sync'],default='daily'); p.add_argument('--recover',action='store_true'); p.add_argument('--root',type=Path,default=ROOT)
    args=p.parse_args()
    with (args.root/'.update.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try: print(run(args.root,datetime.now(timezone.utc),args.mode,args.recover))
        except Exception as e:
            dump(args.root/'data/health.json',{'status':'FAILED','updatedAt':iso(),'issues':[str(e) if isinstance(e,(AssertionError,ValueError)) else type(e).__name__]})
            raise SystemExit('Update failed safely: '+type(e).__name__)

if __name__=='__main__': main()
