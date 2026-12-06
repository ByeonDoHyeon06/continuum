import unittest
from dataclasses import replace
from continuum.multicycle import run
from continuum.lifecycle import ContractError
from experiments.m6.fixtures import cases, inputs
from experiments.m6.compare import check, evaluate_case, summary, ARMS


class M6ComparisonTests(unittest.TestCase):
    def test_manual_delay_only_after_forced_stop(self):
        t,w,s = inputs('short-clear', 20261260)
        self.assertEqual(run(t,s,w,'reactive'), run(t,s,w,'reactive',manual_delay=6))
        with self.assertRaises(ContractError):
            run(t,s,w,'fixed-15',manual_delay=6)

    def test_manual_wait_advances_wall_clock(self):
        t,w,s = inputs('near-finish', 20261260)
        # Force initial operation to exceed remaining, but fit after replenishment.
        t = replace(t, limits=(replace(t.limits[0], initial=0), t.limits[1]))
        a = run(t,s,w,'reactive')
        b = run(t,s,w,'reactive',manual_delay=6)
        self.assertGreater(a.forced,0)
        self.assertGreaterEqual(b.wait_seconds,60)
        self.assertEqual(a.status,'completed')
        self.assertEqual(b.status,'completed')

    def test_matched_summary_and_invariants(self):
        c = next(cases())
        row = evaluate_case(c)
        self.assertEqual(tuple(row),ARMS)
        report = summary([(c,row)])
        self.assertEqual(report['cases'],1)
        self.assertEqual(report['paired']['both_completed'],1)
        self.assertFalse(report['numeric_gates']['forced_case_reduction'])
        with self.assertRaises(AssertionError):
            check(c,replace(row['reactive'],progress=0))

    def test_numeric_screen_rejects_incomplete_fast_case(self):
        c = next(cases())
        row = evaluate_case(c)
        row['fixed-15'] = replace(row['fixed-15'],status='blocked',seconds=0,progress=0)
        report = summary([(c,row)])
        self.assertFalse(report['numeric_gates']['completion'])
        self.assertEqual(report['metrics']['fixed-15']['capped_elapsed'],4000)


if __name__ == '__main__':
    unittest.main()
