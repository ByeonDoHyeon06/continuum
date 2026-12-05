"""Frozen M6.1 synthetic input panel; no policy runs or live provider I/O."""
from dataclasses import dataclass, asdict
from hashlib import sha256
import json
from random import Random

from continuum.multicycle import WallTick
from continuum.replay import Limit, Tick, Trace

SCHEMA = 1
SEEDS = tuple(range(20261260, 20261272))
STRATA = ('short-clear', 'long-steady', 'burst', 'delayed', 'shared',
          'overlap', 'missing', 'near-finish')
REDO = (0, 2, 5)
ARMS = ('manual-reactive', 'reactive', 'native-zero-loss', 'fixed-15', 'adaptive')
WALL_TICKS = 400
MAX_CYCLES = 24
MANUAL_DELAY = 6


@dataclass(frozen=True, slots=True)
class Case:
    name: str
    stratum: str
    seed: int
    redo: int
    trace: Trace
    wall: tuple[WallTick, ...]
    signals: tuple[tuple[str, int], ...]


def inputs(stratum, seed):
    """Construct equal exogenous inputs per matched arm; wall load is independent of cursor."""
    if stratum not in STRATA or seed not in SEEDS:
        raise ValueError('outside frozen panel')
    rng = Random(seed * 100 + STRATA.index(stratum))
    count = 5 if stratum == 'short-clear' else rng.randint(18, 34)
    if stratum == 'near-finish':
        count = 2
    short = Limit('short', 'percent', 100, 100, 20, 3)
    long = Limit('long', 'requests', 1000, 1000, 50, 20)
    if stratum == 'overlap':
        short = Limit('short', 'percent', 100, 40, 8, 3)
        long = Limit('long', 'requests', 1000, 180, 19, 20)
    if stratum == 'near-finish':
        short = Limit('short', 'percent', 100, 12, 20, 3)
    steps = []
    signals = []
    for i in range(count):
        c = rng.randint(2, 6)
        if stratum == 'burst' and i == count // 2:
            c += 40
        if stratum == 'near-finish':
            c = 3
        e = c if stratum in ('short-clear', 'near-finish') else max(1, c + rng.randint(-3, 2))
        if stratum == 'burst' and i == count // 2:
            e = 5
        steps.append(Tick((c, c * 8), (e, e * 8), (0, 0),
                          lag=2 if stratum == 'delayed' else 0))
        phase = 'verify' if i >= count - 2 else 'implement'
        signals.append((phase, 0 if phase == 'verify' else i))
    wall = []
    for i in range(WALL_TICKS):
        external = (0, 0)
        if stratum == 'shared' and i % 5 == 4:
            external = (rng.randint(10, 25), rng.randint(50, 120))
        missing = stratum == 'missing' and i in (3, 4, 5, 24)
        drop = stratum == 'missing' and i in (6, 7, 8, 25)
        wall.append(WallTick(external, drop=drop, missing=missing))
    trace = Trace(f'{stratum}-{seed}', (short, long), tuple(steps), interval=10,
                  poll_every=1, max_age=30, error=0)
    return trace, tuple(wall), tuple(signals)


def cases():
    for stratum in STRATA:
        for seed in SEEDS:
            trace, wall, signals = inputs(stratum, seed)
            for redo in REDO:
                yield Case(f'{trace.name}-redo{redo}', stratum, seed, redo, trace, wall, signals)


def manifest():
    rows = []
    for case in cases():
        raw = json.dumps(asdict(case), sort_keys=True, separators=(',', ':')).encode()
        rows.append({'case': case.name, 'sha256': sha256(raw).hexdigest()})
    return {'schema': SCHEMA, 'kind': 'synthetic-inputs-only',
            'seeds': SEEDS, 'strata': STRATA, 'redo': REDO, 'arms': ARMS,
            'wall_ticks': WALL_TICKS, 'max_cycles': MAX_CYCLES,
            'manual_delay_ticks': MANUAL_DELAY, 'cases': rows}


if __name__ == '__main__':
    print(json.dumps(manifest(), indent=2))
