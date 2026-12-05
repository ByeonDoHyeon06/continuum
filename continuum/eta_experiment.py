"""M2.6a held-out, synthetic task-class experiment; no real user data."""
from collections import Counter
from random import Random

from .calibration import metrics, qualifies
from .eta import DurationSample, TimingHistory, TimingProfile, completion_advice
from .replay import Limit, Tick, Trace, generated, run
from .usage import QuotaScope

SCOPE = QuotaScope('fake:replay','account','model','trace')
CLASSES = {'quick':(4,10),'standard':(11,23),'deep':(24,45),'generic':(5,35)}
ARCHIVE_SEED = 20261207
TEST_SEED = 20261208
GENERIC_SEED = 20261209


def archives(seed=ARCHIVE_SEED):
    rng = Random(seed)
    result = {}
    for kind,(lo,hi) in CLASSES.items():
        profile = TimingProfile(SCOPE,kind,'fixture-config')
        history = TimingHistory(profile)
        for i in range(240):
            duration = rng.randint(lo,hi)*10
            complete = rng.randrange(5) != 0
            observed = duration if complete else rng.randrange(1,duration//10)*10
            history.add(DurationSample(f'archive-{i}',profile,observed,complete))
        result[kind] = history
    return result


def typed_cases(seed=TEST_SEED,count=240):
    rng = Random(seed)
    kinds = tuple(k for k in CLASSES if k != 'generic')
    for i in range(count):
        kind = kinds[i % len(kinds)]  # label is assigned BEFORE sampling duration
        lo,hi = CLASSES[kind]
        limits = (Limit('short','percent',100,rng.randint(40,100),rng.randint(12,40),3),
                  Limit('long','requests',1000,rng.randint(350,1000),rng.randint(20,60),20))
        steps = []
        for _ in range(rng.randint(lo,hi)):
            c = rng.randint(2,8)+(rng.randint(8,24) if rng.randrange(12)==0 else 0)
            steps.append(Tick((c,c*8),(max(1,c+rng.randint(-2,2)),max(1,c*8+rng.randint(-12,12))),
                              (rng.randint(5,18) if rng.randrange(10)==0 else 0,rng.randint(20,80) if rng.randrange(10)==0 else 0),
                              lag=i%3,missing=rng.randrange(80)==0,drop=rng.randrange(30)==0))
        yield kind,Trace(f'eta-{i:03}',limits,tuple(steps),poll_every=1+i%2,error=i%2)


def compare_cases(cases,histories):
    cases=tuple(cases)
    traces=tuple(t for _,t in cases)
    reactive=tuple(run(t,'reactive') for t in traces)
    results={p:metrics(traces,reactive if p=='reactive' else (run(t,p) for t in traces),reactive)
             for p in ('reactive','fixed-5','fixed-10','fixed-15','adaptive')}
    reasons=Counter()
    def experiment_case(kind,t):
        h=histories[kind]
        def advisor(buffer,costs,now):
            answer=completion_advice(buffer,costs,now,history=h,profile=h.profile,elapsed=now,task_ref=t.name)
            reasons[answer.reason]+=1
            return answer.allow
        return run(t,'eta-experiment',completion_advisor=advisor)
    results['eta-experiment']=metrics(traces,(experiment_case(k,t) for k,t in cases),reactive)
    return {'metrics':results,'override_decisions':reasons['historical-completion-likely'],'advice_reasons':dict(sorted(reasons.items())),
            'gate':qualifies(results['eta-experiment'],results['fixed-15'])}


def forecast_diagnostic(cases,histories):
    """Descriptive calibration at a fixed 30s landmark, 60s forecast horizon.

    Truth is accessed only here, after decisions; not given to the policy.
    """
    result={}
    for kind,h in histories.items():
        if kind == 'generic':
            continue
        durations=[len(t.ticks)*t.interval for k,t in cases if k==kind and len(t.ticks)*t.interval>30]
        f=h.estimate(h.profile,30,60)
        result[kind]={'archive_at_risk':f.samples,'lower':str(f.lower),'upper':str(f.upper),
                      'heldout_at_risk':len(durations),'heldout_completed_within_horizon':sum(t<=90 for t in durations)}
    return result


def experiment():
    histories=archives()
    typed=tuple(typed_cases())
    return {'schema_version':1,'archive_seed':ARCHIVE_SEED,'test_seed':TEST_SEED,
            'generic_seed':GENERIC_SEED,'archive_samples':960,'typed_count':240,'generic_count':240,
            'typed':compare_cases(typed,histories),'forecast_diagnostic':forecast_diagnostic(typed,histories),
            'generic':compare_cases((('generic',t) for t in generated(GENERIC_SEED,240)),histories)}


if __name__=='__main__':
    import json
    print(json.dumps(experiment(),indent=2))
