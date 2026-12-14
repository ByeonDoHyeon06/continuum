"""Bounded structured verification feedback from unittest's stderr."""

import re

NAME = r'[A-Za-z_][A-Za-z0-9_]{0,63}'
TEST = re.compile(rf'^(FAIL|ERROR): (test_{NAME}) \(({NAME}(?:\.{NAME}){{0,5}})\)$')
FRAME = re.compile(rf'^  File "([^"\r\n]{{1,512}})", line ([1-9][0-9]{{0,6}}), in ({NAME}|<module>)$')
ERROR = re.compile(rf'^({NAME}(?:Error|Exception|Failure))(?::.*)?$')
ATTRIBUTE = re.compile(rf"^AttributeError: '({NAME})' object has no attribute '({NAME})'$")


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
