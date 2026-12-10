import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from common import load,dump,dt,iso
import health_check as watch

NOW=dt('2026-12-10T12:00:00Z')

class WatchdogTests(unittest.TestCase):
    def setup_root(self,tmp):
        root=Path(tmp)
        c=load(Path(__file__).parent/'fixtures/config.json')
        c.update(programId='beta-001',registrationStart='2026-12-01T00:00:00Z',dailySnapshotWindow='calendar-day')
        c['notifications']['telegramEnabled']=True
        dump(root/'data/program-state.json',{'lastSnapshotDate':'2026-12-10','lastSnapshotAt':iso(NOW)})
        dump(root/'data/health.json',{'snapshotId':'beta-001:2026-12-10','status':'SUCCESS'})
        dump(root/'data/history/beta-001/2026-12-10/snapshot.json',{'snapshotId':'beta-001:2026-12-10'})
        dump(root/'data/control-health.json',{'programId':'beta-001','updatedAt':iso(NOW),'registrationSyncStatus':'SUCCESS','lastSuccessfulRegistrationSyncAt':iso(NOW),'status':'SUCCESS'})
        return root,c

    def test_cycle_failures_are_reported_without_waiting_for_day_end(self):
        issues=watch.cycle_issues({'cycle':{'outcome':'failure'},'deployment':{'outcome':'failure'}})
        self.assertIn('cycle-cycle',issues)
        self.assertIn('cycle-deployment',issues)
        self.assertEqual(watch.cycle_issues({'cycle':{'outcome':'success'},'deployment':{'outcome':'success'}}),{})

    def test_healthy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,c=self.setup_root(tmp)
            self.assertEqual(watch.inspect(root,c,NOW,lambda p:load(root/p)),{})

    def test_collects_daily_sync_and_public_errors_together(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,c=self.setup_root(tmp)
            dump(root/'data/program-state.json',{})
            dump(root/'data/control-health.json',{'registrationSyncStatus':'FAILED'})
            def offline(_): raise TimeoutError()
            issues=watch.inspect(root,c,NOW,offline)
            self.assertIn('daily-missing',issues)
            self.assertIn('sync-failed',issues)
            self.assertIn('sync-stale',issues)
            self.assertEqual(len([k for k in issues if k.startswith('unavailable-')]),2)

    def test_sync_stale_and_legacy_compatibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,c=self.setup_root(tmp)
            dump(root/'data/control-health.json',{'updatedAt':'2026-12-09T12:00:00Z','status':'SUCCESS'})
            self.assertNotIn('sync-stale',watch.inspect(root,c,NOW,lambda p:load(root/p)))
            dump(root/'data/control-health.json',{'updatedAt':'2026-12-09T09:00:00Z','status':'SUCCESS'})
            self.assertIn('sync-stale',watch.inspect(root,c,NOW,lambda p:load(root/p)))

    def test_vault_error_is_not_an_import_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,c=self.setup_root(tmp)
            sync=load(root/'data/control-health.json');sync.update(status='DEGRADED',issues=['NAV source stale'])
            dump(root/'data/control-health.json',sync)
            self.assertNotIn('sync-failed',watch.inspect(root,c,NOW,lambda p:load(root/p)))

    def test_public_sync_and_report_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,c=self.setup_root(tmp)
            issues=watch.inspect(root,c,NOW,lambda p:{})
            self.assertIn('public-daily-stale',issues)
            self.assertIn('public-sync-stale',issues)

    def test_not_started_no_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,c=self.setup_root(tmp);c['registrationStart']=None
            with patch.object(watch,'public_json') as fetch:
                self.assertEqual(watch.inspect(root,c,NOW,fetch),{})
                fetch.assert_not_called()

    def test_notification_dedup_and_recurrence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,c=self.setup_root(tmp)
            with patch.dict('os.environ',{'TELEGRAM_BOT_TOKEN':'test','TELEGRAM_CHAT_ID':'test'}),patch.object(watch,'commit_ledger'),patch.object(watch,'send') as send:
                watch.notify(root,c,{'daily-missing':'Missing report'},NOW)
                watch.notify(root,c,{'daily-missing':'Still missing'},NOW)
                self.assertEqual(send.call_count,1)
                watch.notify(root,c,{},NOW)
                watch.notify(root,c,{'daily-missing':'Missing again'},NOW)
                self.assertEqual(send.call_count,2)

    def test_failed_telegram_is_recorded_without_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,c=self.setup_root(tmp)
            with patch.dict('os.environ',{'TELEGRAM_BOT_TOKEN':'test','TELEGRAM_CHAT_ID':'test'}),patch.object(watch,'commit_ledger'),patch.object(watch,'send',side_effect=TimeoutError()) as send:
                with self.assertRaises(ValueError):watch.notify(root,c,{'sync-failed':'Import failed'},NOW)
                watch.notify(root,c,{'sync-failed':'Import failed'},NOW)
                self.assertEqual(send.call_count,1)
                self.assertEqual(load(root/'data/notification-ledger.json')['watchdog:beta-001']['status'],'DELIVERY_UNCERTAIN')
