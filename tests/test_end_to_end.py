"""M4.5 composed multi-cycle offline trial with actual fixture artifacts."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from continuum.baseline import BaselineConfig, evaluate_baseline
from continuum.drain import BoundaryEvent, DrainEpisode, Effect, Operation, Signal
from continuum.eligibility import RetryConfig
from continuum.handoff import NATIVE_SIGNAL
from continuum.host_lifecycle import HostEvent, HostLifecycle, Kind
from continuum.lease import LaunchReceipt, LeaseCoordinator
from continuum.lifecycle import Action, ContractError, ExecutionBinding, RequestContract, State, Support
from continuum.portability import CriterionEvidence, fingerprint
from continuum.quota_recheck import QuotaCoordinator, QuotaPolicy, Rule, rational
from continuum.reconciliation import HostObservation, HostState, history_digest
from continuum.reserve import Decision
from continuum.scheduler import PullScheduler
from continuum.simulation import FakeProvider, SimulationController
from continuum.store import OfflineTaskStore
from continuum.usage import ObservationBuffer, QuotaScope, UsageSnapshot, Window


class EndToEndTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'repo'; self.root.mkdir()
        self.file=self.root/'ledger.jsonl'; self.file.write_bytes(b'')
        self.git('init','-q','-b','main')
        self.git('config','user.name','Fixture'); self.git('config','user.email','fixture@example.invalid')
        self.git('add','.'); self.git('commit','-qm','initial')
        self.path=Path(self.tmp.name)/'state.db'; self.store=OfflineTaskStore(self.path)
        self.addCleanup(lambda:self.store.close())
        self.provider=FakeProvider('fake:codex')
        self.contract=RequestContract('one-request',1,'request','scope',('exact-bytes','all-rows'),1000,4,True,
            sha256(b'Write twelve numbered squares.').hexdigest(),sha256(b'Only ledger.jsonl').hexdigest(),
            'workspace','grant',('read','write'),('code',))
        self.binding=ExecutionBinding(self.provider.name,'account','original-session','workspace','original-config','authority','binding',1,'grant',('read','write'),('code',))
        self.policy=QuotaPolicy(QuotaScope(self.binding.provider,self.binding.account_ref,self.binding.config_fingerprint,'fake:quota'),
            (Rule('short','percent','3','0','2'),Rule('long','requests','3','0','2')),retry=RetryConfig(max_jitter=0))
        self.ctl=SimulationController(self.store)
        self.task=self.ctl.start(self.provider,self.ctl.activate(self.provider,self.contract,self.binding,0,explicit_opt_in=True),1)
        self.commands=[]; self.probes=[]; self.checkpoints=[]
        self.head=self.git('rev-parse','HEAD')

    def git(self,*args):
        return subprocess.check_output(['git','-C',str(self.root),*args],stderr=subprocess.DEVNULL)

    def reopen(self):
        self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        self.ctl=SimulationController(self.store)
        self.assertEqual(self.store.get('one-request',1),self.task)

    def adopt(self,t,state):
        self.assertEqual((t.contract,t.binding,t.ownership_epoch,t.state),(self.contract,self.binding,1,state))
        self.assertEqual(self.store.get('one-request',1),t)
        self.task=t
        return t

    def work(self,start,end):
        self.assertEqual(self.task.state,State.RUNNING)
        rows=self.file.read_bytes().splitlines()
        self.assertEqual(len(rows),start-1)
        with self.file.open('ab') as f:
            for i in range(start,end+1):
                f.write((json.dumps({'n':i,'square':i*i},separators=(',',':'))+'\n').encode())
        self.assertEqual(len(self.file.read_bytes().splitlines()),end)

    def sample(self,now,short=90,long=90,*,reset_short=None,reset_long=None):
        return UsageSnapshot(self.policy.scope,now,Support.MOCKED,True,(
            Window('short','percent',now,short,100,0,reset_short),
            Window('long','requests',now,long,100,0,reset_long)))

    def pause(self,at,due):
        snap=self.sample(at,short=17,reset_short=due)
        buf=ObservationBuffer(self.policy.scope,tuple(r.window_id for r in self.policy.rules))
        buf.ingest(snap)
        self.assertEqual(evaluate_baseline(buf,tuple(r.cost() for r in self.policy.rules),at,
                         BaselineConfig(rational(self.policy.fraction))).decision,Decision.DRAIN)
        t=self.adopt(self.ctl.drain(self.provider,self.task,at).task,State.DRAINING)
        e=DrainEpisode(t,at=at,deadline=at+10,operations=(Operation('ledger-write',Effect.MUTATION),),
                       inventory_complete=True,inventory_receipt='inventory')
        e.accept(BoundaryEvent(e.fence,1,at+1,Signal.SETTLED,'settled','ledger-write'),now=at+1)
        e.accept(BoundaryEvent(e.fence,2,at+2,Signal.QUIESCENT,'boundary'),now=at+2)
        waiting=e.capture(self.ctl,self.provider,t,at+3,root=self.root,allowed_paths=('ledger.jsonl',),due_at=due,
                           native_history_ref='original-history',progress_ref='ledger-progress',next_action_ref='next-row',
                           criteria=tuple(CriterionEvidence(c,'unknown') for c in self.contract.criteria),
                           data_classes=('code',),explicitly_authorized=True)
        self.adopt(waiting,State.WAITING)
        cp=self.store.capture_evidence('one-request',1)
        self.assertEqual(cp.manifest.artifacts[0].worktree_digest,sha256(self.file.read_bytes()).hexdigest())
        self.checkpoints.append(waiting.checkpoint_digest)
        self.assertEqual(len(set(self.checkpoints)),len(self.checkpoints))
        return waiting

    def observation(self,now,active=False):
        t=self.task; evidence=self.store.capture_evidence('one-request',1)
        return HostObservation(fingerprint(t),fingerprint(t.binding),history_digest(evidence),now,
             HostState.ACTIVE if active else HostState.IDLE,True,True,'a'*64,'b'*64 if active else None)

    def begin(self,now):
        due=PullScheduler(self.store).snapshot(now).due
        self.assertEqual(len(due),1)
        q=QuotaCoordinator(self.store).begin(due[0],self.policy,now)
        self.assertIsNotNone(q)
        self.probes.append(q)
        return q

    def resolve(self,q,now,snapshot):
        result=QuotaCoordinator(self.store).resolve(q,now,snapshot=snapshot,observation=self.observation(now),
                           root=self.root,explicitly_authorized=True)
        self.adopt(result.task,State.RESUMING if result.candidate else State.WAITING)
        if result.candidate:
            c=result.candidate
            self.assertEqual((c.continuation.session_id,c.continuation.binding_digest,c.continuation.signal),
                             (self.binding.session_id,fingerprint(self.binding),NATIVE_SIGNAL))
            self.assertEqual(c.resuming_digest,fingerprint(result.task))
            self.commands.append(fingerprint(c))
        return result

    def confirm(self,result,now):
        self.reopen()
        coordinator=LeaseCoordinator(self.store); l=coordinator.current('one-request',1)
        receipt=LaunchReceipt(fingerprint(result.candidate),self.observation(now,active=True))
        t=coordinator.resolve(l,now,receipt=receipt,root=self.root,explicitly_authorized=True).task
        self.adopt(t,State.RUNNING)
        with self.assertRaises(ContractError): coordinator.resolve(l,now,receipt=receipt)
        return t

    def event(self,kind,now,criteria=(),**kw):
        return HostLifecycle(self.store).handle(self.task,HostEvent(fingerprint(self.task),now,kind,'c'*64,criteria),**kw)

    def assert_clean_schedule(self):
        self.assertEqual(PullScheduler(self.store).snapshot(self.task.updated_at).tickets,())
        self.assertIsNone(self.store.pending_wake('one-request',1))
        self.assertIsNone(LeaseCoordinator(self.store).current('one-request',1))
        self.assertIsNone(QuotaCoordinator(self.store).current('one-request',1))

    def first_resume(self):
        self.work(1,3); self.pause(10,30); self.reopen()
        r=self.resolve(self.begin(30),30,self.sample(30))
        self.confirm(r,31)

    def test_three_cycles_complete_exact_original_request(self):
        self.work(1,3); waiting=self.pause(10,30); self.reopen()
        before=self.file.read_bytes(); old=PullScheduler(self.store).snapshot(30).due[0]
        q=self.begin(30)
        self.resolve(q,30,self.sample(30,short=0,long=15,reset_short=40,reset_long=50))
        self.assertEqual(self.store.pending_wake('one-request',1)['due_at'],50)
        self.reopen()
        self.assertIsNone(PullScheduler(self.store).validate(old,50))
        q=self.begin(50); self.assertEqual(q.ordinal,2)
        r=self.resolve(q,50,self.sample(50)); self.confirm(r,51)
        self.assertEqual(self.file.read_bytes(),before)

        self.work(4,6); self.pause(60,80); self.reopen()
        before=self.file.read_bytes(); q=self.begin(80)
        self.adopt(self.event(Kind.SLEEP,81).task,State.WAITING); self.reopen()
        self.assertEqual(PullScheduler(self.store).snapshot(100).excluded[0].reason,'host-unavailable')
        with self.assertRaises(ContractError):
            QuotaCoordinator(self.store).resolve(q,100,snapshot=self.sample(100))
        r=self.event(Kind.ONLINE,100,observation=self.observation(100),authority_current=True,
                     root=self.root,explicitly_authorized=True)
        self.adopt(r.task,State.WAITING)
        q=self.begin(100); self.assertEqual(q.ordinal,2)
        r=self.resolve(q,100,self.sample(100)); self.confirm(r,101)
        self.assertEqual(self.file.read_bytes(),before)

        self.work(7,9); self.pause(110,130); self.reopen()
        before=self.file.read_bytes(); q=self.begin(130); self.reopen()
        self.assertEqual(QuotaCoordinator(self.store).current('one-request',1).pending,q)
        self.adopt(QuotaCoordinator(self.store).expire(q,160).task,State.WAITING)
        self.assertEqual(self.store.pending_wake('one-request',1)['due_at'],170)
        q=self.begin(170); self.assertEqual(q.ordinal,2)
        r=self.resolve(q,170,self.sample(170)); self.confirm(r,171)
        self.assertEqual(self.file.read_bytes(),before)
        self.work(10,12)
        # Independent uninterrupted reference: literal fixture format, no resume code.
        expected=b''.join( ('{"n":%d,"square":%d}\n'%(i,i**2)).encode() for i in range(1,13))
        self.assertEqual(self.file.read_bytes(),expected)
        self.assertEqual([json.loads(row) for row in self.file.read_bytes().splitlines()],
                         [{'n':i,'square':i*i} for i in range(1,13)])
        with self.assertRaises(ContractError): self.event(Kind.COMPLETE,180,('exact-bytes',))
        self.adopt(self.event(Kind.COMPLETE,180,self.contract.criteria).task,State.COMPLETED)
        self.reopen(); self.assert_clean_schedule()
        self.assertEqual(self.task.attempt,4)
        self.assertEqual((len(self.checkpoints),len(self.commands),len(set(self.commands)),len(self.probes)),(3,3,3,6))
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM checkpoints').fetchone()[0],3)
        history=self.store.history('one-request',1)
        actions=[json.loads(row['payload']).get('event',{}).get('action') for row in history]
        self.assertEqual([actions.count(a.value) for a in (Action.CHECKPOINT,Action.DEFER,Action.WAKE,Action.LAUNCHED,Action.COMPLETE)],[3,4,3,3,1])
        self.assertEqual(self.git('rev-parse','HEAD'),self.head)
        self.assertEqual(self.event(Kind.RESTART,181).task,self.task)
        print('M4.5 fixture: cycles=3 probes=6 deferrals=4 candidates=3 rows=12 attempts=4 elapsed_injected_s=179 exact_bytes=true',flush=True)

    def test_later_workspace_drift_blocks(self):
        self.first_resume(); self.work(4,6); self.pause(40,60)
        q=self.begin(60)
        self.file.write_bytes(self.file.read_bytes()+b'external\n')
        before=self.file.read_bytes()
        r=QuotaCoordinator(self.store).resolve(q,60,snapshot=self.sample(60),observation=self.observation(60),
                            root=self.root,explicitly_authorized=True)
        self.adopt(r.task,State.BLOCKED)
        self.assertEqual(r.reason,'workspace-unverified'); self.assertIsNone(r.candidate)
        self.assertEqual(self.file.read_bytes(),before); self.assert_clean_schedule()
        self.assertEqual(len(self.commands),1)

    def test_second_issued_candidate_ambiguity_never_retries(self):
        self.first_resume(); self.work(4,6); self.pause(40,60)
        self.resolve(self.begin(60),60,self.sample(60)); before=self.file.read_bytes()
        self.reopen(); l=LeaseCoordinator(self.store).current('one-request',1)
        r=LeaseCoordinator(self.store).resolve(l,61)
        self.adopt(r.task,State.BLOCKED); self.assertEqual(self.task.attempt,3)
        self.assert_clean_schedule()
        self.assertEqual(self.file.read_bytes(),before)
        with self.assertRaises(ContractError): LeaseCoordinator(self.store).resolve(l,62)
        self.assertEqual(self.event(Kind.RESTART,62).task,self.task)

    def test_later_cancel_invalidates_pending_probe(self):
        self.first_resume(); self.work(4,6); self.pause(40,60)
        q=self.begin(60); before=self.file.read_bytes()
        self.adopt(self.event(Kind.CANCEL,61).task,State.CANCELED); self.reopen()
        with self.assertRaises(ContractError):
            QuotaCoordinator(self.store).resolve(q,62,snapshot=self.sample(62))
        self.assert_clean_schedule(); self.assertEqual(self.file.read_bytes(),before)
        self.assertEqual(self.task.attempt,2); self.assertEqual(len(self.commands),1)


if __name__=='__main__': unittest.main()
