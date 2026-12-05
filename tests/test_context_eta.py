from dataclasses import replace
import unittest

from continuum.context_eta import PhaseHistory, PhaseRecord, advise
from continuum.context_experiment import INVENTORY, SCOPE, archives, cases, compare
from continuum.eta import TimingProfile
from continuum.lifecycle import ContractError, Support
from continuum.reserve import WindowCost
from continuum.usage import ObservationBuffer, UsageSnapshot, Window


class ContextETATests(unittest.TestCase):
    def setUp(self):
        self.h = PhaseHistory(TimingProfile(SCOPE,'quick','config'),INVENTORY,10)
        self.b = ObservationBuffer(SCOPE,('short','long'),max_age=30)
        self.costs = (WindowCost('short','percent',3,0,2),WindowCost('long','requests',20,0,16))

    def sample(self,t=30,remaining=(18,200),*,measured=None,reset=200,error=0,complete=True):
        m=t if measured is None else measured
        w=(Window('short','percent',m,remaining[0],100,error,reset),Window('long','requests',m,remaining[1],1000,error,reset))
        self.b.ingest(UsageSnapshot(SCOPE,t,Support.MOCKED,complete,w if complete else w[:1]))

    def record(self,n,*,cost=(2,16),estimate=(2,16),length=3,phase_steps=None,done=True,exited=True):
        return PhaseRecord(str(n),'verify',length if phase_steps is None else phase_steps,exited,done,((cost,estimate),)*length)

    def populate(self,**kw):
        for i in range(40): self.h.add(self.record(i,**kw))

    def advice(self,now=30,age=0,**kw):
        args=dict(history=self.h,phase='verify',phase_elapsed=age,task_ref='current'); args.update(kw)
        return advise(self.b,self.costs,now,**args)

    def test_positive_joint_cost_and_time_path(self):
        self.sample(); self.populate()
        a=self.advice(); self.assertEqual((a.allow,a.samples,a.fits),(True,40,40))

    def test_censored_samples_never_count_as_success(self):
        self.sample(); self.populate()
        for i in range(40,61): self.h.add(self.record(i,done=False,exited=False,length=1))
        a=self.advice(age=10)
        self.assertEqual((a.allow,a.samples,a.fits),(False,61,40))

    def test_phase_exits_excluded_and_self_excluded(self):
        self.sample(); self.populate()
        for i in range(40,50): self.h.add(self.record(i,phase_steps=1))
        a=self.advice(age=10,task_ref='0')
        self.assertEqual((a.allow,a.samples,a.fits),(True,39,39))
        self.assertEqual(self.advice(age=30).reason,'insufficient-phase-history')

    def test_joint_windows_and_reset_cap(self):
        self.sample(); self.populate(cost=(2,80))
        self.assertFalse(self.advice().allow)
        self.b=ObservationBuffer(SCOPE,('short','long')); self.sample(reset=60)
        self.h=PhaseHistory(self.h.profile,INVENTORY,10); self.populate()
        self.assertEqual(self.advice().fits,0)  # exactly at reset is not assumed safe

    def test_operation_underestimate_guard(self):
        self.sample(remaining=(10,200)); self.populate(cost=(10,16),estimate=(1,16),length=1)
        self.assertEqual(self.advice().reason,'next-operation-risk')

    def test_lag_margin_and_missing_data(self):
        self.populate(); self.sample(30,measured=20)
        self.assertEqual(self.advice().reason,'lag-risk-unavailable')
        self.b=ObservationBuffer(SCOPE,('short','long'))
        for t,r in ((0,40),(10,30),(20,20),(30,18)):
            self.sample(t,remaining=(r,200))
        self.assertEqual(self.advice(40).reason,'joint-completion-below-threshold')
        self.sample(50,remaining=(16,200),complete=False)
        self.assertEqual(self.advice(50).reason,'observation-unavailable')

    def test_cold_start_wrong_scope_phase_and_units(self):
        self.sample(); self.assertEqual(self.advice().reason,'insufficient-phase-history')
        self.populate(); self.assertEqual(self.advice(phase='prepare').reason,'insufficient-phase-history')
        self.assertEqual(self.advice(age=3).reason,'phase-age-unavailable')
        h=PhaseHistory(replace(self.h.profile,scope=replace(SCOPE,model_ref='other')),INVENTORY,10)
        self.assertEqual(self.advice(history=h).reason,'observation-unavailable')
        self.assertEqual(advise(self.b,(replace(self.costs[0],unit='tokens'),self.costs[1]),30,history=self.h,phase='verify',phase_elapsed=0,task_ref='x').reason,'window-unavailable')

    def test_archive_validation_and_dedup(self):
        r=self.record(0); self.assertTrue(self.h.add(r)); self.assertFalse(self.h.add(r))
        for bad in (replace(r,completed=False),replace(r,phase_steps=0),replace(r,exited=False),replace(r,steps=(((True,1),(1,1)),))):
            with self.subTest(bad=bad),self.assertRaises(ContractError): self.h.add(bad)

    def test_joint_outcomes_not_product_of_marginal_success(self):
        self.sample(remaining=(18,200))
        for i in range(40): self.h.add(self.record(i,cost=(6,16) if i<20 else (2,80),estimate=(6,80)))
        self.assertEqual(self.advice().fits,0)

    def test_fresh_suite_reproducible_and_phase_signals_prefix(self):
        a=tuple(cases(11,6)); self.assertEqual(a,tuple(cases(11,6)))
        for _,t,signals in a:
            self.assertEqual(len(t.ticks),len(signals)); self.assertEqual(signals[0],('prepare',0))
            for prev,cur in zip(signals,signals[1:]): self.assertEqual(cur[1],prev[1]+10 if prev[0]==cur[0] else 0)
        h=archives(); self.assertEqual(compare(a,h),compare(a,h))


if __name__=='__main__': unittest.main()
