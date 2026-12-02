"""Wallet-only notifications. Reservation commits prevent duplicate sends on reruns."""
import argparse
import json
import os
import subprocess
import urllib.request
from common import ROOT, load, dump, iso, units


def messages(snapshot):
    result=[]
    for w in snapshot['wallets']:
        if w.get('verification') not in ('FALLBACK','UNVERIFIED'): continue
        attempts=w.get('attempts',[])
        providers=sorted({a['provider'] for a in attempts})
        def amount(k): return str(units(w[k],snapshot['decimals'])) if w.get(k) is not None and snapshot['decimals'] is not None else 'Unavailable'
        severity='URGENT' if w['consecutiveFallbackDays']>=3 else 'WARNING'
        text=f"NUMMUS LOYALTY — {severity}\nProgram: {snapshot['programId']}\nSnapshot: {snapshot['snapshotId']}\nUTC: {snapshot['createdAt']}\nWallet: {w['address']}\nAttempts: {len(attempts)}\nProviders: {', '.join(providers) or 'Unavailable'}\nError: {w.get('technicalNotes','Verification unavailable')}\nLast verified balance: {amount('lastVerifiedRaw')} NUMMUS\nLast verified at: {w.get('lastVerifiedAt') or 'Never'}\nEffective fallback balance: {amount('effectiveRaw')}\nFallback daily points: {amount('dailyPointsRaw')}\nConsecutive fallback days: {w['consecutiveFallbackDays']}\nStatus: {w['status']}\nVerification: {w['verification']}\nNo ban applied by this error.\n"
        repo=os.getenv('GITHUB_REPOSITORY','Happydao/nummus-loyalty-dashboard')
        text+=f"Workflow: https://github.com/{repo}/actions/runs/{os.getenv('GITHUB_RUN_ID','')}\nReport: https://github.com/{repo}/blob/main/data/history/{snapshot['programId']}/{snapshot['date']}/snapshot.json"
        result.append((snapshot['snapshotId']+':'+w['address'],text))
    return result


def commit_ledger():
    if os.getenv('GITHUB_ACTIONS')=='true':
        subprocess.run(['git','add','data/notification-ledger.json'],check=True)
        subprocess.run(['git','commit','-m','Record notification delivery state'],check=True,stdout=subprocess.DEVNULL)
        subprocess.run(['git','push'],check=True,stdout=subprocess.DEVNULL)


def send(text):
    token=os.environ['TELEGRAM_BOT_TOKEN']; chat=os.environ['TELEGRAM_CHAT_ID']
    req=urllib.request.Request('https://api.telegram.org/bot'+token+'/sendMessage',
        json.dumps({'chat_id':chat,'text':text,'disable_web_page_preview':True}).encode(),{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=20) as r:
        if not json.loads(r.read()).get('ok'): raise ValueError('Telegram rejected message')


def main():
    p=argparse.ArgumentParser(); p.add_argument('--test',action='store_true'); args=p.parse_args()
    c=load(ROOT/'config.json'); ledger=load(ROOT/'data/notification-ledger.json',{})
    if not c['notifications']['telegramEnabled']: return
    if args.test: queue=[('telegram-test-once','NUMMUS LOYALTY — Notification test. No real transfer or reward distribution.')]
    else:
        state=load(ROOT/'data/program-state.json',{})
        if not state.get('lastSnapshotDate'): return
        snapshot=load(ROOT/'data/history'/state['programId']/state['lastSnapshotDate']/'snapshot.json')
        queue=messages(snapshot)
    for key,text in queue:
        if key in ledger: continue
        if not os.getenv('TELEGRAM_BOT_TOKEN') or not os.getenv('TELEGRAM_CHAT_ID'):
            raise SystemExit('Telegram Secrets are missing; no notification reserved')
        ledger[key]={'status':'RESERVED','at':iso()}; dump(ROOT/'data/notification-ledger.json',ledger); commit_ledger()
        try: send(text); ledger[key]['status']='SENT'
        except Exception: ledger[key]['status']='DELIVERY_UNCERTAIN'; print('Telegram delivery failed or uncertain; inspect ledger. No automatic resend.')
        dump(ROOT/'data/notification-ledger.json',ledger); commit_ledger()

if __name__=='__main__': main()
