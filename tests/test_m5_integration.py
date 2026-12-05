"""M5 integration review: exercise trusted generated bundles outside the checkout."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile, ZIP_STORED

from continuum.lifecycle import ContractError
from continuum.packaging import build_bundle, inspect_bundle, MANIFEST, setup_status


class M5IntegrationTests(unittest.TestCase):
    def test_extracted_skill_cli_for_all_targets(self):
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for provider in ('codex', 'claude-code', 'gemini-cli'):
                with self.subTest(provider=provider):
                    bundle = root / (provider + '.zip')
                    build_bundle(source, provider, bundle)
                    self.assertFalse(inspect_bundle(bundle, provider)['live_execution_authorized'])
                    target = root / provider
                    target.mkdir()
                    # This is our own generated, inspected archive, not external input.
                    with ZipFile(bundle) as archive:
                        archive.extractall(target)
                    cwd = target / 'continuum'
                    self.assertTrue((cwd / 'SKILL.md').is_file())
                    def run(*args):
                        return json.loads(subprocess.check_output(
                            [sys.executable, '-E', '-s', '-m', 'continuum', *args],
                            cwd=cwd, timeout=30))
                    status = run('setup-status', '--provider', provider)
                    self.assertEqual(status['mode'], 'offline-only')
                    self.assertIsNone(status['cli_version'])
                    self.assertFalse(status['live_execution_authorized'])
                    report = run('bundle-status', '--provider', provider, '--bundle', str(bundle))
                    self.assertFalse(report['authenticity_verified'])
                    demo = run('demo')
                    for trace in demo.values():
                        self.assertEqual(trace['mode'], 'simulation-only')
                        self.assertEqual(trace['states'][-1], 'completed')
                        self.assertFalse(trace['pending_wake'])
                    self.assertEqual(set(demo), {'same-session', 'explicit-transfer'})

    def test_minimum_runtime_matches_m0_decision(self):
        from unittest.mock import patch
        for version, expected in (((3, 10, 9), False), ((3, 11, 0), True)):
            with patch('continuum.packaging.sys.version_info', version):
                self.assertIs(setup_status('codex')['python_minimum_met'], expected)

    def test_manifest_strict_schema_and_duplicate_keys(self):
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / 'bundle.zip'
            build_bundle(source, 'codex', original)
            with ZipFile(original) as z:
                entries = [(i, z.read(i)) for i in z.infolist()]
            manifest = dict((i.filename, raw) for i, raw in entries)[MANIFEST]
            for index, changed in enumerate((
                    manifest.replace(b'"schema":1', b'"schema":true'),
                    manifest.replace(b'"schema":1', b'"schema":1,"schema":1'))):
                self.assertNotEqual(manifest, changed)
                bad = root / (str(index) + '.zip')
                with ZipFile(bad, 'w', compression=ZIP_STORED) as z:
                    for i, raw in entries:
                        z.writestr(i, changed if i.filename == MANIFEST else raw)
                with self.assertRaises(ContractError):
                    inspect_bundle(bad, 'codex')


if __name__ == '__main__':
    unittest.main()
