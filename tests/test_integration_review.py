"""M2.7d explicit synthetic composition; no production controller."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from continuum.baseline import BaselineConfig, evaluate_baseline
from continuum.codex_telemetry import inspect
from continuum.context_eta import PhaseHistory, PhaseRecord
from continuum.eligibility import EligibilityPlanner, Phase
from continuum.eta import TimingProfile
from continuum.learning import Forecast, Kind, LearningStore, Record
from continuum.lifecycle import ContractError, ExecutionBinding, RequestContract, State, Support
from continuum.reserve import Decision, ReserveConfig, WindowCost
from continuum.shadow import inspect_shadow
from continuum.simulation import FakeProvider, SimulationController
from continuum.store import OfflineTaskStore
from continuum.usage import ObservationBuffer, QuotaScope, UsageSnapshot, Window


class IntegrationReviewTests(unittest.TestCase):
    def setUp(self):
        self.scope = QuotaScope('fake:codex','a'*64,'b'*64,'c'*64)
        self.profile = TimingProfile(self.scope,'quick','d'*64)
        self.key = '1'*32
        self.window = '2'*32
        self.buffer = ObservationBuffer(self.scope,(self.window,))
        self.costs = (WindowCost(self.window,'percent',3,0,2),)
        self.baseline = BaselineConfig()

    def sample(self, at, remaining, reset, *, support=Support.MOCKED):
        s = UsageSnapshot(self.scope,at,support,True,(Window(self.window,'percent',at,remaining,100,0,reset),))
        self.buffer.ingest(s)
        return s

    def planner(self, **kw):
        return EligibilityPlanner(self.buffer,self.costs,now=20,deadline=190,seed='fixture',**kw)

    def test_explicit_fixed_policy_used_for_recheck(self):
        # 17 points is ALLOW under cold 10% but DRAIN under fixed 15%.
        self.sample(10,17,100)
        self.assertEqual(self.planner().state.next_check_at,20)
        p=self.planner(baseline=self.baseline)
        self.assertEqual(p.state.next_check_at,100)
        self.assertIsNone(p.claim(99))
        t=p.claim(100); self.sample(100,17,150)
        self.assertEqual(p.resolve(t,100).phase,Phase.WAITING)
        t=p.claim(150); self.sample(150,90,200)
        self.assertEqual(p.resolve(t,150).phase,Phase.READY)

    def test_reject_ambiguous_policy_config(self):
        with self.assertRaises(ContractError): self.planner(baseline=True)
        with self.assertRaises(ContractError): self.planner(baseline=self.baseline,reserve=ReserveConfig(forecast_seconds=5))

    def test_diagnostic_never_supplies_verified_snapshot(self):
        r=inspect({'ordinaryUsageAllowed':True,'rateLimits':{'primary':{'usedPercent':1}}},20)
        self.assertIsNone(r['eligible_to_resume'])
        self.assertFalse(r['coverage_complete'])
        self.assertIsNone(r['windows'][0]['measured_at'])
        self.assertIsNone(r['windows'][0]['error'])
        with self.assertRaises(ContractError): self.buffer.ingest(r)
        self.sample(20,99,100,support=Support.VERIFIED)
        self.assertEqual(evaluate_baseline(self.buffer,self.costs,20).decision,Decision.UNKNOWN)
        self.assertEqual(self.planner(baseline=self.baseline).state.phase,Phase.BLOCKED)

    def test_mocked_cycle_preserves_binding_and_censored_learning(self):
        h=PhaseHistory(self.profile,((self.window,'percent'),),10)
        for i in range(40): h.add(PhaseRecord(str(i),'verify',3,True,True,(((2,),(2,)),)*3))
        with tempfile.TemporaryDirectory() as root:
            state=OfflineTaskStore(Path(root)/'state.db')
            learning=LearningStore(Path(root)/'learning.db',enabled=True)
            try:
                ctl=SimulationController(state); provider=FakeProvider(self.scope.provider)
                contract=RequestContract(self.key,1,'request','scope',('tests','review'),190,4,True,'e'*64,'f'*64,'ws','grant',('read','write'),('code',))
                binding=ExecutionBinding(provider.name,self.scope.account_ref,'session','ws',self.profile.config_ref,'auth','binding',1,'grant',('read','write'),('code',))
                task=ctl.start(provider,ctl.activate(provider,contract,binding,9,explicit_opt_in=True),10)
                learning.enroll(self.key,1,self.profile,10,opted_in=True)
                s=self.sample(20,17,100)
                d=evaluate_baseline(self.buffer,self.costs,20,self.baseline)
                report=inspect_shadow(self.buffer,self.costs,20,opted_in=True,profile=self.profile,history=h,phase='verify',phase_elapsed=0,task_ref=self.key,config=self.baseline)
                self.assertTrue(report.would_continue)
                self.assertEqual(d.decision,Decision.DRAIN)
                def append(record, revision):
                    return learning.append(self.key,1,self.profile,record,expected_revision=revision)
                append(Record.observation(self.profile,s,20,10,'verify'),0)
                append(Record(Kind.FORECAST,20,10,'verify',forecast=Forecast(1,'3/20',report)),1)
                task=ctl.drain(provider,task,20).task
                task=ctl.checkpoint(provider,task,21,due_at=100).task
                append(Record(Kind.PAUSE,21,11),2)
                self.assertEqual(ctl.begin_resume(provider,task,100,quota_ready=None).task,task)
                p=self.planner(baseline=self.baseline)
                ticket=p.claim(100); self.sample(100,90,200)
                self.assertEqual(p.resolve(ticket,100).phase,Phase.READY)
                task=ctl.begin_resume(provider,task,100,quota_ready=True).task
                task=ctl.launched(provider,task,101)
                append(Record(Kind.RESUME,101,11),3)
                with self.assertRaises(ContractError): ctl.complete(provider,task,102,passed_criteria=('tests',))
                task=ctl.complete(provider,task,111,passed_criteria=contract.criteria)
                append(Record(Kind.COMPLETE,111,21),4)
                self.assertEqual((task.state,task.contract,task.binding),(State.COMPLETED,contract,binding))
                self.assertIsNone(state.pending_wake(self.key,1))
                self.assertEqual(learning.outcomes(self.key,1),((2,'censored',1),))
                self.assertEqual(next(iter(learning.duration_history(self.profile)._samples.values())).active_seconds,21)
            finally:
                learning.close(); state.close()

    def test_shadow_failure_not_required_for_fixed_recheck(self):
        self.sample(20,90,100)
        with patch('continuum.shadow.advise',side_effect=AssertionError('must not run')):
            p=self.planner(baseline=self.baseline)
            t=p.claim(20); self.sample(21,90,100)
            self.assertEqual(p.resolve(t,21).phase,Phase.READY)


if __name__=='__main__': unittest.main()
