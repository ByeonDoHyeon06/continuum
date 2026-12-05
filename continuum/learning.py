"""M2.7b opt-in synthetic learning journal; separate from execution state."""
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction
import re
import sqlite3

from .codec import decode, encode
from .eta import DurationSample, TimingHistory, TimingProfile
from .lifecycle import ContractError, Support
from .shadow import ShadowReport, ShadowStatus
from .store import _private_file, _hash
from .usage import UsageSnapshot, Window, timestamp

APP_ID = 0x434C524E
MAX_TASKS = 4096
MAX_EVENTS = 1024


def opaque(value, length):
    if type(value) is not str or not re.fullmatch('[0-9a-f]{%d}' % length, value):
        raise ContractError('opaque identifier required')


def profile_check(p):
    if (type(p) is not TimingProfile or not re.fullmatch(r'fake:[a-z0-9-]{1,40}',p.scope.provider)
            or p.task_kind not in ('quick','standard','deep','generic','unknown')):
        raise ContractError('synthetic learning profile required')
    for x in (p.scope.account_ref,p.scope.model_ref,p.scope.source,p.config_ref):
        opaque(x,64)


@dataclass(frozen=True, slots=True)
class StoredWindow:
    window_id: str
    unit: str
    measured_at: int
    remaining: str | None
    capacity: str | None
    error: str | None
    reset_at: int | None
    exhausted: bool | None

    def __post_init__(self):
        opaque(self.window_id,32)
        if self.unit not in ('percent','requests','credits','tokens'):
            raise ContractError('unsupported stored unit')
        self.window()

    def window(self):
        def q(v):
            if v is None: return None
            if type(v) is not str or not re.fullmatch(r'[0-9]{1,28}(?:/[0-9]{1,10})?',v):
                raise ContractError('invalid stored quantity')
            try: f=Fraction(v)
            except (ValueError,ZeroDivisionError) as e: raise ContractError('invalid stored quantity') from e
            if str(f)!=v: raise ContractError('noncanonical stored quantity')
            return f
        return Window(self.window_id,self.unit,self.measured_at,q(self.remaining),q(self.capacity),q(self.error),self.reset_at,self.exhausted)

    @classmethod
    def capture(cls,w):
        return cls(w.window_id,w.unit,w.measured_at,*(str(x) if x is not None else None for x in (w.remaining,w.capacity,w.error)),w.reset_at,w.exhausted)


class Kind(str, Enum):
    START='start'
    OBSERVE='observe'
    FORECAST='forecast'
    PAUSE='pause'
    RESUME='resume'
    COMPLETE='complete'
    CENSOR='censor'


@dataclass(frozen=True, slots=True)
class Forecast:
    observation_revision: int
    baseline_fraction: str
    report: ShadowReport
    predictor: str = 'context-eta-v1'
    baseline: str = 'fixed-v1'

    def __post_init__(self):
        timestamp(self.observation_revision)
        if type(self.baseline_fraction) is not str or len(self.baseline_fraction)>24:
            raise ContractError('invalid baseline fraction')
        try: f=Fraction(self.baseline_fraction)
        except (ValueError,TypeError,ZeroDivisionError) as e: raise ContractError('invalid baseline fraction') from e
        if type(self.baseline_fraction) is not str or str(f)!=self.baseline_fraction or not 0<f<=1 or f.denominator>10**9:
            raise ContractError('invalid baseline fraction')
        r=self.report
        reasons={ShadowStatus.COMPARED:('joint-completion-likely','joint-completion-below-threshold'),
                 ShadowStatus.ABSTAINED:('matching-profile-required','observation-unavailable','phase-age-unavailable','inventory-mismatch','window-unavailable','lag-risk-unavailable','insufficient-phase-history','next-operation-risk'),
                 ShadowStatus.ERROR:('advisor-failed',)}
        if (type(r) is not ShadowReport or type(r.status) is not ShadowStatus or r.status not in reasons or r.reason not in reasons[r.status]
                or type(r.schema_version) is not int or r.schema_version!=1 or type(r.would_continue) is not bool
                or r.would_continue!=(r.reason=='joint-completion-likely') or type(r.fits) is not int or type(r.cohort) is not int
                or not 0<=r.fits<=r.cohort<=4096 or self.predictor!='context-eta-v1' or self.baseline!='fixed-v1'):
            raise ContractError('invalid shadow forecast')
        timestamp(r.evaluated_at)


@dataclass(frozen=True, slots=True)
class Record:
    kind: Kind
    at: int
    active_seconds: int
    phase: str = 'unknown'
    received_at: int | None = None
    coverage_complete: bool | None = None
    windows: tuple[StoredWindow,...] = ()
    forecast: Forecast | None = None
    profile_digest: str | None = None

    def __post_init__(self):
        timestamp(self.at); timestamp(self.active_seconds)
        if type(self.kind) is not Kind or self.phase not in ('prepare','implement','verify','unknown'):
            raise ContractError('invalid learning event')
        if self.kind==Kind.OBSERVE:
            opaque(self.profile_digest,64)
            timestamp(self.received_at)
            if (self.received_at>self.at or type(self.coverage_complete) is not bool or type(self.windows) is not tuple
                    or len(self.windows)>64 or any(type(w) is not StoredWindow or w.measured_at>self.received_at for w in self.windows)
                    or len({w.window_id for w in self.windows})!=len(self.windows) or self.forecast is not None):
                raise ContractError('invalid stored observation')
        elif self.received_at is not None or self.coverage_complete is not None or self.windows!=() or self.profile_digest is not None:
            raise ContractError('unexpected observation fields')
        if (self.kind==Kind.FORECAST and type(self.forecast) is not Forecast) or (self.kind!=Kind.FORECAST and self.forecast is not None):
            raise ContractError('invalid forecast fields')
        if self.forecast is not None and self.forecast.report.evaluated_at!=self.at:
            raise ContractError('forecast time mismatch')

    @classmethod
    def observation(cls,profile,snapshot,at,active_seconds,phase='unknown'):
        profile_check(profile)
        if type(snapshot) is not UsageSnapshot or snapshot.scope!=profile.scope or snapshot.support!=Support.MOCKED:
            raise ContractError('synthetic matching observation required')
        return cls(Kind.OBSERVE,at,active_seconds,phase,snapshot.received_at,snapshot.coverage_complete,
                   tuple(StoredWindow.capture(w) for w in snapshot.windows),profile_digest=_hash(encode(profile)))


def validate_sequence(records, profile_digest):
    state='new'; last=None; last_obs=None; last_receipt=None; watermarks={}
    for revision,r in enumerate(records):
        if last is None:
            if r.kind!=Kind.START or r.active_seconds!=0: raise ContractError('invalid start')
            state='active'
        else:
            if r.at<last.at or not 0<=r.active_seconds-last.active_seconds<=r.at-last.at:
                raise ContractError('regressed learning time')
            if state=='paused' and r.active_seconds!=last.active_seconds:
                raise ContractError('paused time is not active time')
            allowed={'active':(Kind.OBSERVE,Kind.FORECAST,Kind.PAUSE,Kind.COMPLETE,Kind.CENSOR),
                     'paused':(Kind.RESUME,Kind.CENSOR)}
            if r.kind not in allowed.get(state,()): raise ContractError('invalid learning transition')
            if r.kind==Kind.OBSERVE:
                if r.profile_digest!=profile_digest: raise ContractError('foreign observation profile')
                if last_receipt is not None and r.received_at<=last_receipt:
                    raise ContractError('regressed observation receipt')
                for w in r.windows:
                    old=watermarks.get(w.window_id)
                    if old is not None and (w.unit!=old.unit or w.measured_at<old.measured_at or w.measured_at==old.measured_at and w!=old):
                        raise ContractError('regressed or conflicting observation')
                    watermarks[w.window_id]=w
                last_receipt=r.received_at; last_obs=revision
            if r.kind==Kind.FORECAST:
                f=r.forecast; link=f.observation_revision
                if link!=last_obs or last.kind!=Kind.OBSERVE or not last.coverage_complete or records[link].at!=r.at or records[link].active_seconds!=r.active_seconds or records[link].phase!=r.phase:
                    raise ContractError('forecast must link adjacent matching observation')
            if r.kind in (Kind.PAUSE,Kind.RESUME,Kind.COMPLETE,Kind.CENSOR):
                state={Kind.PAUSE:'paused',Kind.RESUME:'active',Kind.COMPLETE:'completed',Kind.CENSOR:'censored'}[r.kind]
                last_obs=None
        last=r
    return state


class LearningStore:
    """Explicit local synthetic enrollment, bounded metadata, no runtime control."""
    def __init__(self,path,*,enabled=False):
        if enabled is not True: raise ContractError('learning opt-in required')
        path=_private_file(path)
        self.db=sqlite3.connect(path.as_uri()+'?mode=rw',uri=True,isolation_level=None,timeout=5)
        try:
            self.db.execute('PRAGMA foreign_keys=ON')
            self.db.execute('PRAGMA secure_delete=ON')
            with self.tx():
                app=self.db.execute('PRAGMA application_id').fetchone()[0]; ver=self.db.execute('PRAGMA user_version').fetchone()[0]
                if app==ver==0:
                    if self.db.execute("SELECT 1 FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchone(): raise ContractError('unrelated database')
                    self.db.execute('CREATE TABLE tasks (id TEXT NOT NULL, generation INTEGER NOT NULL, profile TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(id,generation))')
                    self.db.execute('CREATE TABLE records (id TEXT NOT NULL, generation INTEGER NOT NULL, revision INTEGER NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(id,generation,revision), FOREIGN KEY(id,generation) REFERENCES tasks ON DELETE CASCADE)')
                    self.db.execute(f'PRAGMA application_id={APP_ID}'); self.db.execute('PRAGMA user_version=1')
                elif (app,ver)!=(APP_ID,1): raise ContractError('unsupported learning database')
            if self.db.execute('PRAGMA journal_mode=DELETE').fetchone()[0]!='delete': raise ContractError('journal mode unavailable')
            self.db.execute('PRAGMA synchronous=FULL')
            if self.db.execute('PRAGMA quick_check').fetchone()[0]!='ok' or self.db.execute('PRAGMA foreign_key_check').fetchone(): raise ContractError('corrupt learning database')
        except BaseException:
            self.db.close(); raise

    @contextmanager
    def tx(self,write=True):
        self.db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            if self.db.in_transaction: self.db.execute('ROLLBACK')
            raise

    def close(self): self.db.close()

    @staticmethod
    def key(task,generation):
        opaque(task,32); timestamp(generation)
        if not generation: raise ContractError('generation required')
        return task,generation

    def _load(self,key):
        p=self.db.execute('SELECT profile,digest FROM tasks WHERE id=? AND generation=?',key).fetchone()
        if p is None or _hash(p[0])!=p[1]: raise ContractError('missing or corrupt learning task')
        profile=decode(TimingProfile,p[0]); profile_check(profile)
        rows=self.db.execute('SELECT revision,payload,digest FROM records WHERE id=? AND generation=? ORDER BY revision LIMIT ?',(*key,MAX_EVENTS+1)).fetchall()
        if not 1<=len(rows)<=MAX_EVENTS or any(i!=row[0] or _hash(row[1])!=row[2] for i,row in enumerate(rows)): raise ContractError('corrupt learning journal')
        records=tuple(decode(Record,row[1]) for row in rows)
        validate_sequence(records,p[1])
        return profile,records

    def enroll(self,task,generation,profile,at,*,opted_in=False):
        if opted_in is not True: raise ContractError('task learning opt-in required')
        key=self.key(task,generation); profile_check(profile); raw=encode(profile); start=encode(Record(Kind.START,at,0))
        with self.tx():
            if self.db.execute('SELECT COUNT(*) FROM tasks').fetchone()[0]>=MAX_TASKS: raise ContractError('learning task bound reached')
            if self.db.execute('SELECT 1 FROM tasks WHERE id=? AND generation=?',key).fetchone(): raise ContractError('already enrolled')
            self.db.execute('INSERT INTO tasks VALUES (?,?,?,?)',(*key,raw,_hash(raw)))
            self.db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(*key,0,start,_hash(start)))

    def append(self,task,generation,profile,record,*,expected_revision):
        key=self.key(task,generation); profile_check(profile); timestamp(expected_revision)
        if type(record) is not Record: raise ContractError('invalid learning record')
        raw=encode(record)
        with self.tx():
            p,rows=self._load(key)
            if p!=profile or expected_revision!=len(rows)-1: raise ContractError('profile or revision mismatch')
            if len(rows)>=MAX_EVENTS: raise ContractError('learning journal bound reached')
            validate_sequence((*rows,record),_hash(encode(p)))
            self.db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(*key,len(rows),raw,_hash(raw)))
            return len(rows)

    def read(self,task,generation):
        with self.tx(False): return self._load(self.key(task,generation))

    def outcomes(self,task,generation):
        _,rows=self.read(task,generation); result=[]
        for i,r in enumerate(rows):
            if r.kind!=Kind.FORECAST: continue
            boundary=next((x for x in rows[i+1:] if x.kind in (Kind.PAUSE,Kind.CENSOR,Kind.COMPLETE)),None)
            label=('pending' if boundary is None else 'observed-completion' if boundary.kind==Kind.COMPLETE else 'censored')
            result.append((i,label,None if boundary is None else boundary.active_seconds-r.active_seconds))
        return tuple(result)

    def duration_history(self,profile):
        profile_check(profile); h=TimingHistory(profile); samples=[]
        with self.tx(False):
            for key in self.db.execute('SELECT id,generation FROM tasks WHERE profile=? ORDER BY id,generation',(encode(profile),)).fetchall():
                _,rows=self._load(key); last=rows[-1]; state=validate_sequence(rows,_hash(encode(profile)))
                if state in ('paused','completed','censored') and last.active_seconds:
                    samples.append((last.at,DurationSample(f'{key[0]}:{key[1]}',profile,last.active_seconds,state=='completed')))
        for _,sample in sorted(samples,key=lambda x:(x[0],x[1].task_ref))[-h.max_samples:]: h.add(sample)
        return h

    def delete(self,task,generation,*,confirmed=False):
        if confirmed is not True: raise ContractError('explicit deletion required')
        with self.tx(): return self.db.execute('DELETE FROM tasks WHERE id=? AND generation=?',self.key(task,generation)).rowcount

    def purge(self,before,*,confirmed=False):
        if confirmed is not True: raise ContractError('explicit retention purge required')
        timestamp(before)
        with self.tx():
            keys=[]
            for key in self.db.execute('SELECT id,generation FROM tasks').fetchall():
                profile,rows=self._load(key)
                if validate_sequence(rows,_hash(encode(profile))) in ('completed','censored') and rows[-1].at<before: keys.append(key)
            for key in keys: self.db.execute('DELETE FROM tasks WHERE id=? AND generation=?',key)
            return len(keys)
