from contextlib import closing, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from continuum.quota_observer import AccountReadGrant, ShadowObserver


def result(short=100, long=100, short_reset=150, long_reset=350):
    meter = {
        'limitId': 'orig-meter',
        'primary': {'windowDurationMins': 300, 'usedPercent': short, 'resetsAt': short_reset},
        'secondary': {'windowDurationMins': 10080, 'usedPercent': long, 'resetsAt': long_reset},
    }
    return {'accountId': 'native-id', 'ordinaryUsageAllowed': False,
            'rateLimits': meter, 'rateLimitsByLimitId': {'orig-meter': meter}}


class AccountAdvisoryTests(unittest.TestCase):
    account = {'account_receipt': {'account': {'type': 'chatgpt'},
                                   'workspaceRouting': {'chatgptAccountId': 'native-id'}},
               'auth_generation': 'fixture-connection'}

    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / 'shadow.db'
        self.observer = self.enterContext(closing(ShadowObserver(self.path)))

    def grant(self, at, *, expires=None, confirmed=True):
        scope, authority = self.observer.advisory_scope(**self.account)
        return AccountReadGrant(scope.account_ref, authority, at, at + 15 if expires is None else expires, confirmed)

    def test_account_only_read_survives_reopen_and_preserves_explicit_denial(self):
        grant = self.grant(100)
        ticket = self.observer.claim_advisory(grant, 101, **self.account)
        self.assertIsNotNone(ticket)
        with closing(ShadowObserver(self.path)) as observer:
            self.assertIsNone(observer.claim(101, discover=True))
            self.assertFalse(observer.ingest(ticket, result(), 101))
            self.assertTrue(observer.ingest_advisory(ticket, grant, result(), 101, **self.account))
            view = observer.view(101)
            self.assertEqual((view['mode'], view['account_verified'], view['local_received_at'],
                              view['model_applicability']), ('account-advisory', True, 101, 'unknown'))
            self.assertEqual({w['duration_minutes'] for w in view['windows']}, {300, 10080})
            self.assertIsNone(view['read_due_in_seconds'])
            self.assertIs(view['ordinary_usage_allowed'], False)
            for field in ('eligible_to_resume', 'provider_measured_at', 'provider_precision',
                          'exact_remaining_tokens'):
                self.assertIsNone(view[field])
            self.assertFalse(observer.matches_labels('unknown', 'fixture-connection', 101))
            self.assertIsNone(observer.claim_advisory(grant, 112, **self.account))
        self.assertNotIn(b'native-id', self.path.read_bytes())
        following = self.grant(112)
        ticket = self.observer.claim_advisory(following, 112, **self.account)
        reply = {**result(short=9), 'ordinaryUsageAllowed': None}
        self.assertTrue(self.observer.ingest_advisory(ticket, following, reply, 113, **self.account))
        view = self.observer.view(113)
        self.assertIsNone(view['ordinary_usage_allowed'])
        self.assertIn('prior-explicit-denial-unresolved', view['issues'])
        self.assertIsNone(view['eligible_to_resume'])

    def test_missing_authority_foreign_account_and_expiry_block(self):
        grant = self.grant(100, expires=105)
        self.assertIsNone(self.observer.claim_advisory(self.grant(100, confirmed=False), 100, **self.account))
        for receipt in (None, {'account': {'type': 'chatgpt'}},
                        {'account': {'type': 'apiKey'}, 'workspaceRouting': {'chatgptAccountId': 'native-id'}}):
            with self.subTest(receipt=receipt):
                self.assertIsNone(self.observer.claim_advisory(grant, 100, **(self.account | {'account_receipt': receipt})))
        self.assertIsNone(self.observer.claim_advisory(grant, 100, **(self.account | {'auth_generation': 'other'})))
        ticket = self.observer.claim_advisory(grant, 101, **self.account)
        self.assertIsNotNone(ticket)
        self.assertFalse(self.observer.ingest_advisory(ticket, self.grant(100), result(), 104, **self.account))
        self.assertFalse(self.observer.ingest_advisory(ticket, grant, result(), 105, **self.account))
        self.assertIsNone(self.observer.claim_advisory(grant, 105, **self.account))
        self.observer.invalidate(112)
        newer = self.grant(112)
        ticket = self.observer.claim_advisory(newer, 112, **self.account)
        self.assertIsNotNone(ticket)
        self.assertFalse(self.observer.ingest_advisory(ticket, newer, {**result(), 'accountId': 'other'},
                                                       113, **self.account))
        view = self.observer.view(113)
        self.assertEqual((view['windows'], view['ordinary_usage_allowed'], view['account_verified']),
                         ([], None, False))
        self.assertIn('account-mismatch', view['issues'])
        self.assertIsNone(self.observer.claim_advisory(newer, 123, **self.account))


class ShadowObserverTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / 'shadow.db'
        self.observer = self.enterContext(closing(ShadowObserver(self.path)))
        self.observer.bind('native-id', 'model', 'session', 100)

    def observe(self, when, response):
        ticket = self.observer.claim(when)
        self.assertIsNotNone(ticket)
        self.assertTrue(self.observer.ingest(ticket, response, when))

    def test_elapsed_hint_rounding_and_partial_rollover_never_grant_permission(self):
        self.observe(100, result())
        elapsed = self.observer.view(151)
        self.assertEqual(elapsed['windows'][0]['status'], 'hint-elapsed')
        self.assertIsNone(elapsed['eligible_to_resume'])
        self.observe(151, result(short=5, short_reset=450))
        view = self.observer.view(151)
        self.assertEqual([w['status'] for w in view['windows']], ['rollover-observed', 'displayed-full'])
        self.assertFalse(view['ordinary_usage_allowed'])
        self.assertIsNone(view['eligible_to_resume'])
        self.assertFalse(view['coverage_complete'])
        self.assertNotIn(b'native-id', self.path.read_bytes())

    def test_sparse_events_only_mark_dirty_and_coalesce_across_restart(self):
        self.observe(100, result())
        event = {'rateLimits': result(short=99)['rateLimits']}
        self.assertTrue(self.observer.rate_event(event, 101))
        self.assertFalse(self.observer.rate_event(event, 102))
        self.assertTrue(self.observer.view(102)['dirty'])
        self.assertIsNone(self.observer.claim(109))
        with closing(ShadowObserver(self.path)) as other:
            ticket = other.claim(110)
            self.assertIsNotNone(ticket)
            self.assertIsNone(self.observer.claim(110))
            self.assertTrue(other.ingest(ticket, result(short=99), 110))
        self.assertFalse(self.observer.view(110)['dirty'])

    def test_scope_changes_drop_state_and_fence_inflight_responses(self):
        for field in range(3):
            with self.subTest(field=field):
                now = 100 + field * 21
                self.observer.request(now)
                ticket = self.observer.claim(now)
                self.assertIsNotNone(ticket)
                parts = ['native-id', 'model', 'session']
                parts[field] += '-new'
                self.observer.bind(*parts, now + 1)
                self.assertFalse(self.observer.ingest(ticket, result(), now + 2))
                self.assertFalse(self.observer.view(now + 2)['windows'])
                self.observer.bind('native-id', 'model', 'session', now + 3)

    def test_foreign_account_and_missing_window_clear_comparison(self):
        self.observe(100, result())
        self.observer.request(111)
        self.observe(111, {**result(), 'rateLimits': {}, 'rateLimitsByLimitId': {}})
        self.assertFalse(self.observer.view(111)['windows'])
        self.observer.request(122)
        ticket = self.observer.claim(122)
        self.assertFalse(self.observer.ingest(ticket, {**result(), 'accountId': 'different'}, 122))
        self.assertFalse(self.observer.view(122)['windows'])

    def test_abandoned_read_is_fenced_and_not_retransmitted(self):
        initial = self.observer.claim(100)
        self.assertIsNone(self.observer.claim(121))
        self.assertFalse(self.observer.ingest(initial, result(), 121))
        self.observer.request(122)
        newer = self.observer.claim(122)
        self.assertIsNotNone(newer)
        self.assertFalse(self.observer.ingest(initial, result(), 122))
        self.assertTrue(self.observer.ingest(newer, result(), 122))

    def test_natural_watch_is_explicit_and_bounded(self):
        from experiments.live.quota_watch import parse_args

        for bad in (['--seconds', '181'], ['--reads', '13'], ['--seconds', '10']):
            with self.subTest(args=bad), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                parse_args(['--run-approved', '--state', str(self.path), '--model-scope', 'm',
                            '--session-scope', 's', *bad])
        args = parse_args(['--run-approved', '--state', str(self.path),
                           '--model-scope', 'm', '--session-scope', 's', '--reads', '2'])
        self.assertEqual(args.reads, 2)

    def test_discovery_reserves_before_wire_and_keeps_only_matching_scope(self):
        self.observe(100, result())
        with closing(ShadowObserver(self.path)) as replacement:
            self.assertIsNone(replacement.claim(109, discover=True))
            ticket = replacement.claim(151, discover=True)
            self.assertIsNotNone(ticket)
            self.assertIsNone(self.observer.claim(151, discover=True))
            self.assertTrue(replacement.ingest(ticket, result(short=5, short_reset=450), 151,
                                               discovery_scope=('model', 'session')))
            self.assertEqual(replacement.view(151)['windows'][0]['status'], 'rollover-observed')
            next_ticket = replacement.claim(162, discover=True)
            self.assertTrue(replacement.ingest(next_ticket, result(short=1, short_reset=500), 162,
                                               discovery_scope=('model', 'new-session')))
            self.assertEqual(replacement.view(162)['windows'][0]['status'], 'hint-pending')

    def test_weekly_rollover_does_not_clear_short_window_with_missing_reset(self):
        self.observe(100, result(short_reset=None, long_reset=150))
        self.observe(151, result(long=8, short_reset=None, long_reset=604950))
        view = self.observer.view(151)
        by_duration = {window['duration_minutes']: window for window in view['windows']}
        self.assertEqual(by_duration[300]['status'], 'hint-unknown')
        self.assertTrue(by_duration[300]['displayed_full'])
        self.assertEqual(by_duration[10080]['status'], 'rollover-observed')
        self.assertIsNone(view['eligible_to_resume'])

    def test_cold_storage_reopens_after_independent_process_and_separate_reset_hints(self):
        import json
        import subprocess
        import sys

        path = self.path.parent / 'cold.db'
        five_hours = 100 + 5 * 3600
        seven_days = 100 + 7 * 86400
        seed = """
import json, sys
from contextlib import closing
from continuum.quota_observer import ShadowObserver
with closing(ShadowObserver(sys.argv[1])) as observer:
    request = observer.claim(100, discover=True)
    assert observer.ingest(request, json.load(sys.stdin), 100, discovery_scope=('model', 'session'))
"""
        subprocess.run([sys.executable, '-c', seed, str(path)],
                       input=json.dumps(result(short_reset=five_hours, long_reset=seven_days)),
                       text=True, check=True, timeout=10)
        with closing(ShadowObserver(path)) as replacement:
            self.assertIsNone(replacement.claim(five_hours - 1))
            first = replacement.claim(five_hours)
            with closing(ShadowObserver(path)) as competing:
                self.assertIsNone(competing.claim(five_hours))
            self.assertTrue(replacement.ingest(first, result(short_reset=five_hours, long_reset=seven_days),
                                               five_hours))
            view = replacement.view(five_hours)
            self.assertEqual([w['status'] for w in view['windows']], ['hint-elapsed', 'displayed-full'])
            self.assertIsNone(view['eligible_to_resume'])
            self.assertIsNone(replacement.claim(five_hours + 10))
        with closing(ShadowObserver(path)) as after_reboot:
            from continuum.lifecycle import ContractError

            with self.assertRaisesRegex(ContractError, 'clock'):
                after_reboot.claim(five_hours - 1)
            late = seven_days + 60
            weekly = after_reboot.claim(late)
            self.assertIsNotNone(weekly)
            self.assertIsNone(after_reboot.claim(late))
            self.assertTrue(after_reboot.ingest(
                weekly, result(long=5, short_reset=five_hours, long_reset=seven_days + 7 * 86400), late,
            ))
            updated = after_reboot.view(late)
            self.assertEqual([w['status'] for w in updated['windows']], ['hint-elapsed', 'rollover-observed'])
            self.assertTrue(updated['windows'][0]['displayed_full'])
            self.assertIsNone(updated['eligible_to_resume'])
