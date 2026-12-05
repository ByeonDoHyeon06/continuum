from dataclasses import replace
from fractions import Fraction
import unittest

from continuum.eta import (DurationSample, TimingHistory, TimingProfile,
                           completion_advice, quota_horizons)
from continuum.eta_experiment import archives, compare_cases, typed_cases
from continuum.lifecycle import ContractError, Support
from continuum.replay import Limit, Tick, Trace, run
from continuum.reserve import WindowCost
from continuum.usage import ObservationBuffer, QuotaScope, UsageSnapshot, Window


class ETATests(unittest.TestCase):
    def setUp(self):
        self.scope = QuotaScope('fake:replay','account','model','trace')
        self.profile = TimingProfile(self.scope,'quick','config')
        self.history = TimingHistory(self.profile,min_samples=5)
        self.buffer = ObservationBuffer(self.scope,('short',),max_age=30)
        self.costs = (WindowCost('short','percent',3,0,3),)

    def add(self, name, duration, done=True):
        return self.history.add(DurationSample(name,self.profile,duration,done))

    def sample(self, at, remaining, *, reset=200, error=0, unit='percent', capacity=100):
        self.buffer.ingest(UsageSnapshot(self.scope,at,Support.MOCKED,True,
                                       (Window('short',unit,at,remaining,capacity,error,reset),)))

    def steady(self):
        for at,r in ((0,20),(10,19),(20,18),(30,17)): self.sample(at,r)

    def advice(self,now=30,elapsed=30,**kw):
        return completion_advice(self.buffer,self.costs,now,history=self.history,profile=self.profile,elapsed=elapsed,**kw)

    def test_conditional_interval_with_censoring(self):
        for i,d in enumerate((10,35,40,45,60,100)): self.add(str(i),d)
        self.add('early',20,False); self.add('late',55,False); self.add('beyond',90,False)
        f=self.history.estimate(self.profile,30,20)
        self.assertEqual((f.samples,f.known_completions,f.possible_completions),(8,3,4))
        self.assertEqual((f.lower,f.upper),(Fraction(3,8),Fraction(1,2)))
        self.assertEqual(self.history.estimate(self.profile,30,0).upper,0)
        self.assertEqual(self.history.estimate(self.profile,30,20,exclude_task_ref='early').samples,7)

    def test_dedup_update_censored_and_reject_conflicts(self):
        self.assertTrue(self.add('x',20,False))
        self.assertFalse(self.add('x',20,False))
        with self.assertRaises(ContractError): self.add('x',10)
        self.assertTrue(self.add('x',40))
        with self.assertRaises(ContractError): self.add('x',50)
        with self.assertRaises(ContractError): self.history.add(DurationSample('x',replace(self.profile,config_ref='other'),10,True))
        with self.assertRaises(ContractError): self.history.estimate(replace(self.profile,task_kind='other'),0,20)

    def test_bounded_history_and_minimum_evidence(self):
        h=TimingHistory(self.profile,min_samples=5,max_samples=5)
        for i in range(5): h.add(DurationSample(str(i),self.profile,40,True))
        self.assertEqual(h.estimate(self.profile,30,20).lower,1)
        h.add(DurationSample('new',self.profile,35,False))
        self.assertIsNone(h.estimate(self.profile,30,20))  # four completed records remain
        self.assertIsNone(self.history.estimate(self.profile,0,100))

    def test_rate_and_horizon_native_units(self):
        self.steady()
        h=quota_horizons(self.buffer,self.costs,30)[0]
        self.assertEqual((h.average_rate,h.risk_rate,h.usable_after_age_and_handoff,h.seconds,h.intervals),
                         (Fraction(1,10),Fraction(1,10),14,140,3))
        self.assertEqual(quota_horizons(self.buffer,self.costs,40)[0].seconds,130)
        self.assertIsNone(quota_horizons(self.buffer,self.costs,61))
        self.assertIsNone(quota_horizons(self.buffer,(replace(self.costs[0],unit='requests'),),30))

    def test_reset_and_correction_break_history(self):
        self.steady(); self.sample(40,90,reset=400)
        self.assertIsNone(quota_horizons(self.buffer,self.costs,40))
        for at in (50,60,70): self.sample(at,90,reset=400)
        self.assertIsNone(quota_horizons(self.buffer,self.costs,70))  # zero burn is not infinite runway
        self.sample(80,95,reset=400)
        self.assertIsNone(quota_horizons(self.buffer,self.costs,80))

    def test_advice_requires_sufficient_likely_completion_and_handoff(self):
        self.steady()
        self.assertEqual(self.advice().reason,'insufficient-history')
        for i in range(30): self.add(str(i),40)
        self.assertTrue(self.advice().allow)
        self.assertEqual(self.advice().forecast.lower,1)
        costs=(replace(self.costs[0],next_operation=14),)
        result=completion_advice(self.buffer,costs,30,history=self.history,profile=self.profile,elapsed=30)
        self.assertEqual(result.reason,'next-operation-risk')
        for i in range(10): self.add('c'+str(i),20,False)
        self.assertEqual(self.advice().reason,'completion-probability-below-threshold')
        self.assertFalse(self.advice().allow)

    def test_multiple_windows_require_complete_rate_history(self):
        b=ObservationBuffer(self.scope,('short','long'))
        costs=self.costs+(WindowCost('long','requests',10,0,10),)
        for at,s,l in ((0,20,100),(10,19,90),(20,18,80),(30,17,70)):
            b.ingest(UsageSnapshot(self.scope,at,Support.MOCKED,True,(Window('short','percent',at,s,100,0,200),Window('long','requests',at,l,1000,0,200))))
        hs=quota_horizons(b,costs,30)
        self.assertEqual([(x.unit,x.seconds) for x in hs],[('requests',60),('percent',140)])
        b.ingest(UsageSnapshot(self.scope,40,Support.MOCKED,False,(Window('short','percent',40,16,100,0,200),)))
        self.assertIsNone(quota_horizons(b,costs,40))

    def test_replay_advisor_has_positive_path_and_no_implicit_activation(self):
        for i in range(30): self.add(str(i),50)
        # 2p consumed each tick; fixed reserve drains at tick 3 with 17p left.
        t=Trace('near-finish',(Limit('short','percent',100,23,100,3),),tuple(Tick((2,),(2,),(0,)) for _ in range(5)))
        def advisor(b,c,now):
            return completion_advice(b,c,now,history=self.history,profile=self.profile,elapsed=now).allow
        self.assertEqual(run(t,'fixed-15').status,'paused')
        self.assertEqual(run(t,'eta-experiment',completion_advisor=advisor).status,'completed')
        with self.assertRaises(ContractError): run(t,'eta-experiment')
        with self.assertRaises(ContractError): run(t,'fixed-15',completion_advisor=advisor)

    def test_synthetic_comparison_reproducible(self):
        cases=tuple(typed_cases(count=6))
        h=archives()
        a=compare_cases(cases,h); b=compare_cases(cases,h)
        self.assertEqual(a,b)
        self.assertEqual(sum(a['metrics']['eta-experiment'][k] for k in ('completed','paused','forced','unknown')),6)


if __name__ == '__main__': unittest.main()
