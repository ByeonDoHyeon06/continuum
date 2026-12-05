"""Shared adapter negotiation and discovery contract fixtures."""
from dataclasses import replace
import unittest

from continuum.adapters import (Assessment, Capability, Environment, Evidence, Level,
    Mode, Profile, assess, check_discovery)
from continuum.codec import decode, encode
from continuum.lifecycle import ContractError


def environment(provider='fake:codex'):
    return Environment(provider,'fixture-v1','opaque-host','linux','fixture-auth','fixture-interface')


def profile(env,level=Level.UNKNOWN,overrides=None):
    overrides=overrides or {}
    rows=[]
    for cap in Capability:
        value=overrides.get(cap,level)
        rows.append(Evidence(cap,value) if value==Level.UNKNOWN else
                    Evidence(cap,value,'fixture:'+cap.value,10,100))
    return Profile(env,tuple(rows))


class FakeDiscovery:
    def __init__(self,*profiles):
        self.profiles=profiles; self.calls=0
    def describe(self):
        p=self.profiles[min(self.calls,len(self.profiles)-1)]
        self.calls+=1
        return p


class AdapterContractTests(unittest.TestCase):
    def test_shared_discovery_for_three_mock_targets(self):
        for provider in ('fake:codex','fake:claude-code','fake:gemini-cli'):
            with self.subTest(provider=provider):
                env=environment(provider); p=profile(env,Level.MOCKED); a=FakeDiscovery(p)
                r=check_discovery(a,env,20)
                self.assertEqual(a.calls,2); self.assertEqual(r.profile,p)
                self.assertEqual(tuple(x.mode for x in r.assessments),tuple(Mode))
                self.assertTrue(all(x.declared_requirements_met and x.synthetic and not x.execution_authorized for x in r.assessments))
                self.assertEqual(decode(Profile,encode(p)),p)

    def test_documentation_is_not_verification(self):
        env=environment('codex'); p=profile(env,Level.DOCUMENTED)
        for mode in (Mode.PROACTIVE,Mode.NATIVE,Mode.REACTIVE):
            r=assess(p,env,mode,20)
            self.assertFalse(r.declared_requirements_met)
            self.assertEqual({x.reason for x in r.gaps},{'documented'})
            self.assertFalse(r.execution_authorized)

    def test_verified_declaration_is_not_execution_permission(self):
        env=environment('codex'); p=profile(env,Level.VERIFIED)
        self.assertTrue(all(x.declared_requirements_met and not x.execution_authorized and not x.synthetic
                            for x in check_discovery(FakeDiscovery(p),env,20).assessments))

    def test_explicit_mode_never_falls_back(self):
        env=environment(); p=profile(env,Level.MOCKED,{Capability.OBSERVATION:Level.UNKNOWN,
                                                         Capability.RESET:Level.UNSUPPORTED})
        proactive=assess(p,env,Mode.PROACTIVE,20)
        self.assertEqual(proactive.mode,Mode.PROACTIVE)
        self.assertFalse(proactive.declared_requirements_met)
        self.assertEqual([(g.capability,g.reason) for g in proactive.gaps],
                         [(Capability.OBSERVATION,'unknown'),(Capability.RESET,'unsupported')])
        self.assertTrue(assess(p,env,Mode.NATIVE,20).declared_requirements_met)
        self.assertTrue(assess(p,env,Mode.REACTIVE,20).declared_requirements_met)

    def test_native_and_reactive_require_distinct_capabilities(self):
        env=environment(); p=profile(env,Level.MOCKED,{Capability.NATIVE_CONTINUATION:Level.UNKNOWN,
                                                        Capability.EXHAUSTION:Level.UNKNOWN})
        self.assertTrue(assess(p,env,Mode.PROACTIVE,20).declared_requirements_met)
        self.assertFalse(assess(p,env,Mode.NATIVE,20).declared_requirements_met)
        self.assertFalse(assess(p,env,Mode.REACTIVE,20).declared_requirements_met)

    def test_all_automation_modes_require_native_coordination(self):
        env=environment(); p=profile(env,Level.MOCKED,{Capability.NATIVE_COORDINATION:Level.UNKNOWN})
        for mode in (Mode.PROACTIVE,Mode.NATIVE,Mode.REACTIVE):
            self.assertFalse(assess(p,env,mode,20).declared_requirements_met)
        r=assess(p,env,Mode.MANUAL,20)
        self.assertTrue(r.declared_requirements_met); self.assertFalse(r.execution_authorized)

    def test_exact_environment_fence(self):
        env=environment(); p=profile(env,Level.MOCKED)
        for field,value in (('provider','fake:other'),('version','v2'),('host_ref','other-host'),
                            ('os','other-os'),('auth_mode','other-auth'),('surface','other-surface')):
            with self.subTest(field=field),self.assertRaises(ContractError):
                assess(p,replace(env,**{field:value}),Mode.PROACTIVE,20)

    def test_future_and_expired_evidence(self):
        env=environment('claude-code'); p=profile(env,Level.VERIFIED)
        for now,reason in ((9,'future-evidence'),(100,'expired-evidence')):
            r=assess(p,env,Mode.REACTIVE,now)
            self.assertFalse(r.declared_requirements_met); self.assertEqual({g.reason for g in r.gaps},{reason})
        self.assertTrue(assess(p,env,Mode.REACTIVE,10).declared_requirements_met)
        self.assertTrue(assess(p,env,Mode.REACTIVE,99).declared_requirements_met)

    def test_fake_and_real_evidence_cannot_be_mixed(self):
        with self.assertRaises(ContractError): profile(environment(),Level.VERIFIED)
        with self.assertRaises(ContractError): profile(environment('codex'),Level.MOCKED)

    def test_evidence_validation(self):
        for args in ((Capability.RESUME,Level.UNKNOWN,'receipt',None,None),
                     (Capability.RESUME,Level.VERIFIED,'receipt',10,None),
                     (Capability.RESUME,Level.MOCKED,'receipt',10,10),
                     (Capability.RESUME,Level.DOCUMENTED,'receipt',True,None),
                     (Capability.RESUME,Level.UNSUPPORTED,'bad\nref',10,None)):
            with self.subTest(args=args),self.assertRaises(ContractError): Evidence(*args)

    def test_inventory_and_schema_validation(self):
        p=profile(environment())
        for rows in (p.evidence[:-1],p.evidence[:-1]+(p.evidence[0],),tuple(reversed(p.evidence))):
            with self.assertRaises(ContractError): replace(p,evidence=rows)
        with self.assertRaises(ContractError): replace(p,schema_version=2)
        with self.assertRaises(ContractError): decode(Profile,encode(p).replace('"schema_version":1','"schema_version":2'))

    def test_discovery_must_be_stable_and_typed(self):
        env=environment(); a=profile(env); b=profile(env,Level.MOCKED)
        with self.assertRaises(ContractError): check_discovery(FakeDiscovery(a,b),env,20)
        with self.assertRaises(ContractError): check_discovery(FakeDiscovery({'profile':a}),env,20)
        with self.assertRaises(ContractError): check_discovery(FakeDiscovery(a),environment('fake:other'),20)

    def test_manual_unknown_profile_is_not_checkpoint_support(self):
        env=environment('gemini-cli'); p=profile(env)
        r=assess(p,env,Mode.MANUAL,20)
        self.assertTrue(r.declared_requirements_met); self.assertFalse(r.execution_authorized)
        for now in (-1,True,2**63):
            with self.assertRaises(ContractError): assess(p,env,Mode.MANUAL,now)


if __name__=='__main__': unittest.main()
