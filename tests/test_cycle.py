import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from common import load,dump,dt
from cycle import run_cycle
import test_core as helpers
VAULT=helpers.VAULT


class CycleTests(unittest.TestCase):
    def test_import_once_then_points_and_repeat_without_double_award(self):
        helper=helpers.IntegrationTests()
        with tempfile.TemporaryDirectory() as tmp:
            root=helper.setup_root(tmp)
            c=load(root/'config.json');c.update(registrationStart='2026-12-01T00:00:00Z',dailySnapshotWindow='calendar-day');dump(root/'config.json',c)
            rpc=helper.fake_rpc()
            with patch('update.RPC',return_value=rpc),patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]) as fetch:
                run_cycle(root,dt('2026-12-10T20:01:00Z'))
                self.assertEqual(fetch.call_count,1)
                self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'10000')
                run_cycle(root,dt('2026-12-10T21:00:00Z'))
                self.assertEqual(fetch.call_count,2)
                self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'10000')
                self.assertEqual(rpc.verified_balance.call_count,1)

    def test_failed_import_defers_all_awards_then_retry_admits_new_wallet(self):
        helper=helpers.IntegrationTests()
        with tempfile.TemporaryDirectory() as tmp:
            root=helper.setup_root(tmp)
            c=load(root/'config.json');c.update(registrationStart='2026-12-01T00:00:00Z',dailySnapshotWindow='calendar-day');dump(root/'config.json',c)
            when=dt('2026-12-10T20:01:00Z')
            with patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',side_effect=TimeoutError()),patch('update.RPC') as rpc:
                with self.assertRaises(ValueError):run_cycle(root,when)
                rpc.assert_not_called()
                self.assertFalse((root/'data/history').exists())
                self.assertEqual(load(root/'data/wallets.json')[0]['pointsRaw'],'0')
                self.assertEqual(load(root/'data/control-health.json')['registrationSyncStatus'],'FAILED')
            new={'programId':'beta-001','address':'9JK2U7aEkp3tWaFNuaJowWRgNys5DVaKGxWk73VT5ray','registeredAt':'2026-12-10T19:00:00Z'}
            with patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[new]),patch('update.RPC',return_value=helper.fake_rpc()):
                run_cycle(root,when)
                rows=load(root/'data/wallets.json')
                self.assertEqual(len(rows),2)
                self.assertTrue(all(w['pointsRaw']=='10000' for w in rows))

    def test_active_import_failure_keeps_published_points_and_bans(self):
        helper=helpers.IntegrationTests()
        with tempfile.TemporaryDirectory() as tmp:
            root=helper.setup_root(tmp)
            c=load(root/'config.json');c.update(registrationStart='2026-12-01T00:00:00Z',dailySnapshotWindow='calendar-day');dump(root/'config.json',c)
            with patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',return_value=[]),patch('update.RPC',return_value=helper.fake_rpc()):
                run_cycle(root,dt('2026-12-10T20:01:00Z'))
            before=load(root/'data/wallets.json')
            with patch('update.fetch_vault',return_value=VAULT),patch('update.fetch_registrations',side_effect=TimeoutError()),patch('update.RPC') as rpc:
                with self.assertRaises(ValueError):run_cycle(root,dt('2026-12-11T08:00:00Z'))
                rpc.assert_not_called()
                self.assertEqual(before,load(root/'data/wallets.json'))
                self.assertFalse((root/'data/history/beta-001/2026-12-11').exists())
