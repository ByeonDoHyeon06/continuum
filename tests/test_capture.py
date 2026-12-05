from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from continuum.capture import capture_workspace, verify_workspace
from continuum.codec import canonical
from continuum.drain import BoundaryEvent, DrainEpisode, Effect, Operation, Signal
from continuum.lifecycle import ContractError, ExecutionBinding, RequestContract, State
from continuum.portability import CriterionEvidence
from continuum.simulation import FakeProvider, SimulationController
from continuum.store import OfflineTaskStore, _hash


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'repo'; self.root.mkdir()
        self.git('init','-q','-b','main'); self.git('config','user.email','fixture@example.invalid'); self.git('config','user.name','Fixture')
        (self.root/'a.py').write_bytes(b'base\n'); (self.root/'delete.txt').write_bytes(b'gone\n'); (self.root/'.gitignore').write_text('.env\n')
        self.git('add','.'); self.git('commit','-qm','fixture')
        self.path=Path(self.tmp.name)/'state.db'; self.store=OfflineTaskStore(self.path); self.addCleanup(lambda:self.store.close())
        self.ctl=SimulationController(self.store); self.provider=FakeProvider('fake:codex')
        c=RequestContract('task',1,'request','scope',('tests','review'),200,4,True,'e'*64,'f'*64,'ws','grant',('read','write'),('code',))
        b=ExecutionBinding(self.provider.name,'account','session','ws','config','auth','binding',1,'grant',('read','write'),('code',))
        self.running=self.ctl.start(self.provider,self.ctl.activate(self.provider,c,b,0,explicit_opt_in=True),1)
        self.task=self.ctl.drain(self.provider,self.running,10).task

    def git(self,*args):
        return subprocess.check_output(['git','-C',str(self.root),*args],stderr=subprocess.DEVNULL)

    def dirty(self):
        (self.root/'a.py').write_bytes(b'staged\n'); self.git('add','a.py')
        (self.root/'a.py').write_bytes(b'worktree\n'); (self.root/'delete.txt').unlink()
        (self.root/'new.bin').write_bytes(b'\x00\xff'); (self.root/'.env').write_text('PRIVATE_SECRET')
        return ('a.py','delete.txt','new.bin')

    def episode(self,ready=True):
        e=DrainEpisode(self.task,at=10,deadline=30,operations=(Operation('tool',Effect.MUTATION),),inventory_complete=True,inventory_receipt='inventory')
        if ready:
            e.accept(BoundaryEvent(e.fence,1,11,Signal.SETTLED,'settled','tool'),now=12)
            e.accept(BoundaryEvent(e.fence,2,13,Signal.QUIESCENT,'boundary'),now=14)
        return e

    def capture(self,e,paths=(),**kw):
        args=dict(root=self.root,allowed_paths=paths,due_at=100,native_history_ref='native-ref',progress_ref='progress',next_action_ref='next',criteria=(CriterionEvidence('tests','passed','test-receipt'),CriterionEvidence('review','unknown')),data_classes=('code',),explicitly_authorized=True)
        args.update(kw); return e.capture(self.ctl,self.provider,self.task,15,**args)

    def test_manifest_actual_index_worktree_deleted_untracked(self):
        paths=self.dirty(); before=self.git('status','--porcelain=v1','-z'); head=self.git('rev-parse','HEAD')
        m=capture_workspace(self.root,paths,explicitly_authorized=True); a,d,u=m.artifacts
        self.assertEqual((a.status,d.status,u.status),('MM',' D','??'))
        self.assertEqual(a.index_digest,sha256(b'staged\n').hexdigest()); self.assertEqual(a.worktree_digest,sha256(b'worktree\n').hexdigest())
        self.assertIsNone(d.worktree_digest); self.assertIsNone(u.index_digest); self.assertEqual(u.worktree_digest,sha256(b'\x00\xff').hexdigest())
        self.assertEqual((self.git('status','--porcelain=v1','-z'),self.git('rev-parse','HEAD')),(before,head))
        self.assertNotIn('PRIVATE_SECRET',str(m)); self.assertEqual(m,capture_workspace(self.root,paths,explicitly_authorized=True))

    def test_durable_capture_reopen_and_verify(self):
        paths=self.dirty(); t=self.capture(self.episode(),paths)
        self.assertEqual((t.state,t.contract,t.binding),(State.WAITING,self.task.contract,self.task.binding))
        ev=self.store.capture_evidence('task',1); self.assertEqual(ev.source,self.task); self.assertEqual(ev.native_history_ref,'native-ref')
        self.assertEqual(ev.checkpoint().receipt_refs,('inventory','settled','boundary'))
        self.assertEqual([x.status for x in ev.criteria],['passed','unknown'])
        self.store.close(); self.store=OfflineTaskStore(self.path,existing_only=True)
        self.assertEqual(self.store.get('task',1),t); self.assertEqual(self.store.capture_evidence('task',1),ev)
        self.assertTrue(verify_workspace(ev,self.root,explicitly_authorized=True)); self.assertIsNotNone(self.store.pending_wake('task',1))
        (self.root/'a.py').write_bytes(b'different\n')
        with self.assertRaises(ContractError): verify_workspace(ev,self.root,explicitly_authorized=True)

    def test_atomic_failure_rolls_back_capture_checkpoint_wake(self):
        e=self.episode()
        with patch.object(self.store,'_journal',side_effect=RuntimeError('injected')):
            with self.assertRaises(RuntimeError): self.capture(e)
        self.assertEqual(self.store.get('task',1),self.task); self.assertIsNone(self.store.pending_wake('task',1))
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM checkpoints').fetchone()[0],0)
        self.assertEqual(self.capture(e).state,State.WAITING)

    def test_modified_journal_detected_even_with_recomputed_row_digest(self):
        t=self.capture(self.episode()); row=self.store.db.execute('SELECT payload FROM journal WHERE revision=?',(t.revision,)).fetchone()
        value=json.loads(row[0]); value['capture']['native_history_ref']='changed'; raw=canonical(value)
        self.store.db.execute('UPDATE journal SET payload=?,payload_digest=? WHERE revision=?',(raw,_hash(raw),t.revision))
        with self.assertRaises(ContractError): self.store.get('task',1)

    def test_allowlist_permissions_and_secret_exclusion(self):
        paths=self.dirty()
        for args,flag in ((paths,False),(paths[:-1],True),(paths+('.env',),True),(paths+('../outside',),True),(paths+('missing',),True)):
            with self.subTest(args=args,flag=flag),self.assertRaises(ContractError): capture_workspace(self.root,args,explicitly_authorized=flag)
        self.assertEqual(self.store.get('task',1),self.task)

    def test_symlink_and_hardlink_blocked(self):
        outside=Path(self.tmp.name)/'outside'; outside.write_text('sensitive')
        (self.root/'link').symlink_to(outside)
        with self.assertRaises(ContractError): capture_workspace(self.root,('link',),explicitly_authorized=True)
        (self.root/'link').unlink(); (self.root/'link').hardlink_to(outside)
        with self.assertRaises(ContractError): capture_workspace(self.root,('link',),explicitly_authorized=True)

    def test_assume_unchanged_and_skip_worktree_rejected(self):
        for flag,undo in (('--assume-unchanged','--no-assume-unchanged'),('--skip-worktree','--no-skip-worktree')):
            self.git('update-index',flag,'a.py')
            with self.assertRaises(ContractError): capture_workspace(self.root,(),explicitly_authorized=True)
            self.git('update-index',undo,'a.py')

    def test_staged_deletion_and_mode(self):
        self.git('rm','delete.txt'); (self.root/'a.py').chmod(0o755); self.git('add','a.py')
        m=capture_workspace(self.root,('delete.txt','a.py'),explicitly_authorized=True)
        self.assertEqual(m.artifacts[0].index_mode,'100755'); self.assertIsNone(m.artifacts[1].index_oid)
        self.assertIsNone(m.artifacts[1].worktree_digest)

    def test_unsafe_boundary_or_changed_criteria_rejected(self):
        with self.assertRaises(ContractError): self.capture(self.episode(False))
        e=self.episode()
        with self.assertRaises(ContractError): self.capture(e,criteria=(CriterionEvidence('tests','unknown'),))
        with self.assertRaises(ContractError): self.capture(e,data_classes=('secret',))
        self.assertEqual(self.store.get('task',1),self.task); self.assertIsNone(self.store.pending_wake('task',1))

    def test_legacy_checkpoint_remains_distinct(self):
        r=self.ctl.checkpoint(self.provider,self.task,15,due_at=100)
        self.assertEqual(r.task.state,State.WAITING)
        with self.assertRaises(ContractError): self.store.capture_evidence('task',1)

    def test_stale_revision_and_deadline(self):
        e=self.episode(); e.expire(30)
        with self.assertRaises(ContractError): self.capture(e)
        e=self.episode(); self.capture(e)
        with self.assertRaises(ContractError): self.capture(e)


if __name__=='__main__': unittest.main()
