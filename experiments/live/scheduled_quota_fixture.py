"""Offline scheduled quota callback rehearsal. Uses a file-only provider reply."""

from contextlib import closing
from pathlib import Path

from continuum.codex_adapter import MAX_REPLY_BYTES, _parse
from continuum.lifecycle import ContractError
from continuum.quota_observer import ShadowObserver
from continuum.store import OfflineTaskStore
from continuum.systemd_wake import SystemdWake


def refresh_once(database, shadow, identifier, projected, current, reply):
    """Exercise callback ownership and Shadow persistence without auth or network."""
    with closing(OfflineTaskStore(database, existing_only=True)) as store:
        claimed = SystemdWake(store).claim(identifier, projected, current)
        if claimed != 'synthetic-lease-claimed':
            return claimed
    # An already-consumed Wake is never retried, including after a failed read.
    path = Path(reply)
    if path.is_symlink() or not path.is_file():
        raise ContractError('fixture reply required')
    with path.open('rb') as stream:
        fresh = _parse(stream.read(MAX_REPLY_BYTES + 1), 5)
    with closing(ShadowObserver(shadow)) as observer:
        observer.request(current.now)
        ticket = observer.claim(current.now)
        if ticket is None:
            return 'shadow-read-not-claimed'
        if not observer.ingest(ticket, fresh, current.now):
            return 'shadow-scope-or-response-unverified'
        return 'shadow-observed'
