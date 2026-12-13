import asyncio
from collections import Counter
import json
from time import monotonic
import unittest

from continuum.codex_telemetry import ProbeError
from experiments.live import quota_pilot


class BufferWriter:
    def __init__(self):
        self.requests = []

    def write(self, data):
        self.requests.append(json.loads(data))

    async def drain(self):
        pass


class QuotaPilotTests(unittest.IsolatedAsyncioTestCase):
    async def test_rpc_excludes_inference_and_has_no_retry_on_timeout(self):
        incoming = asyncio.StreamReader()
        outgoing = BufferWriter()
        rpc = quota_pilot.ReadOnlyRPC(incoming, outgoing, monotonic() + 5)
        with self.assertRaisesRegex(ProbeError, 'method-not-allowed'):
            await rpc.ask('turn/start', {})
        with self.assertRaisesRegex(ProbeError, 'timeout'):
            await rpc.ask('account/rateLimits/read', {}, timeout=0.02)
        self.assertEqual(len(outgoing.requests), 1)
        self.assertEqual(rpc.events, Counter())

    async def test_disconnect_and_mismatched_reply_are_distinct(self):
        for payload, reason in [(b'', 'server-exited'), (b'{"id":2,"result":{}}\n', 'unexpected-response-id')]:
            incoming = asyncio.StreamReader()
            incoming.feed_data(payload)
            incoming.feed_eof()
            rpc = quota_pilot.ReadOnlyRPC(incoming, BufferWriter(), monotonic() + 5)
            with self.assertRaisesRegex(ProbeError, reason):
                await rpc.ask('account/read', {'refreshToken': False})

    async def test_sparse_event_count_keeps_no_payload_and_matches_response(self):
        incoming = asyncio.StreamReader()
        incoming.feed_data(b'{"method":"account/rateLimits/updated","params":{"private":123}}\n'
                           b'{"id":1,"result":{}}\n')
        rpc = quota_pilot.ReadOnlyRPC(incoming, BufferWriter(), monotonic() + 5)
        self.assertEqual(await rpc.ask('account/rateLimits/read', {}), {})
        self.assertEqual(rpc.events, Counter({'account/rateLimits/updated': 1}))

    async def test_scheduled_watch_refuses_unbound_scope_before_native_launch(self):
        from argparse import Namespace
        from contextlib import closing
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from continuum.quota_observer import ShadowObserver
        from experiments.live.quota_watch import observe

        args = Namespace(require_existing_scope=True, model_scope='model', session_scope='wrong-session')
        with TemporaryDirectory() as root, closing(ShadowObserver(Path(root) / 'shadow.db')) as observer:
            observer.bind('fixture-account', 'model', 'session', 1)
            with patch('experiments.live.quota_watch.start_server', side_effect=AssertionError):
                with self.assertRaisesRegex(ProbeError, 'existing-shadow-scope-required'):
                    await observe(args, observer, 'no-binary', 'no-auth', monotonic() + 15, {})
