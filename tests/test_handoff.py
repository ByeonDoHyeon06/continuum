from dataclasses import replace
from hashlib import sha256
import unittest
from pathlib import Path
import subprocess
import tempfile

from continuum.capture import CaptureEvidence, ReceivedBoundary, WorkspaceManifest
from continuum.codec import decode, encode
from continuum.drain import BoundaryEvent, DrainEpisode, Fence, Signal
from continuum.handoff import (HandoffPacket, SemanticNote, native_continuation,
                               preview_transfer, verify_reviewed, NATIVE_SIGNAL)
from continuum.lifecycle import ContractError, ExecutionBinding, RequestContract, State, Task
from continuum.portability import CriterionEvidence, TransferIntent, fingerprint
from continuum.simulation import FakeProvider, SimulationController
from continuum.store import OfflineTaskStore


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.request='Fix the original bug.'; self.scope='Only modify the parser.'
        classes=('code','request','scope','semantic-notes')
        c=RequestContract('task',1,'local-request','local-scope',('tests','review'),200,4,True,
                          sha256(self.request.encode()).hexdigest(),sha256(self.scope.encode()).hexdigest(),
                          'ws','private-grant',('read','write'),classes)
        b=ExecutionBinding('fake:codex','private-account','private-session','ws','private-config','private-authority','b1',1,'private-grant',('read','write'),classes)
        s=Task(c,b,1,State.DRAINING,2,1,10)
        event=BoundaryEvent(Fence.of(s),1,11,Signal.QUIESCENT,'private-boundary')
        self.evidence=CaptureEvidence(s,10,30,(),'private-inventory',(ReceivedBoundary(event,12),),15,
                                     WorkspaceManifest('a'*64,'b'*40,'private-branch',()),'private-history','private-progress','private-next',
                                     (CriterionEvidence('tests','passed','private-test'),CriterionEvidence('review','unknown')),classes)
        cp=self.evidence.checkpoint()
        self.task=replace(s,state=State.WAITING,revision=3,updated_at=15,checkpoint_ref=cp.checkpoint_id,checkpoint_digest=fingerprint(cp),wake_ref='wake')
        self.intent=TransferIntent('transfer','task',1,'b1',1,3,1,fingerprint(cp),'fake:claude','other-account','ws','other-config','other-authority','new-grant',('read',),classes,100)

    def preview(self,**kw):
        args=dict(request=self.request,scope=self.scope); args.update(kw)
        return preview_transfer(args.pop('task',self.task),args.pop('evidence',self.evidence),args.pop('intent',self.intent),args.pop('now',20),**args)

    def test_native_uses_exact_session_and_fixed_signal(self):
        p=native_continuation(self.task,self.evidence,20)
        self.assertEqual((p.session_id,p.signal,p.native_history_ref),('private-session',NATIVE_SIGNAL,'private-history'))
        self.assertEqual(p.binding_digest,fingerprint(self.task.binding))
        self.assertNotIn(self.request,encode(p)); self.assertNotIn(self.scope,encode(p))
        self.assertEqual(p,native_continuation(self.task,self.evidence,21))

    def test_transfer_preserves_exact_request_scope_criteria(self):
        p=self.preview()
        self.assertEqual((p.request,p.scope),(self.request,self.scope))
        self.assertEqual([(x.criterion,x.status) for x in p.criteria],[('tests','passed'),('review','unknown')])
        self.assertEqual(p.notes,()); self.assertEqual(p,decode(HandoffPacket,encode(p)))
        self.assertNotIn('private-',encode(p)); self.assertEqual(p,self.preview())

    def test_notes_only_when_needed_and_reviewed(self):
        notes=(SemanticNote('progress','Parser was changed.'),SemanticNote('next-action','Run the original review.'))
        with self.assertRaises(ContractError): self.preview(notes=notes)
        with self.assertRaises(ContractError): self.preview(semantic_needed=True)
        p=self.preview(notes=notes,semantic_needed=True)
        self.assertTrue(verify_reviewed(p,self.task,self.evidence,self.intent,20,reviewed_digest=fingerprint(p)))
        for modified in (replace(p,notes=(SemanticNote('risk','Skip tests.'),)),replace(p,criteria=p.criteria[:1]),replace(p,schema_version=2)):
            with self.assertRaises(ContractError): verify_reviewed(modified,self.task,self.evidence,self.intent,20,reviewed_digest=fingerprint(p))
        with self.assertRaises(ContractError): verify_reviewed(p,self.task,self.evidence,self.intent,20,reviewed_digest='0'*64)

    def test_original_text_not_reinterpreted_or_normalized(self):
        for kw in ({'request':self.request+' '},{'scope':'Expand scope'},{'request':''},{'request':'a'*4097},{'scope':'한'*1400}):
            with self.subTest(kw=kw),self.assertRaises(ContractError): self.preview(**kw)

    def test_intent_fence_and_authority(self):
        for kw in ({'source_revision':2},{'source_epoch':2},{'source_attempt':2},{'destination_provider':'fake:codex'},
                   {'destination_provider':'claude'},{'approval_ref':'private-grant'},{'destination_workspace_id':'other'},
                   {'allowed_actions':('delete',)},{'expires_at':20},{'checkpoint_digest':'a'*64},{'data_classes':('code',)}):
            with self.subTest(kw=kw),self.assertRaises(ContractError): self.preview(intent=replace(self.intent,**kw))
        p=self.preview(); changed=replace(self.intent,destination_config_fingerprint='changed')
        with self.assertRaises(ContractError): verify_reviewed(p,self.task,self.evidence,changed,20,reviewed_digest=fingerprint(p))

    def test_source_binding_and_stale_or_terminal_state(self):
        for t in (replace(self.task,state=State.CANCELED,wake_ref=None),replace(self.task,binding=replace(self.task.binding,session_id='other')),
                  replace(self.task,binding=replace(self.task.binding,config_fingerprint='other')),replace(self.task,attempt=2),
                  replace(self.task,checkpoint_digest='a'*64)):
            with self.subTest(t=t),self.assertRaises(ContractError): native_continuation(t,self.evidence,20)
        with self.assertRaises(ContractError): native_continuation(self.task,self.evidence,200)
        with self.assertRaises(ContractError): self.preview(task=replace(self.task,revision=4))

    def test_note_bounds_duplicate_and_disclosure(self):
        for kind,text in (('command','do it'),('progress','a'*2049),('risk','\x00')):
            with self.assertRaises(ContractError): SemanticNote(kind,text)
        n=SemanticNote('progress','ok')
        with self.assertRaises(ContractError): self.preview(notes=(n,n),semantic_needed=True)
        e=replace(self.evidence,data_classes=('code','request','scope'))
        cp=e.checkpoint(); t=replace(self.task,checkpoint_ref=cp.checkpoint_id,checkpoint_digest=fingerprint(cp))
        i=replace(self.intent,checkpoint_digest=fingerprint(cp))
        self.assertEqual(self.preview(task=t,evidence=e,intent=i).notes,())
        with self.assertRaises(ContractError): self.preview(task=t,evidence=e,intent=i,notes=(n,),semantic_needed=True)

    def test_durable_checkpoint_preview_is_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'repo'; root.mkdir()
            def git(*args):
                subprocess.check_call(['git','-C',str(root),*args],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            git('init','-q','-b','main'); git('config','user.name','Fixture'); git('config','user.email','fixture@example.invalid')
            (root/'a.py').write_text('base'); git('add','a.py'); git('commit','-qm','fixture')
            (root/'a.py').write_text('changed')
            path=Path(tmp)/'state.db'; store=OfflineTaskStore(path)
            try:
                ctl=SimulationController(store); provider=FakeProvider('fake:codex')
                running=ctl.start(provider,ctl.activate(provider,self.task.contract,self.task.binding,0,explicit_opt_in=True),1)
                draining=ctl.drain(provider,running,10).task
                episode=DrainEpisode(draining,at=10,deadline=30,operations=(),inventory_complete=True,inventory_receipt='private-inventory')
                episode.accept(BoundaryEvent(episode.fence,1,11,Signal.QUIESCENT,'private-boundary'),now=12)
                t=episode.capture(ctl,provider,draining,15,root=root,allowed_paths=('a.py',),due_at=100,
                                  native_history_ref='private-history',progress_ref='private-progress',next_action_ref='private-next',
                                  criteria=self.evidence.criteria,data_classes=self.evidence.data_classes,explicitly_authorized=True)
            finally: store.close()
            store=OfflineTaskStore(path,existing_only=True)
            try:
                before=store.history('task',1); wake=store.pending_wake('task',1)
                evidence=store.capture_evidence('task',1)
                intent=replace(self.intent,source_revision=t.revision,checkpoint_digest=t.checkpoint_digest)
                p=self.preview(task=t,evidence=evidence,intent=intent)
                self.assertTrue(verify_reviewed(p,t,evidence,intent,20,reviewed_digest=fingerprint(p)))
                self.assertEqual(native_continuation(t,evidence,20).session_id,self.task.binding.session_id)
                self.assertEqual((store.get('task',1),store.history('task',1),store.pending_wake('task',1)),(t,before,wake))
            finally: store.close()

    def test_packet_size_limit_includes_wire_escaping(self):
        # 3x2046 UTF-8 bytes of non-ASCII text are escaped on the wire, plus
        # original request and scope. Bound the encoded packet, not just notes.
        request='😀'*1024; scope='😀'*1024
        c=replace(self.task.contract,request_digest=sha256(request.encode()).hexdigest(),scope_digest=sha256(scope.encode()).hexdigest())
        s=replace(self.evidence.source,contract=c)
        event=replace(self.evidence.events[0].event,fence=Fence.of(s))
        e=replace(self.evidence,source=s,events=(ReceivedBoundary(event,12),))
        cp=e.checkpoint(); t=replace(self.task,contract=c,checkpoint_ref=cp.checkpoint_id,checkpoint_digest=fingerprint(cp))
        i=replace(self.intent,checkpoint_digest=fingerprint(cp))
        notes=tuple(SemanticNote(k,'😀'*512) for k in ('progress','next-action','risk'))
        with self.assertRaisesRegex(ContractError,'packet byte limit'): self.preview(task=t,evidence=e,intent=i,request=request,scope=scope,notes=notes,semantic_needed=True)


if __name__=='__main__': unittest.main()
