#!/usr/bin/env python3
"""Keep an installed copy of edit-skill on the newest commit of laipn/edit-skill main.

usage: self_update.py [--dir SKILL_FOLDER] [--check-only]

It compares the head of laipn/edit-skill main with the pinned commit of the installed folder. The pin is the full SHA in
.installed-sha when that file exists, else the 7-character SHA in the SKILL.md description. When they differ it refreshes
the folder: "git pull --ff-only" in a git checkout, or a download of every file of the head commit into a plain skills
folder. Every fetched file must hash to its blob in the commit before anything is written. Then it rewrites the pin in
the SKILL.md description, changing only that value, and writes .installed-sha.

Prints one line: "current", or "updated A→B". Exit codes: 0 done, 1 a hash or pin mismatch (nothing written), 2 a network
or usage error. Standard library only. It pulls only from laipn/edit-skill main.
"""
import argparse, hashlib, json, os, re, subprocess, sys, tempfile, urllib.request

REPO = "laipn/edit-skill"
BRANCH = "main"
API = "https://api.github.com/repos/" + REPO
RAW = "https://raw.githubusercontent.com/" + REPO
PIN_RE = re.compile(r"(doesn't start with )([0-9a-f]{7})(\b)")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
SHORT_RE = re.compile(r"^[0-9a-f]{7}$")
UA = {"User-Agent": "edit-skill-self-update", "Accept": "application/vnd.github+json"}


class Mismatch(Exception):
    pass


def http_get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def blob_sha(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def git(cwd, *args):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout.strip()


def remote_head(get=None, folder=None):
    get = get or http_get
    if folder and os.path.isdir(os.path.join(folder, ".git")):
        rc, out = git(folder, "ls-remote", "https://github.com/%s.git" % REPO, "refs/heads/" + BRANCH)
        if rc == 0 and out:
            return out.split()[0]
    return json.loads(get("%s/commits/%s" % (API, BRANCH)))["sha"]


def read_pin(folder):
    p = os.path.join(folder, ".installed-sha")
    if os.path.exists(p):
        v = open(p, encoding="utf-8").read().strip()
        if SHA_RE.match(v):
            return v
    s = os.path.join(folder, "SKILL.md")
    if os.path.exists(s):
        m = PIN_RE.search(open(s, encoding="utf-8").read())
        if m:
            return m.group(2)
    return None


def write_pin(folder, head):
    if not SHA_RE.match(head):
        raise Mismatch("head is not a full commit SHA: %r" % head)
    short = head[:7]
    if not SHORT_RE.match(short):
        raise Mismatch("bad short SHA")
    s = os.path.join(folder, "SKILL.md")
    text = open(s, encoding="utf-8").read()
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise Mismatch("SKILL.md has no frontmatter")
    end = lines.index("---", 1)
    done = False
    for i in range(1, end):
        if lines[i].startswith("description:") and PIN_RE.search(lines[i]):
            lines[i] = PIN_RE.sub(lambda m: m.group(1) + short + m.group(3), lines[i], count=1)
            done = True
            break
    if not done:
        raise Mismatch("no pinned SHA in the SKILL.md description")
    with open(s, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines))
    with open(os.path.join(folder, ".installed-sha"), "w", encoding="utf-8", newline="\n") as f:
        f.write(head + "\n")


def fetch_commit_files(head, get=None):
    get = get or http_get
    tree = json.loads(get("%s/git/trees/%s?recursive=1" % (API, head)))
    if tree.get("truncated"):
        raise Mismatch("tree listing truncated")
    files = {}
    for e in tree.get("tree", []):
        if e.get("type") != "blob":
            continue
        path = e["path"]
        if path.startswith("/") or ".." in path.split("/"):
            raise Mismatch("unsafe path in tree: %s" % path)
        data = get("%s/%s/%s" % (RAW, head, path))
        if blob_sha(data) != e["sha"]:
            raise Mismatch("hash mismatch: %s" % path)
        files[path] = data
    return files


def install_files(folder, files):
    old = set()
    lst = os.path.join(folder, ".installed-files")
    if os.path.exists(lst):
        old = set(x for x in open(lst, encoding="utf-8").read().split("\n") if x)
    for path, data in files.items():
        dest = os.path.join(folder, *path.split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dest))
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, dest)
    for path in sorted(old - set(files)):
        p = os.path.join(folder, *path.split("/"))
        if os.path.isfile(p):
            os.remove(p)
    with open(lst, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(sorted(files)) + "\n")


def update_checkout(folder, head):
    rc, out = git(folder, "pull", "--ff-only", "https://github.com/%s.git" % REPO, BRANCH)
    if rc:
        raise Mismatch("git pull --ff-only failed: %s" % out[-200:])
    rc, now = git(folder, "rev-parse", "HEAD")
    if now != head:
        raise Mismatch("checkout is at %s, not %s" % (now, head))
    rc, listing = git(folder, "ls-tree", "-r", "HEAD")
    for line in listing.splitlines():
        meta, path = line.split("\t", 1)
        mode, kind, sha = meta.split()
        if kind != "blob" or path == "SKILL.md":
            continue
        if blob_sha(open(os.path.join(folder, path), "rb").read()) != sha:
            raise Mismatch("hash mismatch: %s" % path)


def run(folder, get=None, check_only=False):
    get = get or http_get
    pin = read_pin(folder)
    head = remote_head(get, folder)
    if not SHA_RE.match(head or ""):
        raise Mismatch("remote head is not a commit SHA")
    if pin and head.startswith(pin):
        return "current"
    if check_only:
        return "behind %s→%s" % ((pin or "none")[:7], head[:7])
    if os.path.isdir(os.path.join(folder, ".git")):
        update_checkout(folder, head)
    else:
        install_files(folder, fetch_commit_files(head, get))
    write_pin(folder, head)
    return "updated %s→%s" % ((pin or "none")[:7], head[:7])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--check-only", action="store_true")
    a = ap.parse_args(argv)
    try:
        print(run(a.dir, check_only=a.check_only))
        return 0
    except Mismatch as e:
        print("mismatch: %s" % e)
        return 1
    except (OSError, ValueError, KeyError) as e:
        print("error: %s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
