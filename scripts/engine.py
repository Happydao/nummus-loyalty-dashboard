"""Pure state transitions, independently testable; all raw quantities are strings."""
from copy import deepcopy
from datetime import timedelta
from common import iso, dt, DAO_TREASURY_ADDRESS


def pending(address, registered):
    return {'address':address,'registeredAt':registered,'status':'PENDING','ownershipVerified':False,
            'pointsRaw':'0','verifiedPointsRaw':'0','fallbackPointsRaw':'0','eligiblePointsRaw':'0',
            'participationDays':0,'consecutiveFallbackDays':0,'lastVerifiedRaw':None,'lastVerifiedAt':None,
            'lastVerifiedSlot':0,'effectiveRaw':None,'initialRaw':None,'admittedAt':None,'ban':None,'tokenAccounts':[]}


def transition(wallet, observation, now, award=True, error=None, attempts=None, checks_enabled=True,ban_exempt=False,pending_expiry_days=None):
    if ban_exempt and wallet['address']!=DAO_TREASURY_ADDRESS:
        raise ValueError('Only the official DAO treasury may use the balance decrease exception')
    w = deepcopy(wallet)
    w.update(previousRaw=w.get('effectiveRaw'), previousVerifiedRaw=w.get('lastVerifiedRaw'),
             previousPointsRaw=w['pointsRaw'], previousStatus=w['status'], currentOnchainRaw=None,
             dailyPointsRaw='0',balanceChangeRaw=None,attempts=attempts or [], technicalNotes=error or '',
             checkedAt=iso(now), verification='NOT CHECKED',dailyResult='NOT CHECKED',
             balanceDecreaseExempt=bool(ban_exempt),pointsAdjustmentRaw='0',adjustmentReason='')
    if not checks_enabled or w['status']=='EXPIRED':
        return w
    if observation is None:
        if w['lastVerifiedRaw'] is None:
            w.update(verification='UNVERIFIED',dailyResult='PENDING')
            return w
        w.update(effectiveRaw=w['lastVerifiedRaw'], verification='FALLBACK',dailyResult='FALLBACK')
        w['consecutiveFallbackDays'] += 1
    else:
        raw = observation['raw']
        if int(raw)<0: raise ValueError('Negative balance')
        old = w['lastVerifiedRaw']
        if old is not None and int(raw)<int(old) and w['status']=='ELIGIBLE' and not observation.get('decreaseConfirmed') and not ban_exempt:
            raise ValueError('Unconfirmed decrease cannot enter engine')
        w.update(currentOnchainRaw=raw,effectiveRaw=raw,lastVerifiedRaw=raw,lastVerifiedAt=iso(now),
                 lastVerifiedSlot=observation['slot'],tokenAccounts=observation['accounts'],
                 verification='VERIFIED',consecutiveFallbackDays=0,checks=observation.get('checks',[]))
        if old is not None: w['balanceChangeRaw']=str(int(raw)-int(old))
        if w['status']=='PENDING':
            if int(raw)>0:
                w.update(status='ELIGIBLE', initialRaw=raw, admittedAt=iso(now),dailyResult='ADMITTED')
            else:
                w['dailyResult']='PENDING'
                if pending_expiry_days and now-dt(w['registeredAt'])>=timedelta(days=pending_expiry_days):
                    w.update(status='EXPIRED',dailyResult='EXPIRED',expiredAt=iso(now),
                        expiryReason=f'Pending for at least {pending_expiry_days} days; zero NUMMUS balance verified.')
        elif w['status']=='BANNED': w['dailyResult']='ALREADY BANNED'
        elif int(raw)<int(old) and ban_exempt:
            w['dailyResult']='DECREASED — TREASURY EXEMPT'
        elif int(raw)<int(old):
            w.update(status='BANNED',dailyResult='NEWLY BANNED')
            w['ban']={'at':iso(now),'previousRaw':old,'currentRaw':raw,'decreaseRaw':str(int(old)-int(raw)),
                      'previousVerifiedAt':wallet['lastVerifiedAt'],'previousSlot':wallet['lastVerifiedSlot'],
                      'reason':'Verified aggregate NUMMUS balance decreased.', 'checks':observation['checks'],
                      'evidenceStatus':'Balance decrease confirmed — transaction details unavailable', 'transactions':[]}
        else: w['dailyResult']='INCREASED' if int(raw)>int(old) else 'UNCHANGED'
    if w['status']=='ELIGIBLE' and award:
        points=int(w['effectiveRaw'])
        w['dailyPointsRaw']=str(points)
        w['pointsRaw']=str(int(w['pointsRaw'])+points)
        key='fallbackPointsRaw' if w['verification']=='FALLBACK' else 'verifiedPointsRaw'
        w[key]=str(int(w[key])+points)
        w['participationDays']+=1
    w['eligiblePointsRaw']=w['pointsRaw'] if w['status']=='ELIGIBLE' else '0'
    return w
