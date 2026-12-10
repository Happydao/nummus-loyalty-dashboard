"""Audit daily reports, registration sync and public deployment; alert once per incident."""
import json
import urllib.request
import os
import time
import hashlib
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from common import ROOT,load,dt,dump,iso
from notifications import send, commit_ledger
from configuration import validate, scheduled, snapshot_due
def expected_due(c,now):
    if c.get('dailySnapshotWindow')=='calendar-day':
        # A report may arrive all day. Check yesterday only after two hours of grace
        # into the next local day; before that, check the day before yesterday.
        day=now.astimezone(ZoneInfo(c['snapshotTimezone'])).date()
        midnight=snapshot_due({**c,'programStart':None},day)
        expected=day-timedelta(days=1 if now>=midnight+timedelta(hours=2) else 2)
        due=snapshot_due(c,expected)
    else:
        due=scheduled(c,now.astimezone(ZoneInfo(c['snapshotTimezone'])).date())
        if now<due+timedelta(hours=2): due=scheduled(c,(now-timedelta(days=1)).astimezone(ZoneInfo(c['snapshotTimezone'])).date())
    return due


SYNC_MAX_AGE=timedelta(hours=26)
PUBLIC_BASE='https://happydao.github.io/nummus-loyalty-dashboard/'


def public_json(path):
    for attempt in range(3):
        try:
            request=urllib.request.Request(PUBLIC_BASE+path+'?watchdog='+str(time.time_ns()),headers={'Cache-Control':'no-cache'})
            with urllib.request.urlopen(request,timeout=15) as response:
                value=json.load(response)
            if not isinstance(value,dict): raise ValueError('Expected JSON object')
            return value
        except Exception:
            if attempt==2: raise
            time.sleep(2)


def inspect(root,c,now,fetch=public_json):
    issues={}
    if not c.get('registrationStart') or now<dt(c['registrationStart']): return issues
    state=load(root/'data/program-state.json',{})
    controls=load(root/'data/control-health.json',{})
    due=expected_due(c,now)
    if due>=dt(c['registrationStart']):
        if not state.get('lastSnapshotAt') or dt(state['lastSnapshotAt'])<due:
            issues['daily-missing']='Daily report missing for '+str(due.astimezone(ZoneInfo(c['snapshotTimezone'])).date())+' or a later day.'
    if state.get('lastSnapshotDate'):
        report=load(root/'data/history'/c['programId']/state['lastSnapshotDate']/'snapshot.json',{})
        if report.get('snapshotId')!=c['programId']+':'+state['lastSnapshotDate']:
            issues['daily-file-missing']='Latest daily snapshot file is missing or does not match the recorded program state.'
    health=load(root/'data/health.json',{})
    if health.get('status')=='FAILED': issues['daily-failed']='Latest daily update failed. Inspect Daily snapshot logs.'
    last_sync=controls.get('lastSuccessfulRegistrationSyncAt')
    # Compatibility with sync reports published before the dedicated field existed.
    if not last_sync and controls.get('status')=='SUCCESS': last_sync=controls.get('updatedAt')
    import_failed=controls.get('registrationSyncStatus')=='FAILED' or any('Registration import' in str(x) for x in controls.get('issues',[]))
    if import_failed: issues['sync-failed']='Latest registration import failed. Existing wallets were retained.'
    baseline=dt(last_sync) if last_sync else dt(c['registrationStart'])
    if now-baseline>SYNC_MAX_AGE:
        issues['sync-stale']='No successful wallet registration sync within 26 hours. Last success: '+(last_sync or 'never')
    if controls.get('programId') and controls['programId']!=c['programId']:
        issues['sync-cycle']='Registration sync belongs to a previous program cycle.'
    for path in ('data/health.json','data/control-health.json'):
        try:
            public=fetch(path)
            if path.endswith('/health.json'):
                if state.get('lastSnapshotDate') and public.get('snapshotId')!=c['programId']+':'+state['lastSnapshotDate']:
                    issues['public-daily-stale']='Public dashboard does not show the latest saved daily report.'
                if public.get('status')=='FAILED': issues['public-daily-failed']='Public dashboard reports a failed daily update.'
            elif controls.get('updatedAt') and public.get('updatedAt')!=controls['updatedAt']:
                issues['public-sync-stale']='Public registration sync timestamp differs from the repository.'
        except Exception:
            issues['unavailable-'+path]='Public data unavailable or invalid after three attempts: '+path
    return issues


def notify(root,c,issues,now):
    ledger=load(root/'data/notification-ledger.json',{})
    key='watchdog:'+c.get('programId','configuration')
    previous=ledger.get(key,{})
    if not issues:
        if previous.get('fingerprint'):
            ledger[key]={'fingerprint':None,'resolvedAt':iso(now)}
            dump(root/'data/notification-ledger.json',ledger);commit_ledger()
        return
    if not c.get('notifications',{}).get('telegramEnabled'): return
    # Stable error codes suppress repeat messages while the same incident remains open.
    fingerprint=hashlib.sha256('|'.join(sorted(issues)).encode()).hexdigest()
    if previous.get('fingerprint')==fingerprint: return
    if not os.getenv('TELEGRAM_BOT_TOKEN') or not os.getenv('TELEGRAM_CHAT_ID'):
        raise ValueError('Telegram Secrets missing; watchdog warning has not been reserved.')
    repo=os.getenv('GITHUB_REPOSITORY','Happydao/nummus-loyalty-dashboard')
    message='NUMMUS LOYALTY — WATCHDOG ALERT\nProgram: '+c.get('programId','Unavailable')+'\nUTC: '+iso(now)+'\n\n'+'\n'.join(issues.values())
    message+='\n\nNo points or bans were changed by this watchdog.\nWorkflow: https://github.com/'+repo+'/actions/runs/'+os.getenv('GITHUB_RUN_ID','')
    message+='\nDashboard: '+PUBLIC_BASE
    ledger[key]={'fingerprint':fingerprint,'status':'RESERVED','at':iso(now),'errors':sorted(issues)}
    dump(root/'data/notification-ledger.json',ledger);commit_ledger()
    try:
        send(message[:4000]);ledger[key]['status']='SENT'
    except Exception:
        ledger[key]['status']='DELIVERY_UNCERTAIN'
        dump(root/'data/notification-ledger.json',ledger);commit_ledger()
        raise ValueError('Telegram delivery failed or uncertain. Check notification ledger; no automatic duplicate send.') from None
    dump(root/'data/notification-ledger.json',ledger);commit_ledger()


def cycle_issues(steps):
    labels={'cycle':'Registration sync or daily calculation failed; no incomplete daily snapshot is accepted.',
            'commit':'Saving data to GitHub failed.',
            'package':'Packaging the public dashboard failed.',
            'deployment':'Publishing the dashboard failed.',
            'notifications':'Wallet Telegram notifications failed.'}
    result={}
    for key,label in labels.items():
        outcome=steps.get(key,{}).get('outcome')
        if outcome in ('failure','cancelled'):
            result['cycle-'+key]=label
    if steps and steps.get('cycle',{}).get('outcome')=='skipped':
        result['cycle-not-started']='Update cycle could not start; inspect setup and dependency steps.'
    return result


def main():
    now=datetime.now(timezone.utc)
    c=load(ROOT/'config.json',{})
    try:
        validate(c)
        issues=inspect(ROOT,c,now)
    except Exception:
        issues={'watchdog-check-failed':'Watchdog could not validate configuration or read local monitoring data. Inspect workflow logs.'}
    try: issues.update(cycle_issues(json.loads(os.getenv('WATCHDOG_STEPS','{}'))))
    except Exception: issues['cycle-status-unavailable']='Watchdog could not read this workflow execution status.'
    for message in issues.values(): print(message)
    try: notify(ROOT,c,issues,now)
    except Exception as error:
        # Never print an HTTP exception that may embed the Telegram bot token.
        print('Watchdog notification failed; inspect Secrets and notification-ledger.json.')
        raise SystemExit(1) from None
    if issues: raise SystemExit(1)
    print('Daily report, registration synchronization and public deployment checks passed.')


if __name__=='__main__': main()
