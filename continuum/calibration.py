"""M2.5 offline calibration; held-out synthetic traces never select parameters."""
from dataclasses import asdict
from fractions import Fraction
from itertools import product

from .replay import POLICIES, fixtures, generated, run
from .reserve import ReserveConfig

TRAIN_SEED = 20261205
HOLDOUT_SEED = 20261206
TRAIN_COUNT = 120
HOLDOUT_COUNT = 240
STATUSES = ('completed', 'paused', 'forced', 'unknown')


def candidates():
    for cold, quantile, horizon, intervals in product(
            (10, 15, 20), (50, 75, 90), (5, 10, 20, 30), (3, 5)):
        yield ReserveConfig(Fraction(cold, 100), Fraction(quantile, 100), intervals, horizon)


def config_record(config):
    return {k: str(v) if isinstance(v, Fraction) else v for k, v in asdict(config).items()}


def metrics(traces, outcomes, reactive):
    """Report both costs and benefits, with quota quantities segregated by unit."""
    traces, outcomes, reactive = tuple(traces), tuple(outcomes), tuple(reactive)
    if not len(traces) == len(outcomes) == len(reactive):
        raise ValueError('unmatched replay results')
    m = {s: 0 for s in STATUSES}
    m.update(unnecessary_pauses=0, work_done=0, polls=0, pause_totals={})
    for t, o, r in zip(traces, outcomes, reactive):
        if t.name != o.trace or t.name != r.trace or r.policy != 'reactive':
            raise ValueError('unmatched replay identity')
        m[o.status] += 1
        m['work_done'] += o.work_done
        m['polls'] += o.polls
        if o.status != 'paused':
            continue
        m['unnecessary_pauses'] += int(r.status == 'completed')
        for i, w in enumerate(t.limits):
            row = m['pause_totals'].setdefault(f'{w.name}:{w.unit}',
                {'count': 0, 'remaining_sum': 0, 'handoff_sum': 0})
            row['count'] += 1
            row['remaining_sum'] += o.remaining[i]
            row['handoff_sum'] += o.handoff_cost[i]
    return m


def qualifies(candidate, baseline):
    """Synthetic acceptance rule fixed before replay; not statistical noninferiority."""
    return (all(candidate[k] <= baseline[k] for k in ('forced','unknown','unnecessary_pauses'))
            and all(candidate[k] >= baseline[k] for k in ('completed','work_done'))
            and ((baseline['work_done'] > 0 and 100*candidate['work_done'] >= 105*baseline['work_done'])
                 or (baseline['forced'] > 0 and 10*candidate['forced'] <= 9*baseline['forced'])))


def rank(m):
    # Safety first; utility breaks ties. Candidate iteration is a stable final tiebreaker.
    return (m['forced'], m['unknown'], m['unnecessary_pauses'], -m['completed'], -m['work_done'])


def baseline_metrics(traces):
    reactive = tuple(run(t, 'reactive') for t in traces)
    return reactive, {p: metrics(traces, reactive if p == 'reactive' else
                    (run(t,p) for t in traces), reactive) for p in POLICIES}


def select(traces):
    """Only training traces enter candidate selection; retain every candidate result."""
    traces = tuple(traces)
    reactive, baseline = baseline_metrics(traces)
    rows = []
    for config in candidates():
        m = metrics(traces, (run(t,'adaptive',config) for t in traces), reactive)
        rows.append((config,m,qualifies(m,baseline['fixed-15'])))
    eligible = [row for row in rows if row[2]]
    best = min(eligible or rows, key=lambda row: rank(row[1]))
    return baseline, rows, best


def experiment():
    train = tuple(generated(TRAIN_SEED, TRAIN_COUNT))
    baselines, rows, (config, selected_train, passed_train) = select(train)
    # No holdout construction/read until the training selection is final.
    holdout = tuple(generated(HOLDOUT_SEED, HOLDOUT_COUNT))
    reactive, held_baselines = baseline_metrics(holdout)
    selected_held = metrics(holdout,(run(t,'adaptive',config) for t in holdout),reactive)
    cases = tuple(fixtures())
    reactive, diagnostic = baseline_metrics(cases)
    diagnostic['candidate'] = metrics(cases,(run(t,'adaptive',config) for t in cases),reactive)
    return {'schema_version':1,'train_seed':TRAIN_SEED,'holdout_seed':HOLDOUT_SEED,
            'train_count':len(train),'holdout_count':len(holdout),'named_count':len(cases),
            'candidate_count':len(rows),'selected_config':config_record(config),
            'train_baselines':baselines,'train_candidates':[
                {'config':config_record(c),'metrics':m,'qualifies':ok} for c,m,ok in rows],
            'selected_train':selected_train,'train_gate':passed_train,
            'holdout_baselines':held_baselines,'selected_holdout':selected_held,
            'holdout_gate':qualifies(selected_held,held_baselines['fixed-15']),
            'named_diagnostics':diagnostic,
            'posthoc_fixed_sensitivity':{
                'train':fixed_sensitivity(train), 'holdout':fixed_sensitivity(holdout)}}


def fixed_sensitivity(traces):
    """Exploratory after the initial result: never used to select parameters or gate."""
    reactive = tuple(run(t,'reactive') for t in traces)
    # The replay's buffer retains only 64 samples; 255 intervals never trains.
    return {f'fixed-{p}-equivalent':metrics(traces,(run(t,'adaptive',
                ReserveConfig(cold_fraction=Fraction(p,100),min_intervals=255))
                for t in traces),reactive) for p in (20,25)}


GRID_COLUMNS = ('cold_fraction','quantile','min_intervals','forecast_seconds','qualifies',
                'completed','paused','forced','unknown','unnecessary_pauses','work_done','polls',
                'short_pause_count','short_remaining_sum','short_handoff_sum',
                'long_pause_count','long_remaining_sum','long_handoff_sum')


def compact_report(report):
    """Lossless compact encoding of this generator's grid and its two native units."""
    compact = dict(report)
    rows = compact.pop('train_candidates')
    def values(row):
        c,m = row['config'],row['metrics']
        counts = []
        for unit in ('short:percent','long:requests'):
            item = m['pause_totals'].get(unit,{})
            counts.extend(item.get(k,0) for k in ('count','remaining_sum','handoff_sum'))
        if set(m['pause_totals']) - {'short:percent','long:requests'}:
            raise ValueError('unexpected grid quota unit')
        return [*(c[k] for k in GRID_COLUMNS[:4]),row['qualifies'],
                *(m[k] for k in GRID_COLUMNS[5:12]),*counts]
    compact['grid_columns'] = GRID_COLUMNS
    compact['grid_rows'] = [values(row) for row in rows]
    return compact


def profile_observer(windows=2, iterations=500):
    """Local synthetic poll/ingest/evaluate costs; no network, sleep or inference."""
    from time import perf_counter_ns, process_time_ns
    import tracemalloc
    from .lifecycle import Support
    from .reserve import WindowCost, evaluate
    from .usage import ObservationBuffer, QuotaScope, UsageSnapshot, Window
    if not 1 <= windows <= 64 or not 1 <= iterations <= 10000:
        raise ValueError('invalid profile size')
    scope = QuotaScope('fake:profile','account','model','fixture')
    names = tuple(f'w{i}' for i in range(windows))
    costs = tuple(WindowCost(k,'requests',3,0,4) for k in names)
    def sample(buffer,i,with_policy):
        now = i*10
        assert buffer.claim_poll(now)
        buffer.ingest(UsageSnapshot(scope,now,Support.MOCKED,True,tuple(
            Window(k,'requests',now,1000000-4*i,1000000,1,100000000) for k in names)))
        if with_policy:
            evaluate(buffer,costs,now)
    result = {}
    for mode in ('observe','observe-and-evaluate'):
        def workload(timing):
            b = ObservationBuffer(scope,names)
            for i in range(64): sample(b,i,mode!='observe')
            if not timing: tracemalloc.start()
            t0,c0=perf_counter_ns(),process_time_ns()
            try:
                for i in range(64,64+iterations): sample(b,i,mode!='observe')
                wall, cpu = perf_counter_ns()-t0, process_time_ns()-c0
                peak = tracemalloc.get_traced_memory()[1] if not timing else None
            finally:
                if not timing: tracemalloc.stop()
            return wall,cpu,peak
        wall,cpu,_ = workload(True)
        _,_,peak = workload(False)
        result[mode] = {'windows':windows,'iterations':iterations,'wall_ns':wall,
                        'cpu_ns':cpu,'peak_traced_bytes_after_warmup':peak}
    return result


if __name__ == '__main__':
    import argparse
    import json
    parser = argparse.ArgumentParser(description='Offline reserve calibration')
    parser.add_argument('--profile',action='store_true')
    parser.add_argument('--compact',action='store_true')
    args=parser.parse_args()
    if args.profile:
        output={'two_windows':profile_observer(2,500),'max_windows':profile_observer(64,100)}
    else:
        output=experiment()
        if args.compact: output=compact_report(output)
    print(json.dumps(output,separators=(',',':') if args.compact else None,indent=None if args.compact else 2))
