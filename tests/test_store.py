from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest

from continuum.codec import decode, encode, MAX_BYTES
from continuum.lifecycle import Action, ContractError, Event, ExecutionBinding, RequestContract, State, Task
from continuum.portability import CriterionEvidence, PortableCheckpoint, TransferIntent, fingerprint
from continuum.store import OfflineTaskStore


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'task.db'
        self.store = OfflineTaskStore(self.path)
        self.addCleanup(lambda: self.store.close())
        self.c = RequestContract('t',1,'request','scope',('test',),100,4,True,'a'*64,'b'*64,'ws','grant1',('read','write'),('code',))
        self.src = ExecutionBinding('codex','acct1','s1','ws','config1','authority1','b1',1,'grant1',('read','write'),('code',))
        self.dst = ExecutionBinding('claude','acct2','s2','ws','config2','authority2','b2',2,'grant2',('read',),('code',))
        self.t = self.store.register(self.c,self.src,1)

    def reopen(self):
        self.store.close()
        self.store = OfflineTaskStore(self.path)

    def event(self,t,action,**kw):
        values=dict(task_id=t.contract.task_id,generation=t.contract.generation,revision=t.revision,attempt=t.attempt,action=action,at=t.updated_at+1,binding=t.binding,binding_id=t.binding.binding_id if t.binding else None,ownership_epoch=t.ownership_epoch)
        values.update(kw)
        return Event(**values)

    def running(self):
        return self.store.apply(self.event(self.t,Action.START))

    def draining(self):
        return self.store.apply(self.event(self.running(),Action.DRAIN))

    def checkpoint(self,t,cpid='cp'):
        return PortableCheckpoint(cpid,t.contract.task_id,t.contract.generation,t.contract.request_digest,t.contract.scope_digest,t.binding.binding_id,t.ownership_epoch,'manifest','c'*64,t.updated_at+1,(CriterionEvidence('test','unknown'),),'progress','next',(),(),(),('code',))

    def wait(self,t=None,cpid='cp',wake='w1',due=10):
        t=t or self.draining()
        cp=self.checkpoint(t,cpid)
        t=self.store.apply(self.event(t,Action.CHECKPOINT,checkpoint_ref=cpid,checkpoint_digest=fingerprint(cp),wake_ref=wake),checkpoint=cp,due_at=due)
        return t,cp

    def intent(self,t,cp,tid='transfer1',approval='grant2',provider='claude',account='acct2',config='config2',authority='authority2'):
        return TransferIntent(tid,'t',1,t.binding.binding_id,t.ownership_epoch,t.revision,t.attempt,fingerprint(cp),provider,account,'ws',config,authority,approval,('read',),('code',),90)

    def prepare(self,intent,at=5):
        return self.store.prepare(intent,at,source_quiescence_ref='stop',native_stop_ref='native',workspace_verified_ref='workspace')

    def bind(self,p,dst=None,at=6):
        return self.store.bind('t',1,p.last_transfer_ref,p.revision,dst or self.dst,at,session_receipt_ref='session',artifact_verified_ref='artifact',quota_ready=True)

    def test_strict_codec(self):
        self.assertEqual(decode(Task,encode(self.t)),self.t)
        e=self.event(self.t,Action.START)
        self.assertEqual(decode(Event,encode(e)),e)
        raw=json.loads(encode(e))
        for changes in ({'revision':True},{'quota_ready':1},{'unknown':1},{'action':'bogus'},{'at':2**63},{'schema_version':2},{'verified_criteria':'test'}):
            with self.subTest(changes=changes),self.assertRaises(ContractError): decode(Event,json.dumps(raw|changes))
        for bad in ('{"a":1,"a":2}','NaN','[]',' '* (MAX_BYTES+1),'{'):
            with self.subTest(bad=bad[:20]),self.assertRaises(ContractError): decode(Event,bad)
        del raw['schema_version']
        with self.assertRaises(ContractError): decode(Event,json.dumps(raw))
        with self.assertRaises(ContractError): encode(replace(self.t,state=State.WAITING))

    def test_reopen_preserves_wait_checkpoint_and_resume(self):
        t,cp=self.wait()
        self.reopen()
        self.assertEqual(self.store.get('t',1),t)
        self.assertEqual(self.store.pending_wake('t',1)['due_at'],10)
        with self.assertRaises(ContractError): self.store.apply(self.event(t,Action.WAKE,wake_ref='w1',quota_ready=True))
        r=self.store.apply(self.event(t,Action.WAKE,at=10,wake_ref='w1',quota_ready=True))
        self.assertEqual(r.state,State.RESUMING)
        self.assertIsNone(self.store.pending_wake('t',1))
        self.reopen()
        self.assertEqual(self.store.get('t',1),r)
        done=self.store.apply(self.event(r,Action.LAUNCHED,evidence_ref='launch'))
        done=self.store.apply(self.event(done,Action.COMPLETE,evidence_ref='done',verified_criteria=('test',)))
        self.assertEqual(done.state,State.COMPLETED)
        self.assertEqual(len(self.store.history('t',1)),done.revision+1)
        with self.assertRaises(ContractError): self.store.apply(self.event(done,Action.CANCEL))

    def test_checkpoint_and_wake_rollback(self):
        t=self.draining(); cp=self.checkpoint(t)
        e=self.event(t,Action.CHECKPOINT,checkpoint_ref='cp',checkpoint_digest=fingerprint(cp),wake_ref='w1')
        for due in (None,0,100,True):
            with self.subTest(due=due),self.assertRaises(ContractError): self.store.apply(e,checkpoint=cp,due_at=due)
        self.assertEqual(self.store.get('t',1),t)
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM checkpoints').fetchone()[0],0)
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM wakes').fetchone()[0],0)
        self.store.db.execute("CREATE TRIGGER fail_journal BEFORE INSERT ON journal WHEN NEW.kind='event' BEGIN SELECT RAISE(ABORT,'test failure'); END")
        with self.assertRaises(sqlite3.IntegrityError): self.store.apply(e,checkpoint=cp,due_at=10)
        self.store.db.execute('DROP TRIGGER fail_journal')
        self.assertEqual(self.store.get('t',1),t)
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM checkpoints').fetchone()[0],0)
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM wakes').fetchone()[0],0)
        self.assertEqual(self.store.apply(e,checkpoint=cp,due_at=10).state,State.WAITING)

    def test_checkpoint_binding_and_digest_validation(self):
        t=self.draining(); cp=self.checkpoint(t)
        e=self.event(t,Action.CHECKPOINT,checkpoint_ref='cp',checkpoint_digest=fingerprint(cp),wake_ref='w1')
        for bad in (None,replace(cp,source_epoch=2),replace(cp,scope_digest='d'*64),replace(cp,progress_ref='tampered')):
            with self.subTest(bad=bad),self.assertRaises(ContractError): self.store.apply(e,checkpoint=bad,due_at=10)
        self.assertEqual(self.store.get('t',1),t)

    def test_wake_ids_never_reused_and_cancel_retires(self):
        t,cp=self.wait()
        u=self.store.apply(self.event(t,Action.DEFER,checkpoint_ref='cp',wake_ref='w2'),due_at=11)
        with self.assertRaises(sqlite3.IntegrityError): self.store.apply(self.event(u,Action.DEFER,checkpoint_ref='cp',wake_ref='w1'),due_at=12)
        self.assertEqual(self.store.pending_wake('t',1)['id'],'w2')
        canceled=self.store.apply(self.event(u,Action.CANCEL))
        self.reopen(); self.assertEqual(self.store.get('t',1),canceled)
        self.assertIsNone(self.store.pending_wake('t',1))
        with self.assertRaises(ContractError): self.store.apply(self.event(u,Action.WAKE,wake_ref='w2',quota_ready=True,at=12))

    def test_transfer_lineage_and_restart(self):
        t,cp=self.wait(); intent=self.intent(t,cp)
        p=self.prepare(intent)
        self.reopen(); self.assertEqual(self.store.get('t',1),p)
        self.assertIsNone(self.store.pending_wake('t',1))
        with self.assertRaises(ContractError): self.store.apply(self.event(p,Action.CANCEL,binding_id='b1',ownership_epoch=1,binding=self.src))
        d=self.bind(p)
        self.reopen(); self.assertEqual(self.store.get('t',1),d)
        self.assertEqual(d.contract,self.c)
        self.assertEqual(d.binding,self.dst)
        self.assertEqual(d.ownership_epoch,2)
        self.assertEqual(d.attempt,2)
        with self.assertRaises(ContractError): self.bind(p)
        history=self.store.history('t',1)
        self.assertEqual([x['kind'] for x in history[-2:]],['prepare','bind'])
        self.assertEqual(json.loads(history[-2]['payload'])['intent']['approval_ref'],'grant2')
        self.assertEqual(json.loads(history[-1]['payload'])['receipts']['session_receipt_ref'],'session')
        self.assertEqual(self.store.db.execute('SELECT status FROM transfers').fetchone()[0],'bound')

    def test_transfer_cancel_retires_intent(self):
        t,cp=self.wait(); p=self.prepare(self.intent(t,cp))
        self.store.apply(self.event(p,Action.CANCEL))
        self.reopen()
        self.assertEqual(self.store.db.execute('SELECT status FROM transfers').fetchone()[0],'aborted')
        with self.assertRaises(ContractError): self.bind(p)

    def test_global_transfer_id_and_approval_uniqueness(self):
        t,cp=self.wait(); p=self.prepare(self.intent(t,cp)); d=self.bind(p)
        d=self.store.apply(self.event(d,Action.LAUNCHED,evidence_ref='launched'))
        d=self.store.apply(self.event(d,Action.DRAIN)); w,cp2=self.wait(d,'cp2','w2',15)
        second=self.intent(w,cp2,tid='transfer1',approval='grant3',provider='gemini')
        with self.assertRaises(sqlite3.IntegrityError): self.prepare(second,at=11)
        # A duplicate transfer ID must not consume the fresh approval in a failed transaction.
        self.assertEqual(self.store.get('t',1),w)
        good=replace(second,transfer_id='transfer2')
        p2=self.prepare(good,at=11)
        self.assertEqual(p2.ownership_epoch,3)
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM transfers').fetchone()[0],2)
        third=replace(self.dst,provider='gemini',binding_id='b3',ownership_epoch=3,authority_ref='grant3')
        x=self.bind(p2,third,at=12)
        x=self.store.apply(self.event(x,Action.LAUNCHED,evidence_ref='launch3'))
        x=self.store.apply(self.event(x,Action.DRAIN)); w3,cp3=self.wait(x,'cp3','w3',20)
        reused=self.intent(w3,cp3,tid='transfer3',approval='grant2',provider='claude')
        with self.assertRaises(sqlite3.IntegrityError): self.prepare(reused,at=16)
        self.assertEqual(self.store.get('t',1),w3)

    def test_transfer_transaction_rollback(self):
        t,cp=self.wait(); intent=self.intent(t,cp)
        self.store.db.execute("CREATE TRIGGER fail_prepare BEFORE INSERT ON journal WHEN NEW.kind='prepare' BEGIN SELECT RAISE(ABORT,'test failure'); END")
        with self.assertRaises(sqlite3.IntegrityError): self.prepare(intent)
        self.store.db.execute('DROP TRIGGER fail_prepare')
        self.assertEqual(self.store.get('t',1),t)
        self.assertEqual(self.store.pending_wake('t',1)['id'],'w1')
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM transfers').fetchone()[0],0)
        p=self.prepare(intent)
        self.store.db.execute("CREATE TRIGGER fail_bind BEFORE INSERT ON journal WHEN NEW.kind='bind' BEGIN SELECT RAISE(ABORT,'test failure'); END")
        with self.assertRaises(sqlite3.IntegrityError): self.bind(p)
        self.store.db.execute('DROP TRIGGER fail_bind')
        self.assertEqual(self.store.get('t',1),p)
        self.assertEqual(self.store.db.execute('SELECT status FROM transfers').fetchone()[0],'prepared')
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM bindings').fetchone()[0],1)
        self.assertEqual(self.bind(p).state,State.RESUMING)

    def test_revision_race_one_winner(self):
        e=self.event(self.t,Action.START); barrier=threading.Barrier(2)
        def compete():
            other=OfflineTaskStore(self.path)
            try:
                barrier.wait(timeout=5)
                try: other.apply(e); return 'won'
                except ContractError: return 'stale'
            finally: other.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:compete(),range(2)))
        self.assertCountEqual(results,['won','stale'])
        self.assertEqual(self.store.get('t',1).revision,1)
        self.assertEqual(len(self.store.history('t',1)),2)

    def test_generation_fence(self):
        c2=replace(self.c,generation=2,authorization_ref='grant-new')
        b2=replace(self.src,binding_id='fresh',authority_ref='grant-new')
        with self.assertRaises(ContractError): self.store.register(c2,b2,2)
        self.store.apply(self.event(self.t,Action.SUPERSEDE))
        self.assertEqual(self.store.register(c2,b2,3).contract,c2)
        with self.assertRaises(ContractError): self.store.apply(self.event(self.t,Action.START))

    def test_uncommitted_process_exit_rolls_back(self):
        t,cp=self.wait()
        child="import sqlite3,sys,os; c=sqlite3.connect(sys.argv[1]); c.execute('BEGIN IMMEDIATE'); c.execute('UPDATE tasks SET revision=99'); c.execute('DELETE FROM wakes'); os._exit(0)"
        subprocess.run([sys.executable,'-c',child,str(self.path)],check=True,timeout=5)
        self.reopen(); self.assertEqual(self.store.get('t',1),t)
        self.assertEqual(self.store.pending_wake('t',1)['id'],'w1')

    def test_corruption_fails_closed(self):
        t,cp=self.wait()
        self.store.db.execute('UPDATE wakes SET due_at=9')
        with self.assertRaises(ContractError): self.store.get('t',1)
        self.store.db.execute('UPDATE wakes SET due_at=10')
        self.store.db.execute("UPDATE checkpoints SET payload='{}'")
        with self.assertRaises(ContractError): self.store.get('t',1)
        self.store.db.execute('UPDATE checkpoints SET payload=?',(encode(cp),))
        self.store.db.execute("UPDATE journal SET payload='{}' WHERE revision=0")
        with self.assertRaises(ContractError): self.store.history('t',1)
        self.store.db.execute("UPDATE tasks SET snapshot='{}'")
        with self.assertRaises(ContractError): self.store.get('t',1)

    def test_unknown_schema_and_unsafe_paths(self):
        self.store.db.execute('PRAGMA user_version=99')
        with self.assertRaises(ContractError): OfflineTaskStore(self.path)
        link=self.path.with_name('link.db'); link.symlink_to(self.path)
        with self.assertRaises(ContractError): OfflineTaskStore(link)
        public=self.path.parent/'public'; public.mkdir(mode=0o755)
        with self.assertRaises(ContractError): OfflineTaskStore(public/'task.db')


if __name__ == '__main__':
    unittest.main()
