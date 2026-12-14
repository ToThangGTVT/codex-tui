import os, pty, re, select, signal, termios, time, tty
from .config import args, option, CSI
from .sessions import Stats
from .usage import AccountLimits
from .terminal import View, send, MOUSE, CLEAN

class Session:
    def __init__(self, command, attrs, sid=None, cwd=None):
        self.stats=Stats()
        if cwd is not None:
            self.stats.cwd=cwd
            self.stats.resume=sid is not None
            self.stats.id=sid
        self.view=View()
        self.tick=0
        self.restore=0
        self.pid,self.fd=pty.fork()
        if not self.pid:
            try:
                termios.tcsetattr(0,termios.TCSANOW,attrs)
                os.execvp('codex',command)
            except OSError: os._exit(127)
        os.set_inheritable(self.fd,False)
        self.view.resize(self.fd)

    def key(self):
        return self.stats.log.stem[-36:] if self.stats.log else self.stats.id

    def repaint(self):
        # Trigger a full Codex repaint even if both tabs have identical sizes.
        send(1,b'\033[?1049h\033[0m\033[2J\033[H\033[?2004h\033[?1004h'+MOUSE)
        self.view.resize(self.fd)
        h,w=termios.tcgetwinsize(self.fd)
        termios.tcsetwinsize(self.fd,(max(1,h-1),w))
        self.restore=time.monotonic()+.12
        self.tick=0

def session_command(cwd,sid=None):
    cmd=['codex']
    if sid: cmd.extend(['resume',sid])
    cmd.extend(['-C',str(cwd)])
    for flags in [('-p','--profile'),('-s','--sandbox'),('-a','--ask-for-approval')]:
        value=option(flags,None)
        if value: cmd.extend([flags[-1],value])
    if '--no-daemon' in args: cmd.append('--no-daemon')
    return cmd

def main():
    command=['codex',*args]
    if not (os.isatty(0) and os.isatty(1)) or '--no-alt-screen' in args:
        os.execvp('codex',command)
    attrs=termios.tcgetattr(0)
    active=Session(command,attrs)
    tabs=[active]
    account=AccountLimits()
    try:
        tty.setraw(0)
        signal.signal(signal.SIGWINCH,lambda *_: active.view.resize(active.fd))
        while tabs:
            ready=select.select([0]+[t.fd for t in tabs],[],[],.12)[0]
            for t in tabs[:]:
                if t.fd not in ready: continue
                try: data=os.read(t.fd,65536)
                except OSError: data=b''
                if not data:
                    tabs.remove(t)
                    os.close(t.fd)
                    code=os.waitstatus_to_exitcode(os.waitpid(t.pid,0)[1])
                    if not tabs: return code
                    if t is active:
                        active=tabs[-1]
                        if code: active.stats.notice='Session failed'
                        active.repaint()
                    continue
                out=t.view.output(data)
                if t is active:
                    send(1,out.encode())
                elif CSI+'6n' in out:
                    send(t.fd,b'\033[1;1R')
            v=active.view
            stats=active.stats
            if 0 in ready:
                data=os.read(0,65536)
                if not data: break
                send(active.fd,v.input(data,active.fd))
                row,v.click=v.click,None
                if row is not None:
                    sid=stats.rows.get(row)
                    target=None
                    if row==-1 and len(tabs)>1:
                        target=tabs[-2]
                    elif sid=='new':
                        target=Session(session_command(stats.cwd),attrs,cwd=stats.cwd)
                    elif sid and re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}',sid):
                        target=next((t for t in tabs if t.key()==sid),None)
                        if not target:
                            target=Session(session_command(stats.cwd,sid),attrs,sid,stats.cwd)
                    if target and target is not active:
                        stats.notice=''
                        active=target
                        if target in tabs:
                            tabs.remove(target)
                            active.repaint()
                        tabs.append(target)
                        continue
            now=time.monotonic()
            account.poll(now)
            if active.restore and now>=active.restore:
                active.restore=0
                v.resize(active.fd)
            if v.alt and v.width and not v.pending and not v.decoder.getstate()[0]:
                if now>=active.tick or not v.last:
                    if now>=active.tick:
                        stats.update()
                        active.tick=now+1
                    panel=stats.render(v.h,v.width,account)
                    if panel!=v.last:
                        send(1,MOUSE+panel.encode())
                        v.last=panel
    finally:
        signal.signal(signal.SIGWINCH,signal.SIG_DFL)
        account.close()
        for t in tabs: os.close(t.fd)
        termios.tcsetattr(0,termios.TCSADRAIN,attrs)
        if active.view.alt: send(1,CLEAN)
