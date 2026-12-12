"""M2.7c one-shot Codex read-only diagnostic, never execution telemetry."""
import argparse
import json
import os
import selectors
import shutil
import subprocess
import time

MAX_BYTES = 1024 * 1024
MAX_BUCKETS = 32


class ProbeError(ValueError):
    pass


def _positive(value):
    return type(value) is int and 0 < value < 2**63


def inspect(result, received_at, *, meter_alias=None):
    """Only report allowlisted values; never invent measurement time or precision."""
    if type(result) is not dict or not _positive(received_at):
        raise ProbeError('invalid-result')
    issues = {'coverage-unverified', 'measurement-time-unknown', 'precision-unknown', 'account-binding-unverified'}
    ordinary = result.get('ordinaryUsageAllowed')
    if type(ordinary) is not bool:
        ordinary = None
        issues.add('ordinary-permission-unknown')
    elif not ordinary:
        issues.add('ordinary-permission-denied')
    if set(result) - {'rateLimits','rateLimitsByLimitId','ordinaryUsageAllowed','accountId','rateLimitUpsell','rateLimitResetCredits'}:
        issues.add('unknown-response-fields')
    if result.get('rateLimitResetCredits') is not None:
        issues.add('reset-credit-not-evaluated')
    legacy = result.get('rateLimits')
    if type(legacy) is not dict:
        issues.add('missing-legacy-view')
    mapping = result.get('rateLimitsByLimitId')
    buckets = []
    if mapping is not None:
        if type(mapping) is not dict or len(mapping) > MAX_BUCKETS or any(type(k) is not str or not k or len(k)>256 for k in mapping):
            raise ProbeError('invalid-bucket-map')
        for i, key in enumerate(sorted(mapping)):
            value = mapping[key]
            if type(value) is dict and value.get('limitId') not in (None,key):
                issues.add('bucket-id-mismatch')
            consistent = type(value) is dict and value.get('limitId') in (None, key)
            label = meter_alias(key) if consistent and meter_alias else f'bucket-{i+1}'
            buckets.append((label, value))
        if type(legacy) is dict:
            key = legacy.get('limitId')
            if type(key) is not str or key not in mapping or legacy != mapping[key]:
                issues.add('legacy-alias-unresolved')
                buckets.append(('legacy',legacy))
    elif type(legacy) is dict:
        issues.add('legacy-only-view')
        key = legacy.get('limitId')
        label = meter_alias(key) if meter_alias and type(key) is str and 0 < len(key) <= 256 else 'legacy'
        buckets.append((label, legacy))
    windows = []
    for label,bucket in buckets:
        if type(bucket) is not dict:
            issues.add('invalid-bucket'); continue
        if set(bucket) - {'limitId','limitName','normalModelSlug','planType','primary','secondary','credits','individualLimit','spendControlReached','rateLimitReachedType'}:
            issues.add('unknown-bucket-fields')
        if bucket.get('credits') is not None or bucket.get('individualLimit') is not None:
            issues.add('credit-or-spend-limit-not-evaluated')
        spend = bucket.get('spendControlReached')
        if spend is True: issues.add('spend-control-reached')
        elif spend is not False: issues.add('spend-control-unknown')
        if bucket.get('rateLimitReachedType') is not None:
            issues.add('provider-limit-reached-reported')
        count = len(windows)
        for kind in ('primary','secondary'):
            w = bucket.get(kind)
            if w is None: continue
            if type(w) is not dict or type(w.get('usedPercent')) is not int or not 0 <= w['usedPercent'] <= 100:
                issues.add('invalid-window'); continue
            if set(w) - {'usedPercent','resetsAt','windowDurationMins'}: issues.add('unknown-window-fields')
            reset, duration = w.get('resetsAt'), w.get('windowDurationMins')
            if not _positive(reset): reset=None; issues.add('reset-unknown')
            elif reset <= received_at: issues.add('reset-elapsed')
            if not _positive(duration): duration=None; issues.add('duration-unknown')
            windows.append({'bucket':label,'window':kind,'unit':'percent','remaining':100-w['usedPercent'],
                            'capacity':100,'error':None,'measured_at':None,'reset_at':reset,'duration_minutes':duration})
        if len(windows)==count: issues.add('bucket-without-windows')
    if not windows: issues.add('no-usable-windows')
    return {'schema_version':1,'source':'codex-app-server-read','support':'unknown','received_at':received_at,
            'coverage_complete':False,'ordinary_usage_allowed':ordinary,'eligible_to_resume':None,
            'windows':windows,'issues':sorted(issues)}


def _unique(pairs):
    result = {}
    for k,v in pairs:
        if k in result: raise ProbeError('duplicate-json-key')
        result[k]=v
    return result


def _constant(_):
    raise ProbeError('invalid-json')


def read_once(command, *, timeout=10):
    """Dedicated POSIX child, one initialize and one quota read; no retry."""
    if os.name!='posix' or type(timeout) not in (int,float) or not 0 < timeout <= 30:
        raise ProbeError('unsupported-probe-config')
    try:
        child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    except OSError as e:
        raise ProbeError('spawn-failed') from e
    deadline=time.monotonic()+timeout
    try:
        def send(msg):
            child.stdin.write(json.dumps(msg,separators=(',',':')).encode()+b'\n'); child.stdin.flush()
        send({'id':1,'method':'initialize','params':{'clientInfo':{'name':'continuum_telemetry_probe','version':'0.0.0'}}})
        stage=1; pending=b''; total=0
        with selectors.DefaultSelector() as sel:
            sel.register(child.stdout,selectors.EVENT_READ)
            while True:
                left=deadline-time.monotonic()
                if left<=0 or not sel.select(left): raise ProbeError('timeout')
                chunk=os.read(child.stdout.fileno(),65536)
                if not chunk: raise ProbeError('server-exited')
                total+=len(chunk)
                if total>MAX_BYTES: raise ProbeError('response-too-large')
                pending+=chunk
                while b'\n' in pending:
                    if time.monotonic()>=deadline: raise ProbeError('timeout')
                    line,pending=pending.split(b'\n',1)
                    if not line.strip(): continue
                    try: msg=json.loads(line,object_pairs_hook=_unique,parse_constant=_constant)
                    except (ValueError,UnicodeError,RecursionError) as e: raise ProbeError('invalid-json') from e
                    if type(msg) is not dict: raise ProbeError('invalid-message')
                    if 'method' in msg:
                        if type(msg['method']) is not str or 'id' in msg: raise ProbeError('unexpected-server-request')
                        continue
                    if type(msg.get('id')) is not int or msg['id']!=stage: raise ProbeError('unexpected-response-id')
                    if 'error' in msg: raise ProbeError('rpc-error')
                    if type(msg.get('result')) is not dict: raise ProbeError('invalid-result')
                    if stage==2: return inspect(msg['result'],int(time.time()))
                    stage=2
                    send({'method':'initialized'}); send({'id':2,'method':'account/rateLimits/read'})
    except OSError as e:
        raise ProbeError('transport-error') from e
    finally:
        child.kill()
        child.wait(timeout=2)
        child.stdin.close(); child.stdout.close()


def main(argv=None):
    p=argparse.ArgumentParser(description='One-shot local quota diagnostic; no task execution')
    p.add_argument('--read-quota',action='store_true'); a=p.parse_args(argv)
    if not a.read_quota: return 2
    binary=shutil.which('codex')
    if not binary:
        print(json.dumps({'status':'blocked','reason':'codex-not-installed'})); return 3
    try: report=read_once([binary,'app-server','--listen','stdio://'])
    except (ProbeError,OSError,subprocess.TimeoutExpired):
        print(json.dumps({'status':'blocked','reason':'read-failed'})); return 4
    print(json.dumps(report,indent=2)); return 0 if report['windows'] else 5


if __name__=='__main__':
    raise SystemExit(main())
