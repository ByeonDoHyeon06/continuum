from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile, ZIP_STORED
from continuum.lifecycle import ContractError
from continuum.packaging import FILES, MANIFEST, build_bundle, inspect_bundle, setup_status


class PackagingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'source'
        self.root.mkdir()
        self.output = Path(tmp.name) / 'bundle.zip'
        for rel in FILES:
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(rel.encode())
        (self.root / '.env').write_text('private')

    def test_all_platforms_advisory(self):
        for provider, location in [('codex', '.agents/skills'), ('claude-code', '.claude/skills'),
                                   ('gemini-cli', '.gemini/skills')]:
            report = setup_status(provider, cli_version='1.2.3')
            self.assertEqual(report['user_skill_location'], '~/' + location + '/continuum')
            self.assertEqual(report['cli_compatibility'], 'unknown')
            self.assertFalse(report['live_execution_authorized'])

    def test_invalid_version_or_target(self):
        for version in ('latest', '1', '1.2.3\n', 'x'*100, 1):
            with self.assertRaises(ContractError):
                setup_status('codex', cli_version=version)
        with self.assertRaises(ContractError):
            setup_status('other')

    def test_repeatable_bundle_and_no_secrets(self):
        first = build_bundle(self.root, 'codex', self.output)
        other = self.output.with_name('other.zip')
        second = build_bundle(self.root, 'codex', other)
        self.assertEqual(first, second)
        self.assertEqual(self.output.read_bytes(), other.read_bytes())
        with ZipFile(self.output) as archive:
            self.assertNotIn('continuum/.env', archive.namelist())
            self.assertEqual(set(archive.namelist()), {'continuum/'+p for p in FILES}|{MANIFEST})
        self.assertFalse(inspect_bundle(self.output, 'codex')['authenticity_verified'])

    def test_no_overwrite(self):
        self.output.write_bytes(b'existing')
        with self.assertRaises(FileExistsError):
            build_bundle(self.root, 'codex', self.output)
        self.assertEqual(self.output.read_bytes(), b'existing')

    def test_missing_and_symlink_inputs(self):
        p = self.root / 'SKILL.md'
        p.unlink()
        with self.assertRaises(ContractError):
            build_bundle(self.root, 'codex', self.output)
        p.symlink_to(self.root / '.env')
        with self.assertRaises(ContractError):
            build_bundle(self.root, 'codex', self.output)
        self.assertFalse(self.output.exists())

    def test_foreign_target_and_extra_member(self):
        build_bundle(self.root, 'codex', self.output)
        with self.assertRaises(ContractError):
            inspect_bundle(self.output, 'gemini-cli')
        with ZipFile(self.output, 'a', compression=ZIP_STORED) as archive:
            archive.writestr('../unexpected', b'bad')
        with self.assertRaises(ContractError):
            inspect_bundle(self.output, 'codex')

    def test_actual_repository_bundle(self):
        root = Path(__file__).resolve().parents[1]
        report = build_bundle(root, 'claude-code', self.output)
        self.assertEqual(report['files'], len(FILES))
        self.assertEqual(inspect_bundle(self.output, 'claude-code')['integrity'],
                         'matches-embedded-manifest')


if __name__ == '__main__':
    unittest.main()
