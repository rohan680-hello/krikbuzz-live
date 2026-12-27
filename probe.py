"""Use on your own deployed instance. python probe.py https://example.org"""
import asyncio,sys,time
from aiohttp import ClientSession

async def run(url):
    async with ClientSession() as client:
        async with client.get(url+'/api/matches') as r:
            start=(await r.json())['matches'][0]['latest']['seq']
        async def fan():
            times=[]
            async with client.ws_connect(url+'/ws?matchId=demo&since='+str(start)) as ws:
                while len(times)<5:
                    event=await ws.receive_json(timeout=8)
                    if event['type']=='ball':
                        assert event['seq']==start+len(times)+1
                        times.append((time.time()-event['ts'])*1000)
            return times
        runs=await asyncio.gather(*(fan() for _ in range(50)))
        values=sorted(t for run in runs for t in run)
        print('250 ordered receipts. Median, p95, max ms:',*(round(values[i],1) for i in (124,237,-1)))
        if values[0]<0 or values[-1]>=1000:
            sys.exit('Check clock sync, connection setup and latency')
asyncio.run(run(sys.argv[1].rstrip('/')))
