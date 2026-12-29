"""Numeric carry trace for forecast_lint.py (Kilian 2026-11-18, AMZN: "if you're not providing reasons for why you need extra
rounds the gate is not working as intended"; yes to the AMZN thread's two fixes the same minute).

What slipped: AMZN gate rounds 1 and 2 (2026-11-17) passed a booked Q4 FY2026 AWS revenue of $49,663M that was the 10-29 view
"Q3 x 1.08". AWS revenue is not a driver: it is aws_ppe x aws_turn / 4 (driver_build.quarters.segments). Round 1 moved
aws_ppe (326.5 -> 340.7) and re-solved aws_turn so the product stayed $49,663M; the text said "(held)", then "capacity in service".
forecast_lint's carry-num only looked at drivers and constants one at a time, and its wording rules only at wording, so the
number was carried while the reason changed. This module traces the numbers the model books:

  carry-step   the first forecast quarter of a level series (a driver whose declared unit is not a ratio, a constant a
               line formula adds as dollars, or a revenue line the engine builds) = the last actual x a
               round two-decimal factor (x1.08): a hand step off the last quarter (rule 7). Derived lines also get
               forecast_lint's past same-quarter q/q, y/y and held-flat tests.
  carry-held   a quarter line the engine builds sits exactly at its value in a reference round while the drivers in its
               formula moved: inputs re-solved to hold an old output (what AMZN round 1 did). An input counts as moved only
               if putting it back alone moves the line in that quarter (a pinned quarter ignores its formula's inputs).
  carry-base   a forecast quarter (driver, constant or built line) sits exactly at its value in a reference round, and the
               text that quotes that figure is not the reference round's text: an unchanged value with a changed reason.
Reference rounds: the update's base round (update.json `base`, runs/BASE/SYM/supervisor.json as committed when the update
was created, update.json `created_utc`: a figure the base got later is not one the update carried) and every earlier citation-gate
round of this update (gate/values_rN.json, saved by name_update.py gate through gate_rounds.snapshot). A value equal to the
reference with the same quoting text is not flagged (nothing bears on it and nothing claims otherwise).

Each hit is a forecast_lint failure (gate, finish, gate-merge as trend_only, buys on rounds from BUY_BLOCK_FROM_1118), passed
only by `forecast_lint.py override D SYM KEY --why` with the sourced economic case (>= 60 chars, src id or URL), logged.

  python3 carry_trace.py D SYM      print the hits for runs/D/SYM (exit 1 if any)
"""
import functools, json, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
import held, same
# RULES 54: "the same value" and "moved" are exact (==); a printed or stored-rounded figure is matched at its own written
# decimals through same.py, never within a tolerance
LINE_KEYS = ('revenue', 'ebit', 'da', 'capex', 'sbc', 'gross_profit')
LINE_NAMES = dict(revenue='revenue', ebit='EBIT', da='D&A', capex='capex', sbc='SBC', gross_profit='gross profit')


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def _num(x): return x if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def _same(a, b): return a == b


# ---------------------------------------------------------------------------------------------------------------- series
def series(RI):
    """{name: dict(labels, values, actual (n), inputs (names in its formula) or None, kind 'driver'|'constant'|'line')}"""
    Q = RI.get('quarters') or {}; L = Q.get('labels') or []; A = Q.get('actual')
    if not isinstance(A, int) or not L: return {}
    out = {}
    ds = RI.get('drivers') or []
    for d in (ds.values() if isinstance(ds, dict) else ds):
        q = d.get('quarters') if isinstance(d, dict) else None
        if isinstance(q, list) and len(q) == len(L) and all(_num(x) is not None for x in q) and (d.get('basis') or 'estimate') != 'reported':
            out[f"driver {d.get('id')}"] = dict(labels=L, values=[float(x) for x in q], actual=A, inputs=None, kind='driver', id=str(d.get('id')), unit=str(d.get('unit') or ''))
    db = RI.get('driver_build') if isinstance(RI.get('driver_build'), dict) else {}
    qb = db.get('quarters') if isinstance(db.get('quarters'), dict) else {}
    terms = _terms(qb)
    for k, v in (qb.get('constants') or {}).items():
        if isinstance(v, list) and len(v) == len(L) and all(_num(x) is not None for x in v):
            out[f'constant {k}'] = dict(labels=L, values=[float(x) for x in v], actual=A, inputs=None, kind='constant', id=k, term=k in terms)
    out.update(_lines(RI, qb))
    return out


def _idents(expr): return set(re.findall(r'(?<![\w.])(?:p_|ly_)?([A-Za-z_]\w*)', str(expr or '')))


def _lines(RI, qb):
    """Quarter lines the engine builds (model_drivers.resolve -> _quarters.rows): segment revenue / EBIT and the totals."""
    if not qb: return {}
    try:
        import model_drivers as MD
        rows = (MD.resolve(RI, None, {}).get('_quarters') or {}).get('rows') or []
    except Exception:
        return {}
    if not rows or not any(not r.get('actual') for r in rows): return {}
    A = sum(1 for r in rows if r.get('actual')); L = [r['label'] for r in rows]
    if A < 1 or any(rows[i].get('actual') for i in range(A, len(rows))): return {}
    segs = qb.get('segments') or {}
    def ins(*exprs):
        s = set()
        for e in exprs: s |= _idents(e)
        return s
    out = {}
    def put(name, vals, inputs):
        if len(vals) == len(rows) and all(_num(v) is not None for v in vals) and any(abs(v) > 0 for v in vals):
            out[name] = dict(labels=L, values=[float(v) for v in vals], actual=A, inputs=inputs, kind='line', id=name)
    all_in = set(); rev_in = set()  # rev_in: only what feeds revenue (Kilian 2026-11-23, MRVL: Q3 revenue flagged because opex moved)
    for nm, f in segs.items():
        f = f if isinstance(f, dict) else {}
        all_in |= ins(*f.values()); rev_in |= ins(f.get('revenue'))
        put(f'line {nm} revenue', [((r.get('segments') or {}).get(nm) or {}).get('revenue') for r in rows], ins(f.get('revenue')))
        put(f'line {nm} EBIT', [((r.get('segments') or {}).get(nm) or {}).get('ebit') for r in rows], ins(f.get('ebit'), f.get('revenue'), f.get('ebit_margin')))
    for k in LINE_KEYS:
        if k in qb or (k in ('revenue', 'ebit') and segs):
            e = qb.get(k) if isinstance(qb.get(k), str) else None
            dflt = (set(rev_in) | ins(qb.get('revenue'))) if k == 'revenue' else (set(all_in) | ins(qb.get('revenue'), qb.get('ebit'), qb.get('corporate_ebit')))
            put(f'line {LINE_NAMES[k]}', [r.get(k) for r in rows], ins(e) if e else dflt)
    return out


# ---------------------------------------------------------------------------------------------------------------- texts
def texts(RI):
    """[(where, sentence)] of the set's current text (forecast_lint._texts: drivers, inputs, guidance rows, constants notes)."""
    import forecast_lint as fl
    out = []
    for w, t in fl._texts(RI):
        for s in fl._sentences(t): out.append((w, s))
    for g in RI.get('guidance_check') or []:  # drivers_note quotes the built quarter lines (AMZN "AWS $49,663M (...)")
        if isinstance(g, dict) and isinstance(g.get('drivers_note'), str):
            w = f"guidance_check {g.get('metric')} {g.get('fy')} drivers_note"
            if not any(x == w for x, _ in out):
                for s in fl._sentences(fl._current(g['drivers_note'])): out.append((w, s))
    return out


NUM = re.compile(r'(?<![\w.])-?\$?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+|\d{4,})(?![\d])')
SCALES = (1.0, 1e3, 1e-3, 1e6, 1e-6, 100.0)
PREFIX = re.compile(r'^\s*(?:[A-Z0-9][A-Z0-9 /&+.\'-]{3,}\s+)?\d{4}-\d\d-\d\d(?:\s*\([^)]*\))?\s*:\s*')


def _sig(tok):
    d = tok.replace(',', '').lstrip('-').lstrip('0').replace('.', '').lstrip('0')
    return len(d)


def _figures(s):
    """The figures sentence s prints with >= 4 significant digits, as written (quotes() and Quoting read the same ones)."""
    for m in NUM.finditer(s):
        tok = m.group(1)
        if _sig(tok) >= 4: yield tok  # source: quotes()' own cutoff since the 2026-11-18 carry check, moved here unchanged


def quotes(s, v):
    """True when sentence s prints value v (at some scale: $M / $B / %, rounded as printed) with >= 4 significant digits."""
    for tok in _figures(s):
        for k in SCALES:
            if same.same_rounded(abs(v) * k, tok.replace(',', '')): return True   # ours printed as the sentence prints it
    return False


class Quoting:
    """Which sentences of [(where, sentence)] print a value: the same answer as quotes(sentence, v) for each, from one pass over
    the sentences' figures. 2026-12-17 (nightly data commit hit the 15-minute check limit): holds() asked quotes() of every
    reference sentence for every unchanged quarter of every series, re-reading each sentence's figures each time."""
    def __init__(self, T):
        self.T, self.by = list(T), {}  # decimals -> {figure as written: [sentence index]}
        for i, (_, t) in enumerate(self.T):
            for tok in _figures(t):
                tok = tok.replace(',', '')
                ix = self.by.setdefault(same.decimals(tok), {}).setdefault(same._d(tok), [])
                if not ix or ix[-1] != i: ix.append(i)

    def hits(self, v):
        """Indices (in order) of the sentences quotes(sentence, v) is True for."""
        out = set()
        try:
            for k in SCALES:
                x = abs(v) * k
                for dec, figs in self.by.items():
                    out.update(figs.get(same.printed(x, dec), ()))
        except ArithmeticError:  # a figure Decimal cannot print at some written precision: ask each sentence as before
            return [i for i, (_, t) in enumerate(self.T) if quotes(t, v)]
        return sorted(out)


def clauses(s):
    """A sentence cut at its top-level joins (; + = |, outside brackets): each figure's own reason ("advertising $24,941M (+17%,
    the release's 'high teens')" stays the same clause when the AWS clause beside it changes)."""
    out, cur, depth, i = [], '', 0, 0
    while i < len(s):
        c = s[i]
        if c in '([': depth += 1
        elif c in ')]': depth = max(0, depth - 1)
        if depth == 0 and (c in ';|' or s[i:i + 3] in (' + ', ' = ')):
            out.append(cur); cur = ''; i += 1 if c in ';|' else 3; continue
        cur += c; i += 1
    return [x for x in out + [cur] if x.strip()]


@functools.lru_cache(None)  # the same sentences and values come back for every option of a round
def reasons(s, v):
    """The clauses of sentence s that print value v, as word sets (the figures themselves and fix labels left out)."""
    return tuple(words(c) for c in clauses(s) if quotes(c, v))


SIMILAR = 0.6  # a clause is the same reason when its words overlap a reference clause this much (Jaccard)


def words(c):
    c = norm(c); t = set()
    for w in re.findall(r"[a-z_][\w'+/-]*|[-+$]?\d[\d,.]*%?[bmk]?", c):
        if re.match(r'[-+$]?\d', w) and _sig(re.sub(r'[^\d.,]', '', w)) >= 4: continue  # the figure, not its reason
        t.add(w.strip("'"))
    return frozenset(t)


def _sim(a, b): return len(a & b) / len(a | b) if a | b else 1.0


def norm(s):
    """A sentence without its fix-label prefix ("GATE ROUND 3 FIX 2026-11-17:") and spacing: what the reason says."""
    s = PREFIX.sub('', s.strip()); return re.sub(r'\s+', ' ', s).strip().lower()


# ---------------------------------------------------------------------------------------------------------------- checks
# A level is read from what the set declares, not from its size: a driver whose unit is not a ratio, or a constant a line formula adds
# or subtracts as a term of its own (dollars), not one it multiplies by (a rate). A series that touches or crosses zero has no step
# factor. Was: every value over 2 (no source; Kilian 2026-12-21 on unsourced cutoffs: "GET RID OF THEM").
RATIO = re.compile(r'\s*(?:(?:fraction|ratio|rate|share|percent|bps?|x)\b|%|\$[^/]*\bper \$|\$ revenue / \$)', re.I)


DOLLAR = ('revenue', 'gross_profit', 'ebit', 'corporate_ebit', 'da', 'capex', 'sbc', 'interest', 'other_income', 'preferred', 'cash_tax', 'fcf_other')  # the formulas model_drivers
# books as $M; ebit_margin, tax_rate and cash_tax_share are multiplied by one, so a name in them is a rate


def _terms(qb):
    """Names a dollar formula of the set adds or subtracts as a term of its own, through the named lines it is built from."""
    import ast
    out = set()
    def walk(n, top):
        if isinstance(n, ast.Expression): walk(n.body, True)
        elif isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub)): walk(n.left, top); walk(n.right, top)
        elif isinstance(n, ast.UnaryOp): walk(n.operand, top)
        elif isinstance(n, ast.Name) and top: out.add(re.sub(r'^(?:p_|ly_)', '', n.id))
    def read(e):
        try: walk(ast.parse(str(e), mode='eval'), True)
        except (SyntaxError, ValueError): pass
    for f in [qb, *(qb.get('segments') or {}).values()]:
        for k in DOLLAR:
            if isinstance(f, dict) and isinstance(f.get(k), str): read(f[k])
    lines = dict(qb.get('lines') or {})
    while any(nm in out for nm in lines):  # a named line a dollar formula adds is itself dollars
        nm = next(nm for nm in lines if nm in out); read((lines.pop(nm) or {}).get('expr'))
    return out


def _tells(last, first):
    """The stored quarter is written finely enough to tell one two-decimal factor from the next: 0.01 of the last actual is more than one
    unit of its last written digit. Otherwise nearly any value is some round factor (6 -> 4 = x0.67) and the match says nothing. The later
    quarters do not say how the first was written: they come from growth formulas (SNOW 56.0, 58.0, 59.4531). Reading them too was replayed
    on 117 saved rounds: it brings back five series whose text states no step (4, 56, 85, -75) and no real one."""
    return 0.01 * abs(last) > 10.0 ** -same.written_decimals(first)  # source: 0.01 is the last digit of the factor steps() reads, round(r, 2); 10 is the base decimals are written in


def _level(name, x):
    q = x['values']
    if x['kind'] == 'line': return name.endswith(' revenue')  # EBIT / D&A / capex lines are margin outputs
    if not (all(v > 0 for v in q) or all(v < 0 for v in q)) or len(set(q[:x['actual']])) < 2: return False
    return bool(x.get('term')) if x['kind'] == 'constant' else bool(x.get('unit')) and not RATIO.match(x['unit'])


def steps(S):
    """carry-step on level series (+ past same-quarter / y/y / flat tests on built lines, which forecast_lint does not see)."""
    import forecast_lint as fl
    out = []
    for name, x in S.items():
        q, A, L = x['values'], x['actual'], x['labels']
        if A < 1 or len(q) <= A or not q[A - 1]: continue
        if _level(name, x):
            r = q[A] / q[A - 1]; f = round(r, 2)
            # the stored quarter is the step x f printed at the quarter's own written digits (RULES 54: same rounding, ==)
            if f > 0 and f != 1 and r != 1 and _tells(q[A - 1], q[A]) and same.same_rounded(q[A - 1] * f, repr(float(q[A]))):
                out.append(dict(rule='carry-step', key=f'carry-step:{name}', where=name, value=f'{L[A]} {q[A]:,.6g} = {L[A - 1]} {q[A - 1]:,.6g} x {f:.2f}',
                                why=f'{L[A]} = the last actual {L[A - 1]} x {f:.2f}, a hand step off the last quarter: build the quarter from its economic '
                                    'drivers (capacity in service, backlog, orders, customers, prices) with their own sources (rule 7, Kilian 2026-11-17)'))
                continue
        if x['kind'] == 'line':
            RI = dict(quarters=dict(labels=L, actual=A), drivers=[dict(id=name, quarters=q)])
            for h in fl.numeric_carry(RI):
                out.append(dict(h, key=f'carry-num:{name}', where=name))
    return out


def built(sup, name, line):
    """True when the set's own calculation shows this input's first forecast quarter is no step off a past one (2026-12-23, ABT: 50.9 of interest income,
    worked out from cash and the bill path, happened to equal 53 x 0.96). Asked of the recipe the set names for it in derived_lines, run on copies:
      it gives every forecast quarter exactly as booked; the figure changes when the set's forward drivers do; and no single filed quarter of the line,
      moved alone, carries the whole figure with it (that is a ratio of one period, whatever forward driver it is applied to).
    Not seen: a one-quarter ratio typed as a rate, or a past figure held in a data file or at other digits. A figure that owes nothing to the line's past
    is no step, so not moving with it can't be held against it; the typed rate's own source is what the citation gate and the script's review read.
    No record, a recipe that can't be followed this way, or anything that fails: False, the step stands."""
    import copy, derived_lines as DL
    rec = ((((sup or {}).get('model') or {}).get('reconciled_inputs') or {}).get('derived_lines') or {}).get(name)
    if not rec or rec.get('held') or rec.get('recipe') in ('cohr_lines', 'vst_pause'): return False  # these two run a script the record doesn't name
    A, past, own = line['actual'], line['values'][:line['actual']], DL._run
    kind, _, n = name.partition(' ')

    def figures(change=lambda R: None, args=rec['args']):
        d = copy.deepcopy(sup); R = d['model']['reconciled_inputs']; change(R)
        node, f = DL._node(R, name)
        if rec['recipe'] == 'build_apply': node[f][A:] = [math.nan] * len(node[f][A:])  # it writes into the set: only what it writes comes back
        got = own(d, {name: dict(rec, args=args)})[name]
        return [got[l] for l in line['labels'][A:]]

    def ahead(R):
        ds = R.get('drivers') or []
        for d in (ds.values() if isinstance(ds, dict) else ds):
            if isinstance(d.get('quarters'), list) and not (kind == 'driver' and str(d.get('id')) == n):
                d['quarters'] = [x * 2 if i >= A and _num(x) is not None else x for i, x in enumerate(d['quarters'])]  # source: any change serves; 2 shows at one written decimal

    def moved(at):
        """The first forecast quarter with these filed quarters of the line K times as large, wherever the calculation may take them from."""
        old = {past[i] for i in at if past[i]}; up = lambda x: x * K if _num(x) is not None and x in old else x
        deep = lambda o: {k: deep(v) for k, v in o.items()} if isinstance(o, dict) else [deep(v) for v in o] if isinstance(o, list) else up(o)
        def change(R):
            node, f = DL._node(R, name); rep = ((R.get('driver_build') or {}).get('quarters') or {}).get('reported') or {}
            for i in at:
                node[f][i] = up(node[f][i])
                if line['labels'][i] in rep: rep[line['labels'][i]] = deep(rep[line['labels'][i]])
        real = DL._mod
        DL._mod = lambda rel: _moved(os.path.join(DL.HERE, rel), up)
        try: return figures(change, deep(rec['args']))[0]
        finally: DL._mod = real

    try:
        booked = line['values'][A:]; first = repr(float(booked[0]))
        if figures() != booked or figures(ahead)[0] == booked[0]: return False
        for i in range(A):
            if not past[i]: continue
            x = moved([i])
            if _num(x) is None or any(same.same_rounded(x / p, first) for p in (K, K * K, 1 / K)): return False
        return True
    except (Exception, SystemExit): return False


K = 1000  # source: the output is divided by it again, so an exact one-quarter ratio comes back to the booked figure's written digits


def _moved(path, up):
    """The build script loaded with every number of its text put through up(); nothing is written."""
    import ast, types
    class Numbers(ast.NodeTransformer):
        def visit_UnaryOp(self, n):  # a negative number is written as a minus and a number
            v = n.operand.value if isinstance(n.op, ast.USub) and isinstance(n.operand, ast.Constant) else None
            if type(v) not in (int, float) or up(-v) == -v: return self.generic_visit(n)
            return ast.copy_location(ast.Constant(up(-v)), n)
        def visit_Constant(self, n): return ast.copy_location(ast.Constant(up(n.value)), n) if type(n.value) in (int, float) else n
    m = types.ModuleType('moved_build'); m.__file__ = path; keep, sys.argv = sys.argv, ['x']
    try: exec(compile(ast.fix_missing_locations(Numbers().visit(ast.parse(open(path).read()))), path, 'exec'), m.__dict__)
    finally: sys.argv = keep
    return m


def refs(D, s):
    """Reference rounds for runs/D/SYM: [(label, series, texts)]: the update's base round and this update's earlier gate rounds."""
    import forecast_lint as fl
    rd = os.path.join(fl.RUNS, D, s); out = []
    u = _j(os.path.join(rd, 'update.json'), {}) or {}
    b = u.get('base')
    if b and str(b) != str(D):
        bp = os.path.join(fl.RUNS, str(b), s, 'supervisor.json')
        sp, when = base_as_of(bp, u.get('created_utc'))
        RI = (sp.get('model') or {}).get('reconciled_inputs')
        if isinstance(RI, dict): out.append((f'base round {b}{when}', series(RI), texts(RI)))
    gd = os.path.join(rd, 'gate')
    if os.path.isdir(gd):
        for f in sorted(os.listdir(gd), key=lambda f: int(re.sub(r'\D', '', f) or 0)):
            m = re.match(r'values_r(\d+)\.json$', f)
            if not m: continue
            V = _j(os.path.join(gd, f), {}) or {}
            out.append((f'gate round {m.group(1)} ({V.get("utc", "")})', V.get('series') or {}, [tuple(t) for t in V.get('texts') or []]))
    return out


def base_as_of(path, created):
    """The base round's supervisor.json as it stood when this update was created (its committed state at update.json
    `created_utc`), else the file as it is now. A carry is a value taken from the base the update started from: when the base
    round later gets the same figure from the same rule on a later commit (INTC 11-24 DCAI reshape, commit c7820f6 on 12-16,
    after the 12-09 update began), the update did not carry it, and comparing against today's base read it as a carry
    (coordinator 2026-12-17, INTC 12-09 DCAI Q3 FY2027 9,189.1)."""
    import subprocess
    if created:
        try:
            top = _toplevel(os.path.dirname(path))
            rel = os.path.relpath(os.path.realpath(path), os.path.realpath(top)) if top else ''
            if rel and not rel.startswith('..'):
                rev = _rev_before(top, created)
                if rev:
                    k = (top, rev, rel)
                    if k not in _SHOWN:
                        r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', top, 'show', f'{rev}:{rel}'], capture_output=True, text=True, timeout=60)
                        _SHOWN[k] = r.stdout if r.returncode == 0 else None
                    if _SHOWN[k] is not None:
                        return (json.loads(_SHOWN[k]) or {}), f' (as of {created}, when this update began)'
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return (_j(path, {}) or {}), ''


# 2026-12-17 (nightly data commit hit the 15-minute check limit twice): base_as_of ran `git rev-list -1 --before=...` per round,
# twice per saved round (committed and staged copy), and each walk read every newer commit over the network mount (~15 s each).
# One walk per process now serves every cutoff; the answer is the same commit rev-list would print.
_TOP, _WALK, _SHOWN = {}, {}, {}


def _toplevel(d):
    import subprocess
    if d not in _TOP:
        _TOP[d] = subprocess.run(['git', '-c', 'safe.directory=*', '-C', d, 'rev-parse', '--show-toplevel'], capture_output=True, text=True, timeout=60).stdout.strip()
    return _TOP[d]


def _cutoff(created):
    """`created` as epoch seconds (UTC when it names no zone), else None (git then parses it itself)."""
    import datetime as dt
    try: t = dt.datetime.fromisoformat(str(created).strip().replace('Z', '+00:00'))
    except ValueError: return None
    if t.tzinfo is None: t = t.replace(tzinfo=dt.timezone.utc)
    return int(t.timestamp())


def _rev_before(top, created):
    """The commit `git rev-list -1 --before=created HEAD` prints: the first commit in rev-list's walk order whose committer
    time is at or before the cutoff. The walk (`rev-list --timestamp HEAD`, same order) is read once per repo and HEAD."""
    import subprocess
    c = _cutoff(created)
    if c is None:
        return subprocess.run(['git', '-c', 'safe.directory=*', '-C', top, 'rev-list', '-1', f'--before={created}', 'HEAD'], capture_output=True, text=True, timeout=60).stdout.strip()
    head = subprocess.run(['git', '-c', 'safe.directory=*', '-C', top, 'rev-parse', '--verify', 'HEAD'], capture_output=True, text=True, timeout=60).stdout.strip()
    if (top, head) not in _WALK:
        out = subprocess.run(['git', '-c', 'safe.directory=*', '-C', top, 'rev-list', '--timestamp', head], capture_output=True, text=True, timeout=600).stdout
        _WALK[(top, head)] = [(int(t), h) for t, h in (ln.split() for ln in out.splitlines() if ln.strip())]
    return next((h for t, h in _WALK[(top, head)] if t <= c), '')


def _bites(RI, line, lab, k, v0):
    """True when putting input k back to its reference value v0 at quarter lab (this set otherwise unchanged) moves the built
    line there: the input really feeds that quarter. A name in the formula can still leave a quarter untouched (CRDO 11-23 and
    12-01: hs_self_funded moved 0.73 -> 0.7334 and 0.731 -> 0.3544, the segment line stayed put because that quarter is pinned;
    halving the input left it at the same value), and an input that does not feed the quarter cannot have been re-solved to
    hold it. Unreadable: True (flag, as before)."""
    import copy
    try:
        import model_drivers as MD
        R2 = copy.deepcopy(RI); L = (R2.get('quarters') or {}).get('labels') or []; i = L.index(lab); hit = False
        ds = R2.get('drivers') or []
        for d in (ds.values() if isinstance(ds, dict) else ds):
            if isinstance(d, dict) and str(d.get('id')) == k and isinstance(d.get('quarters'), list): d['quarters'][i] = v0; hit = True
        cs = ((R2.get('driver_build') or {}).get('quarters') or {}).get('constants') or {}
        if not hit and isinstance(cs.get(k), list): cs[k][i] = v0; hit = True
        if not hit: return True
        def at(X):
            S_ = _lines(X, ((X.get('driver_build') or {}).get('quarters') or {})).get(line)
            return S_['values'][S_['labels'].index(lab)] if S_ and lab in S_['labels'] else None
        a, b = at(RI), at(R2)
        return a is None or b is None or not _same(a, b)
    except Exception:
        return True


def holds(S, T, R, RI=None):
    """carry-held and carry-base against each reference round. One hit per series and rule (the first quarter)."""
    out = []; seen = set(); QT = Quoting(T)
    for rlab, RS, RT in R:
        QR = held.get(('quoting', id(RT)), lambda: (RT, Quoting(RT)))[1]  # RT is kept beside it, so its id is not given to another list
        for name, x in S.items():
            r = RS.get(name)
            if not r: continue
            Lr = r['labels']; ra = r['actual']
            for i in range(x['actual'], len(x['values'])):
                lab = x['labels'][i]
                if lab not in Lr: continue
                j = Lr.index(lab)
                if j < ra: continue  # an actual in the reference: a carry from it is the forecast_lint checks' job
                v, v0 = x['values'][i], r['values'][j]
                if not _same(v, v0) or v == 0: continue
                if x['kind'] == 'line' and ('carry-held', name) not in seen and x.get('inputs'):
                    moved = []
                    for k in sorted(x['inputs']):
                        for nm in (f'driver {k}', f'constant {k}'):
                            a, b = S.get(nm), RS.get(nm)
                            if a and b and lab in a['labels'] and lab in b['labels']:
                                aa, bb = a['values'][a['labels'].index(lab)], b['values'][b['labels'].index(lab)]
                                if not _same(aa, bb) and (RI is None or _bites(RI, name, lab, k, bb)): moved.append(f'{k} {bb:.6g} -> {aa:.6g}')
                    if moved:
                        seen.add(('carry-held', name))
                        out.append(dict(rule='carry-held', key=f'carry-held:{name}:{lab}', where=name, value=f'{lab} {v:,.6g} = {rlab}',
                                        why=f'{lab} {name} stays exactly at its {rlab} value {v0:,.6g} while its inputs moved ({"; ".join(moved)}): the inputs '
                                            'were re-solved to hold an old number. Build the quarter from its economic drivers with their own sources, '
                                            'and let the line land where they put it (rules 7, 7; Kilian 2026-11-18)'))
                if ('carry-base', name) in seen: continue
                mine = {x_ for x_ in T if x_[0].startswith(name + ' ')}
                if mine and mine == {x_ for x_ in RT if x_[0].startswith(name + ' ')}: continue  # its own words stand as they were: a neighbour's note that quotes the figure gives it no new reason (AMZN advertising, 2026-12-22)
                was = [r_ for i in QR.hits(v) for r_ in reasons(QR.T[i][1], v)]
                if not was: continue  # the reference gave this figure no reason in words: nothing to compare
                cur = [(w, t, r_) for w, t in (QT.T[i] for i in QT.hits(v)) for r_ in reasons(t, v)]
                if not cur or any(max(_sim(r_, x) for x in was) >= SIMILAR for _, _, r_ in cur): continue  # the old reason still stands
                new = [(w, t) for w, t, _ in cur]
                if new:
                    seen.add(('carry-base', name)); w, t = new[0]
                    out.append(dict(rule='carry-base', key=f'carry-base:{name}:{lab}', where=name, value=f'{lab} {v:,.6g} = {rlab}', sentence=t[:400],
                                    why=f'{lab} {name} is unchanged from {rlab} ({v0:,.6g}) but the text that gives its reason changed ({w}): an unchanged '
                                        'number with a new justification is a carry until the new reason is shown to produce it. Rebuild the quarter '
                                        'from the evidence the new text names, or say plainly it is the old value and card it (rule 7; Kilian 2026-11-18)'))
    seg = {(h['rule'], h['value'].split(' ')[0] + ' ' + h['value'].split(' ')[1]) for h in out if h['where'].startswith('line ') and h['where'].count(' ') > 1}
    return [h for h in out if not (h['where'] in ('line revenue', 'line EBIT') and (h['rule'], ' '.join(h['value'].split(' ')[:2])) in seg)]  # the segment hit says it


def trace(D, s, RI=None, sup=None):
    """sup: the whole set RI belongs to, for a figure whose own calculation has to be asked (built)."""
    import forecast_lint as fl
    if RI is None:
        sp = _j(os.path.join(fl.RUNS, D, s, 'supervisor.json'), {}) or {}
        RI = (sp.get('model') or {}).get('reconciled_inputs'); sup = sp
    if not isinstance(RI, dict): return []
    S = series(RI)
    if not S: return []
    return [h for h in steps(S) if h['rule'] != 'carry-step' or not built(sup, h['where'], S[h['where']])] + holds(S, texts(RI), held.get(('refs', D, s), lambda: refs(D, s)), RI)


def snapshot(rd, n, RI, utc=''):
    """gate/values_rN.json: the series values and quoting text as gate round n saw them (a later round compares against it)."""
    gd = os.path.join(rd, 'gate'); os.makedirs(gd, exist_ok=True)
    S = series(RI) if isinstance(RI, dict) else {}
    json.dump(dict(round=n, utc=utc, series={k: dict(labels=v['labels'], values=v['values'], actual=v['actual'], kind=v['kind']) for k, v in S.items()},
                   texts=[list(t) for t in texts(RI)] if isinstance(RI, dict) else []), open(os.path.join(gd, f'values_r{n}.json'), 'w'))


if __name__ == '__main__':
    if len(sys.argv) < 3: print(__doc__); sys.exit(2)
    H = trace(sys.argv[1], sys.argv[2].upper())
    for h in H: print(f"[{h['rule']}] {h['where']}: {h['value']}\n   {h['why']}" + (f"\n   \"{h['sentence'][:220]}\"" if h.get('sentence') else '') + f"\n   key {h['key']}")
    print(f'{len(H)} hit(s)'); sys.exit(1 if H else 0)
