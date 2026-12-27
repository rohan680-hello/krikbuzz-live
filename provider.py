"""OpenAI-compatible generation, with a persistent rolling request budget."""
import os
import time
from aiohttp import ClientSession, ClientTimeout

URL = 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
MODEL = 'gemini-3.1-flash-lite'
GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'
GROQ_MODEL = 'openai/gpt-oss-20b'


def category(body):
    # Never pass through raw errors, which can include request credentials.
    lower=body.lower()
    for marker,label in [('leaked','key reported leaked'),('api_key_invalid','invalid API key'),
                         ('api key not valid','invalid API key'),('expired','expired credential'),
                         ('location','region restriction'),('api_key_service_blocked','API restriction'),
                         ('billing','billing restriction'),('quota','quota exceeded'),
                         ('not found','resource unavailable'),('not supported','unsupported request'),
                         ('invalid_argument','invalid argument'),('permission_denied','permission denied')]:
        if marker in lower:
            return label
    return 'provider rejection'


class Provider:
    def __init__(self, db):
        self.db = db
        self.status = 'waiting' if os.getenv('AI_KEY') else 'offline'
        self.ok = 0
        self.disabled = False
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS calls(ts REAL, purpose TEXT);
            CREATE TABLE IF NOT EXISTS cooldown(id INTEGER PRIMARY KEY, until REAL);
        """)

    def reserve(self, purpose):
        now = time.time()
        sql = self.db.execute
        with self.db:
            sql('DELETE FROM calls WHERE ts<=?', (now-86400,))
            if sql('SELECT 1 FROM cooldown WHERE until>?', (now,)).fetchone():
                return False
            daily, minute, summaries = sql(
                "SELECT count(*),count(*) FILTER(WHERE ts>?),count(*) FILTER(WHERE purpose='summary') FROM calls",
                (now-60,)).fetchone()
            if (daily >= int(os.getenv('AI_RPD','100')) or
                    minute >= int(os.getenv('AI_RPM','5')) or
                    purpose=='summary' and summaries >= int(os.getenv('AI_SUMMARIES','30'))):
                self.status='local limit'
                return False
            sql('INSERT INTO calls VALUES(?,?)',(now,purpose))
        return True

    async def request(self, prompt, default, purpose='interactive'):
        key=os.getenv('AI_KEY')
        endpoint=os.getenv('AI_URL',URL)
        if key and (key.startswith('gsk_') != (endpoint==GROQ_URL)):
            self.status='credential and provider mismatch'
            return default
        if not key or self.disabled or not self.reserve(purpose):
            return default
        payload={'model':os.getenv('AI_MODEL',MODEL),'temperature':0,
                 'messages':[{'role':'user','content':prompt}],'max_tokens':256}
        if endpoint==GROQ_URL and payload['model'].startswith('openai/gpt-oss-'):
            payload.update(reasoning_effort='low',include_reasoning=False,max_tokens=1024)
            if purpose=='commentary':
                payload['response_format']={'type':'json_object'}
        delay=15
        try:
            async with ClientSession(timeout=ClientTimeout(total=12)) as client:
                async with client.post(endpoint,allow_redirects=False,
                        headers={'Authorization':'Bearer '+key},json=payload) as resp:
                    if resp.status != 200:
                        self.status='HTTP '+str(resp.status)
                        if resp.status!=429:
                            self.status+=' '+category(await resp.text())
                        retry=resp.headers.get('Retry-After','')
                        delay=300 if resp.status==429 else 15
                        if resp.status in (400,401,403,404):
                            self.disabled=True
                        if retry.isdecimal():
                            delay=max(delay,int(retry))
                    else:
                        value=(await resp.json())['choices'][0]['message']['content'].strip()
                        if value:
                            self.status='responding'
                            self.ok+=1
                            return value
                        self.status='empty response'
        except Exception:
            self.status='connection or response error'
        if getattr(self,'disabled',False):
            return default
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO cooldown VALUES(1,?)',(time.time()+delay,))
        return default
