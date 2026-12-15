"""Generic checks of edit-skill: the scripted part of its readability, doc structure, review and trigger rules.

A domain doc's own checker imports these functions and adds its own checks. tools/check.py runs them on any Markdown doc.
Each function takes the doc's lines and returns findings, one string each, shaped "finding: <name>: line <n>: <detail>".
Standard library only.
"""
import os, re, sys

STEPS_MAX_WORDS = 600
STEP_MAX_WORDS = 200
SENTENCE_MAX_WORDS = 50
SKIPPED_BLOCKS = ('Recipe', 'Diagram', 'Changelog')
def _step_kept_lines(body):
    import re as _re
    first = next((j for j, l in enumerate(body) if _re.match(r'\s*\d+\. ', l)), None)
    if first is None:
        return []
    out = []
    depth = 0
    fence = False
    pending = []
    for off, l in enumerate(body[first:]):
        st = l.strip()
        if st.startswith('\x60\x60\x60'):
            fence = not fence
            continue
        if fence:
            continue
        opens = len(_re.findall(r'<details[\s>]', st))
        closes = st.count('</details>')
        if depth > 0:
            depth = max(0, depth + opens - closes)
            continue
        if pending:
            if not st:
                continue
            m = _re.match(r'<summary>(.*?)</summary>', st)
            pending.append((first + off, l))
            if m and m.group(1).strip() in SKIPPED_BLOCKS:
                depth = max(0, 1 + opens - closes)
            else:
                out += pending
            pending = []
            continue
        if not st:
            continue
        if st.startswith('<details'):
            m = _re.search(r'<summary>(.*?)</summary>', st)
            if m is None and closes == 0:
                pending = [(first + off, l)]
                continue
            if m and m.group(1).strip() in SKIPPED_BLOCKS:
                depth = max(0, opens - closes)
                continue
        out.append((first + off, l))
    out += pending
    return out

def _sentence_words(p):
    import re as _re
    p = _re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', p)
    p = _re.sub(r'\x60[^\x60]*\x60', 'CODE', p)
    p = _re.sub(r'<[^>]+>', ' ', p)
    return len([w for w in p.split() if _re.search(r'\w', w)])

def step_size_warnings(lines, is_step_section=None):
    import re as _re
    out = []
    heads = [i for i, l in enumerate(lines) if _re.match(r'#{3,6} ', l)]
    for k, s in enumerate(heads):
        e = heads[k + 1] if k + 1 < len(heads) else len(lines)
        body = lines[s + 1:e]
        if is_step_section is not None and not is_step_section(body):
            continue
        if not any(_re.match(r'\s*\d+\. ', l) for l in body):
            continue
        title = lines[s].lstrip('#').strip()
        kept = _step_kept_lines(body)
        total = len(' '.join(l for _, l in kept).split())
        if total > STEPS_MAX_WORDS:
            out.append('finding: steps too long: line %d: %s: %d words, over %d; split it into smaller steps or sub-rules' % (s + 1, title, total, STEPS_MAX_WORDS))
        cur = None
        steps = []
        for off, l in kept:
            if _re.match(r'\d+\. ', l):
                cur = [off, l.split('.')[0], []]
                steps.append(cur)
            elif l.strip() in ('Notes:', 'Constraints:', 'Policies:'):
                cur = None
                continue
            if cur is not None:
                cur[2].append(l)
        for off, num, ls in steps:
            w = len(' '.join(ls).split())
            if w > STEP_MAX_WORDS:
                out.append('finding: step too long: line %d: %s: step %s: %d words, over %d; split or shorten it' % (s + 2 + off, title, num, w, STEP_MAX_WORDS))
        for off, l in kept:
            t = l
            for p in _re.split(r'(?<=[.;!?])\s+(?=[A-Z\x60"(\[]|\*\*)', t):
                w = _sentence_words(p)
                if w > SENTENCE_MAX_WORDS:
                    out.append('finding: sentence too long: line %d: %s: %d words, over %d: %s' % (s + 2 + off, title, w, SENTENCE_MAX_WORDS, p.strip()[:80]))
    return out

C8_FENCE = chr(96) * 3
C8_KINDS = {
    'acronym-not-spelled-out': 'finding: acronym not spelled out',
    'heading-not-sentence-case': 'finding: heading not sentence case',
    'link-text-is-anchor': 'finding: link text is an anchor name',
    'several-exceptions': 'finding: sentence with several exceptions',
    'hedge-word': 'finding: hedge word',
    'avoid-may': 'finding: may used',
}
C8_NOUN_BEFORE = set('each every this that what which a an any one another same different other the some no of new by whatever its their such and'.split())
C8_RECIPES = {'hedge': 'recipe-hedge-words', 'acronyms': 'recipe-acronym-allow', 'capitals': 'recipe-capital-words', 'names': 'recipe-warning-names'}
C8_LIST_ANCHORS = tuple(C8_RECIPES.values())

def _c8_prose(lines):
    import re as _re
    fence = False
    stack = []
    out = []
    for i, l in enumerate(lines):
        st = l.strip()
        if st.startswith(C8_FENCE):
            fence = not fence
            continue
        if fence:
            continue
        if st.startswith('<details'):
            stack.append(None)
        m = _re.search(r'<summary>(.*?)</summary>', st)
        if m and stack and stack[-1] is None:
            stack[-1] = m.group(1).strip()
        n = st.count('</details>')
        if n and stack:
            for _ in range(n):
                if stack:
                    stack.pop()
            if st.startswith('</details>'):
                continue
        if st.startswith('<details') or '<summary>' in st:
            continue
        if any(s in ('Diagram', 'Changelog') for s in stack):
            continue
        if any(('id="%s"' % a) in l for a in C8_LIST_ANCHORS):
            continue
        out.append((i, l, 'Recipe' in stack))
    return out

def _c8_list(lines, anchor):
    import re as _re
    marker = '<a id="%s"></a>' % anchor
    for i, l in enumerate(lines):
        if marker in l:
            toks = []
            j = i
            while j < len(lines):
                if j > i and (lines[j].strip().startswith('</details>') or _re.match(r'\s*- <a id=', lines[j])):
                    break
                toks += _re.findall(r'\x60([^\x60]+)\x60', lines[j])
                j += 1
            return toks
    return None

def _c8_clean(t, keep_code=False):
    import re as _re
    t = _re.sub(r'<a id="[^"]*"></a>', '', t)
    t = _re.sub(r'\]\([^)]*\)', ']', t)
    t = _re.sub(r'\x60+[^\x60]*\x60+', 'CODE', t)
    t = _re.sub(r'<[^>]+>', ' ', t)
    return t

def _c8_unquote(t):
    import re as _re
    t = _re.sub(r'"[^"]*"', '""', t)
    t = _re.sub(u'\u201c[^\u201d]*\u201d', '""', t)
    return t

def _c8_sentences(t):
    import re as _re
    return _re.split(r'(?<=[.;!?])\s+(?=[A-Z\x60"(\[]|\*\*)', t)

def readability_warnings(lines, defaults=None, names=None, tool_sections=()):
    import re as _re
    defaults = defaults or {}
    out = []
    lists = {}
    for k, anchor in C8_RECIPES.items():
        v = _c8_list(lines, anchor)
        if v is None:
            v = defaults.get(k)
        if v is None:
            out.append('finding: readability recipe missing: line 1: %s' % anchor)
            v = []
        lists[k] = v
    if names is not None and lists['names'] and set(lists['names']) != set(names):
        out.append('finding: readability recipe out of date: line 1: recipe-warning-names must list exactly: %s' % ', '.join(sorted(names)))
    hedges = [h.lower() for h in lists['hedge']]
    allow = set(lists['acronyms'])
    caps = set(lists['capitals'])
    phrases = [c for c in lists['capitals'] if ' ' in c]
    P = _c8_prose(lines)
    gl_start = next((i for i, l in enumerate(lines) if l.startswith('## Glossary')), None)
    gl_end = next((i for i, l in enumerate(lines) if i > (gl_start or 0) and l.startswith('## ')), len(lines))
    gl = set()
    if gl_start is not None:
        for l in lines[gl_start:gl_end]:
            m = _re.match(r'- (?:<a id="[^"]*"></a>)*\*\*([^*]+?)\*\*', l)
            if m:
                gl.add(m.group(1).strip().rstrip(':').split(' (')[0].strip())
    labels = set()
    for l in lines:
        m = _re.match(r'#{1,6} (.*)', l) or _re.match(r'\s*(?:[-*] |\d+\. )?(?:<a id="[^"]*"></a>)*\*\*([^*]+?)\*\*', l)
        if m:
            labels.add(m.group(1).strip().rstrip(':').lower())
        m = _re.match(r'\s*(?:[-*] |\d+\. )?<a id="[^"]*"></a>([^(:.]+?)\s*(?:\(|:|\.|$)', l)
        if m:
            labels.add(m.group(1).strip().lower())
    # hedge words, may, several exceptions, link text
    hedge_re = _re.compile(r'(?<![\w-])(' + '|'.join(_re.escape(h) for h in sorted(hedges, key=len, reverse=True)) + r')(?![\w-])', _re.I) if hedges else None
    exc_re = _re.compile(r'(?<![\w-])(unless|except|other than)(?![\w-])', _re.I)
    may_re = _re.compile(r'(?<![\w-])[Mm]ay(?![\w-])(?! \d)')
    for i, l, rec in P:
        t = _c8_unquote(_c8_clean(l))
        if hedge_re:
            for m in hedge_re.finditer(t):
                if m.group(1).lower() in ('kind of', 'sort of'):
                    before = t[:m.start()].split()
                    if before and before[-1].lower().strip('(*"') in C8_NOUN_BEFORE:
                        continue
                out.append('finding: hedge word: line %d: "%s": %s' % (i + 1, m.group(1), t.strip()[:70]))
        for m in may_re.finditer(t):
            out.append('finding: may used: line %d: %s' % (i + 1, t.strip()[:70]))
        for s in _c8_sentences(t):
            n = len(exc_re.findall(s))
            if n >= 2:
                out.append('finding: sentence with several exceptions: line %d: %d clauses: %s' % (i + 1, n, s.strip()[:70]))
        nocode = _re.sub(r'\x60+[^\x60]*\x60+', lambda m: m.group(0), l)
        for m in _re.finditer(r'\[([^\]]+)\]\((#[^)]*)\)', l):
            txt = m.group(1).strip().strip('\x60')
            tgt = m.group(2)[1:]
            if _re.match(r'^[a-z0-9]+([-_][a-z0-9]+)+$', txt) and txt.lower() not in labels and (txt.lower() == tgt.lower() or '_' in txt or txt.lower() == tgt.lower().split('-', 1)[-1] or tgt.lower().endswith('-' + txt.lower())):
                out.append('finding: link text is an anchor name: line %d: [%s](#%s)' % (i + 1, txt, tgt))
    pset = set(i for i, _, _ in P)
    top = []
    cur = ''
    for l in lines:
        if l.startswith('## '):
            cur = l.strip()
        top.append(cur)
    # sentence case in headings and bold labels
    def label_words(label):
        label = _re.sub(r'\]\([^)]*\)', ']', label).replace('[', '').replace(']', '')
        for ph in phrases:
            label = label.replace(ph, ' ')
        label = _re.sub(r'\x60[^\x60]*\x60', '', label)
        label = _re.sub(r'<[^>]*>', '', label)
        return label
    for i, l, rec in P + [(i, l, False) for i, l in enumerate(lines) if _re.match(r'#{1,6} ', l) and i not in pset]:
        label = None
        if _re.match(r'#{1,6} ', l):
            label = l.lstrip('#').strip()
        else:
            m = _re.match(r'\s*(?:[-*] |\d+\. )?(?:<a id="[^"]*"></a>)*\*\*([^*]+?)\*\*', l)
            if m:
                label = m.group(1).strip()
        if not label or (tool_sections and top[i].startswith(tuple(tool_sections))):
            continue
        words = label_words(label).replace(':', ' ').split()
        bad = []
        for k, w in enumerate(words):
            if k == 0:
                continue
            w2 = w.strip('.,;()[]"\u2019\u201c\u201d?!')
            if not w2 or not w2[0].isupper() or w2 in caps or w2 in allow:
                continue
            if _re.match(r'^[A-Z0-9]+s?$', w2):
                continue
            bad.append(w2)
        if bad:
            out.append('finding: heading not sentence case: line %d: %s: %s' % (i + 1, label[:60], ', '.join(bad)))
    # acronyms spelled out at first use
    first = {}
    for i, l, rec in P + [(i, l, False) for i, l in enumerate(lines) if _re.match(r'#{1,6} ', l) and i not in pset]:
        t = _c8_clean(l)
        for m in _re.finditer(r'(?<![\w-])([A-Z][A-Z0-9]+)(s?)(?![\w-]|\.[a-z])', t):  # a file name such as AGENTS.md is not an acronym
            a = m.group(1)
            if not _re.search(r'[A-Z]{2}', a) or a == 'CODE' or a in caps or _re.fullmatch(r'N+', a):
                continue
            if a not in first or i < first[a][0]:
                first[a] = (i, l)
    for a, (i, l) in sorted(first.items(), key=lambda x: x[1][0]):
        if _re.search(r'\(%s\)|%s \(|\([^()]*\b%s\b[^()]*\)|\[[^\]]*\b%s\b[^\]]*\]\(#glossary-' % (a, a, a, a), l):
            continue
        if a in allow and any(g == a or g.startswith(a + ' (') for g in gl):
            continue
        why = 'allowed but has no Glossary entry' if a in allow else 'not spelled out at its first use'
        out.append('finding: acronym not spelled out: line %d: %s %s' % (i + 1, a, why))
    return out

# The check ids of the generic checks, which are also the names a suppression comment takes.
GENERIC_IDS = {'steps-too-long': 'finding: steps too long', 'step-too-long': 'finding: step too long', 'sentence-too-long': 'finding: sentence too long'}
GENERIC_IDS.update(C8_KINDS)
GENERIC_IDS.update({'redundant-link': 'finding: redundant link', 'bare-this': 'finding: bare this', 'nested-parentheses': 'finding: nested parentheses',
                    'spelled-out-duration': 'finding: spelled-out duration', 'heading-collision': 'finding: heading collision',
                    'missing-enforcer': 'finding: missing enforcer', 'unknown-enforcer': 'finding: unknown enforcer', 'judgment-is-mechanical': 'finding: judgment is mechanical',
                    'bad-suppression': 'finding: bad suppression',
                    'trigger-table-mismatch': 'finding: trigger table mismatch', 'bad-link': 'finding: bad link', 'recipe-placement': 'finding: recipe placement',
                    'paragraph-too-long': 'finding: paragraph too long', 'sentence-chains-too-much': 'finding: sentence chains too much',
                    'subject-far-from-verb': 'finding: subject far from verb'})

def apply_suppressions(lines, warnings, names=None):
    names = GENERIC_IDS if names is None else names
    import re as _re
    heads = [i for i, l in enumerate(lines) if _re.match(r'#{1,6} ', l)]
    def section_of(lineno):
        prev = [h for h in heads if h <= lineno - 1]
        return prev[-1] if prev else -1
    allow = {}
    bad = []
    summary = []
    fence = False
    for i, l in enumerate(lines):
        if l.strip().startswith('\x60\x60\x60'):
            fence = not fence
            continue
        if fence:
            continue
        for m in _re.finditer(r'<!--\s*check:\s*allow\b(.*?)-->', _re.sub(r'\x60[^\x60]*\x60', '', l)):
            rest = m.group(1).strip()
            name, sep, reason = rest.partition(':')
            name = name.strip()
            reason = reason.strip()
            sec = section_of(i + 1)
            title = lines[sec].lstrip('#').strip() if sec >= 0 else '(top)'
            if name not in names:
                bad.append('finding: bad suppression: line %d: %s: unknown check name "%s"' % (i + 1, title, name))
            elif not sep or not reason:
                bad.append('finding: bad suppression: line %d: %s: %s has no reason' % (i + 1, title, name))
            else:
                allow.setdefault(sec, {})[names[name]] = reason
                summary.append('suppressed: %s in %s: %s' % (name, title, reason))
    kept = []
    used = set()
    for w in warnings:
        m = _re.search(r'line (\d+):', w)
        sec = section_of(int(m.group(1))) if m else -1
        kind = w.split(': line')[0]
        if sec in allow and kind in allow[sec]:
            used.add((sec, kind))
            continue
        kept.append(w)
    return kept + bad, summary


def _p11_prose(L):
    out=[]; fence=False; skip=0
    for i,l in enumerate(L):
        st=l.strip()
        if st.startswith('\x60\x60\x60'): fence=not fence; continue
        if fence: continue
        if st.startswith('<details'): continue
        if st.startswith('<summary>'):
            if 'Changelog' in st or 'Diagram' in st: skip=1
            continue
        if st.startswith('</details>'): skip=0; continue
        if skip or not st or st.startswith(('#','|','<a id="','<!--')): continue
        t=re.sub(r'^([-*]|\d+\.)\s+','',st); t=re.sub(r'<a id="[^"]*"></a>','',t)
        out.append((i+1,t))
    return out
def _p11_sents(t):
    return [x for x in re.split(r'(?<=[.!?])\s+(?=[A-Z"])',t) if x.strip()]
def _p11_anchors(L):
    heads=[]; ids={}; fence=False; seen={}
    for i,l in enumerate(L):
        if l.strip().startswith('\x60\x60\x60'): fence=not fence; continue
        if fence: continue
        for m in re.finditer(r'\sid="([^"]+)"',l): ids.setdefault(m.group(1),i+1)
        m=re.match(r'^(#{1,6})\s+(.*?)\s*#*\s*$',l)
        if m:
            t=re.sub(r'\[([^\]]+)\]\([^)]*\)',r'\1',re.sub(r'<[^>]+>','',m.group(2))).replace('\x60','').strip().lower()
            sl=re.sub(r'[^\w\- ]','',t).replace(' ','-'); n=seen.get(sl,0); seen[sl]=n+1
            sl=sl if n==0 else '%s-%d'%(sl,n); ids.setdefault(sl,i+1); heads.append((i+1,len(m.group(1)),sl))
    return heads,ids
def pr11_checks(L, check_ids=None, doc_path=None, rules_start='#### Readability', rules_end='#### Links and glossary'):
    check_ids = set(GENERIC_IDS) if check_ids is None else set(check_ids)
    out=[]; prose=_p11_prose(L); heads,ids=_p11_anchors(L)
    rng={}
    for k,(ln,lv,sl) in enumerate(heads):
        e=len(L)+1
        for ln2,lv2,_ in heads[k+1:]:
            if lv2<=lv: e=ln2; break
        rng[sl]=(ln,e)
    for n,t in prose:
        plain=re.sub(r'\x60[^\x60]*\x60','',t)
        for sen in _p11_sents(plain):
            tg=re.findall(r'\]\(#([^)\s]+)\)',sen)
            seen=set()
            for a in tg:
                if a in seen: out.append('finding: redundant link: line %d: #%s twice in one sentence: %s' % (n,a,sen[:60])); break
                seen.add(a)
            else:
                for a in set(tg):
                    if a in rng:
                        for b in set(tg):
                            if b!=a and b in ids and rng[a][0]<ids[b]<rng[a][1] and not (b in rng and rng[b][0]==rng[a][0]):
                                out.append('finding: redundant link: line %d: #%s is inside #%s: %s' % (n,b,a,sen[:60])); break
            body=re.sub(r'\[([^\]]+)\]\([^)]*\)',r'\1',sen)
            if re.match(r'This (is|are|was|means|does|will|can|keeps|stops|makes|gives|lets|has|runs|applies|only|never|always|also)\b',body):
                out.append('finding: bare this: line %d: %s' % (n,body[:60]))
        q=re.sub(r'"[^"]*"','',re.sub(r'\[[^\]]*\]\([^)]*\)','L',plain)); d=0
        for ch in q:
            if ch=='(': d+=1
            elif ch==')': d=max(0,d-1)
            if d>=2: out.append('finding: nested parentheses: line %d: %s' % (n,t[:60])); break
        if re.search(r'\b\d+(\.\d+)?\s+(seconds?|minutes?)\b',re.sub(r'"[^"]*"|\x60[^\x60]*\x60','',t)): out.append('finding: spelled-out duration: line %d: %s' % (n,t[:60]))
    # heading and bold label collisions
    norm=lambda t: re.sub(r'\s+',' ',re.sub(r'[^a-z0-9 ]','',re.sub(r's\b','',t.lower()))).strip()
    seenh={}
    for ln,lv,sl in heads:
        t=re.sub(r'<[^>]+>|\[|\]|\([^)]*\)','',L[ln-1].lstrip('#')).strip()
        k=norm(t)
        if k in seenh and lv>=3: out.append('finding: heading collision: line %d: %s repeats line %d' % (ln,t[:50],seenh[k]))
        else: seenh.setdefault(k,ln)
    # enforcer check
    text='\n'.join(L)
    pn=re.search(r'recipe-push-gate"></a>.*?(?=\n- <a id=|\n</details>)',text,re.S); passes=set()
    if pn:
        for key in ('Scripted checks','Judgment checks','Scripted passes','Judgment passes'):
            m=re.search(key+r': (.*)',pn.group(0))
            if m: passes|={x.strip().rstrip('.') for x in m.group(1).split(',')}
    a=next((i for i,l in enumerate(L) if l.startswith(rules_start)),None); b=next((i for i,l in enumerate(L) if l.startswith(rules_end)),None)
    if a is not None and b is not None:
        i=a
        while i<b:
            m=re.match(r'^- (?:<a id="[^"]+"></a>)+\*\*(.+?):?\*\*',L[i])
            if m:
                label=m.group(1); j=i+1; i0=i+1
                while j<b and not re.match(r'^- ',L[j]) and not L[j].startswith(('#','<details')): j+=1
                body=' '.join(L[i:j]); i=j
                if label=='Findings here': continue
                em=re.search(r'Enforced by: (.+?)\.(?:\s|$)',body)
                if not em: out.append('finding: missing enforcer: line %d: %s' % (i0,label)); continue
                kinds=[]
                for item in [x.strip() for x in em.group(1).split(';')]:
                    mc=re.match(r'check\.py (.+)$',item); mj=re.match(r'judgment \((.+)\)$',item); mt=re.match(r'tool (tools/[\w\-]+\.py)$',item); mr=re.match(r'runtime \((.+)\)$',item)
                    if mc:
                        for cid in [x.strip() for x in mc.group(1).split(',')]:
                            if cid not in check_ids: out.append('finding: unknown enforcer: line %d: %s names check id %s' % (i0,label,cid))
                        kinds.append('check')
                    elif mj:
                        if passes and mj.group(1) not in passes: out.append('finding: unknown enforcer: line %d: %s names pass %s' % (i0,label,mj.group(1)))
                        kinds.append('judgment')
                    elif mt:
                        import os as _o
                        if not _o.path.exists(_o.path.join(_o.path.dirname(_o.path.abspath(doc_path or '.')),mt.group(1))): out.append('finding: unknown enforcer: line %d: %s names tool %s that does not exist next to the doc' % (i0,label,mt.group(1)))
                        kinds.append('tool')
                    elif mr: kinds.append('runtime')
                    else: out.append('finding: unknown enforcer: line %d: %s: cannot read "%s"' % (i0,label,item[:40]))
                if kinds and all(k=='judgment' for k in kinds):
                    rest=body.split('Enforced by:')[0]
                    if re.search(r'\b(at most|no more than|more than|over|under)\s+(about\s+)?\d+\s+(words|sentences|characters|lines|items)\b',rest): out.append('finding: judgment is mechanical: line %d: %s is marked judgment but states a count limit' % (i0,label))
                continue
            i+=1
    return out

def pr13_trigger_checks(L, triggers_heading='#### Triggers', rules_start='#### Readability', rules_end='#### Links and glossary', skill_text=None):
    """Trigger table mismatch, in both directions: every edit check the doc defines appears in at least one row of the
    Triggers table, and every check a row names matches an edit check. The checks come from passlib.edit_check_entries.
    A doc that defines no edit checks of its own, such as a domain doc, is matched against the edit checks of skill_text,
    the edit-skill doc it binds to; a link in its table to that doc's Triggers section stands for the checks of that row."""
    from passlib import edit_check_entries
    _lvl=len(triggers_heading.split(' ')[0])
    out=[]
    ta=next((i for i,l in enumerate(L) if l.startswith(triggers_heading)),None)
    if ta is None:
        out.append('finding: trigger table mismatch: line 1: the doc has no Triggers section with the trigger table'); return out
    rows=[]
    for k in range(ta+1,len(L)):
        if re.match(r'^#{1,%d} ' % _lvl, L[k]): break
        m=re.match(r'^\| ([a-z][a-z\-]*) \| .*? \| (.*) \|$',L[k])
        if m and m.group(1)!='Trigger': rows.append((k+1, m.group(1), m.group(3-1)))
    if not rows:
        out.append('finding: trigger table mismatch: line %d: the Triggers section has no trigger table' % (ta+1)); return out
    if skill_text is None:
        import os as _os
        _sp=_os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),'SKILL.md')  # the edit-skill doc beside tools/
        if _os.path.exists(_sp): skill_text=open(_sp,encoding='utf-8').read()
    own=edit_check_entries('\n'.join(L))
    checks=own if own else (edit_check_entries(skill_text) if skill_text else [])
    anchors={c['anchor'] for c in checks}
    names={c['name'].lower() for c in checks}
    listed=set()
    for ln, trig, cell in rows:
        for text, target in re.findall(r'\[([^\]]+)\]\(([^)\s]+)\)', cell):
            anchor=target.split('#',1)[1] if '#' in target else None
            if anchor=='triggers' and not own: continue  # a domain doc points at the trigger rows of edit-skill
            listed.add(anchor)
            if anchor not in anchors and text.strip().lower() not in names:
                out.append('finding: trigger table mismatch: line %d: the %s row names %s, which matches no edit check' % (ln, trig, text.strip()))
    for c in own:
        if c['anchor'] not in listed:
            out.append('finding: trigger table mismatch: line %d: %s is in no row of the Triggers table' % (c['line'], c['name']))
    return out


# recipe placement (Groups and membership, Lai 2026-12-15 04:44 PT)
import re, sys
RP_SETTING_ANCHORS = {'recipe-push-gate', 'recipe-review-log', 'recipe-full-review', 'recipe-warning-names', 'recipe-acronym-allow', 'recipe-capital-words'}

def _clean(s):
    return re.sub(r'`[^`]*`', '', s)

def _rp_label(l):
    t = re.sub(r'<[^>]+>', '', l).strip()
    t = re.sub(r'^(?:[-*]|\d+\.)\s+', '', t).replace('**', '')
    m = re.match(r'(.{1,50}?)(?::|\.|$)', t)
    return (m.group(1) if m else t[:50]).strip()

def recipe_placement_findings(L):
    N = len(L)
    fence = False; openst = []; blocks = []; code = [False] * N
    for i, l in enumerate(L):
        st = l.strip()
        if st.startswith('```'):
            fence = not fence; code[i] = True; continue
        code[i] = fence
        if fence: continue
        c = _clean(st)
        if c.startswith('<details'): openst.append([i, None, len(l) - len(l.lstrip())])
        m = re.search(r'<summary>(.*?)</summary>', c)
        if m and openst and openst[-1][1] is None: openst[-1][1] = m.group(1).strip()
        for _ in range(c.count('</details>')):
            if openst:
                s = openst.pop(); blocks.append((s[0], i, s[1], s[2]))
    heads = [i for i in range(N) if not code[i] and re.match(r'^#{1,6} ', L[i])]
    hl = lambda i: len(re.match(r'^(#+) ', L[i]).group(1))
    def hbefore(i, maxlv=6):
        h = [x for x in heads if x <= i and hl(x) <= maxlv]
        return h[-1] if h else None
    def top_section(i):
        h = hbefore(i, 2)
        return L[h].strip() if h is not None else ''
    def recipe_block(i):
        b = [b for b in blocks if b[0] <= i <= b[1] and b[2] == 'Recipe']
        return min(b, key=lambda b: b[1] - b[0]) if b else None
    def changelog_or_glossary(i):
        b = [b for b in blocks if b[0] <= i <= b[1] and b[2] == 'Changelog']
        return bool(b) or top_section(i).startswith('## Glossary')
    recipes = {}
    for i in range(N):
        if code[i]: continue
        for a in re.findall(r'<a id="(recipe-[^"]+)"', L[i]):
            recipes[a] = i
    if not recipes: return []
    # extent of each recipe
    ext = {}
    for a, i in recipes.items():
        b = recipe_block(i)
        if b: ext[a] = (b[0], b[1]); continue
        h = i if re.match(r'^#+ ', L[i]) else i + 1
        if h < N and re.match(r'^#+ ', L[h]):
            lv = hl(h); j = h + 1
            while j < N and not (re.match(r'^#+ ', L[j]) and not code[j] and hl(j) <= lv): j += 1
            ext[a] = (i, j - 1)
        else:
            j = i + 1
            while j < N and not re.match(r'^- <a id="recipe-', L[j]) and not L[j].startswith('#') and not _clean(L[j].strip()).startswith('</details>'): j += 1
            ext[a] = (i, j - 1)
    # settings: anchors named by the Settings part of Binding a domain doc, plus a domain doc's settings recipe block
    settings = set(RP_SETTING_ANCHORS)
    for h in heads:
        if 'settings for edit-skill' in L[h].lower():
            lv = hl(h); j = h + 1
            while j < N and not (re.match(r'^#+ ', L[j]) and hl(j) <= lv): j += 1
            for a, i in recipes.items():
                if h <= i < j: settings.add(a)
    # owners
    item_start = re.compile(r'^(\s*)(?:[-*]|\d+\.) ')
    def enclosing_item(k, indent_below):
        # nearest list item above line k whose indent is < indent_below
        j = k
        while j >= 0:
            m = item_start.match(L[j])
            if m and len(m.group(1)) < indent_below and not recipe_block(j):
                ind = len(m.group(1)); p = j
                # climb to outermost item
                while ind > 0:
                    q = p - 1; found = None
                    while q >= 0:
                        mm = item_start.match(L[q])
                        if mm and len(mm.group(1)) < ind and not recipe_block(q): found = (q, len(mm.group(1))); break
                        if L[q].startswith('#') and not code[q]: break
                        q -= 1
                    if not found: break
                    p, ind = found
                return p
            if L[j].startswith('#') and not code[j]: return None
            j -= 1
        return None
    def owner(j):
        if changelog_or_glossary(j): return None
        b = recipe_block(j)
        if b and b[3] > 0:
            it = enclosing_item(b[0] - 1, b[3] + 1)
            return ('item', it) if it is not None else ('section', hbefore(j))
        if b and b[3] == 0: return ('recipeblock', b[0])
        sec = top_section(j)
        if sec.startswith('## Shared recipes'): return ('sharedrecipe', hbefore(j))
        if sec.startswith('## Principles'):
            k = j
            while k >= 0 and not re.match(r'^- ', L[k]):
                if L[k].startswith('#'): break
                k -= 1
            return ('item', k)
        it = enclosing_item(j, 1)
        if it is None:
            # link inside a nested bullet whose parents are bullets: enclosing_item returns None only at heading
            k = j
            while k >= 0 and not item_start.match(L[k]):
                if L[k].startswith('#') and not code[k]: break
                k -= 1
            if k >= 0 and item_start.match(L[k]):
                it = enclosing_item(k, len(item_start.match(L[k]).group(1)) + 1)
                if it is None and re.match(r'^(?:[-*]|\d+\.) ', L[k]): it = k
        if it is not None: return ('item', it)
        return ('section', hbefore(j))
    out = []
    for a, i in sorted(recipes.items(), key=lambda x: x[1]):
        s, e = ext[a]
        inner = {x for k in range(s, e + 1) for x in re.findall(r'<a id="([^"]+)"', L[k]) if not x.startswith('recipe-')}
        targets = {a} | inner
        users = {}
        for j in range(N):
            if code[j] or s <= j <= e: continue
            linked = [t for t in targets if re.search(r'\]\((?:[^)#\s]*#)?' + re.escape(t) + r'\)', L[j])]
            if not linked: continue
            o = owner(j)
            if o is None: continue
            # a link from another recipe counts as that recipe's users? count the recipe itself as one user
            users.setdefault(o, []).append(j + 1)
        n = len(users)
        b = recipe_block(i)
        # position
        pos = None
        if b and b[3] > 0:
            it = enclosing_item(b[0] - 1, b[3] + 1)
            pos = ('under', ('item', it) if it is not None else None)
        elif top_section(i).startswith('## Shared recipes'):
            pos = ('shared',)
        elif b and b[3] == 0:
            # directly under a top-level item? look upward past blank lines and earlier recipe blocks
            k = b[0] - 1
            while k >= 0:
                if not L[k].strip(): k -= 1; continue
                pb = recipe_block(k)
                if pb and pb[3] == 0 and pb[2] == 'Recipe': k = pb[0] - 1; continue
                break
            it = enclosing_item(k, 1) if k >= 0 and not L[k].startswith('#') else None
            if it is None and k >= 0 and re.match(r'^(?:[-*]|\d+\.) ', L[k]): it = k
            # is it the group's end block? nothing but blocks/blank lines until next heading of level <=2
            q = b[1] + 1; endblock = True
            while q < N:
                st = L[q].strip()
                if re.match(r'^#{1,2} ', L[q]): break
                qb = [x for x in blocks if x[0] == q]
                if qb: q = max(x[1] for x in qb) + 1; continue
                if st and not any(x[0] < q < x[1] for x in blocks): endblock = False; break
                q += 1
            pos = ('under-or-end' if endblock else 'under', ('item', it) if it is not None else None, endblock)
        elif top_section(i).startswith('## Shared recipes'):
            pos = ('shared',)
        else:
            pos = ('other',)
        is_setting = a in settings
        line = i + 1
        ul = ', '.join(sorted(_rp_label(L[o[1]]) if o[1] is not None and o[1] >= 0 else '?' for o in users))
        if is_setting:
            ok = pos[0] in ('shared', 'under-or-end') or (pos[0] == 'under' and len(pos) > 2 and pos[2])
            # settings block of a domain doc is a column-0 recipe block at the end of its section
            if not ok and b and b[3] == 0: ok = True if 'settings' in (L[hbefore(i)] or '').lower() else ok
            if not ok:
                out.append('finding: recipe placement: line %d: %s is a domain doc setting, so it stays in the Recipe block at the end of its group' % (line, a))
            continue
        if n == 1:
            u = next(iter(users))
            direct = pos[0] in ('under', 'under-or-end') and pos[1] == u
            if not direct:
                out.append('finding: recipe placement: line %d: %s is linked by one check only (%s), so it goes in its own Recipe block directly under that check' % (line, a, ul))
        elif n >= 2:
            shared_ok = pos[0] == 'shared' or pos[0] == 'under-or-end'
            if not shared_ok:
                out.append('finding: recipe placement: line %d: %s is linked by %d checks, so it stays in the Recipe block at the end of its group' % (line, a, n))
    return out


# ---- prose checks: block scanner, verb lists and heuristic parser (standard library only)
import re
FENCE = '```'
SKIPPED = ('Recipe', 'Diagram', 'Changelog')
LIST = re.compile(r'^\s*([-*+]|\d+[.)])\s')
def prose_blocks(L):
    """Yield (kind, start_index0, [line indices]) for prose paragraphs, list items (with continuation lines), skipping code, tables, headings, html, and Recipe/Diagram/Changelog details."""
    out = []
    fence = False; stack = []; pending = False
    cur = None
    def close():
        nonlocal cur
        if cur: out.append(cur); cur = None
    i = 0
    while i < len(L):
        l = L[i]; st = l.strip()
        if st.startswith(FENCE):
            fence = not fence; close(); i += 1; continue
        if fence:
            i += 1; continue
        if st.startswith('<details'):
            stack.append(None); pending = '<summary>' not in st
        if pending and not st.startswith('<details') and st:
            pending = False
        m = re.search(r'<summary>(.*?)</summary>', st)
        if m and stack and stack[-1] is None:
            stack[-1] = m.group(1).strip()
        n = st.count('</details>')
        if st.startswith('<details') or '<summary>' in st or st.startswith('</details>'):
            for _ in range(n):
                if stack: stack.pop()
            close(); i += 1; continue
        for _ in range(n):
            if stack: stack.pop()
        if any(s in SKIPPED for s in stack) or not st or st.startswith(('#', '|', '<', '<!--')):
            close(); i += 1; continue
        if LIST.match(l):
            close(); cur = ['list', i, [i]]
        elif cur is not None and cur[0] == 'list' and (l.startswith('  ') or l.startswith('\t')):
            cur[2].append(i)
        elif cur is not None and cur[0] == 'para':
            cur[2].append(i)
        else:
            close(); cur = ['para', i, [i]]
        i += 1
    close()
    return out

AUX = set("is are was were be been being am has have had do does did can could will would shall should must might may cannot isn't aren't wasn't weren't hasn't haven't hadn't doesn't don't didn't can't couldn't won't wouldn't shouldn't mustn't".split())
BASE = set('''shape capture voice badge remix cache balance reframe base narrow convert widen report record add agree allow answer appear apply approve archive ask bake become begin belong bind blend block blur bounce break bridge bring build burn call cancel carry catch center change check choose cite claim clean clear click clone close code collapse collect combine come compare complete compress confirm connect consider continue copy corroborate corroborates cost count cover create crop cross cut decide decode defer define delete deliver demand depend describe detect differ disagree disqualify dissolve divide draft drag draw dress drive drop duck earn edit enact encode end enhance escalate estimate exist exit explain export extend fail fall feed feel fill find finish fire fit fix flag flicker fold follow force form frame free freeze gain garble gate get give go grade group grow guard guess hand handle happen hear hide hit hold hook identify ignore import include inspect install intend interact intercut invent join judge jump keep kill know label lack land lay lead leave let letterbox limit link list live load lock log look lose lower make map mark mask match matter mean measure meet mention merge mind miss mix monitor move mux name narrate need nest note notice offer omit open order outline overlay overwrite own pack pad pair pan parse pass paste patch pause pay pick pin place plan plant play point polish poll pop pose present print propose prove publish pull purge push put rank rate reach read rebuild recompute record recount redo reduce reframe refuse relink remain remember remove rename render repeat replace reply report request require rerun reset resolve restate restore retain return reuse review rewrite roll rotate run sample save say scale scan score script search see seem select send separate serve set settle share shift shoot shorten show shrink shuffle silence sit skip slow snap sort sound speak spell split stand start state stay step stop store stream stretch strip style succeed suggest suit summarize swap switch sync tag take talk target tease tell test tie time touch trace track trade transcribe treat trigger trim trip trust try turn unload update upload use vary verify wait walk want warn watch weaken weigh win work wrap write yield zoom gain generate grade happen land load prove seed sign sort suppress trail'''.split())
IRREG = set('''became begun bound broke broken brought built burnt came caught chose chosen clung cost cut dealt done drew drawn drove driven fell felt fit fled flew flung forgot found froze gave given gone got gotten grew grown had heard held hid hidden hit kept knew known laid lain lay led left lent let lit lost made meant met mistaken overtook paid put ran read rode rose sang sat saw seen sent set shook shot shown shrank shut slid sold sought spat sped spent split spoke spoken spread stood stolen stuck swung swept swam taken taught thought threw thrown told took tore torn understood undertook upset woke won wore worn wrote written arose beaten bent bit bitten blown bore born broken clung crept dug fed fled flung forbid forgotten hung knelt lain leapt lent lit mistaken pled proven rung shone shod sown spun striven strung striven strung striven'''.split())
def forms(b):
    out = {b}
    if b.endswith('e'):
        out |= {b+'s', b+'d', b[:-1]+'ing'}
    elif b.endswith('y') and b[-2] not in 'aeiou':
        out |= {b[:-1]+'ies', b[:-1]+'ied', b+'ing'}
    elif len(b) > 2 and b[-1] not in 'aeiouwxy' and b[-2] in 'aeiou' and b[-3] not in 'aeiou' and b in ('stop','drop','trim','snap','fit','plan','step','ship','wrap','map','pop','crop','shop','pin','scan','refer','prefer','permit','commit','occur','blur','stir','chat','cut','set','put','let','run','split','shut','bid','rid'):
        out |= {b+'s', b+b[-1]+'ed', b+b[-1]+'ing'}
    else:
        out |= {b+'s', b+'ed', b+'ing'}
    if b.endswith(('s','x','z','ch','sh','o')): out.add(b+'es')
    return out
BASE = set(BASE) | set('redraw level shortlist'.split())
VERBS = set(AUX) | set(IRREG)
for b in BASE: VERBS |= forms(b)
# words that are verbs in form but mostly nouns here are handled by context in the parser
NOT_VERB = set('''cuts clips captions frames jobs steps rules checks lines names words files lists records marks notes scenes shots beats chains edits links calls changes logs tracks joins scores points flags labels parts picks drops moves runs sets shows ends starts forms places needs holds sounds looks talks means uses counts limits matches'''.split())

DET = set('the a an this that these those its their his her our your my each every any some no all both either neither one another such'.split())
PRON = set('it they he she we you i who which what there someone something anyone anything everyone everything nobody nothing'.split())
POSS = set("its their his her our your my one's".split())
PREP = set('of in on at by for from with to into onto under over above below after before between through during within without beside besides against across along around near about than as per via upon off'.split())
SUB = set('when if unless because while where whether although though since until once before after as whereas that which who whom whose why how'.split())
ADV_SKIP = set('then also never always only still just often usually optionally otherwise instead already now again first next finally'.split())
def words(s):
    return [w for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9'\u2019_-]*|CODE", s)]
def norm(w): return w.lower().strip("'\u2019")
def is_verb_form(w):
    n = norm(w)
    return n in VERBS
def is_finite(toks, i):
    """toks: list of words; is toks[i] a finite verb (not participle used as adjective, not noun)?"""
    w = norm(toks[i]); prev = norm(toks[i-1]) if i > 0 else ''
    nxt = norm(toks[i+1]) if i + 1 < len(toks) else ''
    if w in AUX: 
        return True
    if w not in VERBS: return False
    if prev in DET or prev in POSS or prev in ('of',):
        # 'the cuts', 'its runs' -> noun
        return False
    if prev == 'to' and w not in AUX: return False  # infinitive
    if prev in ('a', 'an'): return False
    return True
def strip_lead(s):
    s = s.strip()
    s = re.sub(r'^[-*+]\s+', '', s)
    return s
def split_label(s):
    m = re.match(r'^\s*(?:<a id="[^"]*"></a>)?\s*[^:.;!?]{1,70}\(([^()]|\([^()]*\))*\)\s*:\s*', s)
    if m: return s[m.end():], m.group(0)
    m = re.match(r'^\s*(?:[-*+]\s+|\d+[.)]\s+)?' + chr(96) + '[^' + chr(96) + ']{1,60}' + chr(96) + r'\s*:\s+', s)
    if m: return s[m.end():], m.group(0)
    return split_label_old(s)
def split_label_old(s):
    """Remove a leading bold label like '**Roles:**' or 'Roles:' """
    m = re.match(r"^\s*(?:<a id=\"[^\"]*\"></a>)?\s*\*\*([^*]{1,80}?)\*\*\s*:?\s*", s)
    if m: return s[m.end():], m.group(1)
    m = re.match(r"^\s*([A-Z][\w '/-]{0,40}):\s+(?=[A-Z\x60\"(])", s)
    if m and len(m.group(1).split()) <= 5: return s[m.end():], m.group(1)
    m = re.match(r"^\s*([A-Z][\w '/-]{0,40}):\s+(?=[a-z])", s)
    if m and len(m.group(1).split()) <= 4: return s[m.end():], m.group(1)
    return s, None

def strip_front(toks):
    """Drop leading adverbials: fronted subordinate clauses and prepositional phrases ending at a comma, leading adverbs."""
    # toks carries punctuation markers ',' as separate tokens
    changed = True
    while changed and toks:
        changed = False
        while toks and norm(toks[0]) in ADV_SKIP:
            toks = toks[1:]; changed = True
        if toks and toks[0] == ',': toks = toks[1:]; changed = True; continue
        if toks and norm(toks[0]) in SUB | PREP and ',' in toks[:25]:
            k = toks.index(',')
            toks = toks[k+1:]; changed = True
    return toks


REL = ('which', 'who', 'whose', 'whom')
def partic(w):
    n = norm(w)
    return n.endswith('ed') or n.endswith('en') or n in ('built','kept','found','made','held','left','given','written','set','cut','put','lost','known','shown','drawn','done','seen','sent','taken','broken','chosen','split','read','bound','frozen','hidden')
def sv_gap(s):
    s, lab = split_label(s)
    s = re.sub(r'\([^()]*\)', ' ', s)
    s = re.sub(r'\([^()]*\)', ' ', s)
    toks = re.findall(r"[,:]|[A-Za-z0-9][A-Za-z0-9'\u2019_-]*|CODE", s)
    toks = strip_front([t for t in toks if t != ':'])
    if not toks: return None
    first = norm(toks[0])
    if first in ("don't", 'never', 'always') or (first in VERBS and first not in AUX and first not in PRON and first not in DET and not (len(toks) > 1 and norm(toks[1]) in DET)):
        if first.endswith('s') and first not in ('does',) and len(toks) > 1 and norm(toks[1]) not in DET and first not in AUX:
            pass  # 'Cuts are ...' : a plural noun subject
        else:
            return (0, None, toks[0])
    rel = 0
    lastsep = -1
    for i, t in enumerate(toks):
        n = norm(t)
        if t == ',':
            rel = 0; lastsep = i; continue
        if n in REL and i > 0:
            rel = 1; continue
        if rel: continue
        if not is_finite(toks, i): continue
        prev = norm(toks[i-1]) if i > 0 else ''
        nxt = norm(toks[i+1]) if i + 1 < len(toks) else ''
        # reduced participle right after a comma or at the start of a phrase: 'found once', 'styled from'
        if partic(t) and n not in AUX and (i == 0 or toks[i-1] == ',') and nxt not in ('', ) and not (nxt in ('by',) ):
            # participle clause; unless followed by nothing meaningful
            if nxt in PREP or nxt in ('once', 'in', 'from', 'with', 'as', 'for', 'to', 'on', 'at', 'before', 'after', 'when', 'and', 'or'):
                continue
        # a noun that is also a verb, followed by a verb: 'the consistency check covers'
        if i + 1 < len(toks) and is_finite(toks, i + 1) and n not in AUX and norm(toks[i+1]) not in ('and', 'or'):
            if prev not in PRON and not (prev.endswith('ly')):
                continue
        # count words between subject head and verb; subject starts at 0
        gap = gap_from_head(toks[:i])
        return (max(gap, 0), ' '.join(toks[:i]), t)
    return None

QUANT = set('one two three four five six seven eight nine ten several many few more most fewer less both all each every any some no its their his her our'.split())
def gap_from_head(subj):
    ws = [x for x in subj if x != ',']
    if not ws: return 0
    k = 0
    # leading conjunctions
    while k < len(ws) and norm(ws[k]) in ('and', 'or', 'but', 'so', 'then', 'also'): k += 1
    if k >= len(ws): return 0
    n0 = norm(ws[k])
    if n0 in PRON or ws[k] == 'CODE' or ws[k][:1].isupper() and k == 0 and n0 not in DET and n0 not in QUANT and not n0.startswith('`'):
        if n0 in PRON or ws[k] == 'CODE':
            return len(ws) - k - 1
    if n0 in DET or n0 in QUANT or n0 in POSS:
        k += 1
        # skip adjectives/noun modifiers up to the head: take the first noun; nouns that precede another noun are modifiers
        while k < len(ws) and (norm(ws[k]).endswith('ly') or norm(ws[k]) in ('very', 'more', 'most', 'other', 'same', 'own', 'new', 'old', 'first', 'last', 'next', 'whole', 'only')):
            k += 1
        # compound noun: if next word is a noun and the word after it is not a preposition/verb... choose the last noun before a preposition, verb, or relative
        j = k
        while j + 1 < len(ws) and norm(ws[j+1]) not in PREP and norm(ws[j+1]) not in ('that', 'which', 'who', 'whose', 'and', 'or') and not is_finite(ws, j+1) and ws[j+1] != ',':
            j += 1
        k = j
    return max(0, len(ws) - k - 1)


def toks_of(s):
    s = re.sub(r'\([^()]*\)', ' ', s)
    s = re.sub(r'\([^()]*\)', ' ', s)
    return re.findall(r"[,;:]|[A-Za-z0-9][A-Za-z0-9'\u2019_-]*|CODE", s)

def mask_depth(s):
    out = []; d = 0
    for ch in s:
        if ch in '([': d += 1
        if d > 0: out.append(' ' if ch in ',;:' else ch)
        else: out.append(ch)
        if ch in ')]': d = max(0, d - 1)
    return ''.join(out)

def split_clauses(s):
    """Split a sentence into clauses at top-level ; and :, and at ', and' / ', or' / ' and ' / ' or ' when what follows has its own subject and verb."""
    s, lab = split_label(s)
    q = mask_depth(s)
    pieces = [x for x in re.split(r';', q) if x.strip()]
    out = []
    for p in pieces:
        out += split_coord(p.strip())
    return out

def has_subject_verb(c):
    toks = strip_front(toks_of(c))
    while toks and norm(toks[0]) in ('optionally', 'then', 'also', 'otherwise', 'instead', 'first', 'next', 'never', 'always', 'only'): toks = toks[1:]
    if not toks or imperative(toks): return bool(toks) and imperative(toks)
    return bool(finite_positions(toks)) and not (norm(toks[0]) in PREP)

def split_coord(p):
    parts = re.split(r'(,\s+(?:and|or|but)\s+|\s+(?:and|but)\s+)', p)
    res = [parts[0]]; seps = []
    for k in range(1, len(parts), 2):
        seps.append(parts[k]); res.append(parts[k+1])
    out = [res[0]]
    for k, seg in enumerate(res[1:]):
        if has_subject_verb(out[-1]) and starts_subject(seg) and has_subject_verb(seg):
            out.append(seg)
        else:
            out[-1] = out[-1] + seps[k] + seg
    return out

def starts_subject(seg):
    toks = toks_of(seg)
    while toks and norm(toks[0]) in ('then', 'also', 'never', 'always', 'only', 'optionally'): toks = toks[1:]
    if not toks: return False
    n = norm(toks[0])
    return n in DET or n in PRON or n in ('each', 'every', 'no', 'its', 'their') or toks[0] == 'CODE' or toks[0][:1].isupper()

def finite_positions(toks):
    res = []; rel = 0; relverb = 0
    for i, t in enumerate(toks):
        n = norm(t)
        if t == ',': rel = 0; relverb = 0; continue
        if n in REL and i > 0: rel = 1; relverb = 0; continue
        if n == 'that' and i > 0 and toks[i-1] == ',': rel = 1; relverb = 0; continue
        if rel:
            # the relative clause's own verb comes first; a later finite verb after a determiner or pronoun is the main verb
            if not is_finite(toks, i): continue
            prev = norm(toks[i-1]) if i > 0 else ''
            if relverb and prev not in ('and', 'or', 'not', 'never') and prev not in AUX and not prev.endswith('ly'):
                rel = 0
            else:
                relverb = 1; continue
        if not is_finite(toks, i): continue
        prev = norm(toks[i-1]) if i > 0 else ''
        nxt = norm(toks[i+1]) if i + 1 < len(toks) else ''
        if partic(t) and n not in AUX and (i == 0 or toks[i-1] == ',') and nxt in PREP | set(('once', 'and', 'or', 'when', 'before', 'after')):
            continue
        if i + 1 < len(toks) and is_finite(toks, i + 1) and n not in AUX and norm(toks[i+1]) not in ('and', 'or'):
            if prev not in PRON and not prev.endswith('ly'):
                continue
        res.append(i)
    return res

def imperative(toks):
    if not toks: return False
    first = norm(toks[0])
    if first in ("don't", 'never', 'always'): return True
    if first in VERBS and first not in AUX and first not in PRON and first not in DET:
        if first.endswith('s') and len(toks) > 1:
            return False
        if len(toks) > 1 and norm(toks[1]) in DET: return False
        return True
    return False

NOUNY = set('form own review pass frames check log cuts steps runs marks lines records lists notes rules jumps ends starts forms places needs holds sounds looks talks means uses counts limits matches moves sets shows picks drops calls links changes edits chains beats shots scenes flags labels parts scores points tracks joins logs cover time name file step rule check line word model job clip shot beat chain scene frame track mark note list record edit link call change log join score point part flag label cut run set show pick drop move start end place need hold sound look talk mean use count limit match'.split())
def clause_gap(c):
    toks = strip_front(toks_of(c))
    while toks and norm(toks[0]) in ('optionally', 'then', 'also', 'otherwise', 'instead', 'first', 'next'): toks = toks[1:]
    if not toks or imperative(toks): return None
    fp = finite_positions(toks)
    fp = [i for i in fp if not (norm(toks[i]).endswith('ing') and (i == 0 or norm(toks[i-1]) not in AUX))]
    # a verb-shaped noun right before the end or before a preposition/conjunction is not the verb
    def nouny(i):
        n = norm(toks[i])
        if n not in NOUNY: return False
        nxt = norm(toks[i+1]) if i + 1 < len(toks) else ''
        return nxt == '' or nxt in PREP | set(('and', 'or', ',', ';')) or nxt in ('when', 'so', 'that')
    fp = [i for i in fp if not noun_use(toks, i)]
    if not fp: return None
    i = fp[0]
    while i > 0 and norm(toks[i-1]) in ('and', 'or') and any(j < i - 1 for j in fp):
        fp = fp[1:]; i = fp[0]
    # a clause whose only verb candidates are participles with no auxiliary and no subject pronoun is a fragment
    if all(partic(toks[j]) and norm(toks[j]) not in AUX for j in fp) and not any(norm(x) in PRON for x in toks[:i]) and not any(norm(x) in AUX for x in toks):
        if not any(norm(toks[j]).endswith('s') for j in fp):
            return None
    return (gap_from_head(toks[:i]), ' '.join(toks[:i]), toks[i])

def sentence_gap(s):
    best = None
    for c in split_clauses(s):
        g = clause_gap(c)
        if g and (best is None or g[0] > best[0]): best = g + (c,)
    return best

AMBIG = set('form own review pass frames check log cuts steps runs marks lines records lists notes rules jumps ends starts forms places needs holds sounds looks talks means uses counts limits matches moves sets shows picks drops calls links changes edits chains beats shots scenes flags labels parts scores points tracks joins logs cover time name file step rule line word model job clip shot beat chain scene frame track mark note list record edit link call change join score point part flag label cut run set show pick drop move start end place need hold sound look talk mean use count limit match pop trip track count answer left jump draft report base share split range order test play land rest fit plant seed sign trail miss fall hit rise cost dress color style cue hook land light name note plant run state silence trim voice badge box chat clip code copy crop dance drive drop duck fade fill filter fix flag frame gain guard guess hand hash head host image index key label land level limit link list log loop map mark match mix model name note order pack pair pan pause peak phrase place plan plant point pool post push rank rate record render reply report rest review roll sample score script search seed share shift shot sign silence snap sort sound space spot stage state step store stream stretch strip style tag test time title trace track trade treat trigger trim turn type view wait watch work wrap zoom blur boost break bridge cast catch cause center claim clean click close cloud club code cold copy corner cost count cover craft crop cue dance date defect demand detail dip doubt draft dress drive drop duck edit end exchange export fade fall feed fill find fire fit fix flag flow fold force form frame free gain gate grade group guard guess hand hash head hit hold hook host idle image index joke judge jump key label land lead leave level light limit line link list load lock log look loop loss map mark mask match mean measure miss mix moan model mood motion move name need note offer open order outfit pack pad pair pan part pass pause peak phrase pick place plan plant play point pool pose post present print proof pull push question rank rate reach record render reply report request rest result review rewrite roll rule run sample scale scan score script search seed sense set share shift shot show side sign silence skip snap sort sound space speed split spot stage start state step stock stop store stream stretch strip style suit tag talk target test text time tip title tool top touch trace track trade trail treat trick trim trip trust try turn twist type use value view voice wait walk watch wave win wish word work wrap zoom'.split())
def noun_use(toks, i):
    n = norm(toks[i])
    prev = norm(toks[i-1]) if i > 0 else ''
    if i == 0: return False
    if partic(prev) and prev not in AUX and n.endswith('s') and n not in VERBS: return True
    if n not in AMBIG or n in AUX: return False
    if prev in PRON or prev in AUX or prev.endswith('ly') or prev in ('not', 'never', 'always', 'also', 'only', 'then', 'still'): return False
    if prev in DET or prev in POSS: return True
    if partic(prev) and prev not in AUX: return True  # 'its snapped times'
    if partic(n) and n not in AUX and i + 1 < len(toks) and norm(toks[i+1]) in ('or', 'and', 'out') and prev not in PRON:
        return True  # 'kept or omitted', 'kept or left out': participles used as modifiers
    # preceded by an adjective or a noun modifier
    if n.endswith('s') and not partic(n) and prev not in DET and prev not in POSS and prev not in ('short', 'long', 'dark', 'new', 'old', 'same', 'other', 'first', 'last', 'next', 'main'):
        return False  # 'job runs', 'clip stays': a third-person verb after its subject noun
    if prev in AMBIG or prev.endswith(('ed', 'ing', 'y', 'al', 'ous', 'ive', 'ful', 'less')) or prev in ('short', 'long', 'dark', 'new', 'old', 'same', 'own', 'other', 'first', 'last', 'next', 'main', 'full', 'whole', 'final', 'local', 'shared', 'single', 'small', 'big', 'real', 'bad', 'good', 'best', 'one', 'two', 'three'):
        return True
    nxt = norm(toks[i+1]) if i + 1 < len(toks) else ''
    if prev[:1].isupper() or toks[i-1] == 'CODE': return True
    return False


def chain_items(s):
    s, lab = split_label(s)
    q = mask_depth(s)
    parts = re.split(r'(;|,|\b(?:and|or)\b)', q)
    segs = [parts[0]]; seps = []
    for k in range(1, len(parts), 2):
        seps.append(parts[k]); segs.append(parts[k+1])
    segs = [x.strip() for x in segs]
    def verb(x):
        t = toks_of(x)
        return bool(finite_positions(t)) or imperative(strip_front(t))
    def subj_start(x):
        t = toks_of(x)
        while t and norm(t[0]) in ('then', 'also', 'never', 'always', 'only', 'optionally', 'not'): t = t[1:]
        if not t: return False
        return starts_subject(' '.join(t)) or imperative(t)
    n = 1; why = []
    for k, sep in enumerate(seps):
        left = segs[k]; right = segs[k+1] if k+1 < len(segs) else ''
        # left context: the clause so far
        if sep == ';':
            n += 1; why.append(';'); continue
        if sep == ',':
            r0 = norm(right.split()[0]) if right.split() else ''
            if r0 in ('and', 'or'):
                continue  # Oxford comma: the conjunction is counted instead
            if verb(left) and subj_start(right) and verb(right):
                n += 1; why.append(',| ' + right[:25])
            continue
        # and / or
        if verb(right) and (subj_start(right) or imperative(strip_front(toks_of(right)))):
            # the left must contain a verb too, otherwise it's a list of noun phrases
            if verb(' '.join(segs[:k+1])):
                n += 1; why.append(sep + '| ' + right[:25])
    return n, why


# ---------------------------------------------------------------- prose checks (Lai, 2026-12-15 05:01 PT)
# Length limits: a prose paragraph, bullet or numbered step over PARAGRAPH_MAX_SENTENCES sentences or
# PARAGRAPH_MAX_WORDS words gives "paragraph too long"; a sentence over SENTENCE_MAX_WORDS words anywhere in the
# prose, not only in numbered steps, gives "sentence too long".
# Subject-first: a sentence that chains more than CHAIN_MAX_ITEMS items or clauses gives "sentence chains too much";
# a clause with more than SUBJECT_VERB_MAX_GAP words between its subject head and its main verb gives
# "subject far from verb". Both parse with the heuristics below (no parser package).
PARAGRAPH_MAX_SENTENCES = 4
PARAGRAPH_MAX_WORDS = 80
CHAIN_MAX_ITEMS = 3
SUBJECT_VERB_MAX_GAP = 8

def _pc_clean(t):
    t = re.sub(r'<a id="[^"]*"></a>', '', t)
    t = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', t)
    t = re.sub(r'`([^`]*)`', lambda m: 'CODE' if (' ' in m.group(1) or ',' in m.group(1) or ';' in m.group(1)) else m.group(1), t)
    t = re.sub(r'<[^>]+>', ' ', t)
    t = t.replace('**', '')
    t = re.sub(r'"[^"\n]*"', lambda m: m.group(0).replace(',', '\u201a').replace(';', '\u037e'), t)
    t = re.sub(u'\u201c[^\u201d]*\u201d', lambda m: m.group(0).replace(',', '\u201a').replace(';', '\u037e'), t)
    return t

def _pc_sentences(t):
    return [p for p in re.split(r'(?<=[.!?])\s+(?=[A-Z\x60"(\[]|\*\*)', t) if p.strip()]

def _pc_step_lines(lines, is_step_section=None):
    """Line numbers (1-based) whose sentences step_size_warnings already counts."""
    out = set()
    heads = [i for i, l in enumerate(lines) if re.match(r'#{3,6} ', l)]
    for k, s in enumerate(heads):
        e = heads[k + 1] if k + 1 < len(heads) else len(lines)
        body = lines[s + 1:e]
        if is_step_section is not None and not is_step_section(body):
            continue
        if not any(re.match(r'\s*\d+\. ', l) for l in body):
            continue
        for off, l in _step_kept_lines(body):
            out.add(s + 2 + off)
    return out

def prose_limit_warnings(lines, is_step_section=None):
    out = []
    fm = bool(lines) and lines[0].strip() == '---'
    covered = _pc_step_lines(lines, is_step_section)
    for kind, s, ix in prose_blocks(lines):
        if fm and s == 0:
            continue
        t = ' '.join(lines[i].strip() for i in ix)
        if kind == 'list':
            t = re.sub(r'^([-*+]|\d+[.)])\s+', '', t)
        tp = re.sub(r'\s*Enforced by:.*$', '', t)
        tp = re.sub(r'\s*Runs when:[^.]*\.\s*$', '', tp)
        ss = _pc_sentences(tp)
        w = _sentence_words(tp)
        if len(ss) > PARAGRAPH_MAX_SENTENCES or w > PARAGRAPH_MAX_WORDS:
            what = 'paragraph' if kind == 'para' else ('numbered step' if re.match(r'\s*\d+[.)] ', lines[s]) else 'bullet')
            out.append('finding: paragraph too long: line %d: %s: %d sentences, %d words; limits %d sentences and %d words; split it or turn its parallel parts into a list' % (s + 1, what, len(ss), w, PARAGRAPH_MAX_SENTENCES, PARAGRAPH_MAX_WORDS))
        for ln in ix:
            if ln + 1 in covered:
                continue
            for p in re.split(r'(?<=[.;!?])\s+(?=[A-Z\x60"(\[]|\*\*)', lines[ln]):
                pw = _sentence_words(p)
                if pw > SENTENCE_MAX_WORDS:
                    out.append('finding: sentence too long: line %d: prose: %d words, over %d: %s' % (ln + 1, pw, SENTENCE_MAX_WORDS, p.strip()[:80]))
    return out

def subject_first_warnings(lines):
    out = []
    fm = bool(lines) and lines[0].strip() == '---'
    for kind, s, ix in prose_blocks(lines):
        if fm and s == 0:
            continue
        t = ' '.join(lines[i].strip() for i in ix)
        if kind == 'list':
            t = re.sub(r'^([-*+]|\d+[.)])\s+', '', t)
        t = _pc_clean(t)
        for p in _pc_sentences(t):
            p = p.strip()
            n, why = chain_items(p)
            if n > CHAIN_MAX_ITEMS:
                out.append('finding: sentence chains too much: line %d: %d items or clauses chained, over %d: %s' % (s + 1, n, CHAIN_MAX_ITEMS, p[:90]))
            g = sentence_gap(p)
            if g and g[0] > SUBJECT_VERB_MAX_GAP:
                out.append('finding: subject far from verb: line %d: %d words between the subject and "%s", over %d: %s' % (s + 1, g[0], g[2], SUBJECT_VERB_MAX_GAP, p[:90]))
    return out
