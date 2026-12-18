import re,sys,os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from passlib import fence_mask
from editcheck import apply_suppressions
from pathlib import Path

# Findings that block, with the names a suppression comment takes. MANY and SUGGEST used to print
# without failing; they now fail unless the section suppresses them with a reason, like check.py.
CHECK_DOCS_IDS = {
    'long': 'finding: long',
    'many': 'finding: many',
    'suggest': 'finding: suggest',
    'bad-path': 'finding: bad path',
    'bad-anchor': 'finding: bad anchor',
    'bad-xanchor': 'finding: bad xanchor',
    'toc-bad': 'finding: toc bad',
    'principle-number': 'finding: principle number',
    'bad-suppression': 'finding: bad suppression',
}
def doc_label(p: Path) -> str:
    s=str(p)
    if 'EDITING' in p.name.upper() or p.parent.name=='editing': return 'EDITING'
    return p.parent.name if p.stem=='SKILL' else p.stem

if len(sys.argv) < 2:
    print('usage: check-docs.py SKILL.md [OTHER.md ...]', file=sys.stderr)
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
    fm = fence_mask(lines)
    if lines and lines[0].strip() == '---':
        i = 1
        while i < n and lines[i].strip() != '---':
            i += 1
        if i < n:
            i += 1
    def is_heading(s):
        return bool(re.match(r'#{1,6} ', s))
    def is_table(s):
        return s.startswith('|')
    def list_m(s):
        return re.match(r'^(\s*)([-*]|\d+\.)\s+', s)
    while i < n:
        l = lines[i]
        if fm[i]:
            i += 1
            continue
        if is_heading(l) or is_table(l) or not l.strip():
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
                if fm[i] or is_heading(s) or is_table(s):
                    break
                if not s.strip():
                    j = i + 1
                    while j < n and not lines[j].strip() and not fm[j]:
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
            if fm[i] or is_heading(s) or is_table(s) or not s.strip() or list_m(s):
                break
            raw.append(s)
            i += 1
        yield ('paragraph', start, '\n'.join(raw))


def only_anchor(s):
    return bool(re.fullmatch(r'(?:<a id="[^"]*"></a>\s*)+', s.strip()))

def is_unlabeled_paragraph(raw):
    t = re.sub(r'^(?:<a id="[^"]*"></a>\s*)+', '', raw.lstrip())
    return not bool(re.match(r'\*\*[^*]+?\*\*', t))

def details_tag_delta(s):
    t = s.strip()
    opens = len(re.findall(r'<details\b', t, re.I))
    closes = len(re.findall(r'</details>', t, re.I))
    return opens, closes

def is_html_comment_line(s):
    t = s.strip()
    return t.startswith('<!--')

def is_details_markup_line(s):
    t = s.strip()
    return bool(re.match(r'</?(?:details|summary)\b', t, re.I))

def iter_section_units(lines, start, end):
    n = end
    i = start
    fm = fence_mask(lines)
    details_depth = 0
    in_comment = False
    def is_heading(s):
        return bool(re.match(r'#{1,6} ', s))
    def is_table(s):
        return s.startswith('|')
    def list_m(s):
        return re.match(r'^(\s*)([-*]|\d+\.)\s+', s)
    units=[]
    while i < n:
        l = lines[i]
        if fm[i]:
            i += 1
            continue
        # MANY ignores details markup, recipe blocks, diagram blocks and HTML comments,
        # including the content inside those details blocks. Fenced code is already skipped.
        if details_depth:
            opens, closes = details_tag_delta(l)
            details_depth = max(0, details_depth + opens - closes)
            i += 1
            continue
        if re.search(r'<details\b', l.strip(), re.I):
            opens, closes = details_tag_delta(l)
            details_depth = max(0, opens - closes)
            i += 1
            continue
        if in_comment or is_html_comment_line(l):
            if '-->' in l:
                in_comment = False
            elif is_html_comment_line(l) or in_comment:
                in_comment = True
            i += 1
            continue
        if is_details_markup_line(l):
            i += 1
            continue
        if is_heading(l) or is_table(l) or not l.strip() or only_anchor(l):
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
                if fm[i] or is_heading(s) or is_table(s) or is_details_markup_line(s) or is_html_comment_line(s):
                    break
                if not s.strip():
                    j = i + 1
                    while j < n and not lines[j].strip() and not fm[j]:
                        j += 1
                    if j < n and lines[j].strip() and not is_details_markup_line(lines[j]) and not is_html_comment_line(lines[j]) and (list_m(lines[j]) or lines[j].startswith(' ' * (indent + 1))):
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
            if fm[i] or is_heading(s) or is_table(s) or not s.strip() or list_m(s) or only_anchor(s) or is_details_markup_line(s) or is_html_comment_line(s):
                break
            raw.append(s)
            i += 1
        units.append(('paragraph', sline, '\n'.join(raw), 0))
    return units

info={}
for k,p in docs.items():
    txt=p.read_text(); lines=txt.splitlines()
    ids=re.findall(r'<a id="([^"]+)"',txt)
    heads=[]; head_levels=[]; fm=fence_mask(lines)
    for li, l in enumerate(lines):
        m=re.match(r'(#{1,6}) ',l)
        if not fm[li] and m:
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
    fm = fence_mask(lines)
    for i in range(s + 1, e):
        l = lines[i]
        if fm[i]:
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

def toc_line(lines, heading, anchor):
    intoc = False
    for n, l in enumerate(lines, 1):
        if l.startswith('## Table of contents'):
            intoc = True
            continue
        if intoc and l.startswith('## '):
            break
        if intoc:
            m = re.match(r'\s*- \[(.+?)\]\(#(.+?)\)', l)
            if m and m.group(1) == heading and m.group(2) == anchor:
                return n
    return 1

bad = 0
kept_print = []
supp_print = []
for k, d in info.items():
    found = []  # (kind, line, printed)
    print(k, "ids", len(d['ids']), "dup ids", d['dup'], "headings", len(d['heads']))
    fm = fence_mask(d['lines'])
    resolved_docs = {docs[name].resolve(): name for name in docs}
    for n, l in enumerate(d['lines'], 1):
        if fm[n - 1]:
            continue
        for m in re.finditer(r'\]\(([^)\s]*)\)', l):
            u = m.group(1)
            if u.startswith('http'):
                continue
            if u.startswith('#'):
                path, frag = '', u[1:]
            else:
                path, _, frag = u.partition('#')
            if path:
                target = docs[k].parent / path
                if not target.exists():
                    found.append(('bad-path', n, 'BAD PATH %s %s %s' % (k, n, u)))
                    continue
                if frag:
                    name = resolved_docs.get(target.resolve())
                    if name:
                        tgt = info[name]
                        if frag not in tgt['ids'] and frag not in tgt['hs']:
                            found.append(('bad-xanchor', n, 'BAD XANCHOR %s %s %s' % (k, n, u)))
            elif frag not in d['ids'] and frag not in d['hs']:
                found.append(('bad-anchor', n, 'BAD ANCHOR %s %s %s' % (k, n, u)))
    toc = []
    intoc = False
    for l in d['lines']:
        if l.startswith('## Table of contents'):
            intoc = True
            continue
        if intoc and l.startswith('## '):
            break
        if intoc:
            m = re.match(r'\s*- \[(.+?)\]\(#(.+?)\)', l)
            if m:
                toc.append((m.group(1), m.group(2)))
    # TOC lists ## and ### headings only (not the title, the TOC heading, or #### and deeper)
    heads2 = [h for h, lv in zip(d['heads'], d['head_levels']) if lv in (2, 3) and h.strip() != 'Table of contents']
    tt = [a for a, _ in toc]
    print(k, "TOC entries", len(tt), "headings(non-title/TOC)", len(heads2), "match", tt == heads2)
    if tt != heads2:
        for a, b in zip(tt, heads2):
            if a != b:
                print(" diff", a, "|", b)
                break
    for a, b in toc:
        if b not in d['ids'] and b not in d['hs']:
            found.append(('toc-bad', toc_line(d['lines'], a, b), 'TOC BAD %s %s' % (a, b)))
    dbl = [n for n in range(1, len(d['lines'])) if d['lines'][n - 1] == '' and d['lines'][n] == '']
    print(k, "double blank at", dbl, "trailing newline", d['txt'].endswith('\n') and not d['txt'].endswith('\n\n'))
    for kind, line, raw in iter_units(d['txt']):
        w, s = word_count(raw), sentence_count(raw)
        if w > 120 or s > 6:
            preview = visible(raw)[:80]
            found.append(('long', line, 'LONG %s L%s %s %sw %ss  %s' % (k, line, kind, w, s, preview)))

    heads = []
    fm = fence_mask(d['lines'])
    for n, l in enumerate(d['lines'], 1):
        if fm[n - 1]:
            continue
        m = re.match(r'^(#{1,6}) (.*)$', l)
        if m:
            heads.append((n, m.group(2)))
    for hi, (n, title) in enumerate(heads):
        body_start = n  # 0-based index of first body line = heading line number (1-based n)
        # lines are 0-based; heading is at index n-1; body starts at n
        body_end = (heads[hi + 1][0] - 1) if hi + 1 < len(heads) else len(d['lines'])
        units = iter_section_units(d['lines'], body_start, body_end)
        n_para = 0
        for kind, _, raw, ind in units:
            if kind == 'paragraph' and is_unlabeled_paragraph(raw):
                n_para += 1
        if n_para > 5:
            ht = re.sub(r'<[^>]+>', '', title)
            found.append(('many', n, 'MANY %s L%s %s %s' % (k, n, ht, n_para)))

    # Exact duplicate headings fail unless suppressed, like MANY.
    def heading_text(title):
        return re.sub(r'<[^>]+>', '', title).strip()
    seen = {}
    items = [(n, heading_text(title)) for n, title in heads]
    for n, ht in items:
        key = ht.casefold()
        if key in seen:
            found.append(('suggest', n, "SUGGEST %s L%s duplicate heading '%s' (also L%s)" % (k, n, ht, seen[key])))
        else:
            seen[key] = n

    for n, frag in principle_number_findings(d['lines']):
        found.append(('principle-number', n, 'PRINCIPLE NUMBER %s L%s %s' % (k, n, frag)))

    printed_of = {}
    warnings = []
    for kind, line, printed in found:
        w = '%s: line %d: %s' % (CHECK_DOCS_IDS[kind], line, printed)
        warnings.append(w)
        printed_of[w] = printed
    # Leave suppressions meant for check.py alone. This checker only owns CHECK_DOCS_IDS.
    supp_lines = []
    for l in d['lines']:
        def _keep_docs_allow(m, _ids=CHECK_DOCS_IDS):
            name = m.group(1).strip().partition(':')[0].strip()
            return m.group(0) if name in _ids else ''
        supp_lines.append(re.sub(r'<!--\s*check:\s*allow\b(.*?)-->', _keep_docs_allow, l))
    kept, supp = apply_suppressions(supp_lines, warnings, CHECK_DOCS_IDS)
    for w in kept:
        if w.startswith('finding: bad suppression'):
            kept_print.append(w)
        else:
            kept_print.append(printed_of.get(w, w))
        bad += 1
    for s in supp:
        supp_print.append(s)

for line in kept_print:
    print(line)
for line in supp_print:
    print(line)
print("bad", bad)
sys.exit(1 if bad else 0)
