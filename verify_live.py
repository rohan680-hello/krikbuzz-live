"""Run against your own deployment. Creates one fan, prediction and public test message."""
import argparse
import asyncio
from contextlib import AsyncExitStack
import secrets
import time
from urllib.parse import urlsplit

from aiohttp import ClientSession, ClientTimeout


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


async def ball(ws):
    async with asyncio.timeout(8):
        while True:
            event = await ws.receive_json()
            if event['type'] == 'ball':
                return event, (time.time() - event['ts']) * 1000


async def run(origin, require_ai):
    parts = urlsplit(origin)
    require(parts.hostname and not parts.username and not parts.password and not parts.query
            and not parts.fragment and parts.path in ('','/') and
            (parts.scheme == 'https' or
             parts.scheme == 'http' and parts.hostname in ('localhost', '127.0.0.1')),
            'Use a public HTTPS origin or local loopback')
    base = origin.rstrip('/')
    prefix = '/api/matches/demo/'
    async with ClientSession(timeout=ClientTimeout(total=25)) as http:
        async def request(path, data=None, token=None, status=200):
            headers = {'Authorization':'Bearer '+token} if token else {}
            async with http.request('GET' if data is None else 'POST', base+path,
                                    headers=headers, json=data, allow_redirects=False) as r:
                require(r.status == status, f'{path} expected {status}, received {r.status}')
                return await r.json() if status == 200 else None

        async def match():
            rows = (await request('/api/matches'))['matches']
            return next(row for row in rows if row['id']=='demo')

        def connect(cursor):
            return http.ws_connect(base+'/ws?matchId=demo&since='+str(cursor))

        require(await request('/api/health') == {'status':'ok'},'Health check failed')
        info = await match()
        if require_ai:
            require(info['aiEnabled'] and info['aiCommentary'], 'No Gemini commentary choices yet')
        print('Health and demo OK. Cached AI commentary:',info['aiCommentary'])
        login = dict(email='check-'+secrets.token_hex(8)+'@example.org', password=secrets.token_urlsafe(24))
        fan = await request('/api/auth/signup',dict(login,name='Deployment check'))
        require(fan['user']['role']=='fan','Unexpected role')
        await request(prefix+'logout',{},fan['token'])
        token = (await request('/api/auth/login', login))['token']
        try:
            await request(prefix+'simulate',{},token,403)
            await request(prefix+'predictions',{},None,401)
            # Wait for a fresh over to avoid the lock boundary on a slow connection.
            async with connect((await match())['latest']['seq']) as ws:
                for _ in range(12):
                    current,_=await ball(ws)
                    if not current['ended'] and current['legal']%6 in (1,2,3):
                        break
                innings, over=current['next']
                pick=dict(innings=innings,over=over,bucket='6-10')
                await request(prefix+'predictions',pick,token)
                await request(prefix+'predictions',pick,token,409)
                require('leaderboard' in await request(prefix+'leaderboard'),'Leaderboard absent')
                await request(prefix+'chat',{'text':'you idiot'},token,422)
                chat=await request(prefix+'chat',{'text':'Good luck to both teams!'},token)
                async with asyncio.timeout(6):
                    while True:
                        item=await ws.receive_json()
                        if item['type']=='chat' and item['id']==chat['id']:
                            break
                answer=await request(prefix+'ask',{'question':'Who is the top scorer?'},token)
                require(answer['answer'].startswith('Top for '),'Unexpected answer')
                print('Auth, admin denial, prediction lock, leaderboard, chat and ask OK')
                cursor=(await ball(ws))[0]['seq']
            await asyncio.sleep(8)
            history=(await request(prefix+'balls?since='+str(cursor)))['balls']
            require(len(history)>=2,'Simulator did not advance during disconnect')
            async with connect(cursor) as ws:
                for expected in history:
                    actual,_=await ball(ws)
                    cursor+=1
                    require(actual['seq']==cursor==expected['seq'] and
                            actual['outcome']==expected['outcome'],'Replay mismatch')
                require((await ball(ws))[0]['seq']==cursor+1,'Gap after replay')
            print('Ordered reconnect:',len(history),'missed deliveries and next sequence')
        finally:
            await request(prefix+'logout',{},token)

        async with AsyncExitStack() as stack:
            first=(await match())['latest']['seq']
            sockets=await asyncio.gather(*(stack.enter_async_context(connect(first)) for _ in range(50)))
            # Exclude handshake backlog from live delivery latency.
            start=(await match())['latest']['seq']
            async def read_five(ws):
                values=[]
                prev=first
                while len(values)<5:
                    msg,elapsed=await ball(ws)
                    require(msg['seq']==prev+1,'Out-of-order delivery')
                    prev=msg['seq']
                    if prev>start:
                        values.append(elapsed)
                return values
            batches=await asyncio.gather(*(read_five(ws) for ws in sockets))
            values=sorted(v for batch in batches for v in batch)
            print('50 sockets, 250 live receipts. Median/p95/max ms:',*[round(values[i],2) for i in (124,237,-1)])
            require(values[0]>=0 and values[-1]<1000,'Latency or clock synchronization failed')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('origin')
    cli.add_argument('--require-ai',action='store_true')
    args=cli.parse_args()
    asyncio.run(run(args.origin,args.require_ai))
