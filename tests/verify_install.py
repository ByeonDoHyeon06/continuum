"""Build/install the Codex wheel and reopen state from the prior checkout without provider calls."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import venv
from zipfile import ZipFile


def check(repository, previous_ref, root):
    source, previous, project, state = (root / name for name in ('build-source', 'previous', 'project', 'state'))
    previous.mkdir()
    project.mkdir()
    state.mkdir(mode=0o700)
    env = {**os.environ, 'HOME': str(root), 'CODEX_HOME': str(root / 'codex'),
           'XDG_STATE_HOME': str(root / 'xdg'), 'PYTHONDONTWRITEBYTECODE': '1',
           'PIP_DISABLE_PIP_VERSION_CHECK': '1'}
    env.pop('PYTHONPATH', None)
    env.pop('PYTHONHOME', None)

    def call(argv, cwd, *, exit_code=0):
        proc = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=60)
        if proc.returncode != exit_code:
            raise RuntimeError(proc.stderr or proc.stdout)
        return proc.stdout.strip()

    source.mkdir()
    shutil.copytree(repository / 'continuum', source / 'continuum',
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for filename in ('pyproject.toml', 'README.en.md'):
        shutil.copy2(repository / filename, source / filename)
    call([sys.executable, '-m', 'pip', 'wheel', '--no-index', '--no-deps',
          '--no-build-isolation', '--wheel-dir', str(root), '.'], source)
    wheel, = root.glob('continuum_codex-*.whl')
    with ZipFile(wheel) as archive:
        members = archive.namelist()
        assert 'continuum/runtime/native_canary.py' in members
        assert not any(name.startswith(('experiments/', 'tests/')) for name in members)
    venv.create(root / 'venv', with_pip=False)
    python, cli = (root / 'venv' / 'bin' / name for name in ('python', 'continuum'))
    call([sys.executable, '-m', 'pip', '--python', python, 'install', '--no-index', '--no-deps', wheel], project)

    archive_path = root / 'previous.tar'
    call(['git', 'archive', '--format=tar', '--output', str(archive_path), previous_ref, 'continuum'], repository)
    with tarfile.open(archive_path) as archive:
        archive.extractall(previous, filter='data')

    database = state / 'tasks.db'
    request = root / 'request.txt'
    request.write_text('Synthetic retained task')
    selectors = ['--db', database, '--task', 'legacy-task', '--generation', '1']
    prior_cli = [sys.executable, '-m', 'continuum']
    registered = json.loads(call([*prior_cli, 'register', *selectors, '--request-file', request,
                                  '--workspace', project, '--expires-in', '3600', '--confirm'], previous))
    observed = json.loads(call([cli, 'status', *selectors], project))
    assert observed == registered and observed['state'] == 'registered'
    canceled = json.loads(call([cli, 'cancel', *selectors, '--revision', '0', '--confirm'], project))
    assert canceled['state'] == 'canceled'
    history = json.loads(call([cli, 'history', *selectors], project))
    assert [row['action'] for row in history['events']] == ['register', 'cancel']

    (project / 'example.py').write_text('VALUE = 1\n')
    (project / 'tests').mkdir()
    (project / 'tests' / 'test_example.py').write_text('import unittest\n')
    (project / 'continuum.toml').write_text('[native]\nchanges = ["example.py"]\n'
                                           'test = "test_example.py"\ntask_ttl_seconds = 600\n')
    call(['git', 'init', '-q', '-b', 'main'], project)
    call(['git', 'add', '.'], project)
    call(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
          'commit', '-qm', 'fixture'], project)
    preview = json.loads(call([cli, 'run-native', 'Improve the fixture.', '--profile', 'continuum.toml',
                              '--require-text', 'example.py=VALUE = 2', '--model', 'fixture-model',
                              '--effort', 'default', '--observe-on-limit', '--preview'], project))
    assert preview['state'] == 'preview' and preview['paths'] == ['example.py']
    assert preview['continuity']['quota_reads'] == 1 and not preview['continuity']['canary_turns']
    assert not (root / 'xdg').exists()
    version = call([cli, '--version'], project)
    assert version == 'continuum ' + wheel.name.split('-')[1]
    blocked_database = root / 'never-opened.db'
    blocked = json.loads(call([python, '-I', '-m', 'continuum.runtime.native_canary', '--db', blocked_database,
                              '--task', 'fixture', '--generation', '1', '--booked-revision', '1'],
                             project, exit_code=1))
    assert blocked['state'] == 'disabled' and not blocked_database.exists()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous-ref', required=True, help='previous source revision for the upgrade fixture')
    args = parser.parse_args()
    with TemporaryDirectory(prefix='continuum-wheel-') as temp:
        check(Path(__file__).resolve().parents[1], args.previous_ref, Path(temp))
    print('Installed wheel, legacy task status/cancel/history, project preview and closed worker gates verified.')


if __name__ == '__main__':
    main()
