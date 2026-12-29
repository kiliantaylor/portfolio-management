"""Format-preserving edits (RULES 58; Kilian card 2026-12-15 'Every file, enforced at commit', and "i always want to catch and
stop your mistakes as early as possible"). An edit to a project file changes only the lines it means to change: line endings,
final newline, indentation, JSON key order and whitespace stay exactly as they were. Cause 2026-12-15: an XEL purge script loaded
whole data files and wrote them back out, turning CRLF into LF and re-indenting JSON, so git showed ~97,000 changed lines for 296
real ones.

problems(path, old_bytes, new_bytes) lists every formatting-only change:
  - line endings changed (CRLF <-> LF), or the final newline added/removed
  - a changed block whose removed and added lines are the same once all whitespace is dropped (re-indent, re-wrap, spacing)
  - JSON (.json): the indent unit changed, or keys present on both sides changed order
Layers (earliest first): thread-guard hooks/format_guard.py warns before a Bash write to a project file and re-checks the files a
tool call named right after it runs; routines/precommit.py runs this on every staged file (safe_commit.py) and refuses the commit.
  python3 valuation/format_check.py PATH [PATH ...]      each working file against HEAD (exit 1 on problems)
Tests: python3 valuation/test_format_check.py"""
import collections, difflib, json, os, re, subprocess, sys

ROOT = '/mnt/project-files'
WS = re.compile(rb'\s+')
BRACKETS = re.compile(rb'[\[\]{}(),]*')  # a lone closer/opener ('}', '],') pairs with any other at a new nesting depth: not layout
INDENT_SIG = ('.py', '.yml', '.yaml')  # leading indentation is code here, not layout
MAX_BYTES = 60_000_000


def _eol(b):
    n = b.count(b'\n')
    return None if not n else ('crlf' if b.count(b'\r\n') * 2 > n else 'lf')


def _indent(b):
    m = re.search(rb'\n( +|\t+)\S', b)
    return m.group(1) if m else None


def _key_order(a, b, path='', out=None):
    out = [] if out is None else out
    if isinstance(a, dict) and isinstance(b, dict):
        ka = [k for k in a if k in b]; kb = [k for k in b if k in a]
        if ka != kb: out.append(path or '/')
        for k in ka: _key_order(a[k], b[k], f'{path}/{k}', out)
    elif isinstance(a, list) and isinstance(b, list):
        for i, j in _pairs(a, b): _key_order(a[i], b[j], f'{path}[{j}]', out)
    return out


ID_KEYS = ('id', 'input', 'item', 'name')


def _pairs(a, b):
    """Index pairs of the same element in two versions of a list, matched by content, never by position alone.
    2026-12-15 (CRDO top_customer_pct removal): zip paired each row after a deleted one with its neighbour, so dropping a row
    read as 'key order changed'. 2026-12-17 (INTC 12-09 card list: one card moved up two places, same length): equal-length
    lists were still paired by position, so every shifted card read as 'key order changed'. Now:
      1. rows of dicts with a unique identity key (id / input / item / name) on both sides pair by it;
      2. otherwise rows equal in content (keys in any order) pair: in sequence first, then wherever a row moved to;
      3. the rest pair by position only inside a run of changed rows of the same size on both sides (an edit in place).
    A real key reorder is still caught: an untouched or moved row pairs with itself in 1 or 2, an edited row in 1 or 3."""
    for k in ID_KEYS:
        if a and b and all(isinstance(x, dict) and k in x for x in a + b):
            ka = [json.dumps(x[k], sort_keys=True) for x in a]; kb = [json.dumps(y[k], sort_keys=True) for y in b]
            if len(set(ka)) == len(ka) and len(set(kb)) == len(kb):
                ia = {v: i for i, v in enumerate(ka)}
                return [(ia[v], j) for j, v in enumerate(kb) if v in ia]
    ca = [json.dumps(x, sort_keys=True) for x in a]; cb = [json.dumps(y, sort_keys=True) for y in b]
    ops = difflib.SequenceMatcher(None, ca, cb, autojunk=False).get_opcodes()
    out = [p for t, i1, i2, j1, j2 in ops if t == 'equal' for p in zip(range(i1, i2), range(j1, j2))]
    da, db = {i for i, _ in out}, {j for _, j in out}
    ua = {}  # a row moved elsewhere unchanged in content: pair it wherever it went
    for i in range(len(a)):
        if i not in da: ua.setdefault(ca[i], []).append(i)
    for j in range(len(b)):
        if j not in db and ua.get(cb[j]): i = ua[cb[j]].pop(0); out.append((i, j)); da.add(i); db.add(j)
    for t, i1, i2, j1, j2 in ops:  # what is left of an edit in place: same count on both sides, pair in order
        ra = [i for i in range(i1, i2) if i not in da]; rb = [j for j in range(j1, j2) if j not in db]
        if t == 'replace' and ra and len(ra) == len(rb): out += list(zip(ra, rb))
    return out


def _laid_out(b):
    """The (indent, ascii) with which json.dumps gives exactly these bytes, or None. When it is the same before and after, no line can differ in
    layout alone: equal text at another indent sits at another depth, a different entry (Vistra 2026-12-29: 7 lines of removed and
    added rows, "confidence": "medium" at depth 6 and depth 5, read as layout changes)."""
    ind = _indent(b)
    if not ind or ind.strip(b' '): return None
    try: d = json.loads(b); t = b.decode().rstrip('\n')
    except ValueError: return None
    return next(((len(ind), e) for e in (False, True) if json.dumps(d, indent=len(ind), ensure_ascii=e) == t), None)


def problems(path, old, new):
    """Formatting-only changes between old and new bytes of path (both bytes; old None/b'' = new file: nothing to compare)."""
    if not old or new is None or old == new: return []
    if len(old) > MAX_BYTES or len(new) > MAX_BYTES or b'\0' in old[:8192] or b'\0' in new[:8192]: return []
    P = []
    eo, en = _eol(old), _eol(new)
    if eo and en and eo != en: P.append(f'line endings changed from {eo.upper()} to {en.upper()}')
    if old.endswith(b'\n') != new.endswith(b'\n'): P.append('final newline ' + ('removed' if old.endswith(b'\n') else 'added'))
    sig = path.endswith(INDENT_SIG)
    norm = (lambda l: re.match(rb'[ \t]*', l).group(0) + WS.sub(b'', l)) if sig else (lambda l: WS.sub(b'', l))
    lo = old.replace(b'\r\n', b'\n').split(b'\n'); ln = new.replace(b'\r\n', b'\n').split(b'\n')
    sm = difflib.SequenceMatcher(None, lo, ln, autojunk=False)
    blocks = 0; first = None
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal': continue
        ra = collections.Counter(lo[i1:i2]); rb = collections.Counter(ln[j1:j2]); same = ra & rb
        a = collections.Counter(x for x in (norm(l) for l in (ra - same).elements()) if x.strip() and not BRACKETS.fullmatch(x.strip()))
        b = collections.Counter(x for x in (norm(l) for l in (rb - same).elements()) if x.strip() and not BRACKETS.fullmatch(x.strip()))
        k = sum((a & b).values())  # lines that only changed whitespace/layout inside this block
        if k:
            blocks += k; first = first or (i1 + 1)
    if blocks and path.endswith('.json') and _laid_out(old) and _laid_out(old) == _laid_out(new): blocks = 0
    if blocks: P.append(f'{blocks} line(s) changed only in whitespace/layout (first block at old line {first})')
    if path.endswith('.json'):
        io, inn = _indent(old), _indent(new)
        if io and inn and io != inn: P.append(f'JSON indent changed from {len(io)} to {len(inn)} {"tab" if inn[:1] == b"\t" else "space"}(s)')
        try:
            ko = _key_order(json.loads(old), json.loads(new))
            if ko: P.append(f'JSON key order changed at {len(ko)} place(s), e.g. {ko[0]}')
        except ValueError: pass
    return [f'RULES 58 (format-preserving edits): {path}: {x}. Edit only the lines you mean to change (keep line endings, '
            'indent, key order); for scripted edits read and write bytes and replace rows in place.' for x in P]


def head_bytes(path, rev='HEAD'):
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(ROOT)) if os.path.isabs(path) else path
    r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', ROOT, 'show', f'{rev}:{rel}'], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def heads(paths, rev='HEAD'):
    """{path: head_bytes of it}, all from one git (one git a file took 1.6 to 2.5 s for the 25 files of one command, 2026-12-25)."""
    top = os.path.realpath(ROOT); rel = lambda p: os.path.relpath(os.path.realpath(p), top) if os.path.isabs(p) else p
    r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', ROOT, 'cat-file', '--batch'], input=os.fsencode(''.join(f'{rev}:{rel(p)}\n' for p in paths)), capture_output=True)
    out, at = {}, 0
    for p in paths:
        end = r.stdout.find(b'\n', at); m = re.fullmatch(rb'[0-9a-f]+ blob (\d+)', r.stdout[at:end]) if end >= 0 else None
        if m: out[p] = r.stdout[end + 1:end + 1 + int(m[1])]; at = end + 2 + int(m[1])
        elif end >= 0 and r.stdout[at:end].endswith(b' missing'): out[p] = None; at = end + 1
        else: break   # not to be read any further: git is asked one by one below
    return {p: out[p] if p in out else head_bytes(p, rev) for p in paths}


def staged_problems(path, base='HEAD'):
    """Commit layer: the staged blob (honours GIT_INDEX_FILE, as safe_commit.py's private index sets) against base."""
    r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', ROOT, 'show', f':{path}'], capture_output=True)
    return problems(path, head_bytes(path, base), r.stdout) if r.returncode == 0 else []


def check_paths(paths, rev='HEAD'):
    P, old = [], heads([p if os.path.isabs(p) else os.path.join(ROOT, p) for p in paths], rev)
    for p in paths:
        ap = p if os.path.isabs(p) else os.path.join(ROOT, p)
        try: new = open(ap, 'rb').read()
        except OSError: continue
        P += problems(os.path.relpath(os.path.realpath(ap), os.path.realpath(ROOT)), old[ap], new)
    return P


if __name__ == '__main__':
    P = check_paths(sys.argv[1:])
    for x in P: print(x)
    sys.exit(1 if P else 0)
