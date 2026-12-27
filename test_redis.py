"""Isolated integration probe. Set TEST_REDIS_URL to a dedicated Redis service."""
import asyncio
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
import unittest

from aiohttp import ClientSession
from redis.asyncio import Redis


async def serve():
    import server
    runner = server.web.AppRunner(server.app, access_log=None)
    await runner.setup()
    site = server.web.TCPSite(runner, '127.0.0.1', 0)
    await site.start()
    print(runner.addresses[0][1], flush=True)
    try:
        await asyncio.to_thread(sys.stdin.readline)
    finally:
        await runner.cleanup()
        server.db.close()


async def receive(ws, kind):
    async with asyncio.timeout(6):
        while True:
            event = await ws.receive_json()
            if event['type'] == kind:
                return event, (time.time()-event['ts'])*1000


@unittest.skipUnless(os.getenv('TEST_REDIS_URL'), 'set TEST_REDIS_URL for real Redis')
class RedisIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_real_processes(self):
        url = os.environ['TEST_REDIS_URL']
        channel = 'krikbuzz:test:' + secrets.token_hex(8)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        async with Redis.from_url(url, socket_timeout=4) as bus, ClientSession() as http:
            print('Redis', (await bus.info('server'))['redis_version'])
            hosts = []
            for replica in ['0','1']:
                env = dict(os.environ, DB=str(Path(directory.name)/'match.db'), AI_KEY='',
                           REDIS_URL=url, REDIS_CHANNEL=channel, WS_REPLICA=replica)
                proc = subprocess.Popen([sys.executable, __file__, 'serve'], env=env,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
                self.addCleanup(proc.communicate, input='stop\n', timeout=15)
                port = int(await asyncio.wait_for(asyncio.to_thread(proc.stdout.readline), 15))
                hosts.append('http://127.0.0.1:'+str(port))
                print('Replica' if int(replica) else 'Primary', proc.pid, port)
            for _ in range(100):
                if (await bus.pubsub_numsub(channel))[0][1]:
                    break
                await asyncio.sleep(.05)
            else:
                self.fail('No Redis subscription')
            a,b=hosts
            data=dict(email='fan@example.org', name='Test', password=secrets.token_hex(16))
            user=await (await http.post(a+'/api/auth/signup', json=data)).json()
            headers={'Authorization':'Bearer '+user['token']}
            path='/api/matches/demo/'
            self.assertEqual((await http.post(b+path+'chat',headers=headers,json={'text':'x'})).status,503)
            start=(await (await http.get(a+'/api/matches')).json())['matches'][0]['latest']['seq']
            def connect(host, cursor):
                return http.ws_connect(host+'/ws?matchId=demo&since='+str(cursor))
            clients=await asyncio.gather(*(connect(hosts[i%2], start) for i in range(50)))
            try:
                response=await http.post(a+path+'chat',headers=headers,json={'text':'Across Redis'})
                self.assertEqual(response.status,200)
                chat=await asyncio.gather(*(receive(ws,'chat') for ws in clients))
                self.assertTrue(all(x['text']=='Across Redis' for x,_ in chat))
                delays=[]
                for step in range(1,6):
                    batch=await asyncio.gather(*(receive(ws,'ball') for ws in clients))
                    self.assertEqual({x['seq'] for x,_ in batch},{start+step})
                    delays.extend(ms for _,ms in batch)
                delays.sort()
                print('50 clients, 250 deliveries, median/p95/max ms:',*[round(delays[i],2) for i in (124,237,-1)])
                self.assertGreaterEqual(delays[0],0)
                self.assertLess(delays[-1],1000)
                await clients[0].close()
                cursor=start+5
                for _ in range(3):
                    await receive(clients[1],'ball')
                missed=(await (await http.get(a+path+'balls?since='+str(cursor))).json())['balls']
                self.assertGreaterEqual(len(missed),3)
                async with connect(b,cursor) as ws:
                    for ball in missed:
                        self.assertEqual((await receive(ws,'ball'))[0],ball)
                    self.assertEqual((await receive(ws,'ball'))[0]['seq'],cursor+len(missed)+1)
                    print('Cross-server replay:',len(missed),'missed balls plus next live ball')
            finally:
                await asyncio.gather(*(ws.close() for ws in clients))


if __name__ == '__main__':
    if sys.argv[1:]==['serve']:
        asyncio.run(serve())
    else:
        unittest.main()
