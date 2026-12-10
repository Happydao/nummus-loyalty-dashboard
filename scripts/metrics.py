from decimal import Decimal, localcontext, ROUND_FLOOR
from common import number, units, decimal_string


def divide(a,b):
    return a/b if a is not None and b is not None and b!=0 else None


def calculate(wallets,vault,decimals,percentage):
    with localcontext() as ctx:
        ctx.prec=60
        active_wallets=[w for w in wallets if w['status']!='EXPIRED']
        eligible=[w for w in active_wallets if w['status']=='ELIGIBLE']
        raw=sum(int(w['effectiveRaw'] or 0) for w in eligible)
        points=sum(int(w['pointsRaw']) for w in eligible)
        v = vault or {}
        zec=number(v['zecAmount'])*number(percentage)/100 if v.get('zecAmount') is not None else None
        value=zec*number(v['zecPrice']) if zec is not None and v.get('zecPrice') is not None else None
        price=number(v['marketPrice']) if v.get('marketPrice') is not None else None
        supply=number(v['supply']) if v.get('supply') is not None else None
        en=units(raw,decimals) if decimals is not None else None
        current=divide(value,supply); loyalty=divide(value,en)
        cb=divide(current,price); lb=divide(loyalty,price)
        multiplier=divide(loyalty,current)
        metrics={'eligibleSupply':decimal_string(en),'eligibleSupplyRaw':str(raw),'eligiblePointsRaw':str(points),
          'eligibleWallets':len(eligible),'bannedWallets':sum(w['status']=='BANNED' for w in wallets),
          'pendingWallets':sum(w['status']=='PENDING' for w in wallets),'registeredWallets':len(active_wallets),
          'verifiedWallets':sum(w.get('verification')=='VERIFIED' for w in active_wallets),
          'fallbackWallets':sum(w.get('verification')=='FALLBACK' for w in active_wallets),
          'distributableZec':decimal_string(zec),'distributableUsd':decimal_string(value),
          'currentNav':decimal_string(current),'loyaltyNav':decimal_string(loyalty),
          'currentBacking':decimal_string(cb*100 if cb is not None else None),
          'loyaltyBacking':decimal_string(lb*100 if lb is not None else None),
          'currentPremium':decimal_string(divide(price,current)), 'loyaltyPremium':decimal_string(divide(price,loyalty)),
          'backingMultiplier':decimal_string(multiplier),
          'navImprovement':decimal_string((multiplier-1)*100 if multiplier is not None else None),
          'backingDifference':decimal_string((lb-cb)*100 if lb is not None and cb is not None else None),
          'eligibleSupplyPercentage':decimal_string(en/supply*100 if en is not None and supply else None),
          'percentage':percentage}
        # Allocate satoshis by largest remainder; deterministic tie-break on address.
        allocations={}
        if zec is not None and points:
            sat=int((zec*10**8).to_integral_value(rounding=ROUND_FLOOR))
            remainders=[]
            for w in eligible:
                q,r=divmod(sat*int(w['pointsRaw']),points)
                allocations[w['address']]=q
                remainders.append((-r,w['address']))
            for _,address in sorted(remainders)[:sat-sum(allocations.values())]: allocations[address]+=1
            metrics['distributionRoundingZec']=str(zec-Decimal(sat)/10**8)
        for w in wallets:
            balance=units(w['effectiveRaw'],decimals) if w.get('effectiveRaw') is not None and decimals is not None else None
            current_reward=zec*balance/supply if zec is not None and balance is not None and supply else None
            loyalty_reward=Decimal(0) if w['status']=='BANNED' else Decimal(allocations[w['address']])/10**8 if w['address'] in allocations else None
            w['rewards']={'currentZec':decimal_string(current_reward),'loyaltyZec':decimal_string(loyalty_reward),
              'currentUsd':decimal_string(current_reward*number(v['zecPrice']) if current_reward is not None and v.get('zecPrice') is not None else None),
              'loyaltyUsd':decimal_string(loyalty_reward*number(v['zecPrice']) if loyalty_reward is not None and v.get('zecPrice') is not None else None),
              'pointsShare':str(Decimal(int(w['eligiblePointsRaw']))/points) if points else None}
        return metrics
