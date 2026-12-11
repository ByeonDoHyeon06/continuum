"""M6.2 preregistered synthetic comparison, no live provider or wall-clock wait."""
from dataclasses import asdict, fields
from hashlib import sha256
import json
from .fixtures import (ARMS, MANUAL_DELAY, MAX_CYCLES, REDO, STRATA,
                       WALL_TICKS, cases, manifest)
from continuum.multicycle import Result, run, summarize

FIELDS = tuple(f.name for f in fields(Result))
TERMINAL = {'completed', 'blocked', 'deadline', 'cycle-limit'}


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def check(case, result):
    if (result.status not in TERMINAL or not 0 <= result.progress <= len(case.trace.ticks)
            or (result.status == 'completed') != (result.progress == len(case.trace.ticks))
            or not 0 <= result.seconds <= WALL_TICKS * case.trace.interval
            or result.pauses + result.forced > MAX_CYCLES
            or any(type(getattr(result, k)) is not int or getattr(result, k) < 0
                   for k in FIELDS if k not in ('status', 'work_spent', 'overhead_spent'))
            or any(len(v) != len(case.trace.limits) or any(type(n) is not int or n < 0 for n in v)
                   for v in (result.work_spent, result.overhead_spent))):
        raise AssertionError('synthetic invariant failed: ' + case.name)
    # Per-window upper bound: initial allowance plus every possible refill
    # over the full horizon (external demand can only lower available quota).
    for i, limit in enumerate(case.trace.limits):
        capacity = limit.initial + ((WALL_TICKS - 1) // limit.period) * limit.capacity
        if result.work_spent[i] + result.overhead_spent[i] > capacity:
            raise AssertionError('synthetic budget exceeded: ' + case.name)


def evaluate_case(case):
    row = {}
    for arm in ARMS:
        result = run(case.trace, case.signals, case.wall,
                     'reactive' if arm == 'manual-reactive' else arm,
                     redo=case.redo, max_cycles=MAX_CYCLES,
                     manual_delay=MANUAL_DELAY if arm == 'manual-reactive' else 0)
        check(case, result)
        row[arm] = result
    return row


def summary(pairs):
    n = len(pairs)
    if not n:
        raise ValueError('empty comparison')
    deadline = WALL_TICKS * pairs[0][0].trace.interval
    metrics = {}
    for arm in ARMS:
        rs = [row[arm] for _, row in pairs]
        m = summarize(rs)
        m['forced_cases'] = sum(r.forced > 0 for r in rs)
        m['capped_elapsed'] = sum(r.seconds if r.status == 'completed' else deadline for r in rs)
        m['unnecessary_pause_cases'] = sum(
            row[arm].pauses > 0 and row['reactive'].status == 'completed'
            and row['reactive'].forced == 0 for _, row in pairs)
        metrics[arm] = m
    matched = [(row['reactive'], row['fixed-15']) for _, row in pairs]
    both = [(b, c) for b, c in matched if b.status == c.status == 'completed']
    paired = {'both_completed': len(both),
              'reactive_only': sum(b.status == 'completed' and c.status != 'completed' for b, c in matched),
              'fixed_only': sum(c.status == 'completed' and b.status != 'completed' for b, c in matched),
              'neither': sum(b.status != 'completed' and c.status != 'completed' for b, c in matched),
              'reactive_seconds': sum(b.seconds for b, c in both),
              'fixed_seconds': sum(c.seconds for b, c in both)}
    b, c = metrics['reactive'], metrics['fixed-15']
    gates = {'forced_case_reduction': 100*(b['forced_cases'] - c['forced_cases']) >= 10*n,
             'completion': c['completed'] >= b['completed'],
             'rework': c['rework'] <= b['rework'],
             'capped_elapsed': 100*c['capped_elapsed'] <= 105*b['capped_elapsed']}
    return {'cases': n, 'metrics': metrics, 'paired': paired, 'numeric_gates': gates,
            'numeric_screen_pass': all(gates.values())}


def experiment(emit=None):
    # Input manifest generated before any policy is evaluated.
    frozen = manifest()
    if emit:
        emit('MANIFEST', frozen)
    pairs = []
    for case in cases():
        row = evaluate_case(case)
        pairs.append((case, row))
        if emit:
            emit('ROW', {'case': case.name, 'stratum': case.stratum, 'redo': case.redo,
                         'required_operations': len(case.trace.ticks),
                         'results': [[getattr(row[arm], k) for k in FIELDS] for arm in ARMS]})
    report = summary(pairs)
    report['strata'] = {s: summary([(c,r) for c,r in pairs if c.stratum==s]) for s in STRATA}
    report['redo'] = {str(d): summary([(c,r) for c,r in pairs if c.redo==d]) for d in REDO}
    report['schema'] = 1
    report['arms'] = ARMS
    report['fields'] = FIELDS
    report['manifest_sha256'] = sha256(encode(frozen).encode()).hexdigest()
    report['evaluations'] = len(pairs)*len(ARMS)
    report['fault_gate'] = 'requires separate passing full regression suite'
    if emit:
        emit('REPORT', report)
    return report


if __name__ == '__main__':
    def emit(kind, value):
        # Per-case JSONL; output small individual manifest lines for CI log transport.
        if kind == 'MANIFEST':
            emit('MANIFEST_META', {k:v for k,v in value.items() if k != 'cases'})
            for row in value['cases']:
                emit('INPUT', row)
        elif kind == 'REPORT':
            emit('SUMMARY', {k:v for k,v in value.items() if k not in ('strata','redo')})
            for s,v in value['strata'].items():
                emit('STRATUM', {'name':s, 'summary':v})
            for d,v in value['redo'].items():
                emit('REDO', {'name':d, 'summary':v})
        else:
            print('M6_' + kind + ' ' + encode(value), flush=True)
    experiment(emit)
