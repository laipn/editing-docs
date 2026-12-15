#!/usr/bin/env python3
"""Run edit-skill's generic checks on one Markdown doc.

usage: check.py DOC [--root DIR] [--skill SKILL.md] [--step-sections numbered|prolog] [--tool-section HEADING ...]

Checks: readability, length limits, links (in the doc, out to other files and in from other docs under --root),
headings, the enforcer check and the trigger table. Rule and trigger checks run only when the doc has a Triggers
table. Lists the doc leaves out (hedge words, acronyms, capital words, check ids) come from SKILL.md beside tools/.
Prints one line per finding, one line per suppression, then "N findings not suppressed". Exit 1 on any finding.
Standard library only.
"""
import argparse, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import editcheck as ec

TOOL_VERSION = "es1"

def heading_at(lines, title):
    for l in lines:
        m = re.match(r'^(#{1,6}) (.*)$', l)
        if m and m.group(2).strip() == title:
            return l.strip()
    return None

def anchors_of(path):
    try:
        L = open(path, encoding='utf-8').read().split('\n')
    except OSError:
        return None
    return set(ec._p11_anchors(L)[1])

LINK = re.compile(r'\[[^\]]*\]\(([^)\s]+)\)')

def link_findings(doc, lines, root):
    out = []
    own = set(ec._p11_anchors(lines)[1])
    base = os.path.dirname(os.path.abspath(doc))
    fence = False
    for n, l in enumerate(lines, 1):
        if l.strip().startswith('\x60\x60\x60'):
            fence = not fence
            continue
        if fence:
            continue
        for m in LINK.finditer(re.sub(r'\x60[^\x60]*\x60', '', l)):
            tgt = m.group(1)
            if re.match(r'^[a-z]+:', tgt):
                continue
            path, _, anchor = tgt.partition('#')
            if not path:
                if anchor not in own:
                    out.append('finding: bad link: line %d: #%s has no anchor in this doc' % (n, anchor))
                continue
            full = os.path.normpath(os.path.join(base, path))
            if not os.path.exists(full):
                out.append('finding: bad link: line %d: %s does not exist' % (n, path))
            elif anchor and full.endswith('.md'):
                a = anchors_of(full)
                if a is not None and anchor not in a:
                    out.append('finding: bad link: line %d: %s has no anchor #%s' % (n, path, anchor))
    if root:
        me = os.path.abspath(doc)
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if not d.startswith('.') and d not in ('node_modules', '__pycache__')]
            for f in fn:
                if not f.endswith('.md'):
                    continue
                other = os.path.join(dp, f)
                if os.path.abspath(other) == me:
                    continue
                try:
                    OL = open(other, encoding='utf-8').read().split('\n')
                except OSError:
                    continue
                for n, l in enumerate(OL, 1):
                    for m in LINK.finditer(l):
                        path, _, anchor = m.group(1).partition('#')
                        if not path or not anchor or re.match(r'^[a-z]+:', path):
                            continue
                        if os.path.normpath(os.path.join(dp, path)) == me and anchor not in own:
                            out.append('finding: bad link: line 1: %s line %d links to #%s, which this doc no longer has' % (os.path.relpath(other, root), n, anchor))
    return out

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('doc')
    ap.add_argument('--root', help='folder whose Markdown files are checked for links into the doc')
    ap.add_argument('--skill', default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'SKILL.md'))
    ap.add_argument('--step-sections', choices=['numbered', 'prolog'], default='numbered')
    ap.add_argument('--tool-section', action='append', default=[])
    a = ap.parse_args(argv)
    L = open(a.doc, encoding='utf-8').read().split('\n')
    defaults = {}
    if os.path.exists(a.skill):
        SL = open(a.skill, encoding='utf-8').read().split('\n')
        for k, anchor in ec.C8_RECIPES.items():
            v = ec._c8_list(SL, anchor)
            if v is not None:
                defaults[k] = v
    pred = None
    if a.step_sections == 'prolog':
        pred = lambda body: any(l.strip().startswith('\x60\x60\x60prolog') for l in body)
    found = ec.step_size_warnings(L, is_step_section=pred)
    found += ec.readability_warnings(L, defaults=defaults, names=ec.GENERIC_IDS, tool_sections=a.tool_section)
    found += link_findings(a.doc, L, a.root)
    tr = next((l.strip() for l in L if re.match(r'^#{1,6} Triggers$', l.strip())), None)
    if tr is None and any(re.match(r'^\|\s*Trigger\s*\|', l) for l in L):
        h = next(k for k, l in enumerate(L) if re.match(r'^\|\s*Trigger\s*\|', l))  # a renamed Triggers heading still has its table
        tr = next((L[k].strip() for k in range(h - 1, -1, -1) if L[k].startswith('#')), '## Triggers')
    if not any(re.match(r'^\|\s*Trigger\s*\|', l) for l in L): tr = None  # only a doc with a trigger table
    if tr:
        lvl = tr.split(' ')[0]
        start = next((lvl + ' ' + t for t in ('Edit process', 'Prose', 'Readability') if heading_at(L, t) == lvl + ' ' + t), lvl + ' Readability')
        end = lvl + ' Links and glossary' if heading_at(L, 'Links and glossary') else lvl + ' Glossary'
        found += ec.pr11_checks(L, ec.GENERIC_IDS, a.doc, rules_start=start, rules_end=end)
        found += ec.pr13_trigger_checks(L, triggers_heading=tr, rules_start=start, rules_end=end, skill_text=open(a.skill, encoding='utf-8').read() if a.skill and os.path.exists(a.skill) else None)
    else:
        found += [f for f in ec.pr11_checks(L, ec.GENERIC_IDS, a.doc, rules_start='\x00', rules_end='\x00')]
    found += ec.recipe_placement_findings(L)
    pred = pred if a.step_sections == 'prolog' else None
    found += ec.prose_limit_warnings(L, is_step_section=pred)
    found += ec.subject_first_warnings(L)
    kept, supp = ec.apply_suppressions(L, found, ec.GENERIC_IDS)
    seen = set(); final = []
    for f in kept:
        if f not in seen:
            seen.add(f); final.append(f)
    for f in final: print(f)
    for s in supp: print(s)
    n = len([f for f in final if f.startswith('finding:')])
    print('%d findings not suppressed' % n)
    return 1 if n else 0

if __name__ == '__main__':
    sys.exit(main())
