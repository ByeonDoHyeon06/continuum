"""Strict, bounded JSON for the offline persistence boundary (wire v1)."""
from dataclasses import asdict, fields, is_dataclass
from enum import Enum
import json
from types import UnionType
from typing import get_args, get_origin, get_type_hints
from functools import lru_cache

from .lifecycle import ContractError, State, Task, is_experimental, validate_binding

MAX_BYTES = 1024 * 1024
MAX_ITEMS = 4096
MAX_INT = (1 << 63) - 1


def canonical(value):
    try:
        result = json.dumps(value, sort_keys=True, separators=(',', ':'),
                            ensure_ascii=True, allow_nan=False)
        if len(result) > MAX_BYTES:
            raise ContractError('wire payload too large')
        return result
    except (ValueError, TypeError, OverflowError, RecursionError) as error:
        raise ContractError('invalid wire payload') from error


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ContractError('duplicate JSON field')
        result[key] = value
    return result


def _constant(_):
    raise ContractError('non-finite JSON value')


@lru_cache(maxsize=32)
def _schema(cls):
    return get_type_hints(cls), {f.name for f in fields(cls)}


def _typed(cls, value):
    origin = get_origin(cls)
    if origin is UnionType:
        args = get_args(cls)
        if value is None and type(None) in args:
            return None
        inner = [t for t in args if t is not type(None)]
        if len(inner) == 1:
            return _typed(inner[0], value)
    if origin is tuple:
        if type(value) is not list or len(value) > MAX_ITEMS:
            raise ContractError('invalid tuple representation')
        return tuple(_typed(get_args(cls)[0], item) for item in value)
    if cls is int:
        if type(value) is not int or not 0 <= value <= MAX_INT:
            raise ContractError('invalid wire integer')
        return value
    if cls is bool:
        if type(value) is not bool:
            raise ContractError('invalid wire boolean')
        return value
    if cls is str:
        if type(value) is not str or not value.strip() or len(value) > 4096:
            raise ContractError('invalid wire reference')
        return value
    if isinstance(cls, type) and issubclass(cls, Enum):
        if type(value) is not str:
            raise ContractError('invalid wire enum')
        return cls(value)
    if is_dataclass(cls):
        hints, keys = _schema(cls)
        if type(value) is not dict or value.keys() != keys:
            raise ContractError('unknown or missing wire fields')
        return cls(**{key: _typed(hints[key], val) for key, val in value.items()})
    raise ContractError('unsupported wire type')


def validate_task(task):
    c, b = task.contract, task.binding
    if task.ownership_epoch < 1 or task.attempt > c.max_attempts or task.revision < task.attempt:
        raise ContractError('invalid task counters')
    if b is not None:
        validate_binding(c, b)
        if b.ownership_epoch != task.ownership_epoch:
            raise ContractError('invalid owner epoch')
    elif task.state not in (State.TRANSFERRING, State.BLOCKED, State.CANCELED, State.FAILED):
        raise ContractError('missing active binding')
    if task.state == State.REGISTERED and (task.revision or task.attempt or task.ownership_epoch != 1 or b.authority_ref != c.authorization_ref):
        raise ContractError('invalid registration state')
    if task.state in (State.RUNNING, State.DRAINING, State.WAITING, State.RESUMING, State.TRANSFERRING, State.COMPLETED) and task.attempt < 1:
        raise ContractError('missing execution attempt')
    if (task.checkpoint_ref is None) != (task.checkpoint_digest is None):
        raise ContractError('incomplete checkpoint identity')
    for digest in (task.checkpoint_digest, task.pending_transfer_digest):
        if digest is not None and (len(digest) != 64 or any(x not in '0123456789abcdef' for x in digest)):
            raise ContractError('invalid task digest')
    if ((task.wake_ref is not None and task.state != State.WAITING)
            or (task.state == State.WAITING and not is_experimental(task) and task.wake_ref is None)
            or (is_experimental(task) and task.wake_ref is not None and not task.wake_ref.startswith('observe:'))):
        raise ContractError('inconsistent wake state')
    if task.state in (State.WAITING, State.RESUMING, State.TRANSFERRING) and task.checkpoint_ref is None:
        raise ContractError('missing checkpoint')
    if (task.state == State.COMPLETED) != (task.completion_ref is not None):
        raise ContractError('inconsistent completion')
    if (task.state == State.TRANSFERRING) != (task.pending_transfer_digest is not None):
        raise ContractError('inconsistent transfer state')
    if task.state == State.TRANSFERRING and (b is not None or not task.last_transfer_ref or len(task.transfer_receipts) != 3):
        raise ContractError('invalid pending transfer')
    if (task.last_transfer_ref is None) != (not task.transfer_receipts):
        raise ContractError('missing transfer lineage')
    return task


def decode(cls, raw):
    if type(raw) is not str or len(raw) > MAX_BYTES:
        raise ContractError('invalid wire size or type')
    try:
        if len(raw.encode('utf-8')) > MAX_BYTES:
            raise ContractError('wire payload too large')
        obj = _typed(cls, json.loads(raw, object_pairs_hook=_pairs, parse_constant=_constant))
        return validate_task(obj) if cls is Task else obj
    except (ValueError, TypeError, RecursionError, OverflowError) as error:
        raise ContractError('invalid wire contract') from error


def encode(value):
    raw = canonical(asdict(value))
    if decode(type(value), raw) != value:
        raise ContractError('wire roundtrip mismatch')
    return raw
