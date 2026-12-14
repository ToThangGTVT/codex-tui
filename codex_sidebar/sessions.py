import re, datetime, json, sqlite3, time, tomllib
from contextlib import closing
from .config import Path, home, args, option, W, CSI, ESC, reset, divider, mint, blue, muted, white, green, gold, red
from .ui import fit, short, title_lines

class Stats:
    def __init__(self):
        self.start = time.time()-.1
        self.cwd = Path(option(('-C','--cd'),'.')).expanduser().resolve()
        try: cfg=tomllib.loads((home/'config.toml').read_text())
        except (ValueError,OSError): cfg={}
        self.policy=option(('-a','--ask-for-approval'),cfg.get('approval_policy','default'))
        self.history_at=0
        self.history=[]
        self.rows={}
        self.notice=""
        self.log=None
        self.pos=0
        self.ctx=None
        self.resume='resume' in args
        self.id=next((s for s in args if re.fullmatch(r'[0-9a-f-]{36}',s)),None)
    def find(self):
        root=home/'sessions'
        if self.resume and self.id:
            return next(root.glob('*/*/*/*-'+self.id+'.jsonl'),None)
        now=datetime.datetime.now()
        paths=[]
        for day in (now,now-datetime.timedelta(days=1)):
            for p in (root/day.strftime('%Y/%m/%d')).glob('rollout-*.jsonl'):
                t=p.stat().st_mtime
                if t>=self.start and p.stat().st_size: paths.append((t,p))
        for t,p in sorted(paths,reverse=True):
            if p==self.log: return p
            if not self.resume and getattr(p.stat(),"st_birthtime",t) < self.start: continue
            with p.open('rb') as f:
                try: m=json.loads(f.readline())['payload']
                except (KeyError,ValueError): continue
            terminal=m.get('source')=='cli' or m.get('originator')=='codex-tui'
            if terminal and m.get('cwd')==str(self.cwd): return p
        return self.log
    def consume(self,d):
        p=d.get('payload') or {}
        if d.get('type')=='turn_context':
            a=p.get('approval_policy')
            if a: self.policy=a if isinstance(a,str) else 'custom'
        elif p.get('type')=='token_count':
            i=p.get('info') or {}
            n=(i.get('last_token_usage') or {}).get('total_tokens')
            cap=i.get('model_context_window')
            if n is not None and cap: self.ctx=(n,cap)
    def read_history(self):
        try:
            db=max(home.glob('state_[0-9]*.sqlite'),key=lambda p:p.stat().st_mtime)
            with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=.05)) as conn:
                self.history=conn.execute("""
                    SELECT id, updated_at, coalesce(nullif(trim(name),''),title)
                    FROM threads WHERE cwd=? AND archived=0
                      AND source IN ('cli','vscode') AND attached_thread_parent_id IS NULL
                      AND (length(trim(name))>0 OR length(trim(title))>0)
                    ORDER BY updated_at DESC LIMIT 51
                """,(str(self.cwd),)).fetchall()
        except (OSError,ValueError,sqlite3.Error):
            if not self.history: self.history=None
    def update(self):
        if time.monotonic()>=self.history_at:
            self.history_at=time.monotonic()+5
            self.read_history()
        try:
            path=self.find() if not self.log or self.resume else self.log
            if not path: return
            if path!=self.log:
                self.log=path
                self.pos=0
                self.ctx=None
            with path.open('rb') as f:
                f.seek(self.pos)
                for line in f:
                    if not line.endswith(b'\n'): break
                    self.pos+=len(line)
                    if b'token_count' in line or b'turn_context' in line:
                        try: self.consume(json.loads(line))
                        except (ValueError,TypeError,AttributeError): pass
        except OSError: pass
    def render(self,h,width=W,account=None):
        lines=[]
        def add(s='',c=white): lines.append((s,c))
        def meter(value):
            size=width-8
            if value is None: add('░'*size+'    --',muted); return
            count=max(0,min(size,round(value*size/100)))
            percent=round(value)
            color=red if percent>=80 else gold if percent>=50 else green
            add('█'*count+'░'*(size-count)+f' {percent:4d}%',color)
        add('◆  CODEX',mint)
        add()
        add('CONTEXT USED',blue)
        if self.ctx: meter(100*self.ctx[0]/self.ctx[1])
        else: add('Waiting for usage…',muted)
        if self.ctx: add(' / '.join(map(short,self.ctx)),muted)
        add()
        stamp=time.strftime('%H:%M',time.localtime(account.last_success)) if account and account.last_success else ''
        add('LIMITS USED  '+stamp,blue)
        for m,label in ((300,'5h'),(10080,'7d')):
            v=account.values.get(m,{}) if account else {}
            t=v.get('resets_at')
            if t and t<=time.time(): v={};t=None
            add(label+(' ~' if v and account.stale else '  ')+(' ↻ '+time.strftime('%d/%m %H:%M',time.localtime(t)) if t else ''))
            meter(v.get('used_percent'))
        current=self.log.stem[-36:] if self.log else (self.id if self.resume else None)
        recent=[row for row in self.history or [] if row[0]!=current]
        if len(lines)+5+min(5,len(recent))>h:
            lines=[x for x in lines if x[0]]
        if len(lines)+5+max(1,len(recent))<=h: add()
        self.rows={len(lines)+1:'new'}
        add('[ + New ]',green)
        add('RECENT SESSIONS · click',blue)
        if not recent: add('History unavailable' if self.history is None else 'No previous sessions',muted)
        for sid,stamp,title in recent:
            available=h-2-len(lines)
            if available<=0: break
            when=datetime.datetime.fromtimestamp(stamp)
            date=when.strftime('%H:%M' if when.date()==datetime.date.today() else '%d/%m')
            for i,part in enumerate(title_lines(title,width-8,available)):
                self.rows[len(lines)+1]=sid
                add((date+'  ' if i==0 else ' '*7)+part)
        lines.extend([('',white)]*(h-2-len(lines)))
        add(self.notice or 'Approval  '+self.policy,muted)
        lines.append(('F2 hide   Ctrl+\\ back',muted))
        out=[ESC+'7',reset]
        for i,(s,c) in enumerate(lines,1):
            fg='39' if c is None else f'38;5;{c}'
            out.append(f'{CSI}{i};1H{CSI}{fg}m{fit(s,width-1)}{CSI}38;5;{divider}m│')
        return ''.join(out)+reset+ESC+'8'

# Codex fullscreen uses absolute cursor addressing. Leave the normal screen
# alone, including shell output, startup diagnostics and the resume command.
