"""RULES 54: no tolerance matches. When two figures should agree, both sides are computed the same way and compared with ==
(Kilian 2026-12-14: "stop doing this like matches to within X stuff ever. Just compute them the same."). A figure printed
rounded by an outside source is matched by rounding ours to the printed decimals the same way the source did, then ==.

Refused: math/np isclose, allclose, pytest approx, assertAlmostEqual, and any abs(a - b) compared with a bound (a ratio form
abs(a / b - 1) counts). Two uses are not matches and pass when the line (or the line above it) says which one it is:
  # tol-ok: solver <why>      an iterative solver's stop test (bisection, fixed point): nothing is being reconciled
  # tol-ok: threshold <why>   a sized trigger on a gap that flags or acts (DCF 20% off the other legs, a 0.5 pt weight move),
                              its bound sourced under RULES 29; the why may not call it a match, tie, agreement or check of
                              sameness, and it never decides that two figures are the same
Anything else is fixed: compute both sides with one function and compare with ==.

  python3 valuation/tolerance_check.py            every unmarked tolerance comparison in valuation/ and routines/ code
                                                  (one-off history under valuation/runs/ and valuation/driver_models/ is
                                                  judged on new lines only, by the commit check)
Wired into routines/precommit.py (added lines of every .py), safe_commit (runs precommit) and routines/nightly_audit.py.
Tests: python3 valuation/test_tolerance_check.py
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_P = r'[^()\n]*(?:\([^()\n]*(?:\([^()\n]*\)[^()\n]*)*\)[^()\n]*)*'  # up to two levels of nested parentheses
RX = re.compile(r'\b(?:math|np|numpy)\.(?:isclose|allclose)\b|\bisclose\(|\ballclose\(|\bapprox\(|\bassert(?:Not)?AlmostEqual\b'
                r'|\b(?:abs|rel)_tol\s*='
                r'|\babs\(' + _P + r'\s-\s' + _P + r'\)\s*(?:<=?|>=?)'
                r'|(?:<=?|>=?)\s*abs\(' + _P + r'\s-\s'
                r'|(?:<=?|>=?)\s*[\w.]*(?:\b|_)(?:tol|TOL|Tol|tolerance|TOLERANCE|epsilon|EPSILON|MATCH_PCT)\b')
MARK = re.compile(r'#\s*tol-ok:\s*(solver|threshold|float|period)\b\s*[-:,]?\s*(.*)$', re.I)
MATCH_WORDS = re.compile(r'\b(?:match\w*|same|tie[sd]?|ties out|agree\w*|reconcil\w*|equal\w*|identical|consisten\w*|within)\b', re.I)
HISTORY = re.compile(r'^valuation/(?:runs|driver_models)/')
SKIP = {'valuation/tolerance_check.py', 'valuation/test_tolerance_check.py'}
FIX = ('compute both sides with one function and compare with == (a figure an outside source printed rounded: round ours to '
       'its printed decimals, then ==)')


def _code(line):
    """The line without a trailing comment or string contents that could fake a hit."""
    t = re.sub(r"'[^'\n]*'|\"[^\"\n]*\"", "''", line.split('#', 1)[0])
    t = re.sub(r'\)\s*(?:<=?|>=?)\s*(?:np\.|numpy\.)?abs\(', ') ?? abs(', t)  # abs(a - b) < abs(a - c) picks the nearer one: no bound
    while True:  # subscripts (q[A - 1]) are not a difference of two figures
        u = re.sub(r'\[[^\[\]]*\]', '[]', t)
        if u == t: return t
        t = u


def marked(line, prev='', path_=''):
    """(ok, why) for a hit line: ok when it or the line above carries a valid tol-ok mark."""
    for l in (line, prev):
        m = MARK.search(l)
        if not m: continue
        kind, why = m.group(1).lower(), m.group(2).strip()
        if not why: return False, f'the tol-ok: {kind} mark gives no reason (say what it stops or flags)'
        if kind == 'float' and path_ != 'valuation/same.py':
            return False, 'the float mark belongs only to same.float_eq: call same.float_eq(a, b) for one formula on two engines, else ' + FIX
        if kind == 'period' and not re.search(r'\.days\b|\bdate|_days\(', line + prev):
            return False, 'a period mark is only for a date window between fiscal period ends (.days): ' + FIX
        if kind == 'threshold' and MATCH_WORDS.search(why):
            return False, 'a threshold mark that describes a match or agreement is a tolerance match: ' + FIX
        return True, ''
    return False, FIX


def hits(src, path=''):
    """[(line_no, line, why)] for every tolerance comparison in src without a valid mark."""
    out, prev = [], ''
    for i, l in enumerate(src.splitlines(), 1):
        if RX.search(_code(l)):
            ok, why = marked(l, prev, path)
            if not ok: out.append((i, l.strip(), why))
        prev = l
    return out


def problems(path, src, added=None):
    """[message] for a staged .py file; only the lines this change adds are judged (None = the whole file)."""
    if not path.endswith('.py') or path in SKIP: return []
    full = hits(src, path)
    if added is not None:
        new = set(l.strip() for l in added.splitlines())
        full = [h for h in full if h[1] in new]
    return [f'{path}:{n}: TOLERANCE MATCH (RULES 54): {l[:140]!r}: {why}. No override.' for n, l, why in full[:8]]


def scan(root=ROOT, dirs=('valuation', 'routines')):
    """[(path, line_no, line, why)] for every unmarked hit in current code (history folders left to the commit check)."""
    import concurrent.futures as cf
    ex = cf.ThreadPoolExecutor(32)  # source: fscache.py's count for this network folder, speed only
    def names(d):
        with os.scandir(os.path.join(root, d)) as it: return [(os.path.join(d, e.name), e.is_dir(follow_symlinks=False)) for e in it if not (e.is_dir() and e.name.startswith(('.', '__')))]
    todo, level = [], [d for d in dirs if os.path.isdir(os.path.join(root, d))]
    while level:  # each level's folders side by side: one after another took 12 of its 15 s (2026-12-25)
        E = [x for r in ex.map(names, level) for x in r]
        level = [p for p, d in E if d and not HISTORY.match(p + '/')]; todo += [p for p, d in E if not d and p.endswith('.py') and p not in SKIP]
    todo.sort()
    def text(p):
        try: return open(os.path.join(root, p), errors='ignore').read()
        except OSError: return ''
    with ex: return [(p, n, l, w) for p, src in zip(todo, ex.map(text, todo)) for n, l, w in hits(src, p)]


def summary(found):
    """Short lines for the nightly audit."""
    if not found: return []
    files = sorted(set(p for p, *_ in found))
    return [f'{len(found)} tolerance comparison(s) in {len(files)} file(s), first: ' + '; '.join(f'{p}:{n}' for p, n, *_ in found[:6])]


if __name__ == '__main__':
    f = scan()
    for p, n, l, w in f[:200]: print(f'{p}:{n}: {l[:150]}')
    print(f'{len(f)} unmarked tolerance comparison(s)')
    sys.exit(1 if f else 0)
