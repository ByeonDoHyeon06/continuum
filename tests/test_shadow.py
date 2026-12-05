from dataclasses import asdict, replace
from fractions import Fraction
from unittest.mock import patch
import unittest

from continuum.baseline import BaselineConfig, evaluate_baseline
from continuum.context_eta import PhaseHistory, PhaseRecord
from continuum.eta import TimingProfile
from continuum.lifecycle import ContractError, Support
from continuum.reserve import Decision, WindowCost
from continuum.shadow import ShadowStatus, inspect_shadow
from continuum.usage import ObservationBuffer, QuotaScope, UsageSnapshot, Window


class ShadowTests(unittest.TestCase):
    def setUp(self):
        self.scope=QuotaScope('fake:agent','private-account','model','fixture')
        self.profile=TimingProfile(self.scope,'quick','private-config')
        self.history=PhaseHistory(self.profile,(('short','percent'),('long','requests')),10)
        for i in range(40):
            self.history.add(PhaseRecord(str(i),'verify',3,True,True,(((2,16),(2,16)),)*3))
        self.buffer=ObservationBuffer(self.scope,('short','long'))
        self.costs=(WindowCost('short','percent',3,0,2),WindowCost('long','requests',20,0,16))

    def sample(self, short=17, long=200, *, error=0, capacity=1000, support=Support.MOCKED, complete=True, now=30):
        w=(Window('short','percent',now,short,100,error,200),Window('long','requests',now,long,capacity,0,200))
        self.buffer.ingest(UsageSnapshot(self.scope,now,support,complete,w if complete else w[:1]))

    def baseline(self, now=30, **kw):
        return evaluate_baseline(self.buffer,kw.pop('costs',self.costs),now,**kw)

    def shadow(self, now=30, **kw):
        args=dict(opted_in=True,profile=self.profile,history=self.history,phase='verify',phase_elapsed=0,task_ref='private-task')
        args.update(kw)
        return inspect_shadow(self.buffer,self.costs,now,**args)

    def test_fixed_threshold_and_cost_units(self):
        self.sample(short=17)
        r=self.baseline(); self.assertEqual(r.decision,Decision.DRAIN)
        self.assertEqual({w.window_id:w.reserve for w in r.windows},{'short':15,'long':150})
        self.assertEqual(self.baseline(config=BaselineConfig(Fraction(1,10))).decision,Decision.ALLOW)
        self.assertEqual(self.baseline(costs=(replace(self.costs[0],unit='tokens'),self.costs[1])).decision,Decision.UNKNOWN)
        self.assertEqual(self.baseline(costs=(self.costs[0],)).decision,Decision.UNKNOWN)
        with self.assertRaises(ContractError): BaselineConfig(0.15)

    def test_uncertainty_and_live_remain_unknown(self):
        self.assertEqual(self.baseline().decision,Decision.UNKNOWN)
        self.sample(support=Support.VERIFIED)
        self.assertEqual(self.baseline().decision,Decision.UNKNOWN)
        self.sample(now=31,complete=False)
        self.assertEqual(self.baseline(31).decision,Decision.UNKNOWN)
        self.sample(now=32,capacity=None)
        self.assertEqual(self.baseline(32).decision,Decision.UNKNOWN)
        self.assertEqual(self.baseline(100).decision,Decision.UNKNOWN)

    def test_exhaustion_and_boundary_cost(self):
        self.sample(short=0,capacity=None)
        self.assertEqual(self.baseline().decision,Decision.WAIT)
        self.sample(short=40,now=31)
        costs=(replace(self.costs[0],boundary=35),self.costs[1])
        self.assertEqual(self.baseline(31,costs=costs).decision,Decision.DRAIN)

    def test_finish_does_not_override_fixed_floor(self):
        self.sample()
        costs=tuple(replace(c,finish=1,finish_evidence='synthetic') for c in self.costs)
        self.assertEqual(self.baseline(costs=costs).decision,Decision.DRAIN)

    def test_opt_in_off_does_not_evaluate(self):
        self.sample()
        with patch('continuum.shadow.evaluate_baseline',side_effect=AssertionError),patch('continuum.shadow.advise',side_effect=AssertionError):
            self.assertEqual(self.shadow(opted_in=False).status,ShadowStatus.DISABLED)
            with self.assertRaises(ContractError): self.shadow(opted_in=1)

    def test_positive_prediction_cannot_change_baseline(self):
        self.sample(); before=self.baseline(); hist=self.buffer.history
        a=self.shadow()
        self.assertEqual((a.status,a.would_continue,a.cohort,a.fits),(ShadowStatus.COMPARED,True,40,40))
        self.assertEqual(before,self.baseline()); self.assertEqual(hist,self.buffer.history)
        self.assertEqual(before.decision,Decision.DRAIN)
        self.assertNotIn('private',str(asdict(a)))
        self.assertEqual(a,self.shadow())

    def test_non_drain_never_invokes_predictor(self):
        with patch('continuum.shadow.advise',side_effect=AssertionError):
            self.assertEqual(self.shadow().status,ShadowStatus.NOT_APPLICABLE)
            self.sample(short=90,long=900)
            self.assertEqual(self.shadow().status,ShadowStatus.NOT_APPLICABLE)
            self.sample(short=0,now=31)
            self.assertEqual(self.shadow(31).status,ShadowStatus.NOT_APPLICABLE)

    def test_exact_profile_and_failure_are_isolated(self):
        self.sample(); before=self.baseline()
        self.assertEqual(self.shadow(profile=replace(self.profile,config_ref='different')).status,ShadowStatus.ABSTAINED)
        with patch('continuum.shadow.advise',side_effect=RuntimeError('private-secret')):
            a=self.shadow(); self.assertEqual(a.status,ShadowStatus.ERROR)
            self.assertNotIn('private',str(a)); self.assertFalse(a.would_continue)
        self.assertEqual(self.baseline(),before)

    def test_non_fake_scope_is_not_shadow_eligible(self):
        self.scope=replace(self.scope,provider='codex')
        self.buffer=ObservationBuffer(self.scope,('short','long')); self.sample()
        self.assertEqual(self.shadow().reason,'synthetic-scope-required')

    def test_advisor_abstention_and_invalid_result(self):
        self.sample()
        h=PhaseHistory(self.profile,self.history.inventory,10)
        self.assertEqual(self.shadow(history=h).status,ShadowStatus.ABSTAINED)
        with patch('continuum.shadow.advise',return_value=object()):
            self.assertEqual(self.shadow().status,ShadowStatus.ERROR)


if __name__=='__main__': unittest.main()
