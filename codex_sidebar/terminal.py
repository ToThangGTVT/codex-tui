import codecs, os, re, termios
from .config import W, CSI

class View:
    def __init__(self):
        self.alt=False
        self.hidden=False
        self.width=0
        self.pending=''
        self.last=''
        self.paste=False
        self.click=None
        self.fragment=b''
        self.decoder=codecs.getincrementaldecoder('utf8')('replace')
    def resize(self,fd):
        self.h,cols=termios.tcgetwinsize(0)
        self.width=min(W,cols-54) if cols>=80 and self.h>=19 and not self.hidden else 0
        termios.tcsetwinsize(fd,(self.h,max(1,cols-self.width)))
        self.last=''
    def transform(self,m):
        s=m[0]
        if s in (CSI+'?1049h',CSI+'?1049l'):
            self.alt=s.endswith('h')
            self.last=''
        if self.alt and self.width:
            if s.endswith('J'): self.last=''
            if s[-1] in 'HfG' and re.fullmatch(r'[0-9;]*',s[2:-1]):
                row,_,col=s[2:-1].partition(';')
                if s[-1]=='G': return CSI+str(int(row or 1)+self.width)+'G'
                return f'{CSI}{row or 1};{int(col or 1)+self.width}H'
        return s
    def output(self,b):
        s=self.pending+self.decoder.decode(b)
        self.pending=''
        # Keep fragmented controls together, even across PTY reads.
        incomplete=re.search(r'\x1b(?:\[[0-?]*[ -/]*|\][^\x07\x1b]*\x1b?)?\Z',s)
        if incomplete:
            self.pending=incomplete[0]
            s=s[:incomplete.start()]
        return re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]',self.transform,s)
    def input(self,b,fd):
        b=self.fragment+b
        self.fragment=b''
        trailing=re.search(rb'\x1b\[<[0-9;]*$',b)
        if trailing and len(trailing[0])<36:
            self.fragment=trailing[0]
            b=b[:trailing.start()]
        def handle(m):
            s=m[0]
            if s in (b'\x1b[200~',b'\x1b[201~'):
                self.paste=s==b'\x1b[200~'
            elif not self.paste and self.alt:
                if m[1]:
                    x=int(m[2])-self.width
                    if x<0 and m[1]==b'\x1b[<0;' and m[3].endswith(b'M'):
                        self.click=int(m[3][1:-1])
                    return m[1]+str(x).encode()+m[3] if x>0 else b''
                if s==b'\x1c':
                    self.click=-1
                    return b''
                self.hidden=not self.hidden
                self.resize(fd)
                return b''
            return s
        return re.sub(rb'\x1b\[20[01]~|(\x1b\[<\d+;)(\d+)(;\d+[mM])|\x1c|\x1d|\x1b\[93;5u|\x1bOQ|\x1b\[12~',handle,b)

def send(fd,data):
    while data: data=data[os.write(fd,data):]

MOUSE=b'\033[?1000h\033[?1002h\033[?1003h\033[?1006h'
CLEAN=b'\033[?1000l\033[?1002l\033[?1003l\033[?1006l\033[?2004l\033[?1004l\033[?1049l\033[0m\033[?25h'
