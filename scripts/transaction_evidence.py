"""Bounded post-ban forensic lookup. Never used to determine eligibility."""
from datetime import datetime, timezone
from common import MINT, iso, dt


def collect(rpc, wallet, previous_accounts, max_transactions=30):
    ban=wallet['ban']
    start=int(dt(ban['previousVerifiedAt']).timestamp())
    end=int(dt(ban['at']).timestamp())
    signatures={}
    notes=[]
    addresses=list(dict.fromkeys([wallet['address']]+previous_accounts+wallet['tokenAccounts']))
    for address in addresses[:15]:
        try:
            rows,_=rpc.call('getSignaturesForAddress',[address,{'limit':50,'commitment':'finalized'}],wallet['address'])
            if not isinstance(rows,list): raise ValueError()
            for r in rows:
                if r.get('err') is None and r.get('blockTime') is not None and start<=r['blockTime']<=end and r.get('slot',0)<=wallet['lastVerifiedSlot']:
                    signatures[r['signature']]=r
            if len(rows)==50: notes.append('Signature page limit reached; evidence may be incomplete.')
        except Exception: notes.append('Transaction signature lookup unavailable.')
    transactions=[]
    for signature,info in sorted(signatures.items(),key=lambda x:x[1]['slot'])[:max_transactions]:
        try:
            tx,_=rpc.call('getTransaction',[signature,{'encoding':'jsonParsed','commitment':'finalized','maxSupportedTransactionVersion':0}],wallet['address'])
            if not tx or not tx.get('meta') or tx['meta'].get('err'): continue
            meta=tx['meta']
            if 'preTokenBalances' not in meta or 'postTokenBalances' not in meta: continue
            def owned(rows):
                return sum(int(r['uiTokenAmount']['amount']) for r in rows if r.get('mint')==MINT and r.get('owner')==wallet['address'])
            before=owned(meta['preTokenBalances']); after=owned(meta['postTokenBalances'])
            if after>=before: continue
            instructions=list(tx['transaction']['message'].get('instructions',[]))
            for group in meta.get('innerInstructions',[]): instructions.extend(group.get('instructions',[]))
            outgoing=[]
            accounts=set(previous_accounts+wallet['tokenAccounts'])
            for instruction in instructions:
                parsed=instruction.get('parsed',{})
                detail=parsed.get('info',{})
                if parsed.get('type') in ('transfer','transferChecked') and detail.get('source') in accounts and detail.get('destination') not in accounts:
                    outgoing.append(detail)
            kind='Outgoing transfer confirmed' if outgoing else 'Outgoing balance movement confirmed'
            transactions.append({'signature':signature,'url':'https://solscan.io/tx/'+signature,
                'at':iso(datetime.fromtimestamp(info['blockTime'],timezone.utc)), 'slot':info['slot'],
                'amountRaw':str(before-after),'type':kind,
                'destination':outgoing[0].get('destination') if len(outgoing)==1 else None,'note':'Net owner balance decrease in this transaction; sale classification unavailable.'})
        except Exception: notes.append('Transaction details unavailable.')
    if len(signatures)>max_transactions or len(addresses)>15: notes.append('Evidence budget reached; list may be incomplete.')
    ban['transactions']=transactions
    ban['evidenceStatus']='Multiple movements detected' if len(transactions)>1 else transactions[0]['type'] if transactions else 'Balance decrease confirmed — transaction details unavailable'
    ban['evidenceNotes']=list(dict.fromkeys(notes))
