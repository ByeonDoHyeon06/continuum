"""M5.6 offline skill bundle and advisory setup diagnostics, no provider I/O."""
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
from zipfile import ZIP_STORED, ZipFile, ZipInfo, BadZipFile

from .lifecycle import ContractError

SCHEMA = 1
MAX_FILE = 1024 * 1024
MAX_TOTAL = 8 * MAX_FILE
PLATFORMS = {
    'codex': '.agents/skills',
    'claude-code': '.claude/skills',
    'gemini-cli': '.gemini/skills',
}
# Explicit audited source inventory; never glob a live checkout.
FILES = (
    'SKILL.md',
    'continuum/__init__.py',
    'continuum/__main__.py',
    'continuum/adapters.py',
    'continuum/baseline.py',
    'continuum/calibration.py',
    'continuum/capture.py',
    'continuum/claude_adapter.py',
    'continuum/codec.py',
    'continuum/codex_adapter.py',
    'continuum/codex_telemetry.py',
    'continuum/context_eta.py',
    'continuum/context_experiment.py',
    'continuum/demo.py',
    'continuum/drain.py',
    'continuum/eligibility.py',
    'continuum/eta.py',
    'continuum/eta_experiment.py',
    'continuum/gemini_adapter.py',
    'continuum/handoff.py',
    'continuum/host_lifecycle.py',
    'continuum/learning.py',
    'continuum/lease.py',
    'continuum/lifecycle.py',
    'continuum/multicycle.py',
    'continuum/operator.py',
    'continuum/packaging.py',
    'continuum/portability.py',
    'continuum/quota_recheck.py',
    'continuum/reconciliation.py',
    'continuum/replay.py',
    'continuum/reserve.py',
    'continuum/scheduler.py',
    'continuum/shadow.py',
    'continuum/simulation.py',
    'continuum/store.py',
    'continuum/usage.py',
    'docs/README.md',
    'docs/decisions.md',
    'docs/design/adapter-contract.md',
    'docs/design/architecture.md',
    'docs/design/calibration-contract.md',
    'docs/design/capture-contract.md',
    'docs/design/claude-adapter-contract.md',
    'docs/design/codex-adapter-contract.md',
    'docs/design/codex-telemetry-contract.md',
    'docs/design/compatibility.md',
    'docs/design/context-eta-contract.md',
    'docs/design/drain-contract.md',
    'docs/design/e2e-contract.md',
    'docs/design/eligibility-contract.md',
    'docs/design/eta-contract.md',
    'docs/design/evaluation.md',
    'docs/design/fault-injection-contract.md',
    'docs/design/gemini-adapter-contract.md',
    'docs/design/handoff-contract.md',
    'docs/design/host-lifecycle-contract.md',
    'docs/design/hosted-api-research.md',
    'docs/design/learning-contract.md',
    'docs/design/lease-contract.md',
    'docs/design/lifecycle-contract.md',
    'docs/design/m2-offline-disposition.md',
    'docs/design/m5-integration-review.md',
    'docs/design/m5-offline-disposition.md',
    'docs/design/m5-transfer-conformance.md',
    'docs/design/m6-benchmark-protocol.md',
    'docs/design/m6-offline-disposition.md',
    'docs/design/m6-replay-execution.md',
    'docs/design/multicycle-contract.md',
    'docs/design/operator-contract.md',
    'docs/design/packaging-contract.md',
    'docs/design/product.md',
    'docs/design/quota-contract.md',
    'docs/design/quota-recheck-contract.md',
    'docs/design/reconciliation-contract.md',
    'docs/design/recovery.md',
    'docs/design/replay-contract.md',
    'docs/design/scheduler-contract.md',
    'docs/design/security.md',
    'docs/design/shadow-contract.md',
    'docs/design/skill-contract.md',
    'docs/design/storage-contract.md',
    'docs/design/task-portability.md',
    'docs/design/usage-policy.md',
    'docs/milestones/m0-foundation.md',
    'docs/milestones/m1-lifecycle.md',
    'docs/milestones/m2-reserve.md',
    'docs/milestones/m3-checkpoint.md',
    'docs/milestones/m4-resume.md',
    'docs/milestones/m5-adapters.md',
    'docs/milestones/m6-evaluation.md',
    'docs/milestones/m7-release.md',
    'docs/research/m0-codex-read-probe.md',
    'docs/research/m0-disposition.md',
    'docs/research/m0-feasibility.md',
    'docs/roadmap.md',
    'evidence/m1/lifecycle.md',
    'evidence/m1/operator.md',
    'evidence/m1/portability.md',
    'evidence/m1/skill-simulation.md',
    'evidence/m1/storage.md',
    'evidence/m2/calibration.md',
    'evidence/m2/codex-telemetry.md',
    'evidence/m2/context-eta.md',
    'evidence/m2/eligibility.md',
    'evidence/m2/eta-redesign.md',
    'evidence/m2/integration-review.md',
    'evidence/m2/learning.md',
    'evidence/m2/multicycle.md',
    'evidence/m2/quota-reserve.md',
    'evidence/m2/replay.md',
    'evidence/m2/shadow.md',
    'evidence/m3/capture.md',
    'evidence/m3/drain.md',
    'evidence/m3/fault-injection.md',
    'evidence/m3/handoff.md',
    'evidence/m3/reconciliation.md',
    'evidence/m4/e2e.md',
    'evidence/m4/host-lifecycle.md',
    'evidence/m4/lease.md',
    'evidence/m4/quota-recheck.md',
    'evidence/m4/scheduler.md',
    'evidence/m5/adapter-contract.md',
    'evidence/m5/claude-adapter.md',
    'evidence/m5/codex-adapter.md',
    'evidence/m5/gemini-adapter.md',
    'evidence/m5/integration-review.md',
    'evidence/m5/packaging.md',
    'evidence/m5/transfer-conformance.md',
    'evidence/m6/protocol.md',
)
MANIFEST = 'continuum/bundle-manifest.json'


def _platform(provider):
    if type(provider) is not str or provider not in PLATFORMS:
        raise ContractError('unsupported packaging target')
    return PLATFORMS[provider]


def _version(value):
    if value is not None and (type(value) is not str or len(value) > 64
            or re.fullmatch(r'v?[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?', value) is None):
        raise ContractError('invalid supplied CLI version')
    return value


def setup_status(provider, *, cli_version=None):
    """Supplied version is advisory; no PATH, config, auth or process inspection."""
    location = _platform(provider)
    version = _version(cli_version)
    return {'schema': SCHEMA, 'provider': provider,
            'user_skill_location': '~/' + location + '/continuum',
            'project_skill_location': location + '/continuum',
            'python_version': '.'.join(map(str, sys.version_info[:3])),
            'python_minimum_met': sys.version_info >= (3, 11),
            'cli_version': version, 'cli_version_source': 'caller' if version else 'unknown',
            'cli_compatibility': 'unknown', 'auth_mode': 'unknown',
            'live_execution_authorized': False, 'mode': 'offline-only'}


def _read(root, rel):
    p = root
    for part in rel.split('/'):
        p = p / part
        if p.is_symlink():
            raise ContractError('bundle symlink rejected')
    if not p.is_file() or p.stat().st_size > MAX_FILE:
        raise ContractError('bundle input missing or oversized')
    with p.open('rb') as f:
        data = f.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise ContractError('bundle input oversized')
    return data


def _entry(name, data, archive):
    info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    info.compress_type = ZIP_STORED
    archive.writestr(info, data)


def build_bundle(root, provider, output):
    """Build from an explicitly trusted local source, never install or overwrite."""
    _platform(provider)
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ContractError('invalid bundle source')
    root = root.resolve(strict=True)
    data = {}
    total = 0
    for rel in FILES:
        raw = _read(root, rel)
        total += len(raw)
        if total > MAX_TOTAL:
            raise ContractError('bundle total exceeds limit')
        data['continuum/' + rel] = raw
    manifest = {'schema': SCHEMA, 'provider': provider, 'mode': 'offline-only',
                'files': {name: sha256(raw).hexdigest() for name, raw in data.items()}}
    stream = io.BytesIO()
    with ZipFile(stream, 'w') as archive:
        for name, raw in sorted(data.items()):
            _entry(name, raw, archive)
        _entry(MANIFEST, json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode(), archive)
    raw = stream.getvalue()
    # Exclusive create: reject existing output, including dangling symlinks.
    with Path(output).open('xb') as f:
        f.write(raw)
    return {'provider': provider, 'mode': 'offline-only', 'files': len(data),
            'sha256': sha256(raw).hexdigest(), 'bytes': len(raw)}


def _manifest_pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ContractError('duplicate manifest key')
        result[key] = value
    return result


def inspect_bundle(path, provider):
    """Check archive shape and integrity without extracting or executing anything."""
    _platform(provider)
    expected = {'continuum/' + rel for rel in FILES}
    p = Path(path)
    if p.is_symlink() or not p.is_file() or p.stat().st_size > MAX_TOTAL + MAX_FILE:
        raise ContractError('invalid bundle file')
    try:
        with ZipFile(p) as archive:
            entries = archive.infolist()
            names = [e.filename for e in entries]
            if len(names) != len(set(names)) or set(names) != expected | {MANIFEST}:
                raise ContractError('unexpected bundle inventory')
            if any(e.file_size > MAX_FILE or e.compress_type != ZIP_STORED
                   or stat.S_IFMT(e.external_attr >> 16) != stat.S_IFREG for e in entries):
                raise ContractError('invalid bundle entry')
            if sum(e.file_size for e in entries) > MAX_TOTAL + MAX_FILE:
                raise ContractError('bundle size exceeds limit')
            manifest = json.loads(archive.read(MANIFEST), object_pairs_hook=_manifest_pairs)
            if type(manifest) is not dict or type(manifest.get('schema')) is not int:
                raise ContractError('invalid bundle schema')
            hashes = {name: sha256(archive.read(name)).hexdigest() for name in expected}
            if manifest != {'schema': SCHEMA, 'provider': provider,
                            'mode': 'offline-only', 'files': hashes}:
                raise ContractError('bundle manifest mismatch')
    except (BadZipFile, UnicodeError, ValueError, RuntimeError, OSError) as exc:
        raise ContractError('invalid bundle') from exc
    return {'provider': provider, 'integrity': 'matches-embedded-manifest',
            'files': len(expected), 'authenticity_verified': False,
            'live_execution_authorized': False}
