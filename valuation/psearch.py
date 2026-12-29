"""Search the project folder's files side by side. The folder is a network mount: grep -r and find ask for one file at a time and held helpers up 50 to
126 s for one search (2026-12-24, thread "Speed up slow helper runs"; Kilian: "nah optimize everything").

  python3 psearch.py [-i] [-l] [--name GLOB] REGEX DIR...   lines that match (path:line: text), or with -l the files that hold one
  python3 psearch.py --files GLOB DIR...                    files whose name matches GLOB, like find -name
Python regular expressions. Lines come whole, as grep prints them: a JSON file can be one long line, so add | cut -c1-300, or -l. DIR is relative to the current folder or absolute; a file counts too. Hidden folders and __pycache__ are left out, and so are
files with a zero byte (xlsx, pdf), as grep only says that those match. Code and notes: search /tmp/thread-guard-code instead.
Exit 0 with a match, 1 with none, 2 when a file or folder could not be read (named on stderr), so that "nothing found" is never said of a file nobody read.
Tests: test_psearch.py"""
import argparse, concurrent.futures as cf, fnmatch, os, re, sys

WORKERS = 64   # source: thread-guard code_copy.py, 32, 64 and 128 took the same time on this mount (2026-12-24)


def listing(p):
    try:
        with os.scandir(p) as it: es = [(e.path, e.name, e.is_dir(follow_symlinks=False)) for e in it if not e.name.startswith('.') and e.name != '__pycache__']
    except OSError as e: return [], [], [f'{p}: {e.strerror}']
    return [(q, n) for q, n, d in es if not d], [q for q, _, d in es if d], []


def files(dirs, ex, name=None):
    """(the files below dirs whose name matches, what could not be read)."""
    out, bad, todo = [], [], []
    for d in dirs:
        if os.path.isdir(d): todo.append(d.rstrip('/') or '/')
        elif os.path.exists(d): out.append((d, os.path.basename(d)))
        else: bad.append(f'{d}: no such file or folder')
    while todo:
        more = []
        for f, s, b in ex.map(listing, todo): out += f; more += s; bad += b
        todo = more
    return sorted(p for p, n in out if not name or fnmatch.fnmatchcase(n, name)), bad


def lines(p, rx):
    try:
        with open(p, 'rb') as f: b = f.read()
    except OSError as e: return None, f'{p}: {e.strerror}'
    if b'\0' in b: return [], None
    out = []
    for i, l in enumerate(b.decode('utf-8', 'replace').split('\n'), 1):
        if rx.search(l): out.append((i, l))
    return out, None


def main(a):
    q = argparse.ArgumentParser(); q.add_argument('-i', action='store_true'); q.add_argument('-l', action='store_true'); q.add_argument('--name'); q.add_argument('--files', action='store_true'); q.add_argument('what'); q.add_argument('dirs', nargs='+')
    o = q.parse_args(a); hit = False
    try: rx = None if o.files else re.compile(o.what, re.I if o.i else 0)
    except re.error as e: print(f'not a regular expression: {e}', file=sys.stderr); return 2
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        F, bad = files(o.dirs, ex, o.what if o.files else o.name)
        if o.files: hit = bool(F); print('\n'.join(F)) if F else None
        else:
            for p, (L, b) in zip(F, ex.map(lambda p: lines(p, rx), F)):
                if b: bad.append(b)
                if L: hit = True; print(p if o.l else '\n'.join(f'{p}:{i}: {t}' for i, t in L))
    for b in bad: print(f'NOT READ {b}', file=sys.stderr)
    return 2 if bad else 0 if hit else 1


if __name__ == '__main__':
    try: sys.exit(main(sys.argv[1:]))
    except BrokenPipeError: os._exit(0)   # the reader (head) had enough
