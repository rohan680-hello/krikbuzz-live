import asyncio,os,time,unittest
from aiohttp.test_utils import TestClient,TestServer
os.environ['DB']=':memory:'
os.environ.pop('AI_KEY',None)
os.environ.pop('REDIS_URL',None)
os.environ.pop('WS_REPLICA',None)
import server as s

class Cricket(unittest.TestCase):
    def test_final_over(self):
        b={}
        for _ in range(114):
            b=s.deliver(b,'1')
        self.assertEqual(b['next'],[1,20])
        b=s.deliver(b,'Wd')
        self.assertEqual(b['next'],[2,1])
        for _ in range(6):
            b=s.deliver(b,'0')
        self.assertIn('Australia need 116 to win.',s.highlights(b))

    def test_points(self):
        self.assertEqual([s.points('0-5',n) for n in [5,6,10,11]],[10,3,3,0])
        self.assertEqual(s.points('11+',11),10)

    def test_extras(self):
        b={}
        for out in ['Wd','Nb','4','W','1','0','0','2']:
            b=s.deliver(b,out)
        self.assertEqual((b['overs'],b['runs'],b['wickets'],b['rate']),('1.0',9,1,9))
        self.assertEqual(sum(b['stats'].values()),7)
        self.assertEqual(b['next'],[1,2])
        b=s.deliver(b,'Wd')
        self.assertEqual(b['next'],[1,3])

    def test_loop(self):
        b={}
        for _ in range(120):
            b=s.deliver(b,'0')
        self.assertTrue(b['ended'])
        b=s.deliver(b,'1')
        self.assertTrue(b['ended'])
        b=s.deliver(b,'0')
        self.assertEqual((b['innings'],b['seq']),(3,122))

class Contract(unittest.IsolatedAsyncioTestCase):
    async def test_contract(self):
        async with TestClient(TestServer(s.app)) as c:
            for asset in ['/', '/app.js','/style.css','/sw.js','/icon.svg','/manifest.webmanifest']:
                self.assertEqual((await c.get(asset)).status,200)
            self.assertEqual(await (await c.get('/api/health')).json(),{'status':'ok'})
            data=dict(email='a@example.org',password='testing123',name='A',role='admin')
            for action in ['signup','login']:
                auth=await (await c.post('/api/auth/'+action,json=data)).json()
                self.assertEqual(auth['user']['role'],'fan')
            h={'Authorization':'Bearer '+auth['token']}
            path='/api/matches/demo/'
            async def send(op,code=200,**body):
                r=await c.post(path+op,json=body,headers=h)
                self.assertEqual(r.status,code,await r.text())
                if code==200:
                    return await r.json()
            await send('simulate',403)
            self.assertEqual((await c.post(path+'predictions')).status,401)
            self.assertEqual((await c.post(path+'push')).status,401)
            self.assertEqual((await c.get(path+'balls?since=-1')).status,400)
            public=(await (await c.get(path+'push')).json())['publicKey']
            self.assertEqual(len(public),87)
            await send('push',400,subscription={'endpoint':'https://example.org/test'})
            subscription=dict(endpoint='https://fcm.googleapis.com/fcm/send/test-only',
                              keys=dict(p256dh=public,auth='AAAAAAAAAAAAAAAAAAAAAA'))
            await send('push',subscription=subscription)
            await send('push',subscription=subscription)
            self.assertEqual(s.sql('SELECT count(*) FROM subscriptions').fetchone()[0],1)
            await send('push',subscription=subscription,remove=True)
            self.assertEqual(s.sql('SELECT count(*) FROM subscriptions').fetchone()[0],0)
            match=(await (await c.get('/api/matches')).json())['matches'][0]
            i,o=match['latest']['next']
            await send('predictions',innings=i,over=o,bucket='6-10')
            await send('predictions',409,innings=i,over=o,bucket='6-10')
            await send('predictions',409,innings=i,over=o-1,bucket='0-5')
            await send('chat',422,text='you idiot')
            ws=await c.ws_connect('/ws?matchId=demo&since='+str(s.latest()['seq']))
            for j in range(5):
                await send('chat',text='Hello')
            self.assertEqual((await ws.receive_json())['type'],'chat')
            await ws.close()
            await send('chat',429,text='sixth')
            self.assertIn('Top for',(await send('ask',question='Who is the top scorer?'))['answer'])
            self.assertIn('only',(await send('ask',question='Who wins tomorrow?'))['answer'])
            with s.db:
                s.sql("UPDATE users SET role='admin'")
            for _ in range(20):
                await send('simulate')
            self.assertTrue((await (await c.get(path+'leaderboard')).json())['leaderboard'])
            start=s.latest()['seq']
            url='/ws?matchId=demo&since='
            clients=await asyncio.gather(*(c.ws_connect(url+str(start)) for _ in range(50)))
            async def read(ws):
                while True:
                    event=await ws.receive_json(timeout=4)
                    if event['type']=='ball':
                        return event['seq'],time.time()-event['ts']
            delays=[]
            for step in range(1,4):
                events=await asyncio.gather(*(read(x) for x in clients))
                self.assertEqual({seq for seq,_ in events},{start+step})
                delays.extend(d for _,d in events)
            print('150 local deliveries, max ms',round(max(delays)*1000,2))
            self.assertLess(max(delays),1)
            await asyncio.gather(*(x.close() for x in clients))
            for _ in range(4):
                await send('simulate')
            cursor=start+3
            missed=(await (await c.get(path+'balls?since='+str(cursor))).json())['balls']
            self.assertEqual([x['seq'] for x in missed],list(range(cursor+1,cursor+1+len(missed))))
            ws=await c.ws_connect(url+str(cursor))
            await send('simulate')
            for n in range(len(missed)+1):
                self.assertEqual((await read(ws))[0],cursor+n+1)
            await ws.close()
            await send('logout')
            await send('simulate',401)

    async def test_replay_boundary(self):
        from unittest.mock import patch
        async def idle():
            await asyncio.Event().wait()
        with patch.object(s,'clock',idle):
            app=s.web.Application()
            app.router.add_get('/ws',s.socket)
            start=s.latest().get('seq',0)
            for _ in range(260):
                s.tick()
            async with TestClient(TestServer(app)) as c:
                ws=await c.ws_connect('/ws?matchId=demo&since='+str(start))
                s.tick()
                for n in range(1,262):
                    event=await ws.receive_json(timeout=2)
                    self.assertEqual(event['seq'],start+n)
                await ws.close()

class Model(unittest.IsolatedAsyncioTestCase):
    async def test_provider(self):
        from unittest.mock import patch
        async def fake(req):
            prompt=(await req.json())['messages'][0]['content']
            result='012012012' if 'commentator' in prompt else '4, 0, 1' if 'recap' in prompt else 'top'
            return s.reply({'choices':[{'message':{'content':result}}]})
        stub=s.web.Application()
        stub.router.add_post('/completion',fake)
        async with TestServer(stub) as server:
            with patch.dict(os.environ,AI_URL=str(server.make_url('/completion')),AI_KEY='test'):
                b=s.latest() or s.deliver({},'4')
                await s.comment(b)
                self.assertTrue(b['ai'])
                facts=s.highlights(b)
                await s.curate(b,facts)
                self.assertEqual(s.summary()['highlights'],[facts[i] for i in (4,0,1)])
                if s.latest():
                    self.assertIn('Top for',await s.ask('Who is leading?'))
                    self.assertIn('only',await s.ask('Predict tomorrow'))
