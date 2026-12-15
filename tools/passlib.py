"""Shared helpers for the pass tools: sections of the doc, touched sections, hashes."""
import hashlib, re

_FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_FENCE_CLOSE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")

def fence_mask(lines):
    """CommonMark-style fenced code blocks: one flag per line, True on a fence line or a line inside a fence.
    A fence opens on a line of 3 or more backticks or tildes, indented at most 3 spaces (a backtick fence's info string holds no backtick),
    and closes only on a line of the same character, at least as long as the opening fence, with nothing after it.
    So a line of 3 backticks inside an outer fence of 4 backticks is content, not a closing fence."""
    mask = [False] * len(lines); cur = None
    for i, l in enumerate(lines):
        l = l.rstrip("\r\n")
        if cur is None:
            m = _FENCE_OPEN.match(l)
            if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
                cur = (m.group(1)[0], len(m.group(1))); mask[i] = True
        else:
            mask[i] = True
            m = _FENCE_CLOSE.match(l)
            if m and m.group(1)[0] == cur[0] and len(m.group(1)) >= cur[1]:
                cur = None
    return mask

def fenced_blocks(lines):
    """(open_index, close_index, info string) of each CommonMark-style fenced block, 0-based; close_index is None when the fence never closes.
    Same rules as passlib.fence_mask: a fence opens on 3 or more backticks or tildes and closes only on the same character, at least as long, with nothing after it."""
    import re as _re
    out = []; cur = None
    for i, l in enumerate(lines):
        if cur is None:
            m = _re.match(r"^ {0,3}(\x60{3,}|~{3,})(.*)$", l)
            if m and not (m.group(1)[0] == "\x60" and "\x60" in m.group(2)):
                cur = (i, m.group(1)[0], len(m.group(1)), m.group(2).strip())
        else:
            m = _re.match(r"^ {0,3}(\x60{3,}|~{3,})[ \t]*$", l)
            if m and m.group(1)[0] == cur[1] and len(m.group(1)) >= cur[2]:
                out.append((cur[0], i, cur[3])); cur = None
    if cur is not None:
        out.append((cur[0], None, cur[3]))
    return out

def lf(path): return open(path, "rb").read().decode("utf-8").replace("\r\n", "\n")
def sha_text(t): return hashlib.sha256(t.encode("utf-8")).hexdigest()
def slug(name): return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")

def _hslug(title):
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", re.sub(r"<[^>]+>", "", title)).replace(chr(96), "").strip().lower()
    return re.sub(r"[^\w\- ]", "", t).replace(" ", "-")

def sections(text):
    """Every heading of level 2 to 6 outside code fences: a list of dicts with key, level, title, start, end (1-based lines), body."""
    L = text.split("\n"); out = []; seen = {}; fm = fence_mask(L)
    for i, l in enumerate(L):
        if fm[i]: continue
        m = re.match(r"^(#{2,6})\s+(.*?)\s*#*\s*$", l)
        if m:
            s = _hslug(m.group(2)); n = seen.get(s, 0); seen[s] = n + 1
            out.append({"key": s if n == 0 else "%s-%d" % (s, n), "level": len(m.group(1)), "title": m.group(2), "start": i + 1})
    for k, sec in enumerate(out):
        sec["end"] = (out[k + 1]["start"] - 1) if k + 1 < len(out) else len(L)
        sec["body"] = "\n".join(L[sec["start"] - 1:sec["end"]])
    return out

def touched(new_text, base_text):
    base = {s["key"]: s["body"] for s in sections(base_text)}
    return [s["key"] for s in sections(new_text) if base.get(s["key"]) != s["body"]]

def section_of_line(secs, line):
    k = None
    for s in secs:
        if s["start"] <= line <= s["end"]: k = s["key"]
    return k

def edit_check_entries(text):
    """The edit checks a doc defines: each top-level anchored bold entry whose own text has an "Enforced by:" sentence.
    Returns a list of dicts with name (the bold label), anchor (its first anchor), line (1-based) and body (the entry's text).
    check.py, the trigger table check and push-gate.py all read the checks through this one parser."""
    L = text.split("\n"); out = []; fm = fence_mask(L); starts = []
    for i, l in enumerate(L):
        if not fm[i] and (re.match(r"^- ", l) or l.startswith(("#", "<details"))): starts.append(i)
    for k, i in enumerate(starts):
        m = re.match(r'^- ((?:<a id="[^"]+"></a>)+)\*\*(.+?):?\*\*', L[i])
        if not m: continue
        j = starts[k + 1] if k + 1 < len(starts) else len(L)
        body = " ".join(L[i:j])
        if "Enforced by:" in body:
            out.append({"name": m.group(2).strip(), "anchor": re.search(r'id="([^"]+)"', m.group(1)).group(1), "line": i + 1, "body": body})
    return out
