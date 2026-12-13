import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace

from continuum.lifecycle import Action, ContractError, ExecutionBinding, RequestContract, State, Event, reduce
from continuum.operator import OfflineOperator
from continuum.portability import TransferIntent
from continuum.simulation import FakeProvider, SimulationController
from continuum.store import OfflineTaskStore


class OperatorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'state.db'
        self.store = OfflineTaskStore(self.path)
        self.addCleanup(self.store.close)
        self.controller = SimulationController(self.store)
        self.op = OfflineOperator(self.store)
        self.provider = FakeProvider('fake:source')
        self.contract = RequestContract('task', 1, 'PRIVATE-request', 'PRIVATE-scope', ('PRIVATE-criterion',),
                                        100, 4, True, 'a'*64, 'b'*64, 'PRIVATE-workspace', 'PRIVATE-grant', ('read',), ('code',))
        self.binding = ExecutionBinding('fake:source', 'PRIVATE-account', 'PRIVATE-session', self.contract.workspace_id,
                                        'PRIVATE-config', 'PRIVATE-authority', 'PRIVATE-binding', 1,
                                        self.contract.authorization_ref, ('read',), ('code',))

    def active(self):
        t = self.controller.activate(self.provider,self.contract,self.binding,1,explicit_opt_in=True)
        return self.controller.start(self.provider,t,2)

    def waiting(self):
        t = self.controller.drain(self.provider,self.active(),3).task
        return self.controller.checkpoint(self.provider,t,4,due_at=10,data_classes=('code',)).task

    def prepared(self):
        t = self.waiting()
        intent = TransferIntent('PRIVATE-transfer','task',1,self.binding.binding_id,1,t.revision,t.attempt,
                                t.checkpoint_digest,'fake:destination','PRIVATE-target',self.contract.workspace_id,
                                'PRIVATE-target-config','PRIVATE-target-auth','PRIVATE-grant2',('read',),('code',),90)
        return self.controller.prepare_transfer(self.provider,FakeProvider('fake:destination'),t,intent,5,explicit_approval=True)

    def cancel(self,t,**kw):
        args = dict(expected_revision=t.revision,at=t.updated_at+1,confirmed=True)
        args.update(kw)
        return self.op.cancel('task',1,**args)

    def cli(self,*args):
        return subprocess.run([sys.executable,'-m','continuum',*args],capture_output=True,text=True,timeout=10)

    def cli_args(self):
        return ('--db',str(self.path),'--task','task','--generation','1')

    def test_status_and_history_are_consistent_and_redacted(self):
        t = self.waiting()
        before = self.store.history('task',1)
        report = self.op.history('task',1)
        self.assertEqual(report['task'],self.op.status('task',1))
        self.assertEqual(report['task']['wake_due_at'],10)
        self.assertEqual(report['task']['state'],'waiting')
        self.assertEqual(report['task']['revision'],t.revision)
        self.assertEqual([x['action'] for x in report['events']],['register','start','drain','checkpoint'])
        self.assertNotIn('PRIVATE',json.dumps(report))
        self.assertEqual(self.store.history('task',1),before)

    def test_cancel_requires_confirmation_and_revision(self):
        t = self.waiting()
        for kw in ({'confirmed':False},{'confirmed':1},{'expected_revision':t.revision-1},{'expected_revision':True},{'at':0}):
            with self.subTest(kw=kw),self.assertRaises(ContractError): self.cancel(t,**kw)
        self.assertEqual(self.store.get('task',1),t)
        result = self.cancel(t)
        self.assertEqual(result['state'],'canceled')
        self.assertIsNone(result['wake_due_at'])
        with self.assertRaises(ContractError): self.controller.begin_resume(self.provider,t,10,quota_ready=True)
        with self.assertRaises(ContractError): self.cancel(self.store.get('task',1))

    def test_cancel_after_reopen_and_stale_revision(self):
        t = self.waiting()
        with tempfile.TemporaryDirectory() as _:
            second = OfflineTaskStore(self.path,existing_only=True)
            try:
                other = OfflineOperator(second)
                self.assertEqual(other.status('task',1)['revision'],t.revision)
                r = self.controller.begin_resume(self.provider,t,10,quota_ready=True).task
                with self.assertRaises(ContractError): other.cancel('task',1,expected_revision=t.revision,at=11,confirmed=True)
                self.assertEqual(other.cancel('task',1,expected_revision=r.revision,at=11,confirmed=True)['state'],'canceled')
            finally: second.close()
        self.assertEqual(self.store.get('task',1).state,State.CANCELED)

    def test_pending_transfer_history_and_cancel(self):
        t = self.prepared()
        self.assertEqual(self.op.history('task',1)['events'][-1]['action'],'prepare')
        self.assertTrue(self.op.status('task',1)['pending_transfer'])
        r = self.cancel(t)
        self.assertFalse(r['pending_transfer'])
        self.assertEqual(self.store.db.execute('SELECT status FROM transfers').fetchone()[0],'aborted')
        self.assertNotIn('PRIVATE',json.dumps(self.op.history('task',1)))

    def test_transferring_transition_matrix(self):
        t = self.prepared()
        allowed = {Action.CANCEL,Action.SUPERSEDE,Action.BLOCK,Action.FAIL}
        for a in Action:
            e = Event('task',1,t.revision,t.attempt,a,6,None,t.ownership_epoch)
            with self.subTest(action=a):
                if a in allowed: self.assertEqual(reduce(t,e).revision,t.revision+1)
                else:
                    with self.assertRaises(ContractError): reduce(t,e)

    def test_rejects_real_lineage(self):
        t = self.store.register(self.contract,replace(self.binding,provider='codex'),1)
        for fn in (self.op.status,self.op.history):
            with self.assertRaises(ContractError): fn('task',1)
        with self.assertRaises(ContractError): self.cancel(t)
        self.assertEqual(self.store.get('task',1),t)

    def test_cli_status_history_cancel(self):
        t = self.waiting()
        for command in ('status','history'):
            r = self.cli(command,*self.cli_args())
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertNotIn('PRIVATE',r.stdout)
            self.assertIsInstance(json.loads(r.stdout),dict)
        r = self.cli('cancel',*self.cli_args(),'--revision',str(t.revision),'--at','5')
        self.assertNotEqual(r.returncode,0)
        self.assertEqual(self.store.get('task',1),t)
        r = self.cli('cancel',*self.cli_args(),'--revision',str(t.revision),'--at','5','--confirm')
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(json.loads(r.stdout)['state'],'canceled')
        self.assertEqual(self.store.get('task',1).state,State.CANCELED)

    def test_cli_does_not_create_or_initialize_database(self):
        missing = self.path.with_name('missing.db')
        empty = self.path.with_name('empty.db'); empty.touch(mode=0o600)
        for path in (missing,empty):
            r = self.cli('status','--db',str(path),'--task','task','--generation','1')
            self.assertEqual(r.returncode,1)
            self.assertNotIn(str(path),r.stderr)
        self.assertFalse(missing.exists())
        self.assertEqual(empty.stat().st_size,0)

    def test_cli_demo(self):
        r = self.cli('demo')
        self.assertEqual(r.returncode,0,r.stderr)
        result = json.loads(r.stdout)
        self.assertEqual(set(result),{'same-session','explicit-transfer'})
        for v in result.values():
            self.assertEqual(v['states'][-1],'completed')
            self.assertFalse(v['pending_wake'])

    def test_corrupt_journal_rejected(self):
        t = self.active()
        self.store.db.execute("UPDATE journal SET payload='{}' WHERE revision=0")
        with self.assertRaises(ContractError): self.op.history('task',1)
        with self.assertRaises(ContractError): self.cancel(t)
        self.assertEqual(self.store.get('task',1),t)



    def test_codex_registration_cli_persists_scope_without_execution(self):
        request = self.path.with_name('request.txt')
        request.write_text('PRIVATE test request')
        args = ('--db', str(self.path), '--task', 'register-only', '--workspace', str(self.path.parent),
                '--request-file', str(request), '--expires-in', '600')
        self.assertNotEqual(self.cli('register', *args).returncode, 0)
        registered = self.cli('register', *args, '--confirm')
        self.assertEqual(registered.returncode, 0, registered.stderr)
        summary = json.loads(registered.stdout)
        self.assertFalse(summary['live_execution_authorized'])
        self.assertEqual(summary['wait_reason'], 'live-execution-gated')
        self.assertIsNone(summary['next_recheck_at'])
        task = self.store.get('register-only', 1)
        attack = Event('register-only', 1, 0, 0, Action.START, task.updated_at,
                       task.binding.binding_id, 1, binding=task.binding)
        with self.assertRaisesRegex(ContractError, 'no execution authority'):
            self.store.apply(attack)
        self.assertIsNone(self.store.pending_wake('register-only', 1))
        listed = json.loads(self.cli('status', '--db', str(self.path)).stdout)
        self.assertEqual([item['task'] for item in listed['tasks']], ['register-only'])
        history = self.cli('history', '--db', str(self.path), '--task', 'register-only', '--generation', '1')
        self.assertNotIn('PRIVATE', history.stdout)
        canceled = self.cli('cancel', '--db', str(self.path), '--task', 'register-only',
                            '--generation', '1', '--revision', '0', '--confirm')
        self.assertEqual(json.loads(canceled.stdout)['state'], 'canceled')

    def test_codex_cleanup_leaves_simulation_and_audit_intact(self):
        simulated = self.waiting()
        request = self.path.with_name('request.txt')
        request.write_text('keep the audit')
        for name in ('one', 'two'):
            response = self.cli('register', '--db', str(self.path), '--task', name, '--workspace',
                                str(self.path.parent), '--request-file', str(request), '--expires-in', '60', '--confirm')
            self.assertEqual(response.returncode, 0, response.stderr)
        cleaned = self.cli('cleanup', '--db', str(self.path), '--confirm')
        self.assertEqual(json.loads(cleaned.stdout)['retired_registrations'], 2)
        self.assertEqual(self.store.get('task', 1), simulated)
        self.assertEqual([entry['state'] for entry in json.loads(
            self.cli('status', '--db', str(self.path)).stdout)['tasks']], ['canceled', 'canceled'])
        retried = self.cli('cleanup', '--db', str(self.path), '--confirm')
        self.assertEqual(json.loads(retried.stdout)['retired_registrations'], 0)

if __name__ == '__main__':
    unittest.main()
