"""Finalized owner-wide balance reads. Missing/invalid responses never mean zero."""
import json
import os
import random
import time
import urllib.request
import urllib.error
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from common import MINT, address_valid

TOKEN_PROGRAMS = {'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA', 'TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb'}

class RPCError(Exception): pass

class RPC:
    def __init__(self, config, transport=None, sleep=time.sleep):
        self.config = config
        self.sleep = sleep
        self.transport = transport or self._http
        self.deadline = time.monotonic() + config['snapshotTimeoutSeconds']
        self.last_call = 0
        self.attempts = []
        key = os.getenv('HELIUS_API_KEY')
        self.providers = [('Helius', 'https://mainnet.helius-rpc.com/?api-key=' + key)] if key else []
        if config.get('fallbackEnabled'):
            backup = os.getenv('SOLANA_RPC_URL_BACKUP')
            if not backup and os.getenv('HELIUS_API_KEY_BACKUP'):
                backup = 'https://mainnet.helius-rpc.com/?api-key=' + os.environ['HELIUS_API_KEY_BACKUP']
            if backup: self.providers.append(('Backup RPC', backup))
        if transport and not self.providers: self.providers = [('Test', 'https://test.invalid')]

    def _http(self, url, payload):
        req = urllib.request.Request(url, json.dumps(payload).encode(), {'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=20) as r:
            if r.status != 200: raise RPCError('Unexpected HTTP status')
            return json.loads(r.read(16_000_001))

    def call(self, method, params, wallet='', provider=None, validator=None):
        providers = [p for p in self.providers if provider is None or p[0] == provider]
        if not providers: raise RPCError('Provider not configured')
        for name, url in providers:
            for i in range(self.config['maxAttemptsPerProvider']):
                if time.monotonic() >= self.deadline: raise RPCError('Snapshot time budget exhausted')
                self.sleep(max(0, 1/self.config['requestsPerSecond']-(time.monotonic()-self.last_call)))
                self.last_call = time.monotonic()
                record = {'wallet':wallet, 'provider':name, 'method':method, 'attempt':i+1, 'result':'ERROR'}
                retry_after = 0
                try:
                    response = self.transport(url, {'jsonrpc':'2.0','id':1,'method':method,'params':params})
                    if not isinstance(response,dict) or response.get('id') != 1 or response.get('jsonrpc') != '2.0' or response.get('error') or 'result' not in response:
                        raise RPCError('Invalid RPC envelope or RPC error')
                    result = response['result']
                    result = validator(result) if validator else result
                    record['result'] = 'SUCCESS'
                    self.attempts.append(record)
                    return result, name
                except Exception as e:
                    # No exception text: urllib exceptions may contain credentials in URLs.
                    record['error'] = 'HTTP '+str(e.code) if isinstance(e,urllib.error.HTTPError) else type(e).__name__
                    if isinstance(e,urllib.error.HTTPError):
                        header = e.headers.get('Retry-After','0')
                        try: retry_after = max(0,float(header))
                        except ValueError:
                            try: retry_after = max(0,(parsedate_to_datetime(header)-datetime.now(timezone.utc)).total_seconds())
                            except Exception: pass
                    self.attempts.append(record)
                    if i+1 < self.config['maxAttemptsPerProvider']:
                        delay = max(retry_after, min(self.config['maxRetryDelaySeconds'],self.config['initialRetryDelaySeconds']*2**i)+random.uniform(0,3))
                        if time.monotonic()+delay >= self.deadline: raise RPCError('Snapshot time budget exhausted')
                        self.sleep(delay)
        raise RPCError('Verification attempts exhausted')

    def decimals(self):
        def check(r):
            d = r['value']['decimals']
            if type(d) is not int or not 0 <= d <= 18: raise RPCError('Invalid decimals')
            if not str(r['value']['amount']).isdigit(): raise RPCError('Invalid supply')
            return d
        return self.call('getTokenSupply',[MINT,{'commitment':'finalized'}],validator=check)[0]

    def balance(self, wallet, decimals, min_slot=0, provider=None):
        def check(r):
            slot = r['context']['slot']
            if type(slot) is not int or slot < min_slot: raise RPCError('Stale slot')
            rows = r['value']
            if not isinstance(rows,list): raise RPCError('Missing token accounts')
            seen, total, accounts = set(), 0, []
            for row in rows:
                pubkey = row['pubkey']
                if not address_valid(pubkey) or pubkey in seen: raise RPCError('Invalid or duplicate token account')
                seen.add(pubkey)
                account = row['account']
                if account.get('owner') not in TOKEN_PROGRAMS or account.get('executable') is not False: raise RPCError('Invalid program owner')
                parsed = account['data']['parsed']
                info = parsed['info']
                t = info['tokenAmount']
                if parsed['type'] != 'account' or info['owner'] != wallet or info['mint'] != MINT or info.get('state') not in ('initialized','frozen'):
                    raise RPCError('Incomplete account data')
                if t['decimals'] != decimals or not isinstance(t['amount'],str) or not t['amount'].isdigit(): raise RPCError('Invalid amount')
                total += int(t['amount'])
                accounts.append(pubkey)
            return {'raw':str(total),'slot':slot,'accounts':accounts}
        opts = {'encoding':'jsonParsed','commitment':'finalized','minContextSlot':min_slot}
        result, name = self.call('getTokenAccountsByOwner',[wallet,{'mint':MINT},opts],wallet,provider,check)
        return {**result, 'provider':name}

    def verified_balance(self, wallet, decimals, previous=None, min_slot=0, previous_accounts=None):
        first = self.balance(wallet,decimals,min_slot)
        if previous is None or int(first['raw']) >= int(previous):
            return {**first,'checks':[first], 'decreaseConfirmed':False}
        # A new finalized slot is required, even when only one provider is available.
        second = self.balance(wallet,decimals,first['slot']+1,first['provider'])
        checks = [first,second]
        if second['raw'] != first['raw']: raise RPCError('Balance changed during confirmation')
        if len(self.providers)>1:
            other = next(p[0] for p in self.providers if p[0]!=first['provider'])
            third = self.balance(wallet,decimals,second['slot'],other)
            checks.append(third)
            if third['raw'] != first['raw']: raise RPCError('Provider disagreement')
        latest = checks[-1]
        missing=sorted(set(previous_accounts or [])-set(latest['accounts']))
        for offset in range(0,len(missing),100):
            def check_missing(result):
                if result['context']['slot']<latest['slot'] or not isinstance(result.get('value'),list) or len(result['value'])!=len(missing[offset:offset+100]):
                    raise RPCError('Incomplete missing-account check')
                for account in result['value']:
                    if account is None: continue
                    if account.get('owner') not in TOKEN_PROGRAMS: continue
                    info=account['data']['parsed']['info']
                    if info.get('mint')==MINT and info.get('owner')==wallet:
                        if not isinstance(info.get('tokenAmount'),dict) or not str(info['tokenAmount'].get('amount','')).isdigit(): raise RPCError('Invalid missing account')
                        if int(info['tokenAmount']['amount'])>0: raise RPCError('Positive account omitted from owner response')
                return result['context']['slot']
            self.call('getMultipleAccounts',[missing[offset:offset+100],{'encoding':'jsonParsed','commitment':'finalized','minContextSlot':latest['slot']}],wallet,latest['provider'],check_missing)
        return {**latest,'checks':checks,'decreaseConfirmed':True}
