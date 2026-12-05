"""M3.5: terminate only disposable test subprocesses at known boundaries."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import unittest

import test_capture
from continuum.capture import verify_workspace
from continuum.drain import BoundaryEvent, DrainEpisode, Effect, Operation, Signal
from continuum.lifecycle import Action, ContractError, State
from continuum.portability import CriterionEvidence, fingerprint
from continuum.reconciliation import HostObservation, HostState, history_digest
from continuum.simulation import FakeProvider, SimulationController
from continuum.store import OfflineTaskStore

ROOT = Path(__file__).resolve().parents[1]
PATHS = ('a.py','delete.txt','new.bin')


def observation(store, task, now, active=False):
    e=store.capture_evidence(task.contract.task_id,task.contract.generation)
    return HostObservation(fingerprint(task),fingerprint(task.binding),history_digest(e),now,
                           HostState.ACTIVE if active else HostState.IDLE,True,True,'a'*64,
                           'b'*64 if active else None)


def capture(store, task, root):
    ctl=SimulationController(store); provider=FakeProvider('fake:codex')
    episode=DrainEpisode(task,at=10,deadline=30,operations=(Operation('tool',Effect.MUTATION),),
                         inventory_complete=True,inventory_receipt='inventory')
    episode.accept(BoundaryEvent(episode.fence,1,11,Signal.SETTLED,'settled','tool'),now=12)
    episode.accept(BoundaryEvent(episode.fence,2,13,Signal.QUIESCENT,'boundary'),now=14)
    return episode.capture(ctl,provider,task,15,root=root,allowed_paths=PATHS,due_at=100,
                           native_history_ref='native-ref',progress_ref='progress',next_action_ref='next',
                           criteria=(CriterionEvidence('tests','passed','test-receipt'),CriterionEvidence('review','unknown')),
                           data_classes=('code',),explicitly_authorized=True)


def child(path, root, operation, stage, expected_revision, slot=''):
    store=OfflineTaskStore(path,existing_only=True)
    try:
        task=store.get('task',1)
        if task.revision != int(expected_revision):
            raise AssertionError('unexpected initial revision')
        if stage=='race':
            gate=Path(path).parent
            (gate/('ready-'+slot)).touch()
            deadline=time.monotonic()+15
            while not (gate/'go').exists():
                if time.monotonic()>=deadline:
                    raise TimeoutError('race barrier')
                time.sleep(.01)
        if stage=='before':
            original=store._journal
            def terminate(*args,**kwargs):
                original(*args,**kwargs)
                print('fault:journal-written-before-commit',flush=True)
                os.kill(os.getpid(),signal.SIGKILL)
            store._journal=terminate
        if operation=='capture':
            capture(store,task,root)
        elif operation in ('wake','launch'):
            now=100 if operation=='wake' else 101
            o=observation(store,task,now,active=operation=='launch')
            try:
                result=store.reconcile(task,now,observation=o,root=root,
                                       explicitly_authorized=True,quota_ready=True)
            except ContractError as e:
                if stage=='race' and str(e)=='stale recovery snapshot':
                    print('race:stale',flush=True)
                    return
                raise
            expected=Action.WAKE if operation=='wake' else Action.LAUNCHED
            if result.action!=expected:
                raise AssertionError('unexpected transition: '+result.reason)
        else:
            raise AssertionError('unknown test operation')
        if stage=='after':
            print('fault:committed',flush=True)
            os.kill(os.getpid(),signal.SIGKILL)
        elif stage=='race':
            print('race:committed',flush=True)
        else:
            raise AssertionError('fault hook was not reached')
    finally:
        store.close()


@unittest.skipUnless(os.name=='posix' and hasattr(signal,'SIGKILL'),'requires POSIX process signals')
class FaultInjectionTests(unittest.TestCase):
    setUp=test_capture.CaptureTests.setUp
    git=test_capture.CaptureTests.git
    dirty=test_capture.CaptureTests.dirty

    def workspace(self):
        return (self.git('rev-parse','HEAD'),self.git('status','--porcelain=v1','-z'),
                (self.root/'a.py').read_bytes(),(self.root/'new.bin').read_bytes(),
                (self.root/'.env').read_bytes(),(self.root/'delete.txt').exists())

    def command(self,t,operation,stage,slot=''):
        return [sys.executable,str(Path(__file__).resolve()),'--child',str(self.path),str(self.root),
                operation,stage,str(t.revision),slot]

    def env(self):
        return dict(os.environ,PYTHONPATH=str(ROOT))

    def reopen(self):
        self.store=OfflineTaskStore(self.path,existing_only=True)
        self.ctl=SimulationController(self.store)

    def crash(self,t,operation,stage):
        before=self.workspace()
        self.store.close()
        try:
            p=subprocess.run(self.command(t,operation,stage),cwd=ROOT,env=self.env(),
                             capture_output=True,timeout=30)
        finally:
            self.reopen()
        self.assertEqual(p.returncode,-signal.SIGKILL,p.stderr.decode(errors='replace'))
        marker=b'fault:journal-written-before-commit' if stage=='before' else b'fault:committed'
        self.assertEqual(p.stdout.strip(),marker)
        self.assertEqual(self.workspace(),before)
        current=self.store.get('task',1)
        self.assertEqual((current.contract,current.binding),(t.contract,t.binding))
        self.assertEqual(self.store.db.execute('PRAGMA quick_check').fetchone()[0],'ok')
        return current

    def waiting(self):
        self.dirty()
        return capture(self.store,self.task,self.root)

    def wake(self,t,quota=True):
        return self.store.reconcile(t,100,observation=observation(self.store,t,100),root=self.root,
                                    explicitly_authorized=True,quota_ready=quota)

    def check_waiting(self,t):
        self.assertEqual(t.state,State.WAITING)
        self.assertEqual(self.store.pending_wake('task',1)['revision'],t.revision)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM checkpoints').fetchone()[0],1)
        e=self.store.capture_evidence('task',1)
        self.assertTrue(verify_workspace(e,self.root,explicitly_authorized=True))
        self.assertEqual(len(self.store.history('task',1)),t.revision+1)

    def check_blocked(self,r):
        self.assertEqual((r.task.state,r.action),(State.BLOCKED,Action.BLOCK))
        self.assertIsNone(self.store.pending_wake('task',1))

    def test_capture_killed_before_commit(self):
        self.dirty(); before=self.store.history('task',1)
        t=self.crash(self.task,'capture','before')
        self.assertEqual(t,self.task)
        self.assertEqual(self.store.history('task',1),before)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM checkpoints').fetchone()[0],0)
        self.assertIsNone(self.store.pending_wake('task',1))
        self.check_blocked(self.store.reconcile(t,20))

    def test_capture_killed_after_commit(self):
        self.dirty(); t=self.crash(self.task,'capture','after')
        self.assertEqual(t.revision,self.task.revision+1)
        self.check_waiting(t)

    def test_wake_killed_before_commit(self):
        t=self.waiting(); before=self.store.pending_wake('task',1); history=self.store.history('task',1)
        self.assertEqual(self.crash(t,'wake','before'),t)
        self.assertEqual(self.store.pending_wake('task',1),before)
        self.assertEqual(self.store.history('task',1),history)
        self.assertEqual(self.wake(t).task.attempt,t.attempt+1)

    def test_wake_killed_after_commit_ambiguous_launch_blocks(self):
        t=self.waiting(); a=self.crash(t,'wake','after')
        self.assertEqual((a.state,a.revision,a.attempt),(State.RESUMING,t.revision+1,t.attempt+1))
        self.assertIsNone(self.store.pending_wake('task',1))
        r=self.store.reconcile(a,101)
        self.check_blocked(r); self.assertEqual(r.task.attempt,a.attempt)
        self.assertEqual(self.store.reconcile(r.task,102).task,r.task)

    def test_launch_confirmation_killed_before_commit(self):
        t=self.waiting(); a=self.wake(t).task; history=self.store.history('task',1)
        self.assertEqual(self.crash(a,'launch','before'),a)
        self.assertEqual(self.store.history('task',1),history)
        self.assertIsNone(self.store.pending_wake('task',1))
        o=observation(self.store,a,102,active=True)
        r=self.store.reconcile(a,102,observation=o,root=self.root,explicitly_authorized=True)
        self.assertEqual((r.task.state,r.task.attempt),(State.RUNNING,a.attempt))

    def test_launch_confirmation_killed_after_commit(self):
        t=self.waiting(); a=self.wake(t).task; b=self.crash(a,'launch','after')
        self.assertEqual((b.state,b.revision,b.attempt),(State.RUNNING,a.revision+1,a.attempt))
        self.assertIsNone(self.store.pending_wake('task',1))
        self.check_blocked(self.store.reconcile(b,102))

    def test_two_processes_compete_for_one_wake(self):
        t=self.waiting(); before=self.workspace(); self.store.close()
        children=[]
        gate=self.path.parent
        try:
            for slot in ('a','b'):
                children.append(subprocess.Popen(self.command(t,'wake','race',slot),cwd=ROOT,
                                                env=self.env(),stdout=subprocess.PIPE,stderr=subprocess.PIPE))
            deadline=time.monotonic()+15
            while not all((gate/('ready-'+s)).exists() for s in ('a','b')):
                if any(p.poll() is not None for p in children) or time.monotonic()>=deadline:
                    self.fail('race contenders did not reach barrier')
                time.sleep(.01)
            (gate/'go').touch()
            results=[]
            for p in children:
                out,err=p.communicate(timeout=30)
                self.assertEqual(p.returncode,0,err.decode(errors='replace'))
                results.append(out.strip())
            self.assertCountEqual(results,[b'race:committed',b'race:stale'])
        finally:
            for p in children:
                if p.poll() is None: p.kill()
                p.communicate(timeout=5)
            self.reopen()
        a=self.store.get('task',1)
        self.assertEqual((a.state,a.revision,a.attempt),(State.RESUMING,t.revision+1,t.attempt+1))
        self.assertIsNone(self.store.pending_wake('task',1))
        self.assertEqual(self.workspace(),before)

    def test_cancellation_fences_stale_candidate(self):
        t=self.waiting(); o=observation(self.store,t,100)
        other=OfflineTaskStore(self.path,existing_only=True)
        try:
            canceled=SimulationController(other).stop(t,99,action=Action.CANCEL)
            with self.assertRaises(ContractError):
                self.store.reconcile(t,100,observation=o,root=self.root,
                                     explicitly_authorized=True,quota_ready=True)
            self.assertEqual(self.store.get('task',1),canceled)
            self.assertIsNone(self.store.pending_wake('task',1))
        finally:
            other.close()

    def test_quota_surprise_before_and_after_wake(self):
        t=self.waiting(); before=self.store.pending_wake('task',1)
        for quota in (False,None):
            self.assertEqual(self.wake(t,quota).task,t)
            self.assertEqual(self.store.pending_wake('task',1),before)
        a=self.wake(t).task
        # No authenticated negative-launch evidence exists: do not retry.
        r=self.store.reconcile(a,101,observation=observation(self.store,a,101),
                               root=self.root,explicitly_authorized=True,quota_ready=False)
        self.check_blocked(r); self.assertEqual(r.task.attempt,a.attempt)

    def test_capture_and_reconciliation_cost_sample(self):
        self.dirty()
        start=time.perf_counter_ns(); t=capture(self.store,self.task,self.root)
        capture_ms=(time.perf_counter_ns()-start)/1e6
        start=time.perf_counter_ns(); r=self.wake(t)
        recheck_ms=(time.perf_counter_ns()-start)/1e6
        self.assertEqual(r.action,Action.WAKE)
        print(f'M3.5 fixture capture_ms={capture_ms:.3f} recheck_ms={recheck_ms:.3f}',flush=True)


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--child':
        child(*sys.argv[2:])
    else:
        unittest.main()
