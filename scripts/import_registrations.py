import hashlib
import hmac
import json
import os
import time
import urllib.request
from common import address_valid, dt, dump, iso
from engine import pending


def fetch_registrations(config, now,expired_count=0):
    endpoint=config.get('registrationEndpoint')
    if not endpoint:
        if config['registrationsEnabled']: raise ValueError('Registration endpoint not configured')
        return []
    secret=os.environ.get('REGISTRATION_SYNC_SECRET')
    if not secret: raise ValueError('REGISTRATION_SYNC_SECRET missing')
    stamp=str(int(now.timestamp()))
    signature=hmac.new(secret.encode(),(config['programId']+'\n'+stamp).encode(),hashlib.sha256).hexdigest()
    payload={'action':'export','programId':config['programId'],'timestamp':stamp,'signature':signature}
    for attempt in range(3):
        try:
            req=urllib.request.Request(endpoint,json.dumps(payload).encode(),{'Content-Type':'text/plain;charset=utf-8'})
            with urllib.request.urlopen(req,timeout=30) as r: result=json.loads(r.read(5_000_001))
            if result.get('ok') is not True or result.get('programId')!=config['programId'] or not isinstance(result.get('registrations'),list): raise ValueError('Invalid registration export')
            registrations=result['registrations']
            if len(registrations)>min(10000,config['registrationLimit']+expired_count): raise ValueError('Registration limit exceeded')
            seen=set()
            for row in registrations:
                if not address_valid(row['address']) or row['address'] in seen or dt(row['registeredAt'])>now: raise ValueError('Invalid registration')
                if row.get('programId')!=config['programId']: raise ValueError('Wrong cycle')
                seen.add(row['address'])
            return registrations
        except Exception:
            if attempt==2: raise ValueError('Registration import failed; existing registry preserved') from None
            time.sleep(2**attempt)


def renewed(old,registration):
    return bool(old.get('status')=='EXPIRED' and old.get('expiredAt') and
                dt(registration['registeredAt'])>dt(old['expiredAt']))


def merge_rows(existing,new,wallets):
    known={w['address']:w for w in wallets}
    rows={r['address']:r for r in existing}
    for r in new:
        if r['address'] not in rows or (renewed(known.get(r['address'],{}),r) and dt(r['registeredAt'])>dt(rows[r['address']]['registeredAt'])):
            rows[r['address']]=r
    return sorted(rows.values(),key=lambda r:(r['registeredAt'],r['address']))


def merge(wallets, registrations):
    known={w['address']:i for i,w in enumerate(wallets)}
    for r in sorted(registrations,key=lambda x:(x['registeredAt'],x['address'])):
        i=known.get(r['address'])
        if i is None:
            known[r['address']]=len(wallets)
            wallets.append(pending(r['address'],r['registeredAt']))
        elif renewed(wallets[i],r):
            previous=wallets[i]
            fresh=pending(r['address'],r['registeredAt'])
            fresh['expiredRegistrations']=previous.get('expiredRegistrations',[])+[{
                k:previous.get(k) for k in ('registeredAt','expiredAt','expiryReason','lastVerifiedRaw','lastVerifiedAt')}]
            wallets[i]=fresh
    return wallets


def save_expired_index(root,program_id,wallets,now):
    dump(root/'data/expired-registrations.json',{'programId':program_id,'updatedAt':iso(now),
        'registrations':[{k:w.get(k) for k in ('address','registeredAt','expiredAt','expiryReason')}
                         for w in wallets if w['status']=='EXPIRED']})
