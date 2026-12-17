"""Resolve an explicitly selected, data-only native task profile."""

from copy import copy
from pathlib import Path
import tomllib

from continuum.capture import _path

from .protocol import TrialError, digest, require

PATH_LISTS = ('changes', 'context', 'verification_support')
LIMITS = {'seconds': (30, 300), 'max_turns': (1, 2),
          'min_tests': (1, 1000), 'task_ttl_seconds': (31, 8 * 86400)}
DEFAULTS = {'seconds': 120, 'max_turns': 1, 'min_tests': 1}


def resolve_profile(args):
    """Return resolved options and optional approval provenance without starting a task."""
    options = copy(args)
    if getattr(args, 'observe_on_limit', False):
        options.experimental_continuity = True
        options.activate_continuity_observation = True
        options.allow_initial_quota_read = True
        options.allow_quota_read = True
    profile = getattr(args, 'profile', None)
    if profile is None:
        for key, default in DEFAULTS.items():
            if getattr(options, key) is None:
                setattr(options, key, default)
        return options, Path.cwd(), None

    path = Path(profile).absolute()
    require(path.is_file() and not path.is_symlink(), 'project-profile-requires-regular-file')
    with path.open('rb') as stream:
        raw = stream.read(16385)
    require(len(raw) <= 16384, 'project-profile-too-large')
    try:
        parsed = tomllib.loads(raw.decode('utf-8'))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        raise TrialError('invalid-project-profile-toml') from None
    data = parsed.get('native')
    require(parsed.keys() == {'native'} and type(data) is dict
            and data.keys() <= {*PATH_LISTS, *LIMITS, 'workspace', 'test'},
            'unsupported-project-profile-field')
    workspace = data.get('workspace', '.')
    require(type(workspace) is str, 'invalid-project-workspace')
    if workspace != '.':
        _path(workspace)
    source = (path.parent / workspace).resolve(strict=True)
    require(source.is_dir() and source.is_relative_to(path.parent.resolve()), 'project-workspace-outside-profile')

    require(not args.experimental_change_dir, 'project-profile-requires-exact-file-scope')
    for field in PATH_LISTS:
        paths = data.get(field, [])
        require(type(paths) is list and len(paths) <= 16 and all(type(item) is str for item in paths)
                and len(paths) == len(set(paths)), 'invalid-project-profile-path-list')
        for item in paths:
            _path(item)
    # The task's explicit text criteria may name the files. Profile paths are a ceiling.
    options.change = args.change or sorted({criterion.partition('=')[0] for criterion in args.require_text})
    require('changes' in data and set(options.change) <= set(data['changes']),
            'project-task-exceeds-write-ceiling')
    if 'context' in data:
        requested = args.context or data['context']
        require(set(requested) <= set(data['context']), 'project-task-exceeds-context-ceiling')
        options.context = requested
    options.verification_support = sorted(set(data.get('verification_support', ())) | set(args.verification_support))

    if 'test' in data:
        require(type(data['test']) is str and args.test in (None, data['test']), 'project-verifier-changed')
        options.test = data['test']
    for name, (low, high) in LIMITS.items():
        value, override = data.get(name), getattr(args, name)
        if name in data:
            require(type(value) is int and low <= value <= high, 'invalid-project-profile-budget')
            require(override is None or (override >= value if name == 'min_tests' else override <= value),
                    'project-task-exceeds-profile-budget')
        if name != 'task_ttl_seconds' or options.experimental_continuity:
            resolved = override if override is not None else value
            setattr(options, name, DEFAULTS.get(name) if resolved is None else resolved)
    return options, source, {'path': str(path), 'digest': digest(raw)}
