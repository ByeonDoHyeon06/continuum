from dataclasses import replace
from fractions import Fraction
import unittest

from continuum.lifecycle import ContractError, Support
from continuum.usage import ObservationBuffer, QuotaScope, UsageSnapshot, Window


class UsageTests(unittest.TestCase):
    def setUp(self):
        self.scope = QuotaScope('fake:codex', 'account', 'model', 'fixture')
        self.buffer = ObservationBuffer(self.scope, ('short', 'long'), max_age=20, min_poll_interval=5, history_size=3)

    def window(self, key='short', at=10, **kw):
        values = dict(window_id=key, unit='percent', measured_at=at, remaining=70,
                      capacity=100, error=Fraction(1, 10), reset_at=100)
        values.update(kw)
        return Window(**values)

    def snap(self, at=10, windows=None, **kw):
        values = dict(scope=self.scope, received_at=at, support=Support.MOCKED,
                      coverage_complete=True, windows=windows if windows is not None else (self.window(at=at), self.window('long',at)))
        values.update(kw)
        return UsageSnapshot(**values)

    def test_exact_units_and_precision(self):
        w = self.window(remaining=Fraction(917, 10))
        self.assertEqual(w.remaining, Fraction(917, 10))
        n = self.window(unit='requests', remaining=300, capacity=500, error=0)
        self.assertEqual((n.unit, n.remaining, n.capacity), ('requests',300,500))
        for kw in ({'remaining':True},{'remaining':90.1},{'remaining':101}, {'error':-1},
                   {'capacity':None},{'unit':'context_tokens'},{'exhausted':1},
                   {'remaining':0,'exhausted':False},{'reset_at':10}, {'measured_at':-1}):
            with self.subTest(kw=kw),self.assertRaises(ContractError): self.window(**kw)

    def test_invalid_snapshot_and_scope(self):
        w=self.window()
        for kw in ({'windows':[w]}, {'windows':(w,w)}, {'coverage_complete':1}, {'support':'mocked'},
                   {'received_at':9}, {'scope':None}):
            with self.subTest(kw=kw),self.assertRaises(ContractError): self.snap(**kw)
        with self.assertRaises(ContractError): self.buffer.ingest(self.snap(scope=replace(self.scope,model_ref='other')))

    def test_missing_stale_and_future(self):
        self.assertEqual(self.buffer.issues(10),('missing-snapshot',))
        self.buffer.ingest(self.snap())
        self.assertEqual(self.buffer.issues(30),())
        self.assertIn('stale-or-future-window', self.buffer.issues(31))
        self.assertIn('stale-or-future-snapshot',self.buffer.issues(9))
        self.assertIn('observation-unavailable', self.buffer.issues(10,simulation=False))

    def test_inventory_and_unknown_values(self):
        self.buffer.ingest(self.snap(windows=(self.window(),)))
        self.assertIn('incomplete-coverage',self.buffer.issues(10))
        self.buffer.ingest(self.snap(11,windows=(self.window(at=11),self.window('long',11),self.window('extra',11))))
        self.assertIn('incomplete-coverage',self.buffer.issues(11))
        self.buffer.ingest(self.snap(12,windows=(self.window(at=12,remaining=None),self.window('long',12,error=None))))
        self.assertIn('unknown-quantity-or-precision',self.buffer.issues(12))
        self.buffer.ingest(self.snap(13,coverage_complete=False))
        self.assertIn('incomplete-coverage',self.buffer.issues(13))

    def test_reset_is_not_recovery_and_cached_report_stays_stale(self):
        self.buffer.ingest(self.snap(10,windows=(self.window(reset_at=15),self.window('long',reset_at=15))))
        self.assertIn('reset-needs-observation',self.buffer.issues(15))
        self.buffer.ingest(self.snap(25,windows=self.buffer.latest.windows))
        self.assertIn('reset-needs-observation',self.buffer.issues(25))
        self.assertIn('stale-or-future-window',self.buffer.issues(31))

    def test_duplicate_and_out_of_order_events(self):
        s=self.snap(); self.assertTrue(self.buffer.ingest(s)); self.assertFalse(self.buffer.ingest(s))
        for bad in (self.snap(9),self.snap(10,coverage_complete=False),
                    self.snap(11,windows=(self.window(at=9),self.window('long',11))),
                    self.snap(11,windows=(self.window(remaining=60),self.window('long',11)))):
            with self.subTest(bad=bad),self.assertRaises(ContractError): self.buffer.ingest(bad)
        self.assertEqual(self.buffer.latest,s)

    def test_watermark_survives_missing_window_and_history_eviction(self):
        self.buffer.ingest(self.snap())
        for at in (11,12,13,14): self.buffer.ingest(self.snap(at,windows=(self.window('long',at),)))
        self.assertEqual(len(self.buffer.history),3)
        with self.assertRaises(ContractError): self.buffer.ingest(self.snap(15,windows=(self.window(at=9),self.window('long',15))))

    def test_poll_claim_throttles_even_on_failure(self):
        self.assertTrue(self.buffer.claim_poll(10))
        for t in (9,10,11,14): self.assertFalse(self.buffer.claim_poll(t))
        self.assertTrue(self.buffer.claim_poll(15))
        self.assertFalse(self.buffer.poll_due(19))
        self.assertTrue(self.buffer.poll_due(20))


if __name__ == '__main__': unittest.main()
