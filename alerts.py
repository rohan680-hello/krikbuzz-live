import asyncio
import base64
import json
import os
import re
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid
from pywebpush import webpush, WebPushException


def valid(sub):
    try:
        url = urlsplit(sub['endpoint'])
        host = url.hostname or ''
        if (url.scheme!='https' or url.netloc!=host or not url.path.startswith('/')
                or not (host in ('fcm.googleapis.com','updates.push.services.mozilla.com','web.push.apple.com')
                        or host.endswith('.notify.windows.com') or host.endswith('.push.apple.com'))):
            return False
        for field,size in [('p256dh',65),('auth',16)]:
            key=sub['keys'][field]
            if not re.fullmatch('[A-Za-z0-9_-]+',key) or len(base64.urlsafe_b64decode(key+'=='))!=size:
                return False
        return True
    except (TypeError,ValueError,KeyError,AttributeError):
        return False


class Alerts:
    def __init__(self,db):
        self.db=db
        db.executescript("""
            CREATE TABLE IF NOT EXISTS vapid(id INTEGER PRIMARY KEY,pem BLOB);
            CREATE TABLE IF NOT EXISTS subscriptions(endpoint TEXT PRIMARY KEY,uid INT,data TEXT);
        """)
        if not db.execute('SELECT 1 FROM vapid').fetchone():
            signer=Vapid()
            signer.generate_keys()
            with db:
                db.execute('INSERT OR IGNORE INTO vapid VALUES(1,?)',(signer.private_pem(),))
        self.signer=Vapid.from_pem(db.execute('SELECT pem FROM vapid').fetchone()[0])
        raw=self.signer.public_key.public_bytes(Encoding.X962,PublicFormat.UncompressedPoint)
        self.public=base64.urlsafe_b64encode(raw).decode().rstrip('=')
        self.slots=asyncio.Semaphore(8)

    def update(self,uid,sub,remove):
        if not valid(sub):
            return False
        with self.db:
            if remove:
                self.db.execute('DELETE FROM subscriptions WHERE endpoint=? AND uid=?',(sub['endpoint'],uid))
            else:
                self.db.execute('INSERT OR REPLACE INTO subscriptions VALUES(?,?,?)',
                                (sub['endpoint'],uid,json.dumps(sub)))
        return True

    async def wicket(self,b):
        payload=json.dumps(dict(title='Wicket! '+b['team']+' '+str(b['runs'])+'/'+str(b['wickets']),
                                body=b['batter']+' is out at '+b['overs']+' overs.',seq=b['seq']))
        async def send(row):
            async with self.slots:
                try:
                    await asyncio.to_thread(webpush,subscription_info=json.loads(row[1]),data=payload,
                        vapid_private_key=self.signer,ttl=60,timeout=5,
                        vapid_claims={'sub':os.getenv('VAPID_SUBJECT','mailto:admin@example.org')})
                    return True
                except WebPushException as exc:
                    if getattr(exc.response,'status_code',None) in (404,410):
                        with self.db:
                            self.db.execute('DELETE FROM subscriptions WHERE endpoint=?',(row[0],))
                except Exception:
                    pass
                return False
        rows=self.db.execute('SELECT endpoint,data FROM subscriptions').fetchall()
        return sum(await asyncio.gather(*(send(row) for row in rows)))
