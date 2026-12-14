import unicodedata

def fit(s, n):
    out = ''
    for c in s:
        if not c.isprintable(): continue
        w = 0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in 'WF' else 1
        if n<w: break
        out += c
        n -= w
    return out+' '*n

def title_lines(title,room,available):
    name=unicodedata.normalize('NFC',' '.join(title.split()))
    name=''.join(c for c in name if c.isprintable())
    first=fit(name,room).rstrip()
    if first==name: return [first]
    if available==1: return [fit(name,room-1).rstrip()+'…']
    if name[len(first)]!=' ' and ' ' in first:
        first=first.rsplit(' ',1)[0]
    rest=name[len(first):].lstrip()
    if fit(rest,room).rstrip()!=rest:
        rest=fit(rest,room-1).rstrip()+'…'
    return [first,rest]

def short(n):
    return f'{n/1e6:.2f}M' if n>=1e6 else f'{n/1000:.1f}k' if n>=1000 else str(n)
