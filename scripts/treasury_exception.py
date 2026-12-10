"""Explicit treasury policy and auditable, forward-recorded historical adjustment."""
import copy
import hashlib
from zoneinfo import ZoneInfo
from common import DAO_TREASURY_ADDRESS,load,dt,iso

POLICY_ID='dao-treasury-exception-v1'


def exempt(c,address,when):
    p=c.get('treasuryException',{})
    day=when.astimezone(ZoneInfo(c['snapshotTimezone'])).date().isoformat()
    return bool(p.get('enabled') is True and p.get('address')==DAO_TREASURY_ADDRESS and
                address==DAO_TREASURY_ADDRESS and day>=p['effectiveFromLocalDate'])


def apply(root,wallets,c,when,decimals):
    """Only a newly created report may consume this adjustment; never edit history."""
    adjustments=[]
    day=when.astimezone(ZoneInfo(c['snapshotTimezone'])).date().isoformat()
    for w in wallets:
        if not exempt(c,w['address'],when) or w['status']!='BANNED': continue
        prior=w.get('treasuryAdjustment')
        if prior and prior.get('id')==c['programId']+':'+POLICY_ID:
            raise ValueError('Treasury was banned after its exception; administrative review required')
        if not w.get('admittedAt') or w.get('lastVerifiedRaw') is None:
            raise ValueError('Cannot reinstate treasury without verified prior admission')
        recovered=[];unavailable=[];verified=0;fallback=0
        for path in sorted((root/'data/history'/c['programId']).glob('*/snapshot.json')):
            s=load(path)
            if s['date']>=day or s.get('phase') not in ('PROGRAM ACTIVE','INITIALIZING'): continue
            old=next((x for x in s['wallets'] if x['address']==DAO_TREASURY_ADDRESS),None)
            if not old or old['status']!='BANNED' or not old.get('admittedAt'): continue
            if s.get('decimals')!=decimals:
                raise ValueError('Treasury recovery requires consistent historical mint decimals')
            value=old.get('effectiveRaw')
            verification=old.get('verification')
            if value is None or verification not in ('VERIFIED','FALLBACK'):
                unavailable.append({'date':s['date'],'reason':'No documented verified or fallback effective balance'})
                continue
            if int(value)<0: raise ValueError('Invalid documented treasury balance')
            already=int(old.get('dailyPointsRaw') or 0)
            points=int(value)-already
            if points<0: raise ValueError('Historical treasury points exceed its documented balance')
            if verification=='VERIFIED': verified+=points
            else: fallback+=points
            recovered.append({'date':s['date'],'balanceRaw':str(value),'previousDailyPointsRaw':str(already),
                'pointsAddedRaw':str(points),'verification':verification,
                'sourcePath':str(path.relative_to(root)),
                'sourceSha256':hashlib.sha256(path.read_bytes()).hexdigest()})
        before=int(w['pointsRaw'])
        record={'id':c['programId']+':'+POLICY_ID,'type':'DAO_TREASURY_REINSTATEMENT',
            'address':w['address'],'recordedAt':iso(when),'effectiveFromLocalDate':c['treasuryException']['effectiveFromLocalDate'],
            'previousStatus':'BANNED','newStatus':'ELIGIBLE','previousAccumulatedPointsRaw':str(before),
            'reinstatedEligiblePointsRaw':str(before),'pointsAddedRaw':str(verified+fallback),
            'verifiedPointsAddedRaw':str(verified),'fallbackPointsAddedRaw':str(fallback),
            'recoveredDays':recovered,'unrecoverableDays':unavailable,
            'previousBan':copy.deepcopy(w.get('ban')),
            'reason':'Explicit DAO treasury exception. Prior points reinstated; missed banned-day points recovered only from published balances. Historical reports unchanged.'}
        w.update(status='ELIGIBLE',ban=None,pointsRaw=str(before+verified+fallback),
            eligiblePointsRaw=str(before+verified+fallback),
            verifiedPointsRaw=str(int(w.get('verifiedPointsRaw') or 0)+verified),
            fallbackPointsRaw=str(int(w.get('fallbackPointsRaw') or 0)+fallback),
            participationDays=w['participationDays']+sum(int(x['previousDailyPointsRaw'])==0 for x in recovered),
            treasuryAdjustment=record)
        adjustments.append(record)
    return adjustments


def annotate(wallets,adjustments):
    by_address={a['address']:a for a in adjustments}
    for w in wallets:
        a=by_address.get(w['address'])
        if a:
            w.update(previousStatus='BANNED',previousPointsRaw=a['previousAccumulatedPointsRaw'],
                     pointsAdjustmentRaw=a['pointsAddedRaw'],adjustmentReason=a['reason'])
