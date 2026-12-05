import contextlib
import io
import json
import sys
import unittest
from unittest.mock import patch

from continuum.codex_telemetry import ProbeError, inspect, main, read_once


def window(used=25,reset=200):
    return {'usedPercent':used,'resetsAt':reset,'windowDurationMins':300}


def bucket(key='codex',used=25):
    return {'limitId':key,'primary':window(used),'secondary':None,'spendControlReached':False}


FAKE = r'''
import json,sys,time
mode=sys.argv[1]
def read(): return json.loads(input())
def emit(x): print(json.dumps(x),flush=True)
a=read(); assert a['method']=='initialize' and a['id']==1
if mode=='timeout': time.sleep(10)
if mode=='exit': sys.exit(0)
if mode=='large': print('x'*1100000,flush=True); sys.exit(0)
if mode=='bad': print('{',flush=True); sys.exit(0)
if mode=='duplicate': print('{"id":1,"id":1,"result":{}}',flush=True); sys.exit(0)
if mode=='request': emit({'id':99,'method':'account/login/start'}); sys.exit(0)
if mode=='wrong': emit({'id':True,'result':{}}); sys.exit(0)
if mode=='rpc': emit({'id':1,'error':{'message':'PRIVATE'}}); sys.exit(0)
emit({'id':1,'result':{}})
assert read()=={'method':'initialized'}
assert read()=={'id':2,'method':'account/rateLimits/read'}
emit({'method':'notice','params':{'secret':'PRIVATE'}})
emit({'id':2,'result':{'accountId':'PRIVATE','ordinaryUsageAllowed':True,'rateLimits':{'primary':{'usedPercent':92}}}})
time.sleep(10)
'''


class CodexTelemetryTests(unittest.TestCase):
    def test_multi_bucket_and_legacy_dedup(self):
        a,b=bucket(),bucket('PRIVATE',80)
        r=inspect({'rateLimits':a,'rateLimitsByLimitId':{'codex':a,'PRIVATE':b},'accountId':'PRIVATE','ordinaryUsageAllowed':True},100)
        self.assertEqual([w['remaining'] for w in r['windows']],[20,75])
        self.assertNotIn('PRIVATE',json.dumps(r))
        self.assertFalse(r['coverage_complete']); self.assertIsNone(r['eligible_to_resume'])
        self.assertEqual(r['support'],'unknown')
        self.assertTrue(all(w['error'] is None and w['measured_at'] is None for w in r['windows']))

    def test_alias_conflict_is_not_silent_dedup(self):
        r=inspect({'rateLimits':bucket(used=1),'rateLimitsByLimitId':{'codex':bucket()}},100)
        self.assertIn('legacy-alias-unresolved',r['issues'])
        self.assertEqual(len(r['windows']),2)

    def test_legacy_only_and_unknown_permissions(self):
        r=inspect({'rateLimits':{'primary':window()}},100)
        self.assertIn('legacy-only-view',r['issues'])
        self.assertIsNone(r['ordinary_usage_allowed'])
        self.assertIn('ordinary-permission-unknown',r['issues'])

    def test_denied_and_spend_signals_not_ignored(self):
        r=inspect({'ordinaryUsageAllowed':False,'rateLimitResetCredits':{},'rateLimits':dict(bucket(),credits={'balance':'PRIVATE'},spendControlReached=True,rateLimitReachedType='PRIVATE')},100)
        self.assertTrue({'ordinary-permission-denied','reset-credit-not-evaluated','credit-or-spend-limit-not-evaluated','spend-control-reached','provider-limit-reached-reported'}<=set(r['issues']))
        self.assertNotIn('PRIVATE',json.dumps(r))

    def test_unknown_fields_and_bad_windows(self):
        r=inspect({'PRIVATE':1,'rateLimits':{'PRIVATE':1,'primary':window(True),'secondary':dict(window(),PRIVATE=1)}},100)
        self.assertTrue({'unknown-response-fields','unknown-bucket-fields','invalid-window','unknown-window-fields'}<=set(r['issues']))
        self.assertNotIn('PRIVATE',json.dumps(r)); self.assertEqual(len(r['windows']),1)
        for value in (-1,101,25.5,'25'):
            self.assertIn('invalid-window',inspect({'rateLimits':{'primary':window(value)}},100)['issues'])

    def test_missing_and_elapsed_reset(self):
        r=inspect({'rateLimits':{'primary':window(100,99),'secondary':{'usedPercent':0}}},100)
        self.assertTrue({'reset-elapsed','reset-unknown','duration-unknown'}<=set(r['issues']))
        self.assertEqual([w['remaining'] for w in r['windows']],[0,100])
        self.assertIn('no-usable-windows',inspect({},100)['issues'])

    def test_invalid_bounded_map(self):
        for value in ([],{str(i):{} for i in range(33)},{'':{}}):
            with self.subTest(value=value),self.assertRaises(ProbeError): inspect({'rateLimitsByLimitId':value},100)
        with self.assertRaises(ProbeError): inspect({},True)

    def test_read_only_fake_child_and_redaction(self):
        r=read_once([sys.executable,'-u','-c',FAKE,'ok'],timeout=3)
        self.assertEqual(r['windows'][0]['remaining'],8)
        self.assertNotIn('PRIVATE',json.dumps(r)); self.assertIsNone(r['eligible_to_resume'])

    def test_transport_failures(self):
        for mode,reason in [('exit','server-exited'),('large','response-too-large'),('bad','invalid-json'),('duplicate','invalid-json'),('request','unexpected-server-request'),('wrong','unexpected-response-id'),('rpc','rpc-error')]:
            with self.subTest(mode=mode),self.assertRaisesRegex(ProbeError,reason): read_once([sys.executable,'-u','-c',FAKE,mode],timeout=3)
        with self.assertRaisesRegex(ProbeError,'timeout'): read_once([sys.executable,'-u','-c',FAKE,'timeout'],timeout=.2)
        with self.assertRaisesRegex(ProbeError,'spawn-failed'): read_once(['/nonexistent-continuum-probe'])

    def test_cli_explicit_opt_in_and_missing_binary(self):
        with patch('continuum.codex_telemetry.shutil.which',return_value=None) as which:
            self.assertEqual(main([]),2); which.assert_not_called()
            with contextlib.redirect_stdout(io.StringIO()) as out: self.assertEqual(main(['--read-quota']),3)
            self.assertEqual(json.loads(out.getvalue())['reason'],'codex-not-installed')


if __name__=='__main__': unittest.main()
