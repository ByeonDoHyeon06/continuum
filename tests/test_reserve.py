from dataclasses import replace
from fractions import Fraction
import unittest

from continuum.lifecycle import ContractError, Support
from continuum.usage import ObservationBuffer, QuotaScope, UsageSnapshot, Window
from continuum.reserve import Decision, ReserveConfig, WindowCost, evaluate


class ReserveTests(unittest.TestCase):
    def setUp(self):
        self.scope = QuotaScope('fake:agent','account','model','trace')
        self.buffer = ObservationBuffer(self.scope, ('short','long'), max_age=60)
        self.config = ReserveConfig(forecast_seconds=10)
        self.costs = (WindowCost('short','percent',2,1,2),WindowCost('long','requests',5,5,10))

    def add(self, at, short, long=500, *, error=0, reset_at=1000, support=Support.MOCKED, complete=True, capacity=1000):
        w = (Window('short','percent',at,short,100,error,reset_at),
             Window('long','requests',at,long,capacity,0,reset_at))
        self.buffer.ingest(UsageSnapshot(self.scope,at,support,complete,w))

    def decide(self, now, costs=None):
        return evaluate(self.buffer,self.costs if costs is None else costs,now,self.config)

    def test_cold_start_per_window_and_drain(self):
        self.add(10,11)
        d=self.decide(10); self.assertEqual(d.decision,Decision.DRAIN)
        by={w.window_id:w for w in d.windows}
        self.assertEqual((by['short'].reserve,by['long'].reserve),(10,100))
        self.assertEqual(by['short'].method,'cold-start-floor')
        self.add(11,20,110)
        self.assertEqual(self.decide(11).decision,Decision.DRAIN)
        self.add(12,20,111)
        self.assertEqual(self.decide(12).decision,Decision.ALLOW)

    def test_empirical_burst_and_age(self):
        for t,p in ((10,90),(20,89),(30,88),(40,48)): self.add(t,p)
        d=self.decide(40); w={x.window_id:x for x in d.windows}['short']
        self.assertEqual((w.samples,w.margin,w.reserve,w.method),(3,40,43,'empirical-quantile'))
        self.assertEqual(d.decision,Decision.ALLOW)
        self.assertEqual(self.decide(41).decision,Decision.DRAIN)

    def test_precision_subtracts_and_expands_rate(self):
        for t,p in ((10,90),(20,89),(30,88),(40,87)): self.add(t,p,error=Fraction(1,2))
        w={x.window_id:x for x in self.decide(40).windows}['short']
        self.assertEqual(w.available,Fraction(173,2))
        self.assertEqual(w.margin,2)

    def test_no_training_across_reset_or_correction(self):
        for t,p in ((10,90),(20,89),(30,88),(40,87)): self.add(t,p)
        self.add(50,99,reset_at=2000)
        self.assertEqual({w.window_id:w for w in self.decide(50).windows}['short'].samples,0)
        self.add(60,98,reset_at=2000); self.add(70,97,reset_at=2000); self.add(80,99,reset_at=2000)
        self.assertEqual({w.window_id:w for w in self.decide(80).windows}['short'].method,'cold-start-floor')

    def test_no_training_across_partial_coverage(self):
        for t,p in ((10,90),(20,89),(30,88),(40,87)): self.add(t,p)
        self.add(50,86,complete=False); self.add(60,85)
        self.assertEqual({w.window_id:w for w in self.decide(60).windows}['short'].samples,0)

    def test_unknown_and_cost_unit_mismatch(self):
        self.assertEqual(self.decide(0).decision,Decision.UNKNOWN)
        self.add(10,80)
        for costs in ((),(self.costs[0],self.costs[0]),(replace(self.costs[0],unit='tokens'),self.costs[1])):
            self.assertEqual(self.decide(10,costs).decision,Decision.UNKNOWN)
        self.assertEqual(self.decide(71).decision,Decision.UNKNOWN)
        self.add(72,80,support=Support.VERIFIED)
        self.assertEqual(self.decide(72).decision,Decision.UNKNOWN)

    def test_capacity_unknown_is_not_permission(self):
        self.add(10,90,capacity=None)
        self.assertEqual(self.decide(10).decision,Decision.UNKNOWN)

    def test_reported_exhaustion_blocks_other_windows(self):
        self.add(10,90,0)
        self.assertEqual(self.decide(10).decision,Decision.WAIT)
        self.assertEqual(self.decide(1000).decision,Decision.UNKNOWN)

    def test_finish_exception_requires_all_windows(self):
        self.add(10,11,500)
        a=replace(self.costs[0],finish=2,finish_evidence='bounded-finish')
        b=replace(self.costs[1],finish=10,finish_evidence='bounded-finish')
        self.assertEqual(self.decide(10,(a,self.costs[1])).decision,Decision.DRAIN)
        self.assertEqual(self.decide(10,(a,b)).reasons,('bounded-finish-fits-all-windows',))
        self.assertEqual(self.decide(10,(replace(a,finish=4),b)).decision,Decision.DRAIN)
        with self.assertRaises(ContractError): replace(a,finish_evidence=None)

    def test_determinism_and_config_validation(self):
        self.add(10,50); self.assertEqual(self.decide(10),self.decide(10,tuple(reversed(self.costs))))
        for kw in ({'cold_fraction':0.1},{'quantile':Fraction(0)},{'forecast_seconds':0},{'min_intervals':True}):
            with self.subTest(kw=kw),self.assertRaises(ContractError): ReserveConfig(**kw)


if __name__ == '__main__': unittest.main()
