import re,sys
from pathlib import Path
def doc_label(p: Path) -> str:
    s=str(p)
    if 'EDITING' in p.name.upper() or p.parent.name=='editing': return 'EDITING'
    return p.parent.name if p.stem=='SKILL' else p.stem

if len(sys.argv) < 2:
    print('usage: check-docs.py SKILL.md [editing/SKILL.md ...]', file=sys.stderr)
    sys.exit(2)
docs={doc_label(Path(a)):Path(a) for a in sys.argv[1:]}
def slug(h):
    s=re.sub(r'`','',h).strip().lower()
    s=re.sub(r'[^\w\- ]','',s).replace(' ','-')
    return s

ABBREV = r"(?:e\.g|i\.e|etc|vs|cf|Mr|Mrs|Ms|Dr|St|No|Fig|eq|approx)"

def visible(md: str) -> str:
    t = re.sub(r'<a id="[^"]*"></a>', '', md)
    t = re.sub(r'<[^>]+>', '', t)
    t = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', t)
    t = re.sub(r'`([^`]+)`', r'\1', t)
    t = re.sub(r'[*_]{1,3}', '', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t

def word_count(md: str) -> int:
    t = visible(md)
    return len(t.split()) if t else 0

def sentence_count(md: str) -> int:
    t = visible(md)
    if not t:
        return 0
    t = re.sub(ABBREV + r'\.', lambda m: m.group(0)+chr(1), t)
    parts = re.split(r'(?<=[.?!])\s+(?=[A-Z"\'*\[]|\Z)', t)
    parts = [p.replace(chr(1), '').strip() for p in parts if p.strip()]
    return max(len(parts), 1)

def iter_units(text: str):
    lines = text.splitlines()
    n = len(lines)
    i = 0
    incode = False
    if lines and lines[0].strip() == '---':
        i = 1
        while i < n and lines[i].strip() != '---':
            i += 1
        if i < n:
            i += 1
    def is_fence(s):
        return s.startswith('```')
    def is_heading(s):
        return bool(re.match(r'#{1,6} ', s))
    def is_table(s):
        return s.startswith('|')
    def list_m(s):
        return re.match(r'^(\s*)([-*]|\d+\.)\s+', s)
    while i < n:
        l = lines[i]
        if is_fence(l):
            incode = not incode
            i += 1
            continue
        if incode or is_heading(l) or is_table(l) or not l.strip():
            i += 1
            continue
        m = list_m(l)
        if m:
            indent = len(m.group(1))
            raw = [l]
            start = i + 1
            i += 1
            while i < n:
                s = lines[i]
                if is_fence(s) or is_heading(s) or is_table(s):
                    break
                if not s.strip():
                    j = i + 1
                    while j < n and not lines[j].strip() and not is_fence(lines[j]):
                        j += 1
                    if j < n and lines[j].strip() and (list_m(lines[j]) or lines[j].startswith(' ' * (indent + 1))):
                        raw.append(s)
                        i += 1
                        continue
                    break
                cm = list_m(s)
                if cm:
                    if len(cm.group(1)) <= indent:
                        break
                    break
                if s.startswith(' ' * (indent + 1)) or s.startswith('\t'):
                    raw.append(s)
                    i += 1
                    continue
                break
            yield ('bullet', start, '\n'.join(raw))
            continue
        start = i + 1
        raw = [l]
        i += 1
        while i < n:
            s = lines[i]
            if is_fence(s) or is_heading(s) or is_table(s) or not s.strip() or list_m(s):
                break
            raw.append(s)
            i += 1
        yield ('paragraph', start, '\n'.join(raw))


def only_anchor(s):
    return bool(re.fullmatch(r'(?:<a id="[^"]*"></a>\s*)+', s.strip()))

def is_unlabeled_paragraph(raw):
    t = re.sub(r'^(?:<a id="[^"]*"></a>\s*)+', '', raw.lstrip())
    return not bool(re.match(r'\*\*[^*]+?\*\*', t))

def iter_section_units(lines, start, end):
    n = end
    i = start
    incode = False
    def is_fence(s):
        return s.startswith('```')
    def is_heading(s):
        return bool(re.match(r'#{1,6} ', s))
    def is_table(s):
        return s.startswith('|')
    def list_m(s):
        return re.match(r'^(\s*)([-*]|\d+\.)\s+', s)
    units=[]
    while i < n:
        l = lines[i]
        if is_fence(l):
            incode = not incode
            i += 1
            continue
        if incode or is_heading(l) or is_table(l) or not l.strip() or only_anchor(l):
            i += 1
            continue
        m = list_m(l)
        if m:
            indent = len(m.group(1))
            raw = [l]
            sline = i + 1
            i += 1
            while i < n:
                s = lines[i]
                if is_fence(s) or is_heading(s) or is_table(s):
                    break
                if not s.strip():
                    j = i + 1
                    while j < n and not lines[j].strip() and not is_fence(lines[j]):
                        j += 1
                    if j < n and lines[j].strip() and (list_m(lines[j]) or lines[j].startswith(' ' * (indent + 1))):
                        raw.append(s)
                        i += 1
                        continue
                    break
                cm = list_m(s)
                if cm:
                    break
                if s.startswith(' ' * (indent + 1)) or s.startswith('\t'):
                    raw.append(s)
                    i += 1
                    continue
                break
            units.append(('bullet', sline, '\n'.join(raw), indent))
            continue
        sline = i + 1
        raw = [l]
        i += 1
        while i < n:
            s = lines[i]
            if is_fence(s) or is_heading(s) or is_table(s) or not s.strip() or list_m(s) or only_anchor(s):
                break
            raw.append(s)
            i += 1
        units.append(('paragraph', sline, '\n'.join(raw), 0))
    return units

info={}
for k,p in docs.items():
    txt=p.read_text(); lines=txt.splitlines()
    ids=re.findall(r'<a id="([^"]+)"',txt)
    heads=[]; head_levels=[]; incode=False
    for l in lines:
        if l.startswith('```'): incode=not incode
        m=re.match(r'(#{1,6}) ',l)
        if not incode and m:
            heads.append(re.sub(r'^#+ ','',l))
            head_levels.append(len(m.group(1)))
    info[k]=dict(txt=txt,lines=lines,ids=set(ids),dup=[i for i in set(ids) if ids.count(i)>1],heads=heads,head_levels=head_levels,hs=set(slug(h) for h in heads))

# principles hold no numbers (owner decision, 2026-12-14)
# Flags a digit, a percent sign, a unit value or a count written as a word (seconds, beats, bars, dB and so on),
# "half or more" and "twice" in the Principles section. Dates like 2026-12-14 and the tokens in PRINCIPLE_ALLOW pass.
PRINCIPLE_ALLOW = ['9:16', '16:9']  # aspect-ratio names; add a token only when it is a name, not a value
def principle_number_findings(lines):
    import re as _re
    s = next((i for i, l in enumerate(lines) if l.strip() == '## Principles'), None)
    if s is None:
        return []
    e = next((i for i in range(s + 1, len(lines)) if lines[i].startswith('## ')), len(lines))
    nw = r'(?:one|two|three|four|five|six|seven|eight|nine|ten|twice|half|third|quarter|double)'
    un = r'(?:secs?|seconds?|ms|minutes?|hours?|dB|bars?|beats?|passes|strokes|times|percent|bpm)'
    pat = _re.compile(r'\d|%|\bhalf or more\b|\btwice\b|\b' + nw + r'\b(?:\s+\w+){0,2}?\s+' + un + r'\b', _re.I)
    out = []
    fence = False
    for i in range(s + 1, e):
        l = lines[i]
        if l.startswith('```'):
            fence = not fence
            continue
        if fence:
            continue
        t = _re.sub(r'<a id="[^"]*"></a>', '', l)
        t = _re.sub(r'\]\([^)]*\)', ']', t)
        t = _re.sub(r'\b\d{4}-\d{2}-\d{2}\b', '', t)
        for a in PRINCIPLE_ALLOW:
            t = t.replace(a, '')
        m = pat.search(t)
        if m:
            out.append((i + 1, t[max(0, m.start() - 30):m.end() + 30].strip()))
    return out

bad=0
for k,d in info.items():
    print(k,"ids",len(d['ids']),"dup ids",d['dup'],"headings",len(d['heads']))
    incode=False
    resolved_docs={docs[name].resolve():name for name in docs}
    for n,l in enumerate(d['lines'],1):
        if l.startswith('```'): incode=not incode
        if incode: continue
        for m in re.finditer(r'\]\(([^)\s]*)\)',l):
            u=m.group(1)
            if u.startswith('http'): continue
            if u.startswith('#'): path,frag='',u[1:]
            else:
                path,_,frag=u.partition('#')
            if path:
                target=docs[k].parent/path
                if not target.exists(): print("BAD PATH",k,n,u); bad+=1; continue
                if frag:
                    name=resolved_docs.get(target.resolve())
                    if name:
                        tgt=info[name]
                        if frag not in tgt['ids'] and frag not in tgt['hs']: print("BAD XANCHOR",k,n,u); bad+=1
            elif frag not in d['ids'] and frag not in d['hs']: print("BAD ANCHOR",k,n,u); bad+=1
    toc=[];
    intoc=False
    for l in d['lines']:
        if l.startswith('## Table of contents') : intoc=True; continue
        if intoc and l.startswith('## '): break
        if intoc:
            m=re.match(r'\s*- \[(.+?)\]\(#(.+?)\)',l)
            if m: toc.append((m.group(1),m.group(2)))
    # TOC lists ## and ### headings only (not the title, the TOC heading, or #### and deeper)
    heads2=[h for h,lv in zip(d['heads'], d['head_levels']) if lv in (2, 3) and h.strip()!='Table of contents']
    tt=[a for a,_ in toc]
    print(k,"TOC entries",len(tt),"headings(non-title/TOC)",len(heads2),"match",tt==heads2)
    if tt!=heads2:
        for a,b in zip(tt,heads2):
            if a!=b: print(" diff",a,"|",b); break
    for a,b in toc:
        if b not in d['ids'] and b not in d['hs']: print("TOC BAD",a,b); bad+=1
    dbl=[n for n in range(1,len(d['lines'])) if d['lines'][n-1]=='' and d['lines'][n]=='']
    print(k,"double blank at",dbl, "trailing newline",d['txt'].endswith('\n') and not d['txt'].endswith('\n\n'))
    for kind,line,raw in iter_units(d['txt']):
        w,s=word_count(raw),sentence_count(raw)
        if w>120 or s>6:
            preview=visible(raw)[:80]
            print(f"LONG {k} L{line} {kind} {w}w {s}s  {preview}")
            bad+=1

    heads=[]
    incode=False
    for n,l in enumerate(d['lines'],1):
        if l.startswith('```'):
            incode=not incode
            continue
        if incode:
            continue
        m=re.match(r'^(#{1,6}) (.*)$', l)
        if m:
            heads.append((n, m.group(2)))
    for hi,(n,title) in enumerate(heads):
        body_start=n  # 0-based index of first body line = heading line number (1-based n) 
        # lines are 0-based; heading is at index n-1; body starts at n
        body_end = (heads[hi+1][0]-1) if hi+1 < len(heads) else len(d['lines'])
        units=iter_section_units(d['lines'], body_start, body_end)
        n_para=0
        for kind,_,raw,ind in units:
            if kind=='paragraph' and is_unlabeled_paragraph(raw):
                n_para += 1
        if n_para>5:
            ht=re.sub(r'<[^>]+>','',title)
            print(f"MANY {k} L{n} {ht} {n_para}")

    # Heading collision suggestions (non-failing, like MANY)
    GENERIC = {"timing", "style", "eligibility", "speakers", "details", "process", "rules", "settings", "check", "output", "input", "format", "look", "notes", "other", "general", "overview", "background"}
    def heading_text(title):
        return re.sub(r'<[^>]+>', '', title).strip()
    def tokens(s):
        return set(re.findall(r'[a-z0-9]+', heading_text(s).casefold()))
    seen = {}
    items = [(n, heading_text(title)) for n, title in heads]
    for n, ht in items:
        key = ht.casefold()
        if key in seen:
            print(f"SUGGEST {k} L{n} duplicate heading '{ht}' (also L{seen[key]})")
        else:
            seen[key] = n
        bare = re.sub(r'^`+|`+$', '', ht).casefold()
        if bare in GENERIC:
            print(f"SUGGEST {k} L{n} generic heading '{ht}'")
    for i, (n1, t1) in enumerate(items):
        tok1 = tokens(t1)
        for n2, t2 in items[i+1:]:
            if t1.casefold() == t2.casefold():
                continue
            tok2 = tokens(t2)
            if not tok1 or not tok2:
                continue
            smaller, larger = (tok1, tok2) if len(tok1) <= len(tok2) else (tok2, tok1)
            if smaller <= larger:
                print(f"SUGGEST {k} L{n1} similar heading '{t1}' ~ L{n2} '{t2}'")

for k,d in info.items():
    for n,frag in principle_number_findings(d['lines']):
        print(f"PRINCIPLE NUMBER {k} L{n} {frag}"); bad+=1

print("bad",bad)
