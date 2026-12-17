"""Bounded structured verification feedback from unittest's stderr."""

import re

NAME = r'[A-Za-z_][A-Za-z0-9_]{0,63}'
TEST = re.compile(rf'^(FAIL|ERROR): (test_{NAME}) \(({NAME}(?:\.{NAME}){{0,5}})\)$')
FRAME = re.compile(rf'^  File "([^"\r\n]{{1,512}})", line ([1-9][0-9]{{0,6}}), in ({NAME}|<module>)$')
ERROR = re.compile(rf'^({NAME}(?:Error|Exception|Failure))(?::.*)?$')
ATTRIBUTE = re.compile(rf"^AttributeError: '({NAME})' object has no attribute '({NAME})'$")


def completed_unittest(result, minimum):
    if type(result) is not dict or type(result.get('exitCode')) is not int or result['exitCode'] != 0:
        return False
    stderr = result.get('stderr')
    if type(stderr) is not str or len(stderr) > 8192 or result.get('timedOut') or result.get('outputTruncated'):
        return False
    counts = re.findall(r'^Ran ([0-9]{1,7}) tests? in [0-9.]+s$', stderr, re.MULTILINE)
    return len(counts) == 1 and int(counts[0]) >= minimum and re.search(r'^OK\s*\Z', stderr, re.MULTILINE) is not None


def test_diagnostics(stderr, workspace, tracked_paths):
    """Keep identifiers and committed source locations. Drop raw messages, source and absolute paths."""
    tests = []
    current = None
    prefix = str(workspace) + '/'
    for line in stderr[:8192].splitlines():
        if header := TEST.fullmatch(line):
            if len(tests) == 4:
                break
            kind, method, owner = header.groups()
            name = owner + '.' + method
            if len(name) > 160:
                current = None
                continue
            current = {'test': name, 'kind': kind, 'frames': []}
            tests.append(current)
        elif current is not None and (frame := FRAME.fullmatch(line)):
            path, number, function = frame.groups()
            if path.startswith(prefix):
                path = path[len(prefix):]
            if len(path) <= 160 and path in tracked_paths and len(current['frames']) < 4:
                current['frames'].append({'path': path, 'line': int(number), 'function': function})
        elif current is not None and (error := ERROR.fullmatch(line)):
            current['error_type'] = error[1]
            if attribute := ATTRIBUTE.fullmatch(line):
                current['attribute'] = {'type': attribute[1], 'missing': attribute[2]}
    return tests
