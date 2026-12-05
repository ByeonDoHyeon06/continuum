from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import sqlite3
import tempfile
import unittest

from continuum.context_eta import PhaseHistory, PhaseRecord
from continuum.eta import TimingProfile
from continuum.learning import Forecast, Kind, LearningStore, Record, StoredWindow
from continuum.lifecycle import ContractError, Support
from continuum.reserve import WindowCost
from continuum.shadow import ShadowReport, ShadowStatus, inspect_shadow
from continuum.usage import ObservationBuffer, QuotaScope, UsageSnapshot, Window


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'learning.db'
        self.store=LearningStore(self.path,enabled=True); self.addCleanup(lambda:self.store.close())
        self.profile=TimingProfile(QuotaScope('fake:codex','a'*64,'b'*64,'c'*64),'quick','d'*64)
        self.task='1'*32
        self.store.enroll(self.task,1,self.profile,10,opted_in=True)

    def obs(self,at=20,active=10,remaining=Fraction(173,2),profile=None,complete=True,measured=None):
        p=profile or self.profile
        s=UsageSnapshot(p.scope,at,Support.MOCKED,complete,(Window('2'*32,'percent',at if measured is None else measured,remaining,100,Fraction(1,10),200),))
        return Record.observation(p,s,at,active,'verify')

    def append(self,r,rev,*,generation=1,profile=None):
        return self.store.append(self.task,generation,profile or self.profile,r,expected_revision=rev)

    def forecast(self,at=20,active=10,link=1):
        return Record(Kind.FORECAST,at,active,'verify',forecast=Forecast(link,'3/20',ShadowReport(ShadowStatus.COMPARED,'joint-completion-likely',at,40,35,True)))

    def test_opt_in_and_opaque_ids(self):
        p=self.path.with_name('disabled.db')
        with self.assertRaises(ContractError): LearningStore(p)
        self.assertFalse(p.exists())
        with self.assertRaises(ContractError): self.store.enroll('2'*32,1,self.profile,10)
        with self.assertRaises(ContractError): self.store.enroll('raw prompt',1,self.profile,10,opted_in=True)
        with self.assertRaises(ContractError): self.store.enroll('2'*32,1,replace(self.profile,config_ref='secret'),10,opted_in=True)
        with self.assertRaises(ContractError): self.store.enroll('2'*32,1,replace(self.profile,scope=replace(self.profile.scope,provider='codex')),10,opted_in=True)

    def test_native_fraction_restart_and_censored_link(self):
        self.append(self.obs(),0); self.append(self.forecast(),1)
        self.append(Record(Kind.PAUSE,22,12),2)
        self.store.close(); self.store=LearningStore(self.path,enabled=True)
        p,rows=self.store.read(self.task,1)
        self.assertEqual(p,self.profile)
        self.assertEqual(rows[1].windows[0].window().remaining,Fraction(173,2))
        self.assertEqual(self.store.outcomes(self.task,1),((2,'censored',2),))
        self.append(Record(Kind.RESUME,100,12),3); self.append(Record(Kind.COMPLETE,110,22),4)
        self.assertEqual(self.store.outcomes(self.task,1),((2,'censored',2),))
        h=self.store.duration_history(self.profile)
        self.assertEqual(len(h._samples),1)
        s=next(iter(h._samples.values())); self.assertEqual((s.active_seconds,s.completed),(22,True))

    def test_observed_completion_not_counterfactual(self):
        self.append(self.obs(),0); self.append(self.forecast(),1)
        self.assertEqual(self.store.outcomes(self.task,1),((2,'pending',None),))
        self.append(Record(Kind.COMPLETE,25,15),2)
        self.assertEqual(self.store.outcomes(self.task,1),((2,'observed-completion',5),))
        with self.assertRaises(ContractError): self.append(self.obs(26,16),3)

    def test_censoring_and_active_time(self):
        self.append(Record(Kind.PAUSE,20,8),0)
        for r in (Record(Kind.RESUME,100,9),Record(Kind.COMPLETE,100,8)):
            with self.assertRaises(ContractError): self.append(r,1)
        h=self.store.duration_history(self.profile); self.assertFalse(next(iter(h._samples.values())).completed)
        self.append(Record(Kind.RESUME,100,8),1)
        with self.assertRaises(ContractError): self.append(Record(Kind.COMPLETE,101,10),2)
        self.append(Record(Kind.CENSOR,101,9),2)
        self.assertFalse(next(iter(self.store.duration_history(self.profile)._samples.values())).completed)

    def test_revision_and_profile_fencing_across_connections(self):
        other=LearningStore(self.path,enabled=True)
        try:
            self.append(self.obs(),0)
            with self.assertRaises(ContractError): other.append(self.task,1,self.profile,self.forecast(),expected_revision=0)
            with self.assertRaises(ContractError): self.append(self.forecast(),1,profile=replace(self.profile,config_ref='e'*64))
            self.assertEqual(other.append(self.task,1,self.profile,self.forecast(),expected_revision=1),2)
        finally: other.close()

    def test_invalid_forecast_link_and_partial(self):
        self.append(self.obs(complete=False),0)
        with self.assertRaises(ContractError): self.append(self.forecast(),1)
        self.append(self.obs(21,11),1)
        with self.assertRaises(ContractError): self.append(self.forecast(21,11,1),2)
        self.append(self.forecast(21,11,2),2)
        with self.assertRaises(ContractError): self.append(self.forecast(21,11,2),3)
        with self.assertRaises(ContractError): Forecast(2,'3/20',ShadowReport(ShadowStatus.ERROR,'private raw exception',21))

    def test_measurement_watermarks_across_pause(self):
        self.append(self.obs(),0); self.append(Record(Kind.PAUSE,21,11),1)
        self.append(Record(Kind.RESUME,30,11),2)
        with self.assertRaises(ContractError): self.append(self.obs(31,12,measured=19),3)
        with self.assertRaises(ContractError): self.append(self.obs(31,12,remaining=80,measured=20),3)
        self.append(self.obs(31,12,measured=31),3)

    def test_generation_and_profile_history_isolation(self):
        self.store.enroll(self.task,2,self.profile,10,opted_in=True)
        self.append(Record(Kind.COMPLETE,20,10),0,generation=2)
        self.append(Record(Kind.CENSOR,20,5),0)
        h=self.store.duration_history(self.profile)
        self.assertEqual(len(h._samples),2)
        self.assertEqual(sum(s.completed for s in h._samples.values()),1)
        self.assertFalse(self.store.duration_history(replace(self.profile,config_ref='e'*64))._samples)

    def test_delete_and_retention(self):
        self.append(Record(Kind.COMPLETE,20,10),0)
        self.store.enroll(self.task,2,self.profile,10,opted_in=True)
        with self.assertRaises(ContractError): self.store.purge(30)
        self.assertEqual(self.store.purge(20,confirmed=True),0)
        self.assertEqual(self.store.purge(21,confirmed=True),1)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM records').fetchone()[0],1)
        with self.assertRaises(ContractError): self.store.delete(self.task,2)
        self.assertEqual(self.store.delete(self.task,2,confirmed=True),1)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM records').fetchone()[0],0)

    def test_reject_bad_schema_corruption_and_unsafe_paths(self):
        self.store.db.execute("UPDATE records SET payload='{}'")
        with self.assertRaises(ContractError): self.store.read(self.task,1)
        self.store.db.execute('PRAGMA user_version=99')
        with self.assertRaises(ContractError): LearningStore(self.path,enabled=True)
        symlink=self.path.with_name('link.db'); symlink.symlink_to(self.path)
        with self.assertRaises(ContractError): LearningStore(symlink,enabled=True)
        bad=self.path.with_name('bad.db'); bad.touch(mode=0o644)
        with self.assertRaises(ContractError): LearningStore(bad,enabled=True)

    def test_foreign_observation_record_rejected(self):
        other=replace(self.profile,config_ref='e'*64)
        with self.assertRaises(ContractError): self.append(self.obs(profile=other),0)
        self.assertEqual(len(self.store.read(self.task,1)[1]),1)

    def test_actual_shadow_report_roundtrip(self):
        key='2'*32
        b=ObservationBuffer(self.profile.scope,(key,))
        s=UsageSnapshot(self.profile.scope,20,Support.MOCKED,True,(Window(key,'percent',20,17,100,0,200),))
        b.ingest(s)
        h=PhaseHistory(self.profile,((key,'percent'),),10)
        for i in range(40): h.add(PhaseRecord(str(i),'verify',3,True,True,(((2,),(2,)),)*3))
        report=inspect_shadow(b,(WindowCost(key,'percent',3,0,2),),20,opted_in=True,profile=self.profile,history=h,phase='verify',phase_elapsed=0,task_ref=self.task)
        self.assertTrue(report.would_continue)
        self.append(Record.observation(self.profile,s,20,10,'verify'),0)
        self.append(Record(Kind.FORECAST,20,10,'verify',forecast=Forecast(1,'3/20',report)),1)
        self.assertEqual(self.store.read(self.task,1)[1][-1].forecast.report,report)

    def test_strict_units_and_nonmock_observation(self):
        w=self.obs().windows[0]
        for kw in ({'remaining':'1/0'},{'remaining':'02'},{'unit':'context_tokens'},{'window_id':'raw'}):
            with self.subTest(kw=kw),self.assertRaises(ContractError): replace(w,**kw)
        s=UsageSnapshot(self.profile.scope,20,Support.VERIFIED,True,(w.window(),))
        with self.assertRaises(ContractError): Record.observation(self.profile,s,20,10)


if __name__=='__main__': unittest.main()
