import json
import os
import unittest
from unittest.mock import AsyncMock, patch
os.environ['DB']=':memory:'
os.environ.pop('AI_KEY',None)
import server as s


class Provenance(unittest.IsolatedAsyncioTestCase):
    async def test_generation(self):
        lines=dict(zip(s.outcomes,['BATTER is out!', 'Wide for BATTER.', 'No-ball for BATTER.',
                   'BATTER plays a dot ball.', 'BATTER takes a single.', 'BATTER scores two runs.',
                   'BATTER scores three runs.', 'BATTER hits four!', 'BATTER hits a six!']))
        with patch.dict(os.environ, AI_URL=s.GROQ_URL),patch.multiple(s, styles={},refresh_after=0,
                model=AsyncMock(return_value=json.dumps(lines))):
            self.assertTrue(await s.prepare_lines())
            b=s.deliver({},'4')
            self.assertFalse(b['ai'])
            s.apply_line(b)
            self.assertEqual(b['commentary'],'Arjun hits four!')
            self.assertEqual(b['commentarySource'],'groq-generated')
            following=s.deliver(b,'0')
            self.assertFalse(following['ai'])
            self.assertEqual(following['commentarySource'],'local')
        for bad in ['BATTER scores 78 runs.', 'BATTER hits six!', 'Sam hits four!']:
            lines['4']=bad
            self.assertIsNone(s.parse_captions(json.dumps(lines)))

    async def test_answer_origin(self):
        b=s.deliver({},'6')
        with patch.object(s,'latest',return_value=b):
            for label,ai in [('',False),('top',True),('score',False)]:
                with patch.object(s,'model',AsyncMock(return_value=label)):
                    info={}
                    result=await s.ask('Who is the top scorer?',info)
                    self.assertIn('Arjun (6 runs)', result)
                    self.assertEqual(info,{'ai':ai,'seq':1})

    async def test_mismatched_key_stays_local(self):
        import sqlite3
        with patch.dict(os.environ,AI_KEY='dummy',AI_URL=s.GROQ_URL):
            db=sqlite3.connect(':memory:')
            try:
                provider=s.Provider(db)
                self.assertEqual(await provider.request('prompt','fallback'),'fallback')
                self.assertEqual(provider.status,'credential and provider mismatch')
                self.assertEqual(db.execute('SELECT count(*) FROM calls').fetchone()[0],0)
            finally:
                db.close()
