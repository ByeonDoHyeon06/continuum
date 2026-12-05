"""Fresh M2.6b phase-labelled synthetic archive and matched first-stop replay."""
from collections import Counter
from random import Random

from .calibration import metrics, qualifies
from .context_eta import PhaseHistory, PhaseRecord, advise
from .eta import TimingProfile
from .eta_experiment import SCOPE
from .replay import Limit, Tick, Trace, run

ARCHIVE_SEED = 20261210
TEST_SEEDS = (20261211,20261212)
INVENTORY = (('short','percent'),('long','requests'))
PHASES = ('prepare','implement','verify')


def cases(seed,count,*,shift=False):
    rng = Random(seed)
    for i in range(count):
        kind = ('quick','standard','deep')[i%3]
        scale = 1+i%3
        lengths = (rng.randint(1,3),rng.randint(2*scale,5*scale),rng.randint(2,4)+(2 if shift else 0))
        signals, ticks = [], []
        for phase,length in zip(PHASES,lengths):
            for j in range(length):
                base = rng.randint(1,3) if phase=='verify' else rng.randint(2,7)
                c = base + (rng.randint(8,20) if rng.randrange(18 if phase=='verify' else 12)==0 else 0)
                external = (rng.randint(3,12) if rng.randrange(12)==0 else 0,rng.randint(15,60) if rng.randrange(12)==0 else 0)
                ticks.append(Tick((c,c*8),(max(1,c+rng.randint(-2,2)),max(1,c*8+rng.randint(-8,8))),external,lag=i%3,missing=rng.randrange(100)==0,drop=rng.randrange(40)==0))
                signals.append((phase,j*10))  # current phase event, never total phase length
        limits=(Limit('short','percent',100,rng.randint(30,100),rng.randint(15,40),3),Limit('long','requests',1000,rng.randint(300,1000),rng.randint(20,60),20))
        yield kind, Trace(f'{seed}-{i}',limits,tuple(ticks),poll_every=1+i%2,error=i%2),tuple(signals)


def archives():
    result={k:PhaseHistory(TimingProfile(SCOPE,k,'phase-fixture'),INVENTORY,10) for k in ('quick','standard','deep')}
    rng=Random(ARCHIVE_SEED+100)
    for kind,t,signals in cases(ARCHIVE_SEED,900):
        # Independent synthetic censoring; actual observational bias remains unvalidated.
        stop=len(t.ticks) if rng.randrange(10) else rng.randint(1,len(t.ticks)-1)
        for i,(phase,age) in enumerate(signals[:stop]):
            if age: continue
            exit_at=next((j for j in range(i+1,len(signals)) if signals[j][0]!=phase),len(signals))
            steps=tuple((tuple(a+b for a,b in zip(x.work,x.external)),x.estimate) for x in t.ticks[i:stop])
            result[kind].add(PhaseRecord(t.name,phase,min(exit_at,stop)-i,exit_at<=stop,stop==len(t.ticks),steps))
    return result


def compare(cases_,histories):
    cases_=tuple(cases_); traces=tuple(t for _,t,_ in cases_)
    reactive=tuple(run(t,'reactive') for t in traces)
    results={p:metrics(traces,reactive if p=='reactive' else (run(t,p) for t in traces),reactive) for p in ('reactive','fixed-5','fixed-10','fixed-15','adaptive')}
    reasons=Counter()
    def one(kind,t,signals):
        h=histories[kind]
        def advisor(b,c,now):
            phase,age=signals[now//t.interval]
            result=advise(b,c,now,history=h,phase=phase,phase_elapsed=age,task_ref=t.name)
            reasons[result.reason]+=1
            return result.allow
        return run(t,'eta-experiment',completion_advisor=advisor)
    results['context-eta']=metrics(traces,(one(*row) for row in cases_),reactive)
    return {'metrics':results,'advice_reasons':dict(sorted(reasons.items())), 'gate':qualifies(results['context-eta'],results['fixed-15'])}


def experiment():
    h=archives()
    return {'archive_seed':ARCHIVE_SEED,'archive_tasks':900,'archive_phase_records':sum(len(x._records) for x in h.values()),'test_count_per_suite':240,
            'matched':compare(cases(TEST_SEEDS[0],240),h),'shifted':compare(cases(TEST_SEEDS[1],240,shift=True),h),'test_seeds':TEST_SEEDS}


if __name__=='__main__':
    import json
    print(json.dumps(experiment(),indent=2))
