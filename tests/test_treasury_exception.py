import sys
import tempfile
import unittest
import copy
from pathlib import Path
from unittest.mock import patch
from datetime import timedelta
from openpyxl import load_workbook
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from common import DAO_TREASURY_ADDRESS as DAO,load,dump,dt
from engine import pending,transition
from update import run
from treasury_exception import apply,exempt
from configuration import validate
import test_core as helpers

POLICY={'enabled':True,'address':DAO,'policyId':'dao-treasury-exception-v1','effectiveFromLocalDate':'2026-12-11','restoreHistoricalPoints':True}

class TreasuryExceptionTests(unittest.TestCase):
    def history(self,root):
        c=helpers.config();c.update(programStart='2026-12-06T20:00:00Z',registrationStart='2026-12-01T00:00:00Z',dailySnapshotWindow='calendar-day')
        dump(root/'config.json',c)
        dump(root/'data/registrations.json',[{'programId':'beta-001','address':a,'registeredAt':'2026-12-01T00:00:00Z'} for a in (DAO,helpers.ADDRESS)])
        rpc=helpers.IntegrationTests().fake_rpc()
        for day,raw in [(6,100),(7,200),(8,50),(9,50),(10,50)]:
            rpc.verified_balance.return_value=helpers.observation(raw,100+day,True)
            with patch('update.RPC',return_value=rpc),patch('update.fetch_registrations',return_value=[]),patch('update.fetch_vault',return_value=helpers.VAULT),patch('update.collect'):
                run(root,dt(f'2026-12-{day:02d}T21:00:00Z'))
        c['treasuryException']=copy.deepcopy(POLICY);dump(root/'config.json',c)
        return c,rpc

    def test_reinstatement_preserves_history_exact_sum_and_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);c,rpc=self.history(root)
            old={str(p.relative_to(root)):p.read_bytes() for p in (root/'data/history').rglob('*') if p.is_file()}
            # Current treasury balance is zero. It stays eligible with its restored historical points.
            rpc.verified_balance.return_value=helpers.observation(0,200,True)
            with patch('update.RPC',return_value=rpc),patch('update.fetch_registrations',return_value=[]),patch('update.fetch_vault',return_value=helpers.VAULT),patch('update.collect'):
                run(root,dt('2026-12-11T08:00:00Z'))
                s=load(root/'data/history/beta-001/2026-12-11/snapshot.json')
                treasury=next(w for w in s['wallets'] if w['address']==DAO)
                other=next(w for w in s['wallets'] if w['address']==helpers.ADDRESS)
                self.assertEqual(treasury['status'],'ELIGIBLE')
                self.assertEqual(treasury['pointsRaw'],'450') # 100 + 200 already recorded; 50 x 3 recovered.
                self.assertEqual(treasury['eligiblePointsRaw'],'450')
                self.assertEqual(treasury['previousPointsRaw'],'300')
                self.assertEqual(treasury['pointsAdjustmentRaw'],'150')
                self.assertEqual(treasury['dailyPointsRaw'],'0')
                self.assertEqual(treasury['participationDays'],6)
                self.assertEqual(treasury['verifiedPointsRaw'],'450')
                self.assertEqual(treasury['dailyResult'],'DECREASED — TREASURY EXEMPT')
                self.assertEqual(other['status'],'BANNED')
                self.assertEqual(other['eligiblePointsRaw'],'0')
                self.assertEqual(s['metrics']['eligiblePointsRaw'],'450')
                self.assertEqual(len(s['adjustments']),1)
                self.assertEqual(len(s['adjustments'][0]['recoveredDays']),3)
                self.assertIsNotNone(treasury['treasuryAdjustment']['previousBan'])
                self.assertIsNone(treasury['ban'])
                self.assertIn('Adjustments',load_workbook(root/'data/history/beta-001/2026-12-11/report.xlsx').sheetnames)
                # Same-day repeat and next day do not apply the adjustment twice.
                run(root,dt('2026-12-11T09:00:00Z'))
                run(root,dt('2026-12-12T08:00:00Z'))
                latest=load(root/'data/history/beta-001/2026-12-12/snapshot.json')
                self.assertEqual(latest['adjustments'],[])
                w=next(w for w in latest['wallets'] if w['address']==DAO)
                self.assertEqual(w['pointsRaw'],'450')
                self.assertEqual(w['pointsAdjustmentRaw'],'0')
            for path,content in old.items(): self.assertEqual((root/path).read_bytes(),content)

    def test_missed_days_recover_then_apply_exception_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);c,rpc=self.history(root)
            rpc.verified_balance.return_value=helpers.observation(0,200,True)
            with patch('update.RPC',return_value=rpc),patch('update.fetch_registrations',return_value=[]),patch('update.fetch_vault',return_value=helpers.VAULT),patch('update.collect'):
                run(root,dt('2026-12-13T08:00:00Z'),recover=True)
            reports=[load(root/f'data/history/beta-001/2026-12-{day}/snapshot.json') for day in (11,12,13)]
            self.assertEqual([len(s['adjustments']) for s in reports],[1,0,0])
            w=next(w for w in reports[-1]['wallets'] if w['address']==DAO)
            self.assertEqual(w['pointsRaw'],'550')
            self.assertEqual(w['fallbackPointsRaw'],'100')
            self.assertEqual(w['status'],'ELIGIBLE')

    def test_applied_policy_cannot_be_removed_accidentally(self):
        c=helpers.config();c['treasuryException']=copy.deepcopy(POLICY)
        state={'programId':c['programId'],'config':copy.deepcopy(c),'lastSnapshotAt':'2026-12-11T08:00:00Z','lastSnapshotDate':'2026-12-11'}
        validate(c,state)
        c.pop('treasuryException')
        with self.assertRaises(AssertionError):validate(c,state)

    def test_not_applied_in_current_published_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);c,rpc=self.history(root)
            before=(root/'data/history/beta-001/2026-12-10/snapshot.json').read_bytes()
            with patch('update.fetch_registrations',return_value=[]):run(root,dt('2026-12-10T22:00:00Z'))
            self.assertEqual((root/'data/history/beta-001/2026-12-10/snapshot.json').read_bytes(),before)
            self.assertFalse(exempt(c,DAO,dt('2026-12-10T22:00:00Z')))
            self.assertEqual(next(w for w in load(root/'data/wallets.json') if w['address']==DAO)['status'],'BANNED')

    def test_only_dao_and_no_points_from_unknown_first_balance(self):
        now=dt('2026-12-11T08:00:00Z')
        c=helpers.config();c['treasuryException']=copy.deepcopy(POLICY)
        validate(c)
        c['treasuryException']['address']=helpers.ADDRESS
        with self.assertRaises(AssertionError):validate(c)
        w=pending(helpers.ADDRESS,'2026-12-01T00:00:00Z')
        with self.assertRaises(ValueError):transition(w,helpers.observation(100),now,ban_exempt=True)
        w=pending(DAO,'2026-12-01T00:00:00Z')
        result=transition(w,None,now,ban_exempt=True)
        self.assertEqual(result['status'],'PENDING');self.assertEqual(result['pointsRaw'],'0')

    def test_future_decrease_zero_and_rpc_fallback(self):
        now=dt('2026-12-11T08:00:00Z')
        w=transition(pending(DAO,'2026-12-01T00:00:00Z'),helpers.observation(100),now,ban_exempt=True)
        w=transition(w,helpers.observation(20),now+timedelta(days=1),ban_exempt=True)
        self.assertEqual(w['pointsRaw'],'120');self.assertEqual(w['status'],'ELIGIBLE')
        w=transition(w,None,now+timedelta(days=2),ban_exempt=True)
        self.assertEqual(w['pointsRaw'],'140');self.assertEqual(w['fallbackPointsRaw'],'20')
        w=transition(w,helpers.observation(0),now+timedelta(days=3),ban_exempt=True)
        self.assertEqual(w['status'],'ELIGIBLE');self.assertEqual(w['pointsRaw'],'140')

    def test_fallback_recovery_keeps_verified_and_fallback_counters_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);c,rpc=self.history(root)
            # Fixture only: mark one published test snapshot as a documented fallback.
            path=root/'data/history/beta-001/2026-12-09/snapshot.json';s=load(path)
            w=next(w for w in s['wallets'] if w['address']==DAO);w['verification']='FALLBACK';w['currentOnchainRaw']=None;dump(path,s)
            wallets=load(root/'data/wallets.json')
            records=apply(root,wallets,c,dt('2026-12-11T08:00:00Z'),0)
            w=next(w for w in wallets if w['address']==DAO)
            self.assertEqual(w['verifiedPointsRaw'],'400');self.assertEqual(w['fallbackPointsRaw'],'50')
            self.assertEqual(records[0]['fallbackPointsAddedRaw'],'50')
