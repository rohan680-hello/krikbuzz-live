"""Start a local Gemini demo. The credential is read only from a terminal."""
import asyncio
import getpass
import os
import socket
import sqlite3
import sys
import warnings
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from provider import URL, MODEL


async def verify(s):
    # Isolate synthetic users and messages. Keep the real rolling quota ledger.
    original = s.db
    temp = sqlite3.connect(':memory:')
    temp.row_factory = sqlite3.Row
    for row in original.execute("SELECT sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL"):
        temp.execute(row[0])
    s.db, s.sql = temp, temp.execute
    tests = {}
    try:
        ball = {}
        for _ in range(120):
            ball = s.deliver(ball,'4' if not ball else '0')
        with temp:
            temp.execute('INSERT INTO balls VALUES(?,?)',(ball['seq'],s.json.dumps(ball)))
        tests['commentary'] = await s.prepare_lines()
        sample = [s.deliver({},out) for out in s.outcomes]
        for b in sample:
            s.apply_line(b)
        tests['commentary'] &= all(b['ai'] and b['batter'] in b['commentary'] for b in sample)
        test=web.Application()
        test.router.add_post('/api/auth/{action}',s.auth)
        test.router.add_post('/api/matches/demo/{op}',s.action)
        async with TestClient(TestServer(test)) as c:
            user=await (await c.post('/api/auth/signup',json=dict(name='Demo',email='test@example.org',password='temporary123'))).json()
            headers={'Authorization':'Bearer '+user['token']}
            for label,msg,status in [('abuse','You are worthless trash and everyone hates you',422),
                                     ('safe','Great shot by the batter!',200)]:
                before=s.provider.ok
                response=await c.post('/api/matches/demo/chat',json={'text':msg},headers=headers)
                tests[label]=response.status==status and s.provider.ok>before
            before=s.provider.ok
            response=await c.post('/api/matches/demo/ask',json={'question':'Which batter leads the scoring in this innings?'},headers=headers)
            answer=(await response.json())['answer']
            tests['ask']=s.provider.ok>before and 'Arjun' in answer and '(4 runs)' in answer
        facts=s.highlights(ball)
        summary=await s.curate(ball,facts)
        tests['summary']=bool(summary and len(set(summary['highlights']))==3 and set(summary['highlights'])<=set(facts))
    finally:
        s.db, s.sql = original, original.execute
        temp.close()
    return tests


def main():
    if not sys.stdin.isatty():
        raise SystemExit('Open Start-AI.cmd in a terminal. Redirected input is disabled.')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',8001))
    print('Krikbuzz Live | Google Gemini |', MODEL)
    print('Five startup checks. Default local limits: 5 requests/minute, 100 per rolling day.')
    print('Google project limits and billing still apply. Press Ctrl+C to stop.')
    warnings.simplefilter('error',getpass.GetPassWarning)
    def read_key():
        import re
        while True:
            key=getpass.getpass('Paste Gemini key with Ctrl+V (hidden), then press Enter: ').strip()
            if re.fullmatch(r'(?:AQ\.|AIza)[A-Za-z0-9_-]{30,}',key):
                return key
            print('Unexpected key format. Copy only the key from Google AI Studio.')
    key=read_key()
    os.environ.update(AI_URL=URL,AI_KEY=key,AI_MODEL=MODEL,DB='ai-demo.db',WS_REPLICA='0',REDIS_URL='')
    import server as s
    def run_checks():
        print('Checking Gemini responses...')
        results=asyncio.run(verify(s))
        print('Verification:',results,'Provider:',s.provider.status)
        with s.db:
            s.sql('CREATE TABLE IF NOT EXISTS verification(status TEXT, results TEXT)')
            s.sql('DELETE FROM verification')
            s.sql('INSERT INTO verification VALUES(?,?)',(s.provider.status,s.json.dumps(results)))
        return results
    checks=run_checks()
    while getattr(s.provider,'disabled',False) and s.provider.status.startswith(('HTTP 400','HTTP 401','HTTP 403')):
        print('Google rejected this request. Check the key and project settings before retrying.')
        os.environ['AI_KEY']=read_key()
        s.provider.disabled=False
        checks=run_checks()
    async def results(req):
        return web.json_response(dict(checks=checks,status=s.provider.status,responses=s.provider.ok))
    s.app.router.add_get('/api/ai/checks',results)
    web.run_app(s.app,host='127.0.0.1',port=8001,access_log=None)


if __name__=='__main__':
    main()
