"""M3.2 explicit synthetic capture in a trusted, shared local Git workspace."""
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import subprocess
from time import monotonic

from .drain import BoundaryEvent, DrainEpisode, DrainStatus, Operation
from .lifecycle import is_restart_trial, ContractError, State, Task, _digest, _integer, _ref
from .portability import CriterionEvidence, PortableCheckpoint, fingerprint

MAX_FILES = 128
MAX_FILE = 4 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024
PREFIX = 'capture:v1:'


def _path(value):
    if type(value) is not str or len(value) > 240 or not re.fullmatch(r'[A-Za-z0-9_./-]+', value):
        raise ContractError('unsupported artifact path')
    parts = value.split('/')
    if any(not p or p in ('.','..') or p.startswith('.') or p.lower() in ('secrets','credentials','node_modules') or p.lower().endswith(('.pem','.key','.p12','.pfx')) for p in parts):
        raise ContractError('excluded artifact path')


def _oid(value):
    if type(value) is not str or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}',value):
        raise ContractError('invalid Git object identity')


@dataclass(frozen=True, slots=True)
class Artifact:
    path: str
    status: str
    index_oid: str | None
    index_digest: str | None
    index_mode: str | None
    worktree_digest: str | None
    worktree_mode: str | None

    def __post_init__(self):
        _path(self.path)
        if self.status != '??' and (len(self.status)!=2 or self.status=='  ' or any(x not in ' AMD' for x in self.status)):
            raise ContractError('unsupported artifact status')
        if (self.index_oid is None)!=(self.index_digest is None) or (self.index_oid is None)!=(self.index_mode is None):
            raise ContractError('incomplete index evidence')
        if self.index_oid is not None:
            _oid(self.index_oid); _digest(self.index_digest)
            if self.index_mode not in ('100644','100755'): raise ContractError('unsupported index mode')
        if (self.worktree_digest is None)!=(self.worktree_mode is None): raise ContractError('incomplete worktree evidence')
        if self.worktree_digest is not None:
            _digest(self.worktree_digest)
            if self.worktree_mode not in ('100644','100755'): raise ContractError('unsupported worktree mode')
        if (self.index_oid is None)!=(self.status=='??' or self.status[0]=='D') or (self.worktree_digest is None)!=(self.status[1]=='D' or self.status[0]=='D' and self.status[1]==' '):
            raise ContractError('artifact status/content mismatch')


@dataclass(frozen=True, slots=True)
class WorkspaceManifest:
    root_digest: str
    head: str
    branch: str
    artifacts: tuple[Artifact,...]

    def __post_init__(self):
        _digest(self.root_digest); _oid(self.head); _ref(self.branch)
        if type(self.artifacts) is not tuple or len(self.artifacts)>MAX_FILES or any(type(a) is not Artifact for a in self.artifacts):
            raise ContractError('invalid artifact manifest')
        paths=tuple(a.path for a in self.artifacts)
        if paths!=tuple(sorted(set(paths))): raise ContractError('unsorted or duplicate artifact paths')


def capture_workspace(root, allowed_paths, *, explicitly_authorized=False, allow_subset=False, reject_ignored=False,
                      deadline=None, allowed_directories=()):
    """Read-only Git inventory and bytes hashes. Only trusted synthetic repos.

    Not a snapshot or a sandbox: the caller must keep the workspace quiescent.
    Git config/attributes and all paths must be trusted by the caller.
    """
    if explicitly_authorized is not True: raise ContractError('explicit capture permission required')
    if type(allowed_paths) is not tuple or len(allowed_paths)>MAX_FILES: raise ContractError('invalid allowlist')
    for p in allowed_paths: _path(p)
    if len(set(allowed_paths))!=len(allowed_paths): raise ContractError('duplicate allowlist path')
    if type(allowed_directories) is not tuple or len(allowed_directories) > 4 or (allowed_directories and not allow_subset):
        raise ContractError('invalid directory allowlist')
    for p in allowed_directories: _path(p)
    try: root=Path(root).resolve(strict=True)
    except OSError as e: raise ContractError('workspace unavailable') from e
    env={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull,GIT_OPTIONAL_LOCKS='0',GIT_TERMINAL_PROMPT='0',LC_ALL='C')
    def git(*args, limit=1024*1024):
        timeout = 10 if deadline is None else min(10, deadline - monotonic())
        if timeout <= 0:
            raise ContractError('workspace inspection deadline expired')
        try:
            r=subprocess.run(['git','-c','core.fsmonitor=false','-c','core.hooksPath='+os.devnull,'-C',str(root),*args],env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=timeout,check=True)
        except (OSError,subprocess.SubprocessError) as e: raise ContractError('Git inspection failed') from e
        if len(r.stdout)>limit: raise ContractError('Git response bound exceeded')
        return r.stdout
    if os.fsdecode(git('rev-parse','--show-toplevel').rstrip(b'\n'))!=str(root): raise ContractError('workspace root mismatch')
    def inventory():
        head=git('rev-parse','--verify','HEAD').decode('ascii').strip(); _oid(head)
        # A detached HEAD is deliberately unsupported in this slice.
        branch=git('symbolic-ref','--short','HEAD').decode('ascii').strip()
        index_flags=git('ls-files','-v','-z')
        if any(row[:1]!=b'H' for row in index_flags.split(b'\0')[:-1]):
            raise ContractError('unsupported index visibility flags')
        args = ['status', '--porcelain=v1', '-z', '--untracked-files=all', '--no-renames', '--ignore-submodules=none']
        if reject_ignored:
            args.append('--ignored=matching')
        status = git(*args)
        changes={}
        for raw in status.split(b'\0')[:-1]:
            try: flag=raw[:2].decode('ascii'); path=raw[3:].decode('ascii')
            except UnicodeError as e: raise ContractError('unsupported changed path') from e
            _path(path)
            if (len(raw)<4 or raw[2:3]!=b' ' or path in changes or len(changes)>=MAX_FILES
                    or (path not in allowed_paths and not any(path.startswith(directory + '/') for directory in allowed_directories))):
                raise ContractError('changed path not uniquely allowlisted')
            if flag!='??' and (flag=='  ' or any(c not in ' AMD' for c in flag)):
                raise ContractError('unsupported Git state')
            changes[path]=flag
        if not allow_subset and set(changes)!=set(allowed_paths): raise ContractError('allowlist does not match changed inventory')
        return head,branch,changes
    total=0
    def digest(data):
        nonlocal total
        total+=len(data)
        if total>MAX_TOTAL: raise ContractError('artifact byte bound exceeded')
        return sha256(data).hexdigest()
    def inspect_once():
        head,branch,changes=inventory(); artifacts=[]
        for path,flag in sorted(changes.items()):
            ix=git('ls-files','--stage','-z','--',path)
            oid=ixdigest=ixmode=None
            if ix:
                try:
                    meta,actual=ix[:-1].split(b'\t',1); ixmode,oid,stage=meta.decode('ascii').split()
                except (ValueError,UnicodeError) as e: raise ContractError('invalid index entry') from e
                if actual!=path.encode('ascii') or stage!='0' or ixmode not in ('100644','100755'): raise ContractError('unsupported index entry')
                _oid(oid)
                if int(git('cat-file','-s',oid))>MAX_FILE: raise ContractError('artifact too large')
                ixdigest=digest(git('cat-file','blob',oid,limit=MAX_FILE))
            current=root
            for part in path.split('/')[:-1]:
                current=current/part
                if current.is_symlink() or not current.is_dir(): raise ContractError('unsafe artifact ancestor')
            full=root/path; wd=mode=None
            try: info=full.lstat()
            except FileNotFoundError: info=None
            if info is not None:
                if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_size>MAX_FILE: raise ContractError('unsafe or oversized worktree artifact')
                fd=os.open(full,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
                with os.fdopen(fd,'rb') as f:
                    opened=os.fstat(f.fileno())
                    if (opened.st_dev,opened.st_ino)!=(info.st_dev,info.st_ino) or not stat.S_ISREG(opened.st_mode): raise ContractError('artifact changed during open')
                    raw=f.read(MAX_FILE+1); after=os.fstat(f.fileno())
                    if len(raw)>MAX_FILE or (opened.st_size,opened.st_mtime_ns,opened.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns): raise ContractError('artifact changed during read')
                wd=digest(raw); mode='100755' if info.st_mode & stat.S_IXUSR else '100644'
            artifacts.append(Artifact(path,flag,oid,ixdigest,ixmode,wd,mode))
        if inventory()!=(head,branch,changes): raise ContractError('workspace changed during capture')
        return WorkspaceManifest(sha256(os.fsencode(root)).hexdigest(),head,branch,tuple(artifacts))
    try:
        a=inspect_once(); total=0; b=inspect_once()
    except (OSError,UnicodeError,ValueError) as e:
        if isinstance(e,ContractError): raise
        raise ContractError('workspace inspection failed') from e
    if a!=b: raise ContractError('workspace changed during capture')
    return a


@dataclass(frozen=True, slots=True)
class ReceivedBoundary:
    event: BoundaryEvent
    received_at: int


@dataclass(frozen=True, slots=True)
class CaptureEvidence:
    source: Task
    started_at: int
    deadline: int
    operations: tuple[Operation,...]
    inventory_receipt: str
    events: tuple[ReceivedBoundary,...]
    captured_at: int
    manifest: WorkspaceManifest
    native_history_ref: str
    progress_ref: str
    next_action_ref: str
    criteria: tuple[CriterionEvidence,...]
    data_classes: tuple[str,...]

    def validate(self):
        if self.source.state!=State.DRAINING or type(self.manifest) is not WorkspaceManifest or len(self.events)>129:
            raise ContractError('invalid capture evidence')
        e=DrainEpisode(self.source,at=self.started_at,deadline=self.deadline,operations=self.operations,inventory_complete=True,inventory_receipt=self.inventory_receipt,
                       restart_trial=is_restart_trial(self.source))
        for r in self.events: e.accept(r.event,now=r.received_at)
        if e.expire(self.captured_at)!=DrainStatus.READY: raise ContractError('capture without safe boundary')
        for r in (self.native_history_ref,self.progress_ref,self.next_action_ref): _ref(r)
        if tuple(c.criterion for c in self.criteria)!=self.source.contract.criteria or not set(self.data_classes)<=set(self.source.binding.data_classes):
            raise ContractError('capture criteria or disclosure mismatch')
        return self

    def checkpoint(self):
        self.validate(); t=self.source; c=t.contract; b=t.binding; digest=fingerprint(self)
        receipts=(self.inventory_receipt,*(r.event.receipt for r in self.events))
        return PortableCheckpoint('capture:'+digest,c.task_id,c.generation,c.request_digest,c.scope_digest,b.binding_id,b.ownership_epoch,
                                  f'{PREFIX}{t.revision+1}:{digest}',fingerprint(self.manifest),self.captured_at,self.criteria,self.progress_ref,self.next_action_ref,(),(),receipts,self.data_classes)


def verify_workspace(evidence, root, *, explicitly_authorized=False, reject_ignored=False):
    """Compare the current trusted shared workspace, without restoring any files."""
    if type(evidence) is not CaptureEvidence:
        raise ContractError('invalid capture evidence')
    evidence.validate()
    paths = tuple(artifact.path for artifact in evidence.manifest.artifacts)
    observed = capture_workspace(root, paths, explicitly_authorized=explicitly_authorized,
                                 reject_ignored=reject_ignored)
    if observed!=evidence.manifest:
        raise ContractError('workspace differs from captured manifest')
    return True
