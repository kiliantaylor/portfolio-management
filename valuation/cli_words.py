"""Reads the whole command line of a script that saves live rounds and stops on any word it does not understand (2026-12-22:
multiple_remark.py dropped '--dry' without a word, so a trial run saved Broadcom's multiple update to its live round).
check(): nightly.py, multiple_remark.py, buyback_reprice.py and stake_marks.py. only(): every other script that writes live or
forecast data, each with its command line written out as its form(s). A new script that saves such data calls only() before it
reads or writes anything. Tests: python3 test_cli_words.py"""
import ast, datetime as dt, glob, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
try: import fscache; fscache.wide_glob()   # every script that loads this one searches the round folders side by side (2026-12-24)
except ImportError: pass   # a test's copy of this file alone


def researched(sym):
    """A name with a driver model or any finished run, archived ones included."""
    return sym.isalnum() and (os.path.isdir(os.path.join(HERE, 'driver_models', sym)) or bool(glob.glob(os.path.join(HERE, 'runs', '*', sym, 'result.json'))))


def problem(a, flags=(), symbol=None, date_optional=False, names_after=None):
    """The first word of `a` that is not understood, as a sentence, or None. Words: D (ISO date), the declared flags in full, and
    tickers `symbol(x)` accepts: after D, or only after the flag `names_after` (nightly.py --after-targets, any case)."""
    seen_d = naming = False; named = 0
    for x in a:
        if x == names_after: naming = True
        elif x.startswith('-'):
            if x not in flags: return f"unknown flag '{x}'"
        elif naming:
            if not symbol(x.upper()): return f"'{x}' after {names_after} is not a researched name"
            named += 1
        elif not seen_d:
            try: ok = dt.date.fromisoformat(x).isoformat() == x
            except ValueError: ok = False
            if not ok: return f"'{x}' is not a date (YYYY-MM-DD)"
            seen_d = True
        elif names_after or symbol is None: return f"unexpected word '{x}'"
        elif not symbol(x): return f"'{x}' is not a name this script can act on"
    if naming and not named: return f'{names_after} names no ticker'
    if not seen_d and not date_optional: return 'no date given'
    return None


def check(a, usage, **kw):
    p = problem(a, **kw)
    if p: sys.exit(f'REFUSED: {p}; nothing was run or saved. Usage: {usage}')


NUMBER = re.compile(r'-?\d+(\.\d+)?|-?\.\d+')
TICKER = re.compile(r'(?=.*[A-Z])[A-Z0-9^][A-Z0-9.^/=-]*')


def _date(x):
    try: return dt.date.fromisoformat(x).isoformat() == x
    except ValueError: return False


def _is(kind, x):
    """Does the word x fit one word of a form? D date, N whole number, X number, SYM ticker (small letters only for a researched
    name), TEXT and PATH anything that is not a flag, REST anything (words handed on to another script), else the literal word(s) a|b."""
    if kind == 'D': return _date(x)
    if kind == 'N': return x.isdigit()
    if kind == 'X': return bool(NUMBER.fullmatch(x))
    if kind == 'SYM': return bool(TICKER.fullmatch(x)) or (x == x.lower() and researched(x.upper()))
    if kind == 'REST': return True
    if kind in ('TEXT', 'PATH'): return not re.fullmatch(r'--?[A-Za-z][\w-]*', x)
    return x in kind.split('|')


def _fit(a, form):
    """None when the words `a` fit `form`, else the first misfit as a sentence. Form: words in order, [optional], 'WORD ...' repeats,
    [--flag], [--flag VALUE] and [--flag SYM ...] anywhere, <--flag VALUE> when the form needs it. An opening --word outside brackets is the form's command."""
    flags, slots = {}, []  # slots: (kind, optional, repeats)
    for t in re.findall(r'\[[^\]]*\]|<[^>]*>|\S+', form):
        w = t.strip('[]<>').split()
        if t == '...': slots[-1] = (*slots[-1][:2], True)
        elif t[0] in '[<' and w[0].startswith('-'):
            flags[w[0]] = w[1:]
            if t[0] == '<' and w[0] not in a: return f'{w[0]} is missing'
        else: slots.append((w[0], t[0] == '[', w[-1] == '...'))
    rest, i = [], 0
    while i < len(a):
        x = a[i]; i += 1
        if x in flags:
            v = flags[x]; n = 0
            while v and i < len(a) and (not n or v[-1] == '...') and _is(v[0], a[i]): i += 1; n += 1
            if v and not n: return f"{x} needs {v[0]} after it" + (f", not '{a[i]}'" if i < len(a) else '')
        elif x.startswith('-') and all(s[0] != 'REST' for s in slots) and not NUMBER.fullmatch(x) and ' ' not in x and (rest or not slots or x not in slots[0][0].split('|')): return f"unknown flag '{x}'"
        else: rest.append(x)
    i = 0
    for kind, optional, repeats in slots:
        n = 0
        while i < len(rest) and (not n or repeats) and _is(kind, rest[i]): i += 1; n += 1
        if not n and not optional: return f"'{rest[i]}' is not {kind}" if i < len(rest) else f'{kind} is missing'
    return f"unexpected word '{rest[i]}'" if i < len(rest) else None


def misfit(a, *forms):
    """None when `a` fits one of the forms, else why not, judged by the form whose command word was typed."""
    P = [(_fit(a, f), f) for f in forms]
    if any(p is None for p, _ in P): return None
    word = lambda f: re.match(r'-*[a-z]', f)
    head = [p for p, f in P if a and word(f) and a[0] in f.split()[0].split('|')]
    free = [p for p, f in P if not word(f)]
    return (head or free or [f"'{a[0]}' is not one of its commands" if a else 'no words given'])[0]


def only(*forms):
    """Stop the running script unless its command line fits one of `forms` (the words after the script's name)."""
    a = sys.argv[1:]; p = misfit(a, *forms)
    if not p: return
    if a in ([], ['-h'], ['--help']): print(sys.modules['__main__'].__doc__ or '')
    name = os.path.basename(sys.argv[0])
    sys.exit(f'REFUSED: {p}; nothing was run or saved. Usage: ' + ' | '.join(f'python3 {name} {f}'.rstrip() for f in forms))


def _reads(path):
    """The words a script looks for on its command line: compared with something (`'--dry' in sys.argv`), looked up (index, remove, get,
    add_argument), or given to a function of its own that reads argv. A word it only prints or passes to another program is not one."""
    if not os.path.exists(path): return set()
    with open(path) as f: t = ast.parse(f.read())
    argv = {'argv'} | {g.id for n in t.body if isinstance(n, ast.Assign) and 'sys.argv' in ast.unparse(n.value) for x in n.targets for g in ast.walk(x) if isinstance(g, ast.Name)}
    own = {n.name for n in ast.walk(t) if isinstance(n, ast.FunctionDef) and any(getattr(x, 'id', getattr(x, 'attr', None)) in argv for x in ast.walk(n))}
    text = lambda nodes: {c.value for n in nodes for c in getattr(n, 'elts', [n]) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
    out = set()
    for n in ast.walk(t):
        if isinstance(n, ast.Compare): out |= text([n.left, *n.comparators])
        elif isinstance(n, ast.Call) and (getattr(n.func, 'attr', None) in ('index', 'remove', 'get', 'add_argument') or getattr(n.func, 'id', None) in own): out |= text(n.args)
    return out


def handed_on(words, scripts):
    """Words name_update.py fix / fixcheck hands to build scripts, which drop what they do not read: a flag counts only when every
    named build reads it; another word only as that flag's value, a date, number, ticker or existing path, or a word every build reads."""
    known = [_reads(p) for p in scripts]; after = False
    for x in words:
        flag = x.startswith('-') and not NUMBER.fullmatch(x); read = bool(known) and all(x in k for k in known)
        if not (read or (not flag and (after or any(_is(k, x) for k in ('D', 'X', 'SYM')) or os.path.exists(x)))):
            sys.exit(f"INPUT ERROR: the build does not read '{x}'; nothing was run or saved. To try a build without saving: name_update.py fixcheck")
        after = flag
