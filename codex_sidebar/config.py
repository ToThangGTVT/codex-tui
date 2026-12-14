import os, pathlib, sys

Path = pathlib.Path
home = Path(os.environ.get('CODEX_HOME', Path.home()/'.codex'))
args = sys.argv[1:]
W = 32
ESC = '\033'
CSI = ESC+'['
reset = CSI+'0m'
divider = 247
mint, blue, muted, white = 29, 25, None, None
green, gold, red = 28, 136, 160

def option(names, default):
    for i, a in enumerate(args):
        if a in names and i+1<len(args): return args[i+1]
        if a.partition('=')[0] in names and '=' in a: return a.partition('=')[2]
    return default
