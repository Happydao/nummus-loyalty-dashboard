import sys
import json
import copy
import csv
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import patch
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from common import load, dump, dt, address_valid, MINT, safe_text
from configuration import validate, phase, registration_open, scheduled
from engine import pending, transition
from rpc_client import RPC, RPCError, TOKEN_PROGRAMS
from metrics import calculate
from generate_reports import generate,COLUMNS
from update import run,make_snapshot,publish
from import_registrations import merge
from vault import parse_history
from notifications import messages
from admin import start_cycle, start_now
from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parents[1]
ADDRESS='11111111111111111111111111111111'
OTHER='So11111111111111111111111111111111111111112'
NOW=dt('2026-12-10T20:01:00Z')
VAULT={'zecAmount':'80','zecPrice':'500','vaultUsd':'40000','supply':'100000000','marketPrice':'0.01','sourceDate':'2026-12-10','stale':False}

def config(): return copy.deepcopy(load(ROOT/'tests/fixtures/config.json'))
def observation(raw,slot=100,confirmed=False):
    row={'raw':str(raw),'slot':slot,'accounts':[OTHER],'provider':'Test'}
    return {**row,'decreaseConfirmed':confirmed,'checks':[row,{**row,'slot':slot+1}] if confirmed else [row]}
def admitted(raw=10000,address=ADDRESS): return transition(pending(address,'2026-12-01T10:00:00Z'),observation(raw),NOW)
def rpc_response(raw='100',slot=100,second=False):
    row={'pubkey':OTHER,'account':{'owner':next(iter(TOKEN_PROGRAMS)),'executable':False,'data':{'parsed':{'type':'account','info':{'owner':ADDRESS,'mint':MINT,'state':'initialized','tokenAmount':{'amount':raw,'decimals':0}}}}}}
    return {'jsonrpc':'2.0','id':1,'result':{'context':{'slot':slot},'value':[row]}}

class ConfigurationTests(unittest.TestCase):
    def test_default_no_launch(self):
        c=config();validate(c);self.assertEqual(phase(c,{},NOW),'COMING SOON');self.assertFalse(registration_open(c,NOW))
    def test_window_and_late(self):
        c=config();c.update(registrationsEnabled=True,registrationStart='2026-12-01T00:00:00Z',programStart='2026-12-05T20:00:00Z')
        self.assertTrue(registration_open(c,NOW));c['allowLateRegistrations']=False;self.assertFalse(registration_open(c,NOW))
    def test_registration_closed(self):
        c=config();c.update(registrationsEnabled=True,registrationEnd='2026-12-09T00:00:00Z');self.assertFalse(registration_open(c,NOW))
    def test_states(self):
        c=config();c.update(registrationsEnabled=True,registrationStart='2026-12-01T00:00:00Z',programStart='2026-12-12T20:00:00Z')
        self.assertEqual(phase(c,{},NOW),'REGISTRATION OPEN');c['registrationsEnabled']=False
        self.assertEqual(phase(c,{},NOW),'REGISTRATION CLOSED — AWAITING START');c['programStart']='2026-12-05T20:00:00Z'
        self.assertEqual(phase(c,{},NOW),'INITIALIZING');self.assertEqual(phase(c,{'effectiveStart':'yes'},NOW),'PROGRAM ACTIVE')
        c['paused']=True;self.assertEqual(phase(c,{},NOW),'PROGRAM PAUSED');c['programEnd']='2026-12-09T20:00:00Z';self.assertEqual(phase(c,{},NOW),'PROGRAM COMPLETED')
    def test_safety_immutable(self):
        for key in config()['errorPolicy']:
            c=config();c['errorPolicy'][key]=False
            with self.assertRaises(AssertionError):validate(c)
    def test_start_locked(self):
        c=config();c['programStart']='2026-12-05T20:00:00Z';validate(c,{'programId':'beta-001'})
        with self.assertRaises(AssertionError):validate(c,{'programId':'beta-001','effectiveStart':'yes','scheduledStart':'2026-12-04T20:00:00Z'})
    def test_dates_and_id(self):
        c=config();c['programId']='../escape'
        with self.assertRaises(AssertionError):validate(c)
        c=config();c.update(programStart='2026-12-10T20:00:00Z',programEnd='2026-12-09T20:00:00Z')
        with self.assertRaises(AssertionError):validate(c)
    def test_italian_dst(self):
        c=config();self.assertEqual(scheduled(c,datetime(2026,12,10).date()).hour,20);self.assertEqual(scheduled(c,datetime(2027,7,10).date()).hour,19)
    def test_address_validation(self):
        self.assertTrue(address_valid(MINT));self.assertTrue(address_valid(ADDRESS))
        for bad in ['abc','0'*44,'1'*31,'1'*33,'=SUM(1,2)',None]:self.assertFalse(address_valid(bad))

class EngineTests(unittest.TestCase):
    def test_first_award(self):
        w=admitted();self.assertEqual(w['pointsRaw'],'10000');self.assertEqual(w['status'],'ELIGIBLE')
    def test_increase_no_retroactivity(self):
        w=transition(admitted(),observation(15000,101),NOW+timedelta(days=1));self.assertEqual(w['pointsRaw'],'25000');self.assertEqual(w['dailyResult'],'INCREASED')
    def test_unchanged(self):
        w=transition(admitted(),observation(10000,101),NOW+timedelta(days=1));self.assertEqual(w['pointsRaw'],'20000')
    def test_confirmed_zero_ban(self):
        w=transition(admitted(),observation(0,101,True),NOW+timedelta(days=1));self.assertEqual(w['status'],'BANNED');self.assertEqual(w['eligiblePointsRaw'],'0');self.assertEqual(w['pointsRaw'],'10000')
    def test_unconfirmed_decrease_rejected(self):
        with self.assertRaises(ValueError):transition(admitted(),observation(99),NOW)
    def test_repurchase_permanent(self):
        b=transition(admitted(),observation(1,101,True),NOW);w=transition(b,observation(20000,102),NOW);self.assertEqual(w['status'],'BANNED');self.assertEqual(w['dailyPointsRaw'],'0');self.assertEqual(w['effectiveRaw'],'20000')
    def test_fallback_awards(self):
        w=transition(admitted(),None,NOW,error='timeout');self.assertEqual(w['pointsRaw'],'20000');self.assertIsNone(w['currentOnchainRaw']);self.assertEqual(w['effectiveRaw'],'10000');self.assertEqual(w['fallbackPointsRaw'],'10000')
    def test_repeated_fallback(self):
        w=admitted()
        for i in range(3):w=transition(w,None,NOW+timedelta(days=i+1))
        self.assertEqual(w['consecutiveFallbackDays'],3);self.assertEqual(w['pointsRaw'],'40000')
    def test_recovery_increase(self):
        w=transition(transition(admitted(),None,NOW),observation(20000,102),NOW);self.assertEqual(w['consecutiveFallbackDays'],0);self.assertEqual(w['pointsRaw'],'40000')
    def test_ban_after_fallback(self):
        w=transition(transition(admitted(),None,NOW),observation(9000,102,True),NOW);self.assertEqual(w['eligiblePointsRaw'],'0');self.assertEqual(w['pointsRaw'],'20000');self.assertEqual(w['ban']['previousRaw'],'10000')
    def test_pending_no_invented_balance(self):
        w=transition(pending(ADDRESS,'2026-12-01T00:00:00Z'),None,NOW);self.assertEqual(w['pointsRaw'],'0');self.assertIsNone(w['lastVerifiedRaw'])
    def test_zero_pending(self):
        w=transition(pending(ADDRESS,'2026-12-01T00:00:00Z'),observation(0),NOW);self.assertEqual(w['status'],'PENDING');self.assertEqual(w['pointsRaw'],'0')
    def test_no_checks_before_start_or_pause(self):
        w=transition(admitted(),None,NOW,checks_enabled=False);self.assertEqual(w['pointsRaw'],'10000');self.assertEqual(w['dailyResult'],'NOT CHECKED')
    def test_pause_resume_compares_previous(self):
        w=transition(admitted(),None,NOW,checks_enabled=False);w=transition(w,observation(1,102,True),NOW);self.assertEqual(w['status'],'BANNED')
    def test_duplicate_merge_never_resets_ban(self):
        w=transition(admitted(),observation(0,102,True),NOW);rows=merge([w],[{'address':ADDRESS,'registeredAt':'2026-12-11T00:00:00Z'}]);self.assertEqual(len(rows),1);self.assertEqual(rows[0]['status'],'BANNED')
    def test_no_precision_loss(self):
        n=900719925474099300001;w=admitted(n);w=transition(w,observation(n),NOW);self.assertEqual(w['pointsRaw'],str(n*2))

class RPCTests(unittest.TestCase):
    def client(self,responses):
        results=iter(responses)
        def transport(url,payload):
            value=next(results)
            if isinstance(value,Exception):raise value
            return value
        c=config()['rpc'];c['maxAttemptsPerProvider']=2
        return RPC(c,transport=transport,sleep=lambda n:None)
    def test_success(self):self.assertEqual(self.client([rpc_response()]).balance(ADDRESS,0)['raw'],'100')
    def test_real_zero(self):
        r=rpc_response();r['result']['value']=[];self.assertEqual(self.client([r]).balance(ADDRESS,0)['raw'],'0')
    def test_internal_account_sum(self):
        r=rpc_response('40');row=copy.deepcopy(r['result']['value'][0]);row['pubkey']=MINT;row['account']['data']['parsed']['info']['tokenAmount']['amount']='60';r['result']['value'].append(row)
        self.assertEqual(self.client([r]).balance(ADDRESS,0)['raw'],'100')
    def test_retry_success(self):
        rpc=self.client([TimeoutError(),rpc_response()]);self.assertEqual(rpc.balance(ADDRESS,0)['raw'],'100');self.assertEqual(len(rpc.attempts),2)
    def test_invalid_missing(self):
        for result in [{}, {'context':{'slot':100}}, {'context':{'slot':100},'value':None}]:
            r={'jsonrpc':'2.0','id':1,'result':result}
            with self.assertRaises(RPCError):self.client([r,r]).balance(ADDRESS,0)
    def test_account_wrong_owner(self):
        r=rpc_response();r['result']['value'][0]['account']['data']['parsed']['info']['owner']=OTHER
        with self.assertRaises(RPCError):self.client([r,r]).balance(ADDRESS,0)
    def test_stale_slot(self):
        with self.assertRaises(RPCError):self.client([rpc_response(slot=99)]*2).balance(ADDRESS,0,min_slot=100)
    def test_duplicate_accounts(self):
        r=rpc_response();r['result']['value']*=2
        with self.assertRaises(RPCError):self.client([r,r]).balance(ADDRESS,0)
    def test_confirmed_drop(self):
        rpc=self.client([rpc_response('50',101),rpc_response('50',102)]);r=rpc.verified_balance(ADDRESS,0,'100',100);self.assertTrue(r['decreaseConfirmed']);self.assertEqual(len(r['checks']),2)
    def test_changing_balance_no_ban(self):
        with self.assertRaises(RPCError):self.client([rpc_response('50',101),rpc_response('100',102)]).verified_balance(ADDRESS,0,'100',100)
    def test_same_slot_cannot_confirm(self):
        with self.assertRaises(RPCError):self.client([rpc_response('50',101)]*3).verified_balance(ADDRESS,0,'100',100)
    def test_primary_failure_backup(self):
        rpc=self.client([TimeoutError(),TimeoutError(),rpc_response()]);rpc.providers=[('Primary','https://p.invalid'),('Secondary','https://s.invalid')]
        self.assertEqual(rpc.balance(ADDRESS,0)['provider'],'Secondary')
    def test_disagreeing_providers(self):
        rpc=self.client([rpc_response('50',101),rpc_response('50',102),rpc_response('40',103)]);rpc.providers=[('Primary','https://p.invalid'),('Secondary','https://s.invalid')]
        with self.assertRaises(RPCError):rpc.verified_balance(ADDRESS,0,'100',100)
    def test_http_and_retry_after(self):
        rpc=self.client([HTTPError('https://secret.invalid',429,'secret',{'Retry-After':'60'},None),rpc_response()]);delays=[];rpc.sleep=delays.append
        rpc.balance(ADDRESS,0);self.assertTrue(any(x>=60 for x in delays));self.assertNotIn('secret',json.dumps(rpc.attempts))
    def test_deadline(self):
        rpc=self.client([]);rpc.deadline=0
        with self.assertRaises(RPCError):rpc.balance(ADDRESS,0)

class MetricsTests(unittest.TestCase):
    def test_exact_conservation_and_banned_exclusion(self):
        ws=[admitted(1),admitted(2,OTHER)];m=calculate(ws,VAULT,0,100)
        self.assertEqual(sum(Decimal(w['rewards']['loyaltyZec']) for w in ws),Decimal(80));self.assertEqual(Decimal(m['currentNav']),Decimal('.0004'))
        ws[0]=transition(ws[0],observation(0,102,True),NOW);calculate(ws,VAULT,0,100);self.assertEqual(ws[0]['rewards']['loyaltyZec'],'0');self.assertEqual(Decimal(ws[1]['rewards']['loyaltyZec']),Decimal(80))
    def test_zero_distribution(self):
        ws=[admitted()];m=calculate(ws,VAULT,0,0);self.assertEqual(m['currentNav'],'0');self.assertIsNone(m['loyaltyPremium']);self.assertEqual(ws[0]['rewards']['loyaltyZec'],'0')
    def test_no_eligible(self):
        m=calculate([],VAULT,0,100);self.assertIsNone(m['loyaltyNav']);self.assertIsNone(m['backingMultiplier'])
    def test_missing_vault(self):
        ws=[admitted()];m=calculate(ws,{},0,100);self.assertIsNone(m['currentNav']);self.assertIsNone(ws[0]['rewards']['loyaltyZec'])
    def test_same_percentage(self):
        m=calculate([admitted()],VAULT,0,50);self.assertEqual(Decimal(m['currentNav']),Decimal('.0002'));self.assertEqual(Decimal(m['loyaltyNav']),Decimal(2))
    def test_rewards_allocation_random_weights(self):
        import random
        for seed in range(20):
            random.seed(seed);ws=[admitted(random.randint(1,10**18),str(i)) for i in range(10)]
            calculate(ws,VAULT,6,37)
            self.assertEqual(sum(Decimal(w['rewards']['loyaltyZec']) for w in ws),Decimal('29.6'))

class ReportsTests(unittest.TestCase):
    def test_formats_and_injection_and_fallback(self):
        w=transition(admitted(),None,NOW,error='=HYPERLINK("evil")')
        s=make_snapshot(config(),{'decimals':0},[w],VAULT,NOW,NOW,False,[],NOW)
        with tempfile.TemporaryDirectory() as tmp:
            generate(tmp,s);p=Path(tmp)
            self.assertEqual(load(p/'snapshot.json')['wallets'][0]['pointsRaw'],'20000')
            with (p/'wallets.csv').open(encoding='utf-8-sig') as file: rows=list(csv.DictReader(file))
            self.assertEqual(rows[0]['Current On-chain Balance'],'');self.assertEqual(rows[0]['Effective Balance Used'],'10000');self.assertTrue(rows[0]['Technical Notes'].startswith("'="))
            book=load_workbook(p/'report.xlsx');self.assertEqual(book.sheetnames,['Summary','Wallets','New Bans','RPC Errors','Model Comparison','Transaction Evidence'])
            self.assertEqual(book['Wallets'].max_row,2);self.assertEqual(book['RPC Errors'].max_row,2)
            self.assertIsNone(book['Wallets']['I2'].value)
            for sheet in book:
                self.assertIsNotNone(sheet.freeze_panes);self.assertIsNotNone(sheet.auto_filter.ref)
                self.assertFalse(any(c.data_type=='f' for row in sheet for c in row))
    def test_notification_wallet_only(self):
        ws=[admitted(),transition(admitted(100,OTHER),None,NOW)]
        s=make_snapshot(config(),{'decimals':0},ws,VAULT,NOW,NOW,False,[],NOW);msgs=messages(s)
        self.assertEqual(len(msgs),1);self.assertIn(OTHER,msgs[0][1]);self.assertIn('No ban applied',msgs[0][1])

class IntegrationTests(unittest.TestCase):
    def test_start_now_before_evening_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=self.setup_root(tmp); c=load(root/'config.json')
            c.update(registrationStart='2026-12-01T00:00:00Z',programStart='2026-12-13T20:00:00Z',registrationsEnabled=True,allowLateRegistrations=True)
            dump(root/'config.json',c)
            early=NOW.replace(hour=10)
            with patch('update.RPC',return_value=self.fake_rpc()),patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]):
                start_now(root,early)
                w=load(root/'data/wallets.json')[0]
                self.assertEqual(w['pointsRaw'],'10000')
                self.assertEqual(load(root/'config.json')['dailySnapshotTimeLocal'],'21:00')
                self.assertTrue(load(root/'config.json')['allowLateRegistrations'])
                self.assertEqual(load(root/'config.json')['manualStart']['previousProgramStart'],c['programStart'])
                with self.assertRaises(ValueError):start_now(root,early+timedelta(minutes=1))
                run(root,NOW)
                self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'10000')
                run(root,NOW+timedelta(days=1))
                self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'20000')

    def test_start_now_unknown_balance_stays_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=self.setup_root(tmp);c=load(root/'config.json');c['registrationStart']='2026-12-01T00:00:00Z';dump(root/'config.json',c)
            rpc=self.fake_rpc();rpc.verified_balance.side_effect=RPCError('offline')
            with patch('update.RPC',return_value=rpc),patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]):
                start_now(root,NOW.replace(hour=10))
                w=load(root/'data/wallets.json')[0]
                self.assertEqual(w['status'],'PENDING');self.assertEqual(w['pointsRaw'],'0')
                with self.assertRaises(ValueError):start_now(root,NOW.replace(hour=11))

    def setup_root(self,tmp):
        root=Path(tmp);(root/'data').mkdir();c=config();c.update(programStart='2026-12-10T20:00:00Z');dump(root/'config.json',c);dump(root/'data/registrations.json',[{'programId':'beta-001','address':ADDRESS,'registeredAt':'2026-12-01T00:00:00Z'}]);return root
    def fake_rpc(self):
        from unittest.mock import Mock
        r=Mock();r.attempts=[];r.decimals.return_value=0;r.verified_balance.return_value=observation(10000);return r
    def test_daily_idempotency_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=self.setup_root(tmp)
            with patch('update.RPC',return_value=self.fake_rpc()),patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]):
                run(root,NOW);self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'10000')
                run(root,NOW);self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'10000')
                with self.assertRaises(ValueError):run(root,NOW+timedelta(days=2))
                run(root,NOW+timedelta(days=2),recover=True)
                self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'30000')
                missed=load(root/'data/history/beta-001/2026-12-11/snapshot.json');self.assertTrue(missed['recovered']);self.assertIsNone(missed['wallets'][0]['currentOnchainRaw'])
                self.assertEqual(len(load(root/'data/history-index.json')),3)
    def test_total_rpc_outage_complete_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=self.setup_root(tmp);rpc=self.fake_rpc()
            with patch('update.RPC',return_value=rpc),patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]):
                run(root,NOW);rpc.decimals.side_effect=RPCError('outage');run(root,NOW+timedelta(days=1))
                w=load(root/'data/wallets.json')[0];self.assertEqual(w['pointsRaw'],'20000');self.assertEqual(w['status'],'ELIGIBLE');self.assertEqual(load(root/'data/health.json')['status'],'DEGRADED')
    def test_initial_import_failure_no_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=self.setup_root(tmp)
            with patch('update.RPC',return_value=self.fake_rpc()),patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',side_effect=ValueError()):
                with self.assertRaises(ValueError):run(root,NOW)
                self.assertFalse(load(root/'data/program-state.json',{}).get('effectiveStart'))
                self.assertFalse((root/'data/history').exists())
    def test_sync_never_awards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=self.setup_root(tmp)
            with patch('update.fetch_registrations',return_value=[]),patch('update.fetch_vault',return_value=VAULT):run(root,NOW,mode='sync')
            self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'0')
            self.assertEqual(load(root/'data/vault.json'),VAULT)
            self.assertFalse((root/'data/history').exists())
    def test_new_cycle_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=self.setup_root(tmp);c=load(root/'config.json');c['registrationEndpoint']='https://script.google.com/macros/s/test/exec';dump(root/'config.json',c)
            start_cycle(root,'beta-002',5,now=NOW)
            self.assertTrue((root/'data/cycles/beta-001/config.json').exists());self.assertEqual(load(root/'data/wallets.json'),[]);self.assertEqual(load(root/'config.json')['programStart'],'2026-12-15T20:00:00Z')

if __name__=='__main__':unittest.main()

class AdditionalSafetyTests(unittest.TestCase):
    def test_missing_known_positive_account_blocks_ban(self):
        c=config()['rpc'];c['maxAttemptsPerProvider']=1
        responses=iter([{'jsonrpc':'2.0','id':1,'result':{'context':{'slot':101},'value':[]}},
            {'jsonrpc':'2.0','id':1,'result':{'context':{'slot':102},'value':[]}},
            {'jsonrpc':'2.0','id':1,'result':{'context':{'slot':103},'value':[rpc_response()['result']['value'][0]['account']]}}])
        rpc=RPC(c,transport=lambda u,p:next(responses),sleep=lambda n:None)
        with self.assertRaises(RPCError):rpc.verified_balance(ADDRESS,0,'100',100,[OTHER])
    def test_closed_account_can_confirm_zero(self):
        c=config()['rpc'];c['maxAttemptsPerProvider']=1
        responses=iter([{'jsonrpc':'2.0','id':1,'result':{'context':{'slot':101},'value':[]}},
            {'jsonrpc':'2.0','id':1,'result':{'context':{'slot':102},'value':[]}},
            {'jsonrpc':'2.0','id':1,'result':{'context':{'slot':103},'value':[None]}}])
        rpc=RPC(c,transport=lambda u,p:next(responses),sleep=lambda n:None)
        self.assertTrue(rpc.verified_balance(ADDRESS,0,'100',100,[OTHER])['decreaseConfirmed'])
    def test_vault_real_shape_and_staleness(self):
        from common import ZEC_MINT
        history={'generatedAt':'2026-12-10T00:00:00Z','records':[{'date':'2026-12-10','zecAmount':'80','vaultUsd':'40000','supply':'100000000','marketPrice':'.01',
            'valuationReport':{'pricedAssets':[{'mint':ZEC_MINT,'amount':'80','priceUsd':'500'}]}}]}
        parsed=parse_history(history,NOW,36);self.assertEqual(parsed['zecPrice'],'500');self.assertFalse(parsed['stale'])
        self.assertTrue(parse_history(history,NOW+timedelta(days=3),36)['stale'])
        history['records'][0]['vaultUsd']='10'
        with self.assertRaises(ValueError):parse_history(history,NOW,36)
    def test_vault_outage_preserves_previous(self):
        from vault import fetch_vault
        with patch('vault.urllib.request.urlopen',side_effect=TimeoutError()),patch('vault.time.sleep'):
            v=fetch_vault(config()['vault'],VAULT,NOW)
        self.assertEqual(v['zecAmount'],'80');self.assertTrue(v['stale']);self.assertIsNotNone(v['error'])
    def test_pending_no_balance_on_total_initial_outage(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=IntegrationTests();root=helper.setup_root(tmp);rpc=helper.fake_rpc();rpc.decimals.side_effect=RPCError('unavailable')
            with patch('update.RPC',return_value=rpc),patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]):run(root,NOW)
            w=load(root/'data/wallets.json')[0];self.assertEqual(w['status'],'PENDING');self.assertEqual(w['pointsRaw'],'0');self.assertIsNone(w['initialRaw'])
    def test_missing_pause_day_does_not_award(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=IntegrationTests();root=helper.setup_root(tmp)
            with patch('update.RPC',return_value=helper.fake_rpc()),patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]):
                run(root,NOW)
                c=load(root/'config.json');c['pauseIntervals']=[{'start':'2026-12-11T00:00:00Z','end':'2026-12-12T00:00:00Z'}];dump(root/'config.json',c)
                run(root,NOW+timedelta(days=2),recover=True)
                self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'20000')
                missed=load(root/'data/history/beta-001/2026-12-11/snapshot.json');self.assertEqual(missed['wallets'][0]['dailyResult'],'NOT CHECKED')
    def test_completed_cycle_no_points_or_bans(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=IntegrationTests();root=helper.setup_root(tmp);rpc=helper.fake_rpc()
            with patch('update.RPC',return_value=rpc),patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]):
                run(root,NOW);rpc.verified_balance.return_value=observation(0,102,True)
                c=load(root/'config.json');c['programEnd']='2026-12-11T19:00:00Z';dump(root/'config.json',c)
                run(root,NOW+timedelta(days=1));w=load(root/'data/wallets.json')[0]
                self.assertEqual(w['pointsRaw'],'10000');self.assertEqual(w['status'],'ELIGIBLE')
    def test_atomic_history_repairs_projections(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=IntegrationTests();root=helper.setup_root(tmp)
            with patch('update.RPC',return_value=helper.fake_rpc()),patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]):
                run(root,NOW);dump(root/'data/program-state.json',{})
                run(root,NOW);self.assertEqual(load(root/'data/program-state.json')['lastSnapshotDate'],'2026-12-10');self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'10000')
    def test_annotation_does_not_mutate_snapshot(self):
        from revise import annotate
        with tempfile.TemporaryDirectory() as tmp:
            helper=IntegrationTests();root=helper.setup_root(tmp)
            with patch('update.RPC',return_value=helper.fake_rpc()),patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]):run(root,NOW)
            p=root/'data/history/beta-001/2026-12-10/snapshot.json';original=p.read_bytes()
            annotate(root,'beta-001','2026-12-10','review-1','Detailed investigation of the published result.')
            self.assertEqual(p.read_bytes(),original);self.assertEqual(len(load(root/'data/revisions-index.json')),1)
            with self.assertRaises(ValueError):annotate(root,'beta-001','2026-12-10','review-1','Duplicate revision should be rejected.')
    def test_failed_publication_generates_no_partial_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=IntegrationTests();root=helper.setup_root(tmp)
            with patch('update.RPC',return_value=helper.fake_rpc()),patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]),patch('update.generate',side_effect=OSError('disk error')):
                with self.assertRaises(OSError):run(root,NOW)
            self.assertFalse((root/'data/history/beta-001/2026-12-10').exists())
    def test_ban_evidence_failure_keeps_ban(self):
        from transaction_evidence import collect
        from unittest.mock import Mock
        w=transition(admitted(),observation(50,102,True),NOW+timedelta(days=1));rpc=Mock();rpc.call.side_effect=TimeoutError()
        collect(rpc,w,[OTHER]);self.assertEqual(w['status'],'BANNED');self.assertEqual(w['eligiblePointsRaw'],'0');self.assertTrue(w['ban']['evidenceNotes'])
    def test_global_notification_dedup(self):
        import notifications
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir();dump(root/'config.json',config())
            with patch.object(notifications,'ROOT',root),patch('sys.argv',['notifications.py','--test']),patch.dict('os.environ',{'TELEGRAM_BOT_TOKEN':'test','TELEGRAM_CHAT_ID':'test'}),patch.object(notifications,'commit_ledger'),patch.object(notifications,'send') as send:
                notifications.main();notifications.main();self.assertEqual(send.call_count,1)
    def test_notification_uncertain_not_retried(self):
        import notifications
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir();dump(root/'config.json',config())
            with patch.object(notifications,'ROOT',root),patch('sys.argv',['notifications.py','--test']),patch.dict('os.environ',{'TELEGRAM_BOT_TOKEN':'test','TELEGRAM_CHAT_ID':'test'}),patch.object(notifications,'commit_ledger'),patch.object(notifications,'send',side_effect=TimeoutError()) as send:
                notifications.main();notifications.main();self.assertEqual(send.call_count,1)
                self.assertEqual(load(root/'data/notification-ledger.json')['telegram-test-once']['status'],'DELIVERY_UNCERTAIN')

class DailyGateTests(unittest.TestCase):
    def test_calendar_window_first_morning_run_and_midnight_idempotency(self):
        from daily_gate import should_run
        from configuration import snapshot_due
        helper=IntegrationTests()
        with tempfile.TemporaryDirectory() as tmp:
            root=helper.setup_root(tmp)
            with patch('update.RPC',return_value=helper.fake_rpc()) as rpc,patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]):
                run(root,NOW)
                original=(root/'data/history/beta-001/2026-12-10/snapshot.json').read_bytes()
                c=load(root/'config.json');c['dailySnapshotWindow']='calendar-day';c['registrationStart']='2026-12-01T00:00:00Z';dump(root/'config.json',c)
                morning=dt('2026-12-11T06:34:00Z')
                self.assertTrue(should_run(root,morning))
                run(root,morning,recover=True)
                self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'20000')
                self.assertEqual(original,(root/'data/history/beta-001/2026-12-10/snapshot.json').read_bytes())
                rpc.reset_mock()
                self.assertFalse(should_run(root,dt('2026-12-11T22:59:59Z')))
                run(root,dt('2026-12-11T22:59:59Z'),recover=True)
                rpc.assert_not_called()
                midnight=dt('2026-12-11T23:00:00Z')
                self.assertTrue(should_run(root,midnight))
                run(root,midnight,recover=True)
                self.assertEqual(load(root/'data/program-state.json')['lastSnapshotDate'],'2026-12-12')
                self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'30000')
                self.assertFalse(should_run(root,midnight))
            c=load(root/'config.json')
            self.assertEqual(snapshot_due(c,datetime(2027,7,10).date()),dt('2027-07-09T22:00:00Z'))

    def test_calendar_watchdog_allows_full_day_and_grace(self):
        from health_check import expected_due
        c=config();c['dailySnapshotWindow']='calendar-day';c['programStart']='2026-12-01T20:00:00Z'
        self.assertEqual(expected_due(c,dt('2026-12-11T00:59:59Z')),dt('2026-12-08T23:00:00Z'))
        self.assertEqual(expected_due(c,dt('2026-12-11T01:00:00Z')),dt('2026-12-09T23:00:00Z'))
        self.assertEqual(expected_due(c,dt('2026-12-11T18:00:00Z')),dt('2026-12-09T23:00:00Z'))

    def test_calendar_window_preserves_launch_time(self):
        from daily_gate import should_run
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            c=config();c.update(registrationStart='2026-12-01T00:00:00Z',dailySnapshotWindow='calendar-day',dailySnapshotTimeLocal='09:00',programStart='2026-12-06T08:00:00Z')
            dump(root/'config.json',c)
            self.assertFalse(should_run(root,dt('2026-12-06T07:59:00Z')))
            self.assertTrue(should_run(root,dt('2026-12-06T08:00:00Z')))

    def test_overnight_recovery_does_not_award_today(self):
        from daily_gate import should_run
        helper=IntegrationTests()
        with tempfile.TemporaryDirectory() as tmp:
            root=helper.setup_root(tmp)
            c=load(root/'config.json');c['registrationStart']='2026-12-01T00:00:00Z';dump(root/'config.json',c)
            with patch('update.RPC',return_value=helper.fake_rpc()),patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]):
                run(root,NOW)
                overnight=dt('2026-12-12T01:00:00Z')
                self.assertTrue(should_run(root,overnight))
                run(root,overnight,recover=True)
                self.assertEqual(load(root/'data/program-state.json')['lastSnapshotDate'],'2026-12-11')
                self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'20000')
                self.assertFalse(should_run(root,overnight))
                self.assertFalse((root/'data/history/beta-001/2026-12-12').exists())

    def test_morning_gate_and_completed_report(self):
        from daily_gate import should_run
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir()
            c=config();c.update(registrationStart='2026-12-01T00:00:00Z',dailySnapshotTimeLocal='09:00',programStart='2026-12-06T08:00:00Z')
            dump(root/'config.json',c)
            self.assertFalse(should_run(root,dt('2026-12-06T07:59:00Z')))
            self.assertTrue(should_run(root,dt('2026-12-06T08:07:00Z')))
            dump(root/'data/history/beta-001/2026-12-06/snapshot.json',{'health':'DEGRADED'})
            self.assertFalse(should_run(root,dt('2026-12-06T08:37:00Z')))
            self.assertTrue(should_run(root,dt('2026-12-07T08:07:00Z')))
