import asyncio
import base64
import os
import sqlite3
import unittest
from unittest.mock import patch, Mock

from aiohttp import web
from aiohttp.test_utils import TestServer
from alerts import Alerts
from provider import Provider

os.environ['DB']=':memory:'
os.environ.pop('AI_KEY',None)
os.environ.pop('REDIS_URL',None)
os.environ.pop('WS_REPLICA',None)


class Quota(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)

    def test_budget_survives_restart(self):
        with patch.dict(os.environ,AI_RPD='3',AI_RPM='2',AI_SUMMARIES='1'):
            p=Provider(self.db)
            self.assertTrue(p.reserve('summary'))
            self.assertFalse(p.reserve('summary'))
            self.assertTrue(p.reserve('interactive'))
            self.assertFalse(Provider(self.db).reserve('interactive'))
            self.db.execute('UPDATE calls SET ts=ts-61')
            self.assertTrue(p.reserve('interactive'))
            self.assertFalse(p.reserve('interactive'))
            self.db.execute('UPDATE calls SET ts=ts-86400')
            self.assertTrue(p.reserve('summary'))

    async def test_backoff(self):
        calls=[]
        async def busy(request):
            calls.append(1)
            return web.Response(status=429,headers={'Retry-After':'400'})
        test=web.Application()
        test.router.add_post('/',busy)
        async with TestServer(test) as c:
            with patch.dict(os.environ,AI_URL=str(c.make_url('/')),AI_KEY='dummy'):
                p=Provider(self.db)
                self.assertEqual(await p.request('q','fallback'),'fallback')
                self.assertEqual(p.status,'HTTP 429')
                self.assertEqual(await Provider(self.db).request('q','fallback'),'fallback')
                self.assertEqual(len(calls),1)

    async def test_provider_error_redaction(self):
        async def reject(request):
            return web.Response(status=400,text='API_KEY_INVALID secret-example')
        test=web.Application()
        test.router.add_post('/',reject)
        async with TestServer(test) as c:
            with patch.dict(os.environ,AI_URL=str(c.make_url('/')),AI_KEY='dummy'):
                p=Provider(self.db)
                self.assertEqual(await p.request('q','fallback'),'fallback')
                self.assertEqual(p.status,'HTTP 400 invalid API key')
                self.assertTrue(p.disabled)

    async def test_startup_checks(self):
        import server as s
        from start_ai import verify
        async def fake(req):
            prompt=(await req.json())['messages'][0]['content']
            value=('012012012' if 'commentator' in prompt else '4,0,1' if 'recap' in prompt
                   else 'BLOCK' if 'worthless' in prompt else 'SAFE' if 'fan chat' in prompt else 'top')
            return web.json_response({'choices':[{'message':{'content':value}}]})
        test=web.Application()
        test.router.add_post('/',fake)
        async with TestServer(test) as c:
            p=Provider(self.db)
            with patch.dict(os.environ,AI_URL=str(c.make_url('/')),AI_KEY='dummy'),patch.multiple(
                    s,provider=p,model=p.request,styles={},refresh_after=0):
                results=await verify(s)
                self.assertEqual(p.ok,5)
                self.assertTrue(all(results.values()),results)

    async def test_encrypted_push_and_expiry(self):
        alerts=Alerts(self.db)
        self.assertEqual(alerts.public,Alerts(self.db).public)
        keys=dict(p256dh=Alerts(sqlite3.connect(':memory:')).public,
                  auth=base64.urlsafe_b64encode(os.urandom(16)).decode().rstrip('='))
        invalid=dict(endpoint='https://127.0.0.1/test',keys=keys)
        self.assertFalse(alerts.update(1,invalid,False))
        sub=dict(endpoint='https://fcm.googleapis.com/fcm/send/test',keys=keys)
        self.assertTrue(alerts.update(1,sub,False))
        b=dict(team='India',runs=42,wickets=1,batter='Arjun',overs='5.2',seq=32)
        response=Mock(status_code=201,text='',headers={})
        with patch('requests.post',return_value=response) as post:
            self.assertEqual(await alerts.wicket(b),1)
            self.assertNotIn(b'Arjun',post.call_args.kwargs['data'])
            self.assertEqual(post.call_args.kwargs['headers']['content-encoding'],'aes128gcm')
            response.status_code=410
            self.assertEqual(await alerts.wicket(b),0)
            self.assertEqual(self.db.execute('SELECT count(*) FROM subscriptions').fetchone()[0],0)

    async def test_slow_provider_does_not_block_balls(self):
        import server as s
        from aiohttp.test_utils import TestClient
        event=asyncio.Event()
        async def delayed(*args):
            await event.wait()
            return '012012012'
        test=web.Application()
        test.router.add_get('/ws',s.socket)
        with patch.dict(os.environ,AI_KEY='dummy'),patch.object(s,'model',delayed),patch.object(s,'styles',{}),patch.object(s,'refresh_after',0):
            async with TestClient(TestServer(test)) as c:
                cursor=s.latest().get('seq',0)
                ws=await c.ws_connect('/ws?matchId=demo&since='+str(cursor))
                s.tick()
                s.tick()
                for step in (1,2):
                    while (msg:=await ws.receive_json(timeout=1))['type']!='ball':
                        pass
                    self.assertEqual(msg['seq'],cursor+step)
                    self.assertFalse(msg['ai'])
                event.set()
                await asyncio.gather(*s.tasks)
                self.assertTrue(all(b['ai'] for b in s.replay(cursor)))
                await ws.close()
