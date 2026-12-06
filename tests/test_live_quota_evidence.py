import json
import unittest

from continuum.codex_telemetry import inspect
from experiments.m0.live_quota_evidence import redact_observation


class LiveQuotaEvidenceTests(unittest.TestCase):
    def test_published_evidence_drops_private_values_but_keeps_window_shape(self):
        report = inspect({
            'accountId': 'private-account',
            'ordinaryUsageAllowed': True,
            'rateLimits': {
                'limitId': 'private-bucket',
                'primary': {'usedPercent': 23, 'resetsAt': 987654321, 'windowDurationMins': 300},
                'secondary': {'usedPercent': 8, 'windowDurationMins': 10080},
            },
        }, 100)

        evidence = redact_observation(report)
        self.assertEqual(evidence['windows'], [
            {'bucket': 'legacy', 'window': 'primary', 'duration_minutes': 300,
             'reset_hint_at_receipt': 'future'},
            {'bucket': 'legacy', 'window': 'secondary', 'duration_minutes': 10080,
             'reset_hint_at_receipt': 'unknown'},
        ])
        self.assertTrue(evidence['ordinary_usage_permission_reported'])
        serialized = json.dumps(evidence)
        for private_value in ('private-', '987654321', 'remaining', 'usedPercent',
                              'ordinary_usage_allowed'):
            self.assertNotIn(private_value, serialized)

    def test_failure_records_only_the_known_cli_reason(self):
        self.assertEqual(redact_observation({'status': 'blocked', 'reason': 'read-failed',
                                             'detail': 'private error'}),
                         {'status': 'blocked', 'reason': 'read-failed'})
        self.assertEqual(redact_observation({'status': 'blocked', 'reason': 'private error'}),
                         {'status': 'blocked', 'reason': 'unknown'})
