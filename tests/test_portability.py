from dataclasses import replace
import unittest
from continuum.lifecycle import (Action, ContractError, Event, ExecutionBinding,
                                 RequestContract, State, reduce, register)
from continuum.portability import (CriterionEvidence, PortableCheckpoint, TransferIntent,
                                   bind_destination, fingerprint, prepare_transfer)


class PortabilityTests(unittest.TestCase):
    def setUp(self):
        self.c = RequestContract('t', 1, 'request', 'scope', ('test', 'review'), 100, 3,
                                 True, 'a'*64, 'b'*64, 'ws', 'grant1', ('read','write'), ('code','tests'))
        self.source = ExecutionBinding('codex','acct1','s1','ws','config1','authority1',
                                       'b1',1,'grant1',('read','write'),('code','tests'))
        self.dest = ExecutionBinding('claude','acct2','s2','ws','config2','authority2',
                                     'b2',2,'grant2',('read',),('code',))
        t = register(self.c, self.source, 1)
        t = self.step(t, Action.START)
        t = self.step(t, Action.DRAIN)
        self.cp = PortableCheckpoint('cp','t',1,'a'*64,'b'*64,'b1',1,'manifest','c'*64,4,
                                     (CriterionEvidence('test','passed','test-run'), CriterionEvidence('review','unknown')),
                                     'progress','next',(),(),('test-run',),('code',))
        self.wait = self.step(t, Action.CHECKPOINT, checkpoint_ref='cp', checkpoint_digest=fingerprint(self.cp), wake_ref='wake1')
        self.intent = TransferIntent('x','t',1,'b1',1,self.wait.revision,self.wait.attempt,
                                     fingerprint(self.cp),'claude','acct2','ws','config2','authority2',
                                     'grant2',('read',),('code',),90)

    def event(self, t, action, **kw):
        values = dict(task_id=t.contract.task_id,generation=t.contract.generation,revision=t.revision,
                      attempt=t.attempt,action=action,at=t.updated_at+1,binding=t.binding,
                      binding_id=t.binding.binding_id if t.binding else None,ownership_epoch=t.ownership_epoch)
        values.update(kw)
        return Event(**values)

    def step(self,t,action,**kw):
        return reduce(t,self.event(t,action,**kw))

    def prepare(self, t=None, intent=None, cp=None, at=5, **kw):
        receipts = dict(source_quiescence_ref='stop-receipt',native_stop_ref='native-fence',workspace_verified_ref='workspace-check')
        receipts.update(kw)
        return prepare_transfer(t or self.wait,intent or self.intent,cp or self.cp,at,**receipts)

    def bind(self,t,intent=None,cp=None,dest=None,at=6,**kw):
        receipts = dict(session_receipt_ref='new-session',artifact_verified_ref='artifact-check',quota_ready=True)
        receipts.update(kw)
        return bind_destination(t,intent or self.intent,cp or self.cp,dest or self.dest,at,**receipts)

    def test_same_task_new_binding_and_global_budget(self):
        p = self.prepare()
        self.assertEqual((p.state,p.ownership_epoch,p.binding,p.wake_ref,p.attempt),(State.TRANSFERRING,2,None,None,1))
        d = self.bind(p)
        self.assertIs(d.contract,self.c)
        self.assertEqual(len(d.transfer_receipts),5)
        self.assertEqual((d.state,d.binding,d.ownership_epoch,d.attempt),(State.RESUMING,self.dest,2,2))
        d = self.step(d,Action.LAUNCHED,evidence_ref='launch2')
        d = self.step(d,Action.COMPLETE,evidence_ref='done',verified_criteria=('test','review'))
        self.assertEqual(d.state,State.COMPLETED)

    def test_old_owner_rejected_even_with_current_revision(self):
        p = self.prepare()
        d = self.bind(p)
        for t in (p,d,self.step(d,Action.LAUNCHED,evidence_ref='launch')):
            for action in Action:
                with self.subTest(state=t.state,action=action),self.assertRaises(ContractError):
                    self.step(t,action,binding_id='b1',ownership_epoch=1,binding=self.source)

    def test_cancel_pending_transfer_and_replay(self):
        p = self.prepare()
        stopped = self.step(p,Action.CANCEL)
        self.assertEqual(stopped.state,State.CANCELED)
        self.assertIsNone(stopped.pending_transfer_digest)
        for t in (stopped,self.bind(p),self.wait):
            with self.assertRaises(ContractError): self.bind(t)
        with self.assertRaises(ContractError): self.prepare(t=p)

    def test_resume_does_not_implicitly_rebind(self):
        with self.assertRaises(ContractError):
            self.step(self.wait,Action.WAKE,binding=self.dest,quota_ready=True,wake_ref='wake1')
        d = self.step(self.wait,Action.WAKE,quota_ready=True,wake_ref='wake1')
        self.assertEqual(d.binding,self.source)
        self.assertEqual(d.ownership_epoch,1)

    def test_fresh_approval_scope_and_time(self):
        for changes in ({'approval_ref':'grant1'},{'destination_provider':'codex'},
                        {'destination_workspace_id':'other'},{'allowed_actions':('delete',)},
                        {'data_classes':('secret',)},{'source_epoch':2},{'source_revision':0},
                        {'source_attempt':2},{'generation':2},{'expires_at':4},{'expires_at':101}):
            with self.subTest(changes=changes),self.assertRaises(ContractError):
                self.prepare(intent=replace(self.intent,**changes))
        for receipt in ('source_quiescence_ref','native_stop_ref','workspace_verified_ref'):
            with self.subTest(receipt=receipt),self.assertRaises(ContractError): self.prepare(**{receipt:''})

    def test_checkpoint_tampering_and_unresolved_work(self):
        for changes in ({'scope_digest':'d'*64},{'source_epoch':2},{'checkpoint_id':'wrong'},
                        {'created_at':6},{'criteria':(CriterionEvidence('test','unknown'),)},
                        {'unresolved_operations':('pending-push',)},{'blockers':('approval',)},
                        {'data_classes':('tests',)}):
            cp = replace(self.cp,**changes)
            with self.subTest(changes=changes),self.assertRaises(ContractError):
                self.prepare(t=replace(self.wait,checkpoint_digest=fingerprint(cp)),cp=cp,intent=replace(self.intent,checkpoint_digest=fingerprint(cp)))
        with self.assertRaises(ContractError): self.prepare(cp=replace(self.cp,progress_ref='tampered'))
        self.assertEqual(fingerprint(self.cp),fingerprint(replace(self.cp)))
        modified = replace(self.cp, progress_ref='new')
        with self.assertRaises(ContractError):
            self.prepare(cp=modified,intent=replace(self.intent,checkpoint_digest=fingerprint(modified)))

    def test_destination_matches_entire_approved_envelope(self):
        p = self.prepare()
        for changes in ({'provider':'gemini'},{'account_ref':'other'},{'workspace_id':'other'},
                        {'config_fingerprint':'downgrade'},{'authority_fingerprint':'other'},
                        {'authority_ref':'grant1'},{'allowed_actions':('read','write')},
                        {'data_classes':('code','tests')},{'binding_id':'b1'},{'ownership_epoch':3}):
            with self.subTest(changes=changes),self.assertRaises(ContractError): self.bind(p,dest=replace(self.dest,**changes))
        for kw in ({'quota_ready':False},{'session_receipt_ref':''},{'artifact_verified_ref':''},{'at':90}):
            with self.subTest(kw=kw),self.assertRaises(ContractError): self.bind(p,**kw)
        with self.assertRaises(ContractError): self.bind(p,intent=replace(self.intent,approval_ref='another'))

    def test_attempt_budget_not_reset(self):
        t = replace(self.wait,attempt=3)
        with self.assertRaises(ContractError): self.prepare(t=t,intent=replace(self.intent,source_attempt=3))

    def test_register_rejects_expanded_authority(self):
        for changes in ({'allowed_actions':('delete',)},{'data_classes':('secret',)},
                        {'authority_ref':'wrong'},{'ownership_epoch':2},{'workspace_id':'wrong'}):
            with self.subTest(changes=changes),self.assertRaises(ContractError): register(self.c,replace(self.source,**changes),1)

    def test_checkpoint_evidence_and_schema_validation(self):
        with self.assertRaises(ContractError): CriterionEvidence('test','passed')
        with self.assertRaises(ContractError): replace(self.cp,schema_version=2)
        with self.assertRaises(ContractError): replace(self.intent,checkpoint_digest='bad')


if __name__ == '__main__':
    unittest.main()
