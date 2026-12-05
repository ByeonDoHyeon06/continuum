from dataclasses import replace
import unittest

from continuum.eligibility import EligibilityPlanner, Failure, Phase, RetryConfig
from continuum.lifecycle import ContractError, Support
from continuum.reserve import WindowCost
from continuum.usage import MAX_TIME, ObservationBuffer, QuotaScope, UsageSnapshot, Window


class EligibilityTests(unittest.TestCase):
    def setUp(self):
        self.scope = QuotaScope('fake:agent','account','model','fixture')
        self.buffer = ObservationBuffer(self.scope, ('short','long'), max_age=30, min_poll_interval=5)
        self.costs = (WindowCost('short','percent',2,1,2), WindowCost('long','requests',5,5,10))
        self.retry = RetryConfig(base_delay=5,max_delay=20,max_jitter=0,max_attempts=4,probe_timeout=10)

    def sample(self, at, short=90, long=900, *, short_reset=100,long_reset=200,
               measured=None, support=Support.MOCKED, complete=True, windows=None):
        m = at if measured is None else measured
        values = (Window('short','percent',m,short,100,0,short_reset),
                  Window('long','requests',m,long,1000,0,long_reset))
        s = UsageSnapshot(self.scope,at,support,complete,values if windows is None else windows)
        self.buffer.ingest(s)
        return s

    def planner(self, now=10, **kw):
        args = dict(now=now,deadline=1000,seed='task',retry=self.retry)
        args.update(kw)
        return EligibilityPlanner(self.buffer,self.costs,**args)

    def test_waits_for_latest_limiting_reset_then_requires_fresh_read(self):
        self.sample(10,0,0)
        p=self.planner()
        self.assertEqual(p.state.next_check_at,200)
        self.assertIsNone(p.claim(199))
        t=p.claim(200); self.assertEqual(p.state.phase,Phase.PROBING)
        self.assertIsNone(p.claim(200))
        self.sample(200,90,900,short_reset=300,long_reset=400)
        self.assertEqual(p.resolve(t,200).phase,Phase.READY)
        self.assertIsNone(p.claim(201))
        with self.assertRaises(ContractError): p.resolve(t,201)

    def test_only_limiting_windows_set_reset_hint(self):
        self.sample(10,11,900)
        p=self.planner()
        self.assertEqual(p.state.next_check_at,100)

    def test_no_initial_allow_without_recheck(self):
        self.sample(10)
        p=self.planner(); self.assertEqual(p.state.phase,Phase.WAITING)
        t=p.claim(10)
        r=p.resolve(t,10)
        self.assertEqual((r.phase,r.reason,r.next_check_at),(Phase.WAITING,'fresh-observation-required',15))
        t=p.claim(15); self.sample(15)
        self.assertEqual(p.resolve(t,15).phase,Phase.READY)

    def test_cached_measurement_and_delayed_receipt_not_fresh(self):
        self.sample(10)
        p=self.planner(11); t=p.claim(11)
        self.sample(12,measured=10)
        self.assertEqual(p.resolve(t,12).reason,'fresh-observation-required')
        t=p.claim(17); self.sample(18,measured=16)
        self.assertEqual(p.resolve(t,18).reason,'fresh-observation-required')

    def test_reset_without_recovery_rechecks_later_reset(self):
        self.sample(10,0,0)
        p=self.planner(); t=p.claim(200)
        self.sample(200,0,900,short_reset=250,long_reset=400)
        r=p.resolve(t,200)
        self.assertEqual((r.phase,r.next_check_at,r.reason),(Phase.WAITING,250,'wait'))
        t=p.claim(250); self.sample(250,90,900,short_reset=350,long_reset=400)
        self.assertEqual(p.resolve(t,250).phase,Phase.READY)

    def test_unknown_reset_and_partial_coverage_use_bounded_retry(self):
        self.sample(10,0,900,short_reset=None)
        p=self.planner(); t=p.claim(10)
        self.sample(11,0,900,short_reset=None)
        self.assertEqual(p.resolve(t,11).next_check_at,16)
        t=p.claim(16); self.sample(16,complete=False)
        self.assertEqual(p.resolve(t,16).reason,'unknown')
        t=p.claim(26); self.sample(26)
        self.assertEqual(p.resolve(t,26).phase,Phase.READY)

    def test_transient_retry_after_and_capped_budget(self):
        p=self.planner(); t=p.claim(10)
        r=p.resolve(t,10,failure=Failure.TRANSPORT,retry_after=50)
        self.assertEqual(r.next_check_at,50)
        for at,due in ((50,60),(60,80),(80,None)):
            t=p.claim(at); r=p.resolve(t,at,failure=Failure.QUOTA)
            self.assertEqual(r.next_check_at,due)
        self.assertEqual((r.phase,r.reason,r.attempts),(Phase.BLOCKED,'retry-budget-exhausted',4))
        self.assertIsNone(p.claim(100))

    def test_auth_approval_unsupported_permanent_never_retry(self):
        for failure in (Failure.AUTHENTICATION,Failure.APPROVAL,Failure.UNSUPPORTED,Failure.PERMANENT):
            with self.subTest(failure=failure):
                b=ObservationBuffer(self.scope,('short','long'),min_poll_interval=5)
                p=EligibilityPlanner(b,self.costs,now=10,deadline=100,seed='task')
                t=p.claim(10); r=p.resolve(t,10,failure=failure)
                self.assertEqual((r.phase,r.reason,r.next_check_at),(Phase.BLOCKED,failure.value,None))
                self.assertIsNone(p.claim(20))

    def test_deadline_exclusive_for_reset_retry_and_late_result(self):
        self.sample(10,0,0)
        p=self.planner(deadline=200)
        self.assertEqual(p.state.reason,'deadline-before-next-check')
        b=ObservationBuffer(self.scope,('short','long'),min_poll_interval=5)
        p=EligibilityPlanner(b,self.costs,now=10,deadline=15,seed='x',retry=self.retry)
        t=p.claim(10); self.assertEqual(p.resolve(t,10,failure=Failure.TRANSPORT).phase,Phase.BLOCKED)
        b=ObservationBuffer(self.scope,('short','long'),min_poll_interval=5)
        p=EligibilityPlanner(b,self.costs,now=10,deadline=15,seed='x',retry=self.retry)
        t=p.claim(10); self.assertEqual(p.resolve(t,15).reason,'deadline-expired')

    def test_timeout_expire_and_late_ticket(self):
        p=self.planner(); t=p.claim(10)
        self.assertEqual(p.expire(19).phase,Phase.PROBING)
        self.sample(20)
        r=p.expire(20); self.assertEqual((r.phase,r.reason,r.next_check_at),(Phase.WAITING,'probe-timeout',25))
        with self.assertRaises(ContractError): p.resolve(t,20)
        t2=p.claim(25); self.sample(25)
        self.assertEqual(p.resolve(t2,25).phase,Phase.READY)

    def test_poll_gate_and_backward_time(self):
        self.assertTrue(self.buffer.claim_poll(10))
        p=self.planner(11); self.assertEqual(p.state.next_check_at,15)
        self.assertIsNone(p.claim(14))
        with self.assertRaises(ContractError): p.claim(13)
        self.assertTrue(self.buffer.claim_poll(15))
        self.assertIsNone(p.claim(15)); self.assertEqual(p.state.next_check_at,20)
        t=p.claim(20)
        with self.assertRaises(ContractError): p.resolve(t,19)
        self.sample(20); self.assertEqual(p.resolve(t,20).phase,Phase.READY)

    def test_foreign_ticket_and_failure_not_overridden_by_allow(self):
        p=self.planner(); t=p.claim(10)
        with self.assertRaises(ContractError): p.resolve(replace(t),10)
        with self.assertRaises(ContractError): p.resolve(t,10,retry_after=20)
        self.sample(10)
        self.assertEqual(p.resolve(t,10,failure=Failure.QUOTA).phase,Phase.WAITING)

    def test_live_or_unsupported_status_blocks_and_unknown_retries(self):
        self.sample(10,support=Support.UNKNOWN)
        p=self.planner(); t=p.claim(10); self.sample(11,support=Support.VERIFIED)
        self.assertEqual(p.resolve(t,11).reason,'observation-unsupported')
        self.sample(12,support=Support.UNSUPPORTED)
        self.assertEqual(self.planner(12).state.phase,Phase.BLOCKED)

    def test_jitter_deterministic_bounded_and_timestamp_overflow(self):
        retry=replace(self.retry,max_jitter=4)
        def due(seed):
            b=ObservationBuffer(self.scope,('short','long'),min_poll_interval=5)
            p=EligibilityPlanner(b,self.costs,now=10,deadline=100,seed=seed,retry=retry)
            return p.resolve(p.claim(10),10,failure=Failure.TRANSPORT).next_check_at
        self.assertEqual(due('same'),due('same'))
        self.assertTrue(all(15 <= due(str(i)) <= 19 for i in range(20)))
        p=self.planner(MAX_TIME-2,deadline=MAX_TIME)
        self.assertEqual(p.resolve(p.claim(MAX_TIME-2),MAX_TIME-2,failure=Failure.TRANSPORT).phase,Phase.BLOCKED)

    def test_invalid_config_and_cost_inventory(self):
        for kw in ({'base_delay':0},{'max_delay':86401},{'max_attempts':65},{'max_jitter':True},{'probe_timeout':0}):
            with self.subTest(kw=kw),self.assertRaises(ContractError): replace(self.retry,**kw)
        with self.assertRaises(ContractError): EligibilityPlanner(self.buffer,(),now=10,deadline=100,seed='task')
        with self.assertRaises(ContractError): self.planner(deadline=10)


if __name__ == '__main__': unittest.main()
