import threading, time, unittest
import wb_accounts

class FakeAccount:
    def __init__(self, uid, expires_in, refresh_token="rt", is_api_key=False, enabled=True, ok=True):
        self.uid=uid; self.enabled=enabled; self.is_api_key=is_api_key
        self.refresh_token=refresh_token; self.access_token="at"
        self.expires_at=time.time()+expires_in; self.ok=ok; self.calls=0; self.last_error=""
    def refresh(self):
        self.calls+=1
        if self.ok: self.expires_at=time.time()+86400
        else: self.last_error="boom"
        return self.ok

class FakePool:
    def __init__(self, accounts): self.accounts=accounts; self._lock=threading.Lock(); self.dir="/tmp"

class CredentialRefresherTest(unittest.TestCase):
    def test_refreshes_due_only(self):
        due=FakeAccount("due00001",3600); fresh=FakeAccount("fresh001",86400*3)
        key=FakeAccount("key00001",60,is_api_key=True); nrt=FakeAccount("nrt00001",60,refresh_token="")
        off=FakeAccount("off00001",60,enabled=False); expired=FakeAccount("exp00001",-60)
        r=wb_accounts.CredentialRefresher(FakePool([due,fresh,key,nrt,off,expired]))
        out=r.refresh_due()
        self.assertEqual(sorted(out),["due00001","exp00001"])
        self.assertEqual((fresh.calls,key.calls,nrt.calls,off.calls),(0,0,0,0))
    def test_failure_parked(self):
        bad=FakeAccount("bad00001",60,ok=False)
        r=wb_accounts.CredentialRefresher(FakePool([bad]))
        self.assertEqual(r.refresh_due(),[]); self.assertEqual(r.refresh_due(),[])
        self.assertEqual(bad.calls,1)

if __name__=="__main__": unittest.main()
