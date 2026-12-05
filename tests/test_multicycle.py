import unittest
from dataclasses import replace
from continuum.context_experiment import archives, cases
from continuum.multicycle import WallTick, compare, run, summarize, wall_trace, POLICIES
from continuum.lifecycle import ContractError
from continuum.replay import Limit, Tick, Trace


class MultiCycleTests(unittest.TestCase):
    def trace(self, costs, *, initial=100, period=6, handoff=3):
        return Trace('test',(Limit('short','percent',100,initial,period,handoff),),
                     tuple(Tick((c,),(c,),(0,)) for c in costs))

    def execute(self,t,policy,*,wall=None,redo=2,max_cycles=24):
        return run(t,tuple(('verify',i*10) for i in range(len(t.ticks))),wall or (WallTick((0,)),)*100,
                   policy,redo=redo,max_cycles=max_cycles)

    def test_uninterrupted_preserves_every_operation(self):
        t=self.trace([2,3,4])
        for p in POLICIES[:-1]:
            r=self.execute(t,p)
            self.assertEqual((r.status,r.progress,r.seconds,r.work_spent,r.overhead_spent),('completed',3,30,(9,),(0,)))
            self.assertEqual(r.operation_seconds,30)

    def test_native_zero_loss_and_reactive_rework(self):
        t=self.trace([30]*5,period=6)
        a=self.execute(t,'native-zero-loss'); b=self.execute(t,'reactive')
        self.assertEqual(a.status,'completed'); self.assertEqual(b.status,'completed')
        self.assertGreater(a.forced,0); self.assertEqual(a.rework,0)
        self.assertGreater(b.rework,0); self.assertGreater(b.work_spent[0],a.work_spent[0])
        self.assertGreater(b.seconds,a.seconds)

    def test_checkpoint_preserves_progress_across_cycles(self):
        t=self.trace([20]*12,period=8)
        r=self.execute(t,'fixed-15')
        self.assertEqual((r.status,r.progress,r.rework,r.forced),('completed',12,0,0))
        self.assertGreater(r.pauses,1); self.assertEqual(r.recoveries,r.pauses)
        self.assertEqual(r.work_spent,(240,))
        self.assertGreater(r.overhead_spent[0],0)
        self.assertGreater(r.wait_seconds,0)
        self.assertEqual(r.seconds,r.wait_seconds+r.recovery_seconds+r.checkpoint_seconds+r.operation_seconds)

    def test_unknown_does_not_execute_work_and_probe_failure_is_bounded(self):
        t=self.trace([1])
        r=self.execute(t,'fixed-15',wall=(WallTick((0,),drop=True),)*100)
        self.assertEqual(r.status,'blocked'); self.assertEqual(r.progress,0)
        self.assertEqual(r.work_spent,(0,)); self.assertEqual(r.unknown,1)
        self.assertEqual(r.polls,9)  # one active read plus eight retry claims
        self.assertEqual(r.seconds,r.wait_seconds+r.checkpoint_seconds)

    def test_finite_deadline_and_cycle_limit(self):
        t=self.trace([90]*4,period=50)
        r=self.execute(t,'reactive',wall=(WallTick((0,)),)*4)
        self.assertIn(r.status,('blocked','deadline')); self.assertLessEqual(r.seconds,40)
        r=self.execute(t,'reactive',max_cycles=1)
        self.assertEqual(r.status,'cycle-limit'); self.assertEqual(r.forced,1)

    def test_external_load_and_recovery_charged_separately(self):
        t=self.trace([5],initial=8,period=4)
        a=self.execute(t,'native-zero-loss'); b=self.execute(t,'native-zero-loss',wall=(WallTick((4,)),)+(WallTick((0,)),)*99)
        self.assertEqual(a.status,'completed'); self.assertEqual(a.seconds,10)
        self.assertEqual(b.status,'completed'); self.assertGreater(b.seconds,a.seconds)
        self.assertEqual(b.forced,1); self.assertEqual(b.work_spent,(9,)); self.assertEqual(b.overhead_spent,(1,))

    def test_invalid_inputs_and_missing_advisor(self):
        t=self.trace([1])
        for policy,wall in (('other',(WallTick((0,)),)),('fixed-15',(WallTick((-1,)),)),('context-eta',(WallTick((0,)),))):
            with self.subTest(policy=policy),self.assertRaises(ContractError): self.execute(t,policy,wall=wall)

    def test_wall_schedule_independent_and_reproducible(self):
        t=self.trace([1]); a=wall_trace(t,7,100)
        self.assertEqual(a,wall_trace(replace(t,ticks=t.ticks*4),7,100))
        self.assertNotEqual(a,wall_trace(t,8,100))

    def test_matched_small_suite_and_accounting(self):
        h=archives(); a=compare(99,h,count=4,ticks=100); b=compare(99,h,count=4,ticks=100)
        self.assertEqual(a,b)
        for p,m in a['metrics'].items():
            self.assertEqual(sum(m[k] for k in ('completed','blocked','deadline','cycle_limit')),4,p)
            self.assertEqual(m['elapsed_sum'],sum(m[k] for k in ('wait_seconds','recovery_seconds','checkpoint_seconds','operation_seconds')),p)
        self.assertEqual(len(a['rows']),4)


if __name__=='__main__': unittest.main()
