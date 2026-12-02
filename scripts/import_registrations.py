import hashlib
import hmac
import json
import os
import time
import urllib.request
from common import address_valid, dt
from engine import pending


def fetch_registrations(config, now):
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
            if len(registrations)>config['registrationLimit']: raise ValueError('Registration limit exceeded')
            seen=set()
            for row in registrations:
                if not address_valid(row['address']) or row['address'] in seen or dt(row['registeredAt'])>now: raise ValueError('Invalid registration')
                if row.get('programId')!=config['programId']: raise ValueError('Wrong cycle')
                seen.add(row['address'])
            return registrations
        except Exception:
            if attempt==2: raise ValueError('Registration import failed; existing registry preserved') from None
            time.sleep(2**attempt)


def merge(wallets, registrations):
    known={w['address'] for w in wallets}
    for r in sorted(registrations,key=lambda x:(x['registeredAt'],x['address'])):
        if r['address'] not in known:
            wallets.append(pending(r['address'],r['registeredAt']))
            known.add(r['address'])
    return wallets
