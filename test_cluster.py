"""Optional two-instance integration test. Install fakeredis>=2.26,<3."""
import asyncio
import importlib.util
import os
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

try:
    import fakeredis
except ImportError:
    fakeredis = None


def instance(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name('server.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(fakeredis, 'requires fakeredis')
class Cluster(unittest.IsolatedAsyncioTestCase):
    async def test_two_hubs(self):
        bus = fakeredis.FakeServer()
        def connect(url, **kwargs):
            return fakeredis.FakeAsyncRedis(server=bus, decode_responses=True)

        with ExitStack() as stack:
            folder = stack.enter_context(tempfile.TemporaryDirectory())
            stack.enter_context(patch.dict(os.environ, DB=str(Path(folder)/'demo.db'),
                                           AI_KEY='', REDIS_URL='redis://test', WS_REPLICA='0'))
            stack.enter_context(patch('redis.asyncio.Redis.from_url', connect))
            primary = instance('primary')
            stack.callback(primary.db.close)
            os.environ['WS_REPLICA']='1'
            replica = instance('replica')
            stack.callback(replica.db.close)
            async with TestClient(TestServer(primary.app)) as first, TestClient(TestServer(replica.app)) as second:
                for _ in range(100):
                    if bus.subscribers:
                        break
                    await asyncio.sleep(.01)
                self.assertTrue(bus.subscribers)
                cursor=primary.latest()['seq']
                url='/ws?matchId=demo&since='+str(cursor)
                a,b=await asyncio.gather(first.ws_connect(url),second.ws_connect(url))
                primary.tick()
                primary.emit(dict(type='chat',text='hello'))
                for ws in (a,b):
                    events=[await ws.receive_json(timeout=1) for _ in range(2)]
                    self.assertEqual(events[0]['seq'],cursor+1)
                    self.assertEqual(events[1]['text'],'hello')
                    await ws.close()
                self.assertEqual((await second.post('/api/matches/demo/simulate')).status,503)
