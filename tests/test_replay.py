from dataclasses import replace
import unittest

from continuum.lifecycle import ContractError
from continuum.replay import (Limit, Tick, Trace, POLICIES, compare, fixtures,
                              generated, pause_totals, report, run)


class ReplayTests(unittest.TestCase):
    def trace(self, costs, *, initial=100, handoff=3, period=100, **kw):
        limit=Limit('short','percent',100,initial,period,handoff)
        ticks=tuple(Tick((x,),(x,),(0,)) for x in costs)
        return Trace('example',(limit,),ticks,**kw)

    def test_matched_reactive_and_safe_pause(self):
        t=self.trace([5]*30)
        r=run(t,'reactive'); p=run(t,'fixed-10')
        self.assertEqual((r.status,r.work_done,r.polls),('forced',20,0))
        self.assertEqual(p.status,'paused')
        self.assertEqual(p.handoff_cost,(3,))
        self.assertEqual(p.remaining,(100-p.work_done*5-3,))

    def test_forced_handoff_and_underestimate(self):
        t=self.trace([10],initial=2,handoff=3)
        self.assertEqual(run(t,'adaptive').reason,'insufficient-handoff-budget')
        t=replace(self.trace([99,2]),ticks=(Tick((99,),(1,),(0,)),Tick((2,),(1,),(0,))))
        self.assertEqual(run(t,'adaptive').status,'forced')

    def test_no_future_or_actual_cost_leak(self):
        t=self.trace([6,6,6],initial=12)
        a=run(t,'adaptive')
        u=replace(t,ticks=(replace(t.ticks[0],work=(90,)),*t.ticks[1:]))
        self.assertEqual(a,run(u,'adaptive'))
        self.assertEqual(a.status,'paused')

    def test_missing_and_stale_data_block(self):
        t=self.trace([1]*12,max_age=20)
        missing=replace(t,ticks=(replace(t.ticks[0],missing=True),*t.ticks[1:]))
        self.assertEqual(run(missing,'adaptive').status,'unknown')
        stale=replace(t,ticks=(t.ticks[0],*(replace(x,drop=True) for x in t.ticks[1:])))
        self.assertEqual(run(stale,'fixed-10').work_done,3)
        self.assertEqual(run(stale,'adaptive').status,'unknown')

    def test_delayed_and_regressed_measurements(self):
        t=self.trace([1]*8)
        u=replace(t,ticks=(*t.ticks[:3],replace(t.ticks[3],lag=3),*t.ticks[4:]))
        self.assertEqual(run(u,'adaptive').status,'completed')

    def test_external_consumption_and_overlapping_resets(self):
        cases={t.name:t for t in fixtures()}
        self.assertEqual(run(cases['shared-account'],'reactive').status,'forced')
        self.assertEqual((run(cases['overlapping-resets'],'reactive').status,run(cases['overlapping-resets'],'reactive').work_done),('forced',6))
        self.assertEqual(run(cases['long-window-limiting'],'fixed-10').status,'paused')
        t=self.trace([30]*4,initial=70,period=2)
        self.assertEqual(run(t,'reactive').status,'completed')

    def test_bounded_finish_and_invalid_bound(self):
        t=self.trace([3],initial=12)
        self.assertEqual(run(t,'adaptive').status,'paused')
        u=replace(t,ticks=(replace(t.ticks[0],finish_bound=True),))
        self.assertEqual(run(u,'adaptive').status,'completed')
        with self.assertRaises(ContractError): replace(u,ticks=(replace(u.ticks[0],work=(10,)),))
        with self.assertRaises(ContractError): replace(u,ticks=u.ticks*2)

    def test_polling_bound(self):
        t=self.trace([1]*9,poll_every=3,max_age=30)
        for p in POLICIES[1:]:
            r=run(t,p)
            self.assertEqual((r.status,r.polls),('completed',3))

    def test_unnecessary_pause_hindsight_and_native_units(self):
        t=self.trace([4],initial=12)
        rows=dict((o.policy,(o,flag)) for o,flag in compare((t,)))
        self.assertTrue(rows['adaptive'][1])
        self.assertFalse(rows['reactive'][1])
        totals=pause_totals((t,))['adaptive']
        self.assertEqual(totals,{'short:percent':{'count':1,'remaining_sum':9,'handoff_sum':3}})

    def test_deterministic_suite_and_accounting(self):
        a=tuple(generated(count=20)); b=tuple(generated(count=20))
        self.assertEqual(a,b)
        self.assertEqual(compare(a),compare(b))
        for p,v in report(a).items():
            self.assertEqual(sum(v[k] for k in ('completed','paused','forced','unknown')),20,p)
            self.assertLessEqual(v['unnecessary_pauses'],v['paused'])
        self.assertNotEqual(a,tuple(generated(seed=3,count=20)))

    def test_invalid_trace_and_policy(self):
        t=self.trace([1])
        for kw in ({'ticks':()},{'limits':[]},{'poll_every':0},{'ticks':(Tick((1,2),(1,),(0,)),)}):
            with self.subTest(kw=kw),self.assertRaises(ContractError): replace(t,**kw)
        with self.assertRaises(ContractError): run(t,'other')
        with self.assertRaises(ContractError): pause_totals((t,t))


if __name__ == '__main__': unittest.main()
