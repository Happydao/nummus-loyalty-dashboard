import json
import time
import urllib.request
from decimal import Decimal
from common import ZEC_MINT, dt, iso, number


def parse_history(history, now, max_age):
    candidates=[r for r in history['records'] if r.get('zecAmount') is not None]
    if not candidates: raise ValueError('No ZEC records')
    record=max(candidates,key=lambda r:r['date'])
    asset=next(a for a in record['valuationReport']['pricedAssets'] if a['mint']==ZEC_MINT)
    values={k:format(number(v),'f') for k,v in {'zecAmount':record['zecAmount'],'zecPrice':asset['priceUsd'],
              'vaultUsd':record['vaultUsd'],'supply':record['supply'],'marketPrice':record['marketPrice']}.items()}
    if any(number(v)<0 for v in values.values()) or number(values['supply'])<=0 or number(values['marketPrice'])<=0 or number(values['zecPrice'])<=0:
        raise ValueError('Invalid valuation')
    expected=number(values['zecAmount'])*number(values['zecPrice'])
    if abs(expected-number(values['vaultUsd']))>max(Decimal('.01'),expected*Decimal('.00001')): raise ValueError('Incoherent Vault valuation')
    if number(asset['amount'])!=number(values['zecAmount']): raise ValueError('Incoherent ZEC amount')
    # Record date is conservative: generatedAt is not proof every metric was refreshed.
    observed=dt(record['date']+'T00:00:00Z')
    if observed>now: raise ValueError('Future Vault data')
    return {**values,'sourceDate':record['date'],'sourceGeneratedAt':history.get('generatedAt'),
            'fetchedAt':iso(now),'stale':(now-observed).total_seconds()>max_age*3600,
            'official':{k:format(number(record[k]),'f') if record.get(k) is not None else None for k in ('nav','backing','premium')},
            'source':'NUMMUS NAV dashboard / current mint supply','error':None}


def fetch_vault(config, previous, now):
    for i in range(3):
        try:
            request=urllib.request.Request(config['sourceUrl'],headers={'User-Agent':'NUMMUS-Loyalty/1.0'})
            with urllib.request.urlopen(request,timeout=20) as r:
                h=json.loads(r.read(30_000_001),parse_float=Decimal)
            result=parse_history(h,now,config['maxAgeHours'])
            result['sourceUrl']=config['sourceUrl']
            return result
        except Exception:
            if i<2: time.sleep(2**i)
    return {**(previous or {}),'stale':True,'error':'NAV source unavailable after 3 attempts'}
