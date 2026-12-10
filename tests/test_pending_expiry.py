import sys
import tempfile
import unittest
from pathlib import Path
from datetime import timedelta
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from common import load,dump,dt
from engine import pending,transition
from import_registrations import merge,merge_rows
from metrics import calculate
from update import run
import test_core as helpers

class PendingExpiryTests(unittest.TestCase):
    def test_exact_five_days_requires_verified_zero(self):
        start=dt('2026-12-01T10:00:00Z');w=pending(helpers.ADDRESS,'2026-12-01T10:00:00Z')
        early=transition(w,helpers.observation(0),start+timedelta(days=5,seconds=-1),pending_expiry_days=5)
        self.assertEqual(early['status'],'PENDING')
        expired=transition(w,helpers.observation(0),start+timedelta(days=5),pending_expiry_days=5)
        self.assertEqual(expired['status'],'EXPIRED');self.assertEqual(expired['pointsRaw'],'0')
        unknown=transition(w,None,start+timedelta(days=10),pending_expiry_days=5)
        self.assertEqual(unknown['status'],'PENDING');self.assertIsNone(unknown.get('expiredAt'))
        admitted=transition(w,helpers.observation(100),start+timedelta(days=10),pending_expiry_days=5)
        self.assertEqual(admitted['status'],'ELIGIBLE');self.assertEqual(admitted['pointsRaw'],'100')

    def test_expired_is_not_admitted_by_later_balance_without_new_registration(self):
        w=pending(helpers.ADDRESS,'2026-12-01T10:00:00Z')
        expired=transition(w,helpers.observation(0),dt('2026-12-06T10:00:00Z'),pending_expiry_days=5)
        result=transition(expired,helpers.observation(100),dt('2026-12-07T10:00:00Z'),pending_expiry_days=5)
        self.assertEqual(result['status'],'EXPIRED');self.assertEqual(result['pointsRaw'],'0')

    def test_old_sheet_row_does_not_restore_expired_or_banned_wallet(self):
        w=pending(helpers.ADDRESS,'2026-12-01T10:00:00Z')
        expired=transition(w,helpers.observation(0),dt('2026-12-06T10:00:00Z'),pending_expiry_days=5)
        original={'address':helpers.ADDRESS,'registeredAt':w['registeredAt']}
        wallets=[expired];merge(wallets,[original]);self.assertEqual(wallets[0]['status'],'EXPIRED')
        renewed={'address':helpers.ADDRESS,'registeredAt':'2026-12-07T10:00:00Z'}
        self.assertEqual(merge_rows([original],[renewed],wallets)[0]['registeredAt'],renewed['registeredAt'])
        merge(wallets,[renewed]);self.assertEqual(wallets[0]['status'],'PENDING');self.assertEqual(wallets[0]['registeredAt'],renewed['registeredAt'])
        self.assertEqual(len(wallets[0]['expiredRegistrations']),1)
        banned={**expired,'status':'BANNED'};wallets=[banned];merge(wallets,[renewed]);self.assertEqual(wallets[0]['status'],'BANNED')

    def test_expired_not_counted_as_active_or_verified(self):
        w=pending(helpers.ADDRESS,'2026-12-01T10:00:00Z')
        expired=transition(w,helpers.observation(0),dt('2026-12-06T10:00:00Z'),pending_expiry_days=5)
        metrics=calculate([expired],helpers.VAULT,0,100)
        self.assertEqual(metrics['registeredWallets'],0);self.assertEqual(metrics['pendingWallets'],0);self.assertEqual(metrics['verifiedWallets'],0)

    def test_daily_expiry_does_not_query_again_and_renewal_can_be_admitted(self):
        with tempfile.TemporaryDirectory() as tmp:
            helper=helpers.IntegrationTests();root=helper.setup_root(tmp)
            c=load(root/'config.json');c.update(pendingRegistrationExpiryDays=5,dailySnapshotWindow='calendar-day');dump(root/'config.json',c)
            rpc=helper.fake_rpc();rpc.verified_balance.return_value=helpers.observation(0)
            with patch('update.RPC',return_value=rpc),patch('update.fetch_registrations',return_value=[]),patch('update.fetch_vault',return_value=helpers.VAULT):
                run(root,helpers.NOW)
                self.assertEqual(load(root/'data/wallets.json')[0]['status'],'EXPIRED')
                self.assertEqual(len(load(root/'data/expired-registrations.json')['registrations']),1)
                rpc.verified_balance.reset_mock();run(root,helpers.NOW+timedelta(days=1))
                rpc.verified_balance.assert_not_called()
            new={'programId':c['programId'],'address':helpers.ADDRESS,'registeredAt':'2026-12-12T10:00:00Z'}
            rpc.verified_balance.return_value=helpers.observation(100)
            with patch('update.RPC',return_value=rpc),patch('update.fetch_registrations',return_value=[new]),patch('update.fetch_vault',return_value=helpers.VAULT):
                run(root,helpers.NOW+timedelta(days=2))
            w=load(root/'data/wallets.json')[0]
            self.assertEqual(w['status'],'ELIGIBLE');self.assertEqual(w['pointsRaw'],'100')
            self.assertEqual(load(root/'data/expired-registrations.json')['registrations'],[])
