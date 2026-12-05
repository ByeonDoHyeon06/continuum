import unittest
from collections import Counter

from experiments.m6.fixtures import (
    ARMS, REDO, SEEDS, STRATA, WALL_TICKS, cases, inputs, manifest,
)


class M6FixtureTests(unittest.TestCase):
    def test_balanced_unique_panel(self):
        rows = tuple(cases())
        self.assertEqual(len(rows), 288)
        self.assertEqual(len({r.name for r in rows}), 288)
        self.assertEqual(Counter(r.stratum for r in rows), dict.fromkeys(STRATA, 36))
        self.assertEqual(Counter(r.redo for r in rows), dict.fromkeys(REDO, 96))
        self.assertEqual(len(ARMS), 5)

    def test_matched_inputs_across_rework_sensitivity(self):
        rows = tuple(cases())
        for i in range(0, len(rows), 3):
            a, b, c = rows[i:i + 3]
            self.assertEqual((a.redo, b.redo, c.redo), REDO)
            self.assertEqual(a.trace, b.trace)
            self.assertEqual(b.trace, c.trace)
            self.assertEqual(a.wall, c.wall)
            self.assertEqual(a.signals, c.signals)
            self.assertEqual(len(a.wall), WALL_TICKS)
            self.assertEqual(len(a.signals), len(a.trace.ticks))

    def test_manifest_reproducible_and_bounded(self):
        a = manifest()
        self.assertEqual(a, manifest())
        self.assertEqual(len({r['sha256'] for r in a['cases']}), 288)
        self.assertTrue(all(len(r['sha256']) == 64 for r in a['cases']))
        self.assertEqual(a['kind'], 'synthetic-inputs-only')
        with self.assertRaises(ValueError):
            inputs('short-clear', SEEDS[-1] + 1)

    def test_named_stressors_present(self):
        seed = SEEDS[0]
        trace, wall, _ = inputs('short-clear', seed)
        self.assertLess(sum(t.work[0] for t in trace.ticks), trace.limits[0].initial)
        self.assertFalse(any(w.drop or w.missing or any(w.external) for w in wall))
        trace, _, _ = inputs('burst', seed)
        self.assertTrue(any(t.work[0] > 40 and t.estimate[0] == 5 for t in trace.ticks))
        trace, _, _ = inputs('delayed', seed)
        self.assertTrue(all(t.lag == 2 for t in trace.ticks))
        _, wall, _ = inputs('shared', seed)
        self.assertTrue(any(all(w.external) for w in wall))
        trace, _, _ = inputs('overlap', seed)
        self.assertNotEqual(trace.limits[0].period, trace.limits[1].period)
        _, wall, _ = inputs('missing', seed)
        self.assertTrue(any(w.missing for w in wall))
        self.assertTrue(any(w.drop for w in wall))


if __name__ == '__main__':
    unittest.main()
