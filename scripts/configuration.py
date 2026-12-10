from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import re
from common import MINT, dt, iso, DAO_TREASURY_ADDRESS


def validate(c, state=None):
    assert c['schemaVersion'] == 1 and c['betaMode'] is True, 'Only BETA supported'
    assert c['mint'] == MINT, 'Immutable official mint'
    assert re.fullmatch(r'[a-z0-9][a-z0-9-]{0,40}', c['programId']), 'Invalid programId'
    for key in ('registrationsEnabled', 'allowLateRegistrations', 'paused'):
        assert type(c[key]) is bool, f'{key}: boolean required'
    assert c['snapshotTimezone'] == 'Europe/Rome'
    if c.get('pendingRegistrationExpiryDays') is not None:
        assert type(c['pendingRegistrationExpiryDays']) is int and 1<=c['pendingRegistrationExpiryDays']<=365, 'Invalid pending registration expiry'
    if c.get('treasuryException'):
        p=c['treasuryException']
        assert p['enabled'] is True and p['address']==DAO_TREASURY_ADDRESS, 'Treasury exception is restricted to the official treasury'
        assert p['policyId']=='dao-treasury-exception-v1' and p['restoreHistoricalPoints'] is True
        assert re.fullmatch(r'\d{4}-\d{2}-\d{2}',p['effectiveFromLocalDate'])
        datetime.fromisoformat(p['effectiveFromLocalDate'])
    assert c.get('dailySnapshotWindow','scheduled') in ('scheduled','calendar-day'), 'Invalid daily snapshot window'
    assert re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', c['dailySnapshotTimeLocal'])
    for key in ('registrationStart', 'registrationEnd', 'programStart', 'programEnd'):
        if c.get(key):
            dt(c[key])
    for first, last in [('registrationStart','registrationEnd'),('programStart','programEnd'),('registrationStart','programStart')]:
        if c.get(first) and c.get(last):
            assert dt(c[first]) < dt(c[last]), f'{first} must precede {last}'
    assert type(c['defaultDistributionPercentage']) in (int,float) and 0 <= c['defaultDistributionPercentage'] <= 100
    assert c['vault']['sourceUrl'] == 'https://raw.githubusercontent.com/Happydao/nummus-nav-dashboard/main/data/history.json', 'Unapproved NAV source'
    assert 1 <= c['vault']['maxAgeHours'] <= 168
    assert type(c['rpc']['fallbackEnabled']) is bool
    for key in ('telegramEnabled','notifyEveryUnresolvedWallet','dailySummary'):
        assert type(c['notifications'][key]) is bool
    if c['programStart']:
        local=dt(c['programStart']).astimezone(ZoneInfo(c['snapshotTimezone']))
        manual=c.get('manualStart')
        if manual:
            assert manual['requestedAt']==c['programStart'] and manual['reason']=='ADMIN_START_NOW', 'Invalid manual start record'
            dt(manual['previousProgramStart'])
        else:
            assert local.strftime('%H:%M') == c['dailySnapshotTimeLocal'] and local.second==0, 'Launch must match the daily snapshot time'
    assert 1 <= c['registrationLimit'] <= 10000
    rpc = c['rpc']
    assert 1 <= rpc['maxAttemptsPerProvider'] <= 10
    assert 30 <= rpc['initialRetryDelaySeconds'] <= rpc['maxRetryDelaySeconds'] <= 600
    assert 0 < rpc['requestsPerSecond'] <= 5
    assert 60 <= rpc['snapshotTimeoutSeconds'] <= 2700
    assert all(c['errorPolicy'].get(k) is True for k in ('useLastVerifiedBalance','awardPointsOnFallback','neverBanOnRpcError')), 'Safety rules cannot be disabled'
    assert all(c['reports'].get(k) is True for k in ('json','csv','xlsx')), 'Daily audit formats are mandatory'
    endpoint = c.get('registrationEndpoint','')
    assert not endpoint or re.fullmatch(r'https://script.google.com/macros/s/[A-Za-z0-9_-]+/exec',endpoint), 'Invalid Apps Script deployment URL'
    intervals = c.get('pauseIntervals', [])
    for i, p in enumerate(intervals):
        assert dt(p['start']) < dt(p['end']), 'Invalid pause interval'
        if i:
            assert dt(intervals[i-1]['end']) <= dt(p['start']), 'Overlapping pauses'
    if state and state.get('programId'):
        assert c['programId'] == state['programId'], 'Use new-cycle workflow to change programId'
        if state.get('effectiveStart'):
            assert c['programStart'] == state['scheduledStart'], 'Start is locked after initialization'
        previous = state.get('config')
        if previous and state.get('lastSnapshotAt'):
            cutoff = dt(state['lastSnapshotAt'])
            prior_exception=previous.get('treasuryException')
            if prior_exception and state.get('lastSnapshotDate','')>=prior_exception['effectiveFromLocalDate']:
                assert c.get('treasuryException')==prior_exception, 'Applied treasury exception policy is locked for this cycle'
            for k in ('pauseIntervals',):
                before = [p for p in previous.get(k,[]) if dt(p['start']) <= cutoff]
                after = [p for p in c.get(k,[]) if dt(p['start']) <= cutoff]
                assert before == after, 'Past pause intervals are immutable'
            assert previous['snapshotTimezone'] == c['snapshotTimezone']
            if state.get('effectiveStart'):
                assert previous['dailySnapshotTimeLocal'] == c['dailySnapshotTimeLocal'], 'Snapshot time locked for active cycle'
            assert not c.get('programEnd') or dt(c['programEnd']) > cutoff or c['programEnd'] == previous.get('programEnd'), 'Cannot backdate program end'
    return c


def paused_at(c, when):
    return c['paused'] or any(dt(p['start']) <= when < dt(p['end']) for p in c.get('pauseIntervals', []))


def scheduled(c, day):
    h,m = map(int,c['dailySnapshotTimeLocal'].split(':'))
    return datetime.combine(day, datetime.min.time(), ZoneInfo(c['snapshotTimezone'])).replace(hour=h,minute=m).astimezone(timezone.utc)


def snapshot_due(c, day):
    """Earliest daily observation; preserve the real launch instant on launch day."""
    if c.get('dailySnapshotWindow','scheduled') != 'calendar-day':
        return scheduled(c, day)
    opening=datetime.combine(day, datetime.min.time(), ZoneInfo(c['snapshotTimezone'])).astimezone(timezone.utc)
    start=dt(c['programStart']) if c.get('programStart') else None
    if start and start.astimezone(ZoneInfo(c['snapshotTimezone'])).date()==day:
        return max(opening,start)
    return opening


def registration_open(c, now):
    if not c['registrationsEnabled'] or paused_at(c,now): return False
    if c.get('registrationStart') and now < dt(c['registrationStart']): return False
    if c.get('registrationEnd') and now >= dt(c['registrationEnd']): return False
    if c.get('programEnd') and now >= dt(c['programEnd']): return False
    if c.get('programStart') and now >= dt(c['programStart']) and not c['allowLateRegistrations']: return False
    return True


def phase(c, state, now):
    if c.get('programEnd') and now >= dt(c['programEnd']): return 'PROGRAM COMPLETED'
    if paused_at(c,now): return 'PROGRAM PAUSED'
    if c.get('programStart') and now >= dt(c['programStart']):
        return 'PROGRAM ACTIVE' if state.get('effectiveStart') else 'INITIALIZING'
    if registration_open(c,now): return 'REGISTRATION OPEN'
    return 'REGISTRATION CLOSED — AWAITING START' if c.get('registrationStart') and now >= dt(c['registrationStart']) else 'COMING SOON'
