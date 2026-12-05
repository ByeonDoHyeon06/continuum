from dataclasses import replace
from fractions import Fraction
import unittest
from unittest.mock import patch

from continuum.calibration import (GRID_COLUMNS, candidates, compact_report, experiment,
                                    metrics, profile_observer, qualifies, rank, select)
from continuum.replay import generated, run
from continuum.reserve import ReserveConfig


class CalibrationTests(unittest.TestCase):
    def test_grid_is_unique_and_preserves_defaults(self):
        configs=tuple(candidates())
        self.assertEqual(len(configs),72)
        self.assertEqual(len(set(configs)),72)
        self.assertIn(ReserveConfig(),configs)
        self.assertEqual(ReserveConfig().forecast_seconds,30)

    def test_gate_rejects_safety_or_utility_regression(self):
        b=dict(forced=10,unknown=3,unnecessary_pauses=2,completed=5,work_done=100)
        self.assertFalse(qualifies(b,b))
        self.assertTrue(qualifies(b|{'forced':9},b))
        self.assertTrue(qualifies(b|{'work_done':105},b))
        for k,v in (('forced',11),('unknown',4),('unnecessary_pauses',3),('completed',4),('work_done',99)):
            c=b|{'forced':9,'work_done':110,k:v}
            with self.subTest(k=k): self.assertFalse(qualifies(c,b))

    def test_rank_prioritizes_safety(self):
        a=dict(forced=10,unknown=3,unnecessary_pauses=2,completed=5,work_done=100)
        self.assertLess(rank(a|{'forced':9,'work_done':1}),rank(a))

    def test_metrics_match_and_keep_native_units(self):
        t=tuple(generated(count=4)); r=tuple(run(x,'reactive') for x in t)
        outcomes=tuple(run(x,'fixed-15') for x in t)
        m=metrics(t,outcomes,r)
        self.assertEqual(sum(m[k] for k in ('completed','paused','forced','unknown')),4)
        self.assertTrue(set(m['pause_totals']) <= {'short:percent','long:requests'})
        with self.assertRaises(ValueError): metrics(t,outcomes[:-1],r)
        with self.assertRaises(ValueError): metrics(t,tuple(replace(o,trace='foreign') for o in outcomes),r)

    def test_selection_deterministic_and_reports_all_candidates(self):
        t=tuple(generated(count=5))
        a=select(t); b=select(t)
        self.assertEqual(a,b)
        self.assertEqual(len(a[1]),72)
        self.assertIn(a[2],a[1])

    def test_holdout_does_not_change_selection(self):
        configs=(ReserveConfig(),ReserveConfig(cold_fraction=Fraction(1,5)))
        with patch('continuum.calibration.TRAIN_COUNT',5),patch('continuum.calibration.HOLDOUT_COUNT',4),patch('continuum.calibration.candidates',lambda: iter(configs)):
            a=experiment()
            with patch('continuum.calibration.HOLDOUT_SEED',12345): b=experiment()
        self.assertEqual(a['selected_config'],b['selected_config'])
        self.assertEqual(a['train_candidates'],b['train_candidates'])
        self.assertNotEqual(a['holdout_seed'],b['holdout_seed'])
        self.assertNotEqual(a['holdout_baselines'],b['holdout_baselines'])
        c=compact_report(a)
        self.assertEqual(c['grid_columns'],GRID_COLUMNS)
        self.assertEqual(len(c['grid_rows']),2)
        for row in c['grid_rows']: self.assertEqual(len(row),len(GRID_COLUMNS))

    def test_profile_smoke(self):
        r=profile_observer(1,2)
        self.assertEqual(set(r),{'observe','observe-and-evaluate'})
        for v in r.values():
            self.assertEqual(v['iterations'],2)
            self.assertGreater(v['cpu_ns'],0)
            self.assertGreater(v['peak_traced_bytes_after_warmup'],0)


if __name__ == '__main__': unittest.main()
