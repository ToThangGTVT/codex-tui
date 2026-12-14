import datetime, json, os, subprocess, time
from .config import home

class AccountLimits:
    """A single account-wide poller, independent of the active terminal."""
    def __init__(self):
        self.values={}
        self.next_poll=0
        self.deadline=0
        self.process=None
        self.stale=True
        self.last_success=None
        self.cached={}
        self.load_cached_limits()
        self.values=self.cached

    def request(self,method,params=None,seq=None):
        msg={'method':method}
        if params is not None: msg['params']=params
        if seq is not None: msg['id']=seq
        self.process.stdin.write((json.dumps(msg)+'\n').encode())

    def read_limits(self):
        self.request('account/rateLimits/read',{'excludeResetCreditDetails':True},2)

    def close(self):
        p=self.process
        self.process=None
        if p is None: return
        p.stdin.close()
        p.stdout.close()
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=.2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()

    def accept(self,result):
        data=(result.get('rateLimitsByLimitId') or {}).get('codex') or result.get('rateLimits') or {}
        values={}
        for key in ('primary','secondary'):
            window=data.get(key) or {}
            mins=window.get('windowDurationMins')
            used=window.get('usedPercent')
            if mins in (300,10080) and isinstance(used,(int,float)):
                values[mins]={'used_percent':used,'resets_at':window.get('resetsAt')}
        if not values: raise ValueError('no usage windows')
        self.values=values
        self.last_success=time.time()
        self.stale=False
        self.deadline=0

    def poll(self,now):
        try:
            if now>=self.next_poll:
                self.next_poll=now+60
                self.deadline=now+15
                if self.process is None or self.process.poll() is not None:
                    self.close()
                    self.buffer=b''
                    self.process=subprocess.Popen(['codex','app-server','--stdio'],
                        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                        bufsize=0,start_new_session=True)
                    os.set_blocking(self.process.stdout.fileno(),False)
                    self.request('initialize',{'clientInfo':{'name':'codex_side','version':'1.0'}},1)
                else: self.read_limits()
            if self.process is None: return
            if self.deadline and now>=self.deadline: raise TimeoutError
            chunk=self.process.stdout.read(65536)
            if chunk is None: return
            if not chunk: raise EOFError
            self.buffer+=chunk
            *lines,self.buffer=self.buffer.split(b'\n')
            for line in lines:
                msg=json.loads(line)
                if 'method' in msg: continue
                if 'error' in msg: raise ValueError
                if msg.get('id')==1:
                    self.request('initialized')
                    self.read_limits()
                elif msg.get('id')==2:
                    self.accept(msg['result'])
        except (OSError,EOFError,KeyError,ValueError,TypeError,AttributeError):
            self.close()
            self.stale=True
            self.deadline=0
            if self.last_success is None:
                self.load_cached_limits()
                self.values=self.cached

    def load_cached_limits(self):
        # Quotas can be shown before the first turn. Never reuse another
        # thread's context, model or approvals.
        try:
            root=home/'sessions'
            paths=[]
            for offset in range(8):
                day=datetime.date.today()-datetime.timedelta(days=offset)
                paths.extend((root/day.strftime('%Y/%m/%d')).glob('rollout-*.jsonl'))
            newest=''
            for path in sorted(paths,key=lambda p:p.stat().st_mtime,reverse=True)[:8]:
                with path.open('rb') as f:
                    f.seek(max(0,path.stat().st_size-524288))
                    for line in reversed(f.readlines()):
                        if b'"token_count"' not in line: continue
                        try: d=json.loads(line)
                        except ValueError: continue
                        p=d.get('payload') or {}
                        limits=p.get('rate_limits') or {}
                        if p.get('type')!='token_count' or limits.get('limit_id')!='codex': continue
                        if d.get('timestamp','')>newest:
                            newest=d['timestamp']
                            self.cached={v['window_minutes']:v for k in ('primary','secondary')
                                         if (v:=limits.get(k)) and v.get('window_minutes')
                                         and 'used_percent' in v and (v.get('resets_at') or 0)>time.time()}
                        break
        except OSError: pass
