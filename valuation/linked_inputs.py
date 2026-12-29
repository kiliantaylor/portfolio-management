"""Every input tied to a changed one, listed before the change is first sized (2026-12-22, Credo: a peer multiple changed; the growth
factor, operating costs, cash balance and margins tied to it were found one at a time, each after another sizing and source re-check).

Whether an input B is tied to input A is read from what set B, never from a list kept by hand:
  code       code works B out from the engine lines A moves (growth factor in the exit multiples, derived and rule drivers), or A and B
             carry the same growth factor
  cash       A moves free cash flow, and B is the interest line's input, horizon net debt or the share count
  names      B's written working names A, or A's names B
  figure     B's written working shows a figure that only A has in this set
  evidence   one source figure set both, or both use one shared market figure
  line       B's written working shows a figure only an engine line has (revenue, EBIT, ...) and A moves that line (A is moved in the engine)
  formula    both are in the formula of one segment, and not in every segment's
  patch      an alternative of this set moves both
  before     both moved in one saved change of this name's rounds
  possible   B's working shows a figure only A or a line A moves has, but its sentence does not name it
  shared     another file or name holds the same figure (driver_models/shared/, shared_inputs.json, shared_markets.json)
A list, not a verdict: whoever makes the change reads each line and moves the input or knows why it stays. The kinds were scored
on the project's own saved changes: see adhoc/linked_inputs_1222/README.md for what they find and miss.

  python3 linked_inputs.py show D SYM INPUT [INPUT ...]   inputs tied to these (driver id, constant name, P/E, EV/FCF, net_debt_horizon ...)
  python3 linked_inputs.py inputs D SYM                   every input of the set by the name `show` takes
  python3 linked_inputs.py older D SYM                    inputs worked out from another one that was changed later

Runs by itself: judgment_check.py size prints the list and stops once, before the engine, when an alternative moves inputs
that were not sized together in the saved round and whose list was not printed yet; the same command then sizes. name_update.py fixcheck prints it for what a build moves.
When inputs last changed comes from git; what was read is kept in data/input_history.json (rebuilt when missing).
A thread's own script that values a changed set gets the list from the engine (at_engine), once a thread for the same change of the same saved round;
after that one line names the file that holds it.
Tests: test_linked_inputs.py"""
import contextlib, fastcopy, functools, hashlib, json, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
GIT = ['git', '-c', 'safe.directory=*', '-C', HERE]
CACHE = os.path.join(HERE, 'data', 'input_history.json')
LISTED = os.path.join(tempfile.gettempdir(), 'linked_inputs_listed.json')  # what the engine listed on this machine, which is one thread's: a later script of the thread is pointed to it
LISTS = os.path.join(os.path.dirname(HERE), 'usage', 'linked_lists')  # the lists themselves, whole
WORKING = ('agent_views', 'guidance_check', 'quarter_guidance_check')  # other people's views and guide comparisons: not how B was worked out
MULT, GROWTH = 'multiple ', 'growth term'


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def _ri(S): return ((S or {}).get('model') or {}).get('reconciled_inputs') or {}
def _q(R): return (R.get('driver_build') or {}).get('quarters') or {}
def _dicts(v): return [x for x in v or [] if isinstance(x, dict)]


def _growth(S):
    c = (S or {}).get('comps_summary'); g = c.get('growth_term') if isinstance(c, dict) else None
    return g if isinstance(g, dict) else None


def inputs(S):
    """{input: value} of a set: what a person or a build types and the engine reads."""
    R = _ri(S); o = {}
    for d in _dicts(R.get('drivers')): o[f"driver {d.get('id')}"] = d.get('quarters') or d.get('years')
    for k, v in (_q(R).get('constants') or {}).items(): o[f'constant {k}'] = v
    for i, h in enumerate(_dicts(R.get('horizon_multiples'))): o[f"{MULT}{h.get('metric')}#{i}"] = h.get('value')
    for k in ('balance', 'shares'):
        for a, v in (R.get(k) or {}).items():
            if isinstance(v, (int, float, list)) and not isinstance(v, bool): o[f'{k} {a}'] = v
    for i, h in enumerate(_dicts(R.get('adjustments'))): o[f"adjustment {h.get('name') or i}"] = h.get('value')
    if _growth(S): o[GROWTH] = _growth(S).get('factor')
    return o


MONEY = dict(revenue=r'\brevenues?\b|\bsales\b', ebitda=r'\bebitda\b', ebit=r'\b(?:ebit|operating (?:income|profit|margin))\b', eps=r'\beps\b|\bearnings per share\b', fcff=r'\bfree cash flow\b|\bfcf\b')
LINES = MONEY | dict(gross_profit=r'\bgross (?:profit|margin)\b', capex=r'\bcapex\b|\bcapital (?:expenditures?|spending)\b', da=r'\bd&a\b|\bdepreciation\b|\bamorti[sz]ation\b',
                     sbc=r'\bsbc\b|\b(?:stock|share)-based\b', dnwc=r'\bworking capital\b', nopat=r'\bnopat\b|\bafter[- ]tax (?:profit|operating)', tax=r'\btax', shares=r'\bshares\b|\bshare count\b',
                     returns=r'\bbuybacks?\b|\brepurchas|\bdividends?\b', other_income=r'\b(?:other|interest) income\b', nonop_after=r'\b(?:other|interest) income\b', adj_ebitda=r'\bebitda\b')  # how a sentence names each engine line; any other line by its own key
PLAIN = ('eps', 'tax')  # engine lines that are not in millions: 1.44M is not an EPS


def _words(t): return {w for w in re.findall(r'[a-z]{3,}', str(t).lower().replace('_', ' '))} - STOP
STOP = {'the', 'and', 'for', 'per', 'with', 'from', 'share', 'rate', 'year', 'years', 'quarter', 'fiscal', 'non', 'gaap', 'base', 'forecast', 'reported', 'usd', 'its', 'not', 'other', 'total', 'net', 'average', 'value'}  # words any sentence of a working can hold


def _text(x):
    out = []
    def walk(v, k=''):
        if isinstance(v, str):
            if k not in ('id', 'unit', 'basis', 'agg'): out.append(re.split(r'\|\|\s*PREVIOUS', v)[0])  # what replaced workings said is history
        elif isinstance(v, dict):
            for a, b in v.items():
                if a not in WORKING: walk(b, a)
        elif isinstance(v, list):
            for y in v: walk(y, k)
    walk(x); return ' \n '.join(out)


class _Texts(dict):
    """An option can move a field that is no typed input, such as shares.buyback: it has no working of its own."""
    def __missing__(self, k): return ''


def workings(S):
    """{input: the text that says how it was worked out}."""
    R = _ri(S); I = inputs(S); det = _dicts(R.get('inputs_detail')); T = {}
    note = _q(R).get('constants_note'); note = note if isinstance(note, dict) else {}
    rows = lambda f: ' \n '.join(_text(r) for r in det if f(str(r.get('input'))))
    for d in _dicts(R.get('drivers')): T[f"driver {d.get('id')}"] = _text(d) + ' \n ' + rows(lambda n: n == f"driver:{d.get('id')}")
    for k in _q(R).get('constants') or {}: T[f'constant {k}'] = _text(note.get(k))
    for i, h in enumerate(_dicts(R.get('horizon_multiples'))): T[f"{MULT}{h.get('metric')}#{i}"] = _text(h)
    for k in ('balance', 'shares'):
        for a in R.get(k) or {}: T[f'{k} {a}'] = rows(lambda n: n.startswith(f'{k}.{a}')) + ' \n ' + _text((R[k] or {}).get(f'{a}_note'))
    for i, h in enumerate(_dicts(R.get('adjustments'))): T[f"adjustment {h.get('name') or i}"] = _text(h)
    if _growth(S): T[GROWTH] = _text(_growth(S))
    return {k: T.get(k, '') for k in I}


def of_path(S, path):
    """The input a patch path moves, or None (a weight, a scenario, a rule)."""
    R = _ri(S)
    for pat, f in ((r'drivers\[id=([^\]]+)\]', lambda m: f'driver {m[1]}'), (r'driver_build\.quarters\.constants\.(\w+)', lambda m: f'constant {m[1]}'),
                   (r'(balance|shares)\.(\w+)', lambda m: f'{m[1]} {m[2]}')):
        m = re.match(pat, path)
        if m: return f(m)
    m = re.match(r'(horizon_multiples|adjustments)\[(-?\d+|\w+=[^\]]+)\]\.value', path)
    if not m: return None
    L = _dicts(R.get(m[1])); k, _, v = m[2].partition('=')
    i = next((j for j, h in enumerate(L) if str(h.get(k)) == v), None) if v else int(k) % len(L) if L else None
    if i is None: return None
    return f"{MULT}{L[i].get('metric')}#{i}" if m[1] == 'horizon_multiples' else f"adjustment {L[i].get('name') or i}"


def _lines(R, as_of):
    """{engine line: {period: value}} before valuation, and {line} the target is worked out from."""
    import model_engine
    was, _ENGINE['busy'] = _ENGINE['busy'], True  # this file's own runs of the engine ask for no list
    try: v = model_engine.value(dict(fastcopy.dup(R), _allow_long=True), as_of)
    finally: _ENGINE['busy'] = was
    o = {}
    for x in (v.get('quarters') or []) + (v.get('rows') or []):
        for k, y in x.items():
            if isinstance(y, (int, float)) and not isinstance(y, bool): o.setdefault(k, {})[x['label']] = y
            elif k == 'segments':
                for s, z in y.items():
                    for a, b in z.items():
                        if isinstance(b, (int, float)): o.setdefault(f'{s} {a}', {})[x['label']] = b
    return o


def _moved(S, name):
    """The set with one input's forecast values moved, or None when the engine lines cannot depend on it (a multiple, an adjustment)."""
    kind, _, k = name.partition(' '); R = fastcopy.dup(_ri(S)); n = int((R.get('quarters') or {}).get('actual', 4))
    f = 1.01  # source: any move shows which lines depend on the input; only whether a line changes is read, never by how much
    def s(v, yearly=False):
        if isinstance(v, list): return [(a * f or .01) if isinstance(a, (int, float)) and (yearly or i >= n) else a for i, a in enumerate(v)]  # a zero is switched on
        return (v * f or .01) if isinstance(v, (int, float)) else v
    if kind == 'driver':
        for d in R['drivers']:
            if str(d.get('id')) == k: c = 'quarters' if d.get('quarters') else 'years'; d[c] = s(d[c], c == 'years')
    elif kind == 'constant': _q(R)['constants'][k] = s(_q(R)['constants'][k], len(_q(R)['constants'][k] or []) <= n if isinstance(_q(R)['constants'][k], list) else False)
    elif kind in ('balance', 'shares'): R[kind][k] = s(R[kind][k])
    else: return None
    return R


class Set:
    """One set read once: inputs, workings, engine lines, who owns each figure shown."""
    def __init__(self, S, as_of, sym=None, past=()):
        self.S, self.as_of, self.sym, self.past, self.problems = S, as_of, sym, list(past), []
        self.I, self.T = inputs(S), _Texts(workings(S))
        try: self.B = _lines(_ri(S), as_of)
        except (Exception, SystemExit) as e: self.B = {}; self.problems.append(f'the engine did not run on this set ({type(e).__name__}: {str(e)[:200]}): ties through its lines and through cash are missing from the list')
        ok = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and x
        self.have = [(k, x) for k, v in self.I.items() for x in (v if isinstance(v, list) else [v]) if ok(x)]
        self.cells = [((l, q), x) for l, z in self.B.items() for q, x in z.items() if ok(x)]  # one engine line in one period
        self.memo, self.read, self.prints = {}, {}, {}
        self.lines = {}
        R = _ri(S)
        note = _q(R).get('constants_note'); note = note if isinstance(note, dict) else {}
        about = {f"driver {d.get('id')}": d for d in _dicts(R.get('drivers'))} | {f'constant {k}': v for k, v in note.items() if isinstance(v, dict)}
        self.unit = {k: str(v.get('unit') or '') for k, v in about.items()}
        self.words = {k: _words(f"{k.partition(' ')[2]} {about.get(k, {}).get('label') or ''}") for k in self.I}
        unit = lambda k: self.unit.get(f'driver {k}') or self.unit.get(f'constant {k}') or ''
        self.interest = {k for k in re.findall(r'[A-Za-z_]\w*', str(_q(R).get('other_income') or '')) if '$' in unit(k) or not unit(k)}  # the money in it, not its rate
        self.expense = {k for k in re.findall(r'[A-Za-z_]\w*', str(_q(R).get('interest') or '')) if '$' in unit(k) or not unit(k)} - self.interest
        n = int((R.get('quarters') or {}).get('actual', 4)); done = set(((R.get('quarters') or {}).get('labels') or [])[:n]) | {(R.get('base') or {}).get('label')}
        seg = [' '.join(str(e) for e in v.values() if isinstance(e, str)) for v in (_q(R).get('segments') or {}).values() if isinstance(v, dict)]
        use = [{k for k in self.I if k.startswith(('driver', 'constant')) and re.search(r'(?<!\w)' + re.escape(k.partition(' ')[2]) + r'(?!\w)', e)} for e in seg]
        self.formulas = [u - set.intersection(*use) for u in use] if len(use) > 1 else use  # what every segment uses (total opex, a haircut) ties no one pair
        self.buys = any(x for q, x in self.B.get('returns', {}).items() if q not in done)  # cash goes back to holders in a forecast period
        alts = [a for it in _dicts(S.get('judgment_alternatives')) for k in ('alternatives', 'rejected_alternatives') for a in _dicts(it.get(k))]
        self.patches = [{of_path(S, str(p.get('path'))) for p in _dicts(a.get('patch'))} - {None} for a in alts]
        self.coded, self.computed = {}, None
        self.scaled = {k for k in self.I if k.startswith(MULT)} if GROWTH in self.I else set()

        self.markets = [{k for k in self.I if k.partition(' ')[2] in [c.get('row')] + (c.get('uses') or [])} for m in ((_j(os.path.join(HERE, 'driver_models', 'shared_markets.json')) or {}).get('markets') or {}).values() for c in [(m.get('consumers') or {}).get(sym) or {}]]
        self.traced = [{f'driver {i}' for i, why in (t.get('drivers') or {}).items() if str(why).lower().startswith('changed')} for t in _dicts(S.get('source_trace')) if isinstance(t.get('drivers'), dict)]

    def _fits(self, a, tok):
        """The figure's own unit can be input a's: a percent is no dollar amount, dollars are no ratio."""
        u = self.unit.get(a, '')
        return not (tok['pct'] and '$' in u) and not ('$' in tok['text'] and u and '$' not in u)

    def shown(self, b):
        """{owner: [(figure, sure)]}: the inputs and engine lines (in the periods) of this set that a figure of b's working prints as. sure: the
        figure's sentence names that owner, and no other owner of the same figure as well. Several owners and none of them named: the figure
        tells nothing. Also fills self.cited[b]."""
        if b in self.read: return self.read[b]
        import pregate_diff as P
        t = self.T[b]; o_ = self.read[b] = {}; self.cited = getattr(self, 'cited', {}); self.cited[b] = set()
        for tok in P.tokens(t):
            if tok.get('bare') or t[tok['start'] + len(tok['text']):][:1].isalpha(): continue  # a bare whole number identifies nothing; 1.6T is a product
            i, j = P._sentence(t, tok['start']); sen = t[i:j]
            self.cited[b] |= {(tok['text'], n) for n in re.findall(r'\bsrc\s?(\d+)', sen)}
            key = (tok['text'], tok.get('hdr'))
            if key not in self.memo:
                o = {k for k in self._print_as(P, tok, 'have') if self._fits(k, tok)}
                if not tok['pct']: o |= {k for k in self._print_as(P, tok, 'cells') if k[0] not in PLAIN or not tok['unit']}
                self.memo[key] = sorted(o, key=str)  # one order, so that the same change gives the same text
            for w, sure in self._owners(self.memo[key], sen, b):
                L = o_.setdefault(w, [])
                if (tok['text'], sure) not in L: L.append((tok['text'], sure))
        return o_

    def _print_as(self, P, tok, which):
        """Owners of the figures in self.have or self.cells that print as the token (pregate_diff._shows). Each figure is printed once per scale and
        number of decimals and looked up, not compared with every token again: that was 1.3 of the 2 million calls a list took."""
        out = []
        for s in P._scales(tok):
            at = (which, s, tok['d'])
            if at not in self.prints:
                m = self.prints[at] = {}
                for k, x in getattr(self, which): m.setdefault(P.same.printed(x * s, tok['d']), []).append(k)
            out += self.prints[at].get(P.same.printed(tok['v'], tok['d']), [])
        return out

    def _named(self, w, sen):
        """How many words of the sentence name the owner w."""
        if isinstance(w, str): return len(_words(sen) & self.words[w])
        k = w[0].split()[-1]; n = bool(re.search(LINES.get(k) or r'\b' + re.escape(k).replace('_', '[ _]') + r'\b', sen, re.I))
        return n and 1 + len(_words(sen) & _words(' '.join(w[0].split()[:-1])))  # a segment's line: its segment counts too

    def _owners(self, o, sen, b):
        """[(owner, sure)] of the candidates o. An input and the line it feeds unchanged are one owner, and so is one line in several periods:
        they are put together before owners are counted. One owner no word names is possible; of several, only those named are."""
        I = [w for w in o if isinstance(w, str)]; G = {}
        for w in o:
            fed = [a for a in I if w in self.moves(a)] if isinstance(w, tuple) else []
            G.setdefault(w if isinstance(w, str) else fed[0] if len(fed) == 1 else w[0], []).append(w)
        n = {g: max(int(self._named(w, sen)) for w in ws) for g, ws in G.items()}
        n = {g: c for g, c in n.items() if g != b and (c or len(G) == 1)}  # b's own figure under another owner's name was set to it
        top = [g for g, c in n.items() if c and c == max(n.values())]
        return [(w, top == [g]) for g in n for w in G[g]]

    def _code_values(self, R):
        """{input: value} of the inputs code computes, run on R: rule drivers and the set's own derived_lines record."""
        import derived_lines, rule_drivers
        R = fastcopy.dup(R); o = {}
        try: ids = list(rule_drivers.apply(R))
        except (Exception, SystemExit) as e: ids = []; self.problems.append(f'the rule drivers did not run ({str(e)[:160]}): ties through them are missing')
        for d in _dicts(R.get('drivers')):
            if d.get('id') in ids: o[f"driver {d['id']}"] = d.get('quarters') or d.get('years')
        F = derived_lines.followed(R)
        if F:
            S = dict(self.S, model=dict(self.S['model'], reconciled_inputs=R))
            try: derived_lines.sync(S, False); I = inputs(S); o.update({b: v for b, v in I.items() if any(b == k or k.startswith('adjustment') and b.startswith(k) for k in F)})
            except (Exception, SystemExit) as e: self.problems.append(f'inputs worked out from other lines did not run ({str(e)[:160]}): ties through them are missing')
        return o

    def computes(self, a):
        """Inputs whose code gives another value once a is moved."""
        if self.computed is None: self.computed = self._code_values(_ri(self.S))
        if a not in self.coded:
            R = _moved(self.S, a) if self.computed else None; N = self._code_values(R) if R is not None else {}
            self.coded[a] = {b for b, v in N.items() if v != self.computed.get(b)}
        return self.coded[a]

    def moves(self, a):
        """{(engine line, period)} input a moves."""
        if a not in self.lines:
            self.lines[a] = set(); R = _moved(self.S, a) if self.B else None
            if R is not None:
                try: C = _lines(R, self.as_of); self.lines[a] = {(l, q) for l, z in self.B.items() for q, x in z.items() if x != C.get(l, {}).get(q)}
                except (Exception, SystemExit) as e: self.problems.append(f'{a} could not be moved in the engine ({str(e)[:120]}): ties through the lines it moves are missing')
        return self.lines[a]

    def names(self, b, a):
        k = a.partition(' ')[2] if a.startswith(('driver', 'constant')) else a.replace(' ', '.') if a.startswith(('balance', 'shares')) else ''  # 'cash' alone is a word
        return bool(k) and re.search(r'(?<!\w)' + re.escape(k) + r'(?!\w)', self.T[b]) is not None

    def on(self, b, a):
        """Why b was worked out from a: [(kind, words)]."""
        w = []; mc = self.moves(a); ml = {l for l, _ in mc}
        if 'nopat' in ml and b == GROWTH: w.append(('code', 'code works it out from the profit path (exit_growth.py)'))
        if 'nopat' in ml and b in self.scaled: w.append(('code', 'carries the growth factor, which code works out from the profit path'))
        if a == GROWTH and b in self.scaled: w.append(('code', 'carries the growth factor'))
        if b in self.computes(a): w.append(('code', 'code works it out from it'))
        if 'fcff' in ml:
            k = b.partition(' ')[2]
            if b.startswith(('driver', 'constant')) and k in self.interest: w.append(('cash', 'interest income follows the cash balance'))
            elif b.startswith(('driver', 'constant')) and k in self.expense: w.append(('cash', 'interest expense follows the debt, which cash pays down or new borrowing raises'))
            elif b == 'balance net_debt_horizon' or self.buys and b in ('shares annual_change', 'shares horizon') and re.search(r'buyback|repurchas', self.T[b], re.I): w.append(('cash', 'follows the cash the business makes'))
        if self.names(b, a): w.append(('names', 'its working names it'))
        if b.startswith('adjustment') and ml:
            t = sorted({m[0].lower() for l, r_ in MONEY.items() if l in ml for m in re.finditer(r_, self.T[b], re.I)})
            if t: w.append(('line', f"typed adjustment worked out from {', '.join(t)}, which it moves"))
        own = self.shown(b); f = own.get(a, []); l = [(t, k, ok) for k, v in own.items() if isinstance(k, tuple) and k in mc for t, ok in v]
        if any(ok for _, ok in f): w.append(('figure', 'its working shows ' + ', '.join(t for t, ok in f if ok)))
        if any(ok for _, _, ok in l): w.append(('line', 'its working shows ' + ', '.join(f'{t} ({k[0]} {k[1]})' for t, k, ok in l if ok)))
        if not w and (f or l): w.append(('possible', 'shows ' + ', '.join([t for t, _ in f] + [f'{t} ({k[0]} {k[1]})' for t, k, _ in l])))
        return w

    def tied(self, changed):
        """{input: {changed input: [(kind, words)]}} for every input tied to one of `changed` and not itself in it."""
        out = {}
        for a in changed:
            for b in self.I:
                if b in changed: continue
                w = self.on(b, a)
                if self.names(a, b): w.append(('names', f'the working of {a} names it'))
                if a in self.scaled and (b in self.scaled or b == GROWTH): w.append(('code', 'both carry the growth factor'))
                if any({a, b} <= u for u in self.formulas): w.append(('formula', 'in the formula of the same segment'))
                if any({a, b} <= t for t in self.traced): w.append(('evidence', 'one source figure changed both (source_trace)'))
                self.shown(a); self.shown(b); c = sorted(self.cited[a] & self.cited[b])
                if c: w.append(('evidence', 'both rest on ' + ', '.join(f"{t} [src {', '.join(n for u, n in c if u == t)}]" for t in dict.fromkeys(t for t, _ in c))))
                if any({a, b} <= m for m in self.markets): w.append(('evidence', 'both use one shared market figure'))
                if any({a, b} <= p for p in self.patches): w.append(('patch', 'an alternative of the set moves both'))
                n = sum(1 for p in self.past if a in p and b in p)
                if n: w.append(('before', f"moved together in {n} saved change{'s' if n > 1 else ''}"))
                if w: out.setdefault(b, {})[a] = w
        return out


# ---- when each input last changed, and what moved with it ----
def _git(*a, **k): return subprocess.run(GIT + list(a), capture_output=True, check=True, **k).stdout


def _load():
    c = _j(CACHE) or {}
    return c if c.get('v') == 2 else dict(v=2, head=None, names={})


def _blobs(want):
    """(blob id, bytes) one at a time, so a first read of every saved set does not sit in memory."""
    p = subprocess.Popen(GIT + ['cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    for b in want:
        p.stdin.write(f'{b}\n'.encode()); p.stdin.flush(); n = int(p.stdout.readline().split()[2]); yield p.stdout.read(n); p.stdout.read(1)
    p.stdin.close(); p.wait()


@functools.lru_cache(None)
def _figures(t):
    """A mark that changes when the figures or numbered sources of a working change; new wording around the same ones is no re-working."""
    import pregate_diff as P
    return hashlib.md5(repr(sorted({k['text'] for k in P.tokens(t)} | set(re.findall(r'\bsrc\s?\d+', t)))).encode()).hexdigest()[:12]


def refresh():
    """Every name's saved input changes, brought up to the newest commit. Only commits since the last read are opened."""
    c = _load(); head = _git('rev-parse', 'HEAD').decode().strip()
    if c['head'] == head: return c
    if c['head'] and subprocess.run(GIT + ['merge-base', '--is-ancestor', c['head'], head], capture_output=True).returncode: c = dict(v=2, head=None, names={})
    new = _git('log', '--raw', '--no-abbrev', '--no-renames', '--reverse', '--format=C %cI', (c['head'] + '..' if c['head'] else '') + head, '--', './runs/*/supervisor.json').decode()
    todo = []; t = None
    for l in new.splitlines():
        if l.startswith('C '): t = l[2:]
        elif l.startswith(':'):
            meta, p = l.split('\t'); m = re.search(r'/runs/([^/]+)/([^/]+)/supervisor\.json$', p); blob = meta.split()[-2]
            if m and blob.strip('0'): todo.append((t, m[1], m[2], blob))  # an all-zero blob is a deletion
    for (t, U, sym, blob), raw in zip(todo, _blobs([x[3] for x in todo])):
        try: S = json.loads(raw); I = inputs(S)
        except ValueError: continue  # a copy that is not a set
        W = {k: _figures(v) for k, v in workings(S).items()} if I else {}
        n = c['names'].setdefault(sym, dict(rounds={}, written={}, changes=[]))
        b_ = (_j(os.path.join(RUNS, U, sym, 'update.json')) or {}).get('base'); was = n['rounds'].get(U) or n['rounds'].get(b_)  # a new round starts as a copy of its base round
        w0 = n['written'].get(U) or n['written'].get(b_) or {}
        n['written'][U] = {k: w0[k] if k in w0 and w0[k][0] == W[k] and was and was.get(k) == I[k] else [W[k], t, blob] for k in I}  # the save that last set b's value or its working
        if was:
            ch = [k for k in I if k in was and was[k] != I[k]]
            if ch: n['changes'].append(dict(round=U, time=t, inputs=ch, start=U not in n['rounds']))  # a round's first save rolls every reported quarter
        if I: n['rounds'][U] = I
    c['head'] = head; q = f'{CACHE}.{os.getpid()}'; json.dump(c, open(q, 'w')); os.replace(q, CACHE); return c


def history(sym):
    """[{round, time, inputs}] of this name's saved input changes, oldest first."""
    return (refresh()['names'].get(sym) or {}).get('changes') or []


def older(X, saves):
    """[(b, when b was last set, {a: words})]: b's value or working was last written in a save where a had another value than now, and in that
    save b was worked out from a. Read on that save, so a figure b still quotes is found where it was true. Multiples are left out: code
    re-marks them at every close."""
    by = {}
    for b, (_, t, blob) in saves.items():
        if b in X.I and not b.startswith(MULT): by.setdefault((t, blob), []).append(b)
    X.computes(next(iter(X.I), '')); right = {b for b, v in X.computed.items() if v == X.I.get(b)}  # code gives the stored value today: not behind
    out = []; blobs = list(dict.fromkeys(k[1] for k in by)); got = dict(zip(blobs, _blobs(blobs)))
    for (t, blob), bs in sorted(by.items()):
        S = json.loads(got[blob]); I = inputs(S); diff = [a for a in X.I if a in I and I[a] != X.I[a] and not a.startswith(MULT)]
        if not diff: continue
        Y = Set(S, S.get('as_of') or X.as_of, X.sym); X.problems += [f'{p} (save of {t[:10]})' for p in Y.problems]
        for b in bs:
            if I[b] != X.I[b] or b in right: continue  # being changed now, or right as it stands
            L = {}
            for a in diff:
                w = Y.on(b, a) if a != b else []
                if w and Y.names(b, a) and Y.names(a, b): w = [(k, x + ', and is named by it' if x == 'its working names it' else x) for k, x in w]
                if w: L[a] = [(k, 'possible: ' + x if k == 'possible' else x) for k, x in w]
            if L: out.append((b, t, L))
    return out


# ---- the list ----
@contextlib.contextmanager
def _aside():
    """`@_aside()` above a function: it runs as it does without keep.py. In a script started through once.py keep.py looks at and saves each of the
    thousands of quick steps a list is made of, which made 2 s of work over 100 s (2026-12-28); the list is what counts, and at_engine saves it whole."""
    K = sys.modules.get('keep')
    with K.aside() if K else contextlib.nullcontext(): yield


@_aside()
def _open(D, sym, S=None):
    S = S or _j(os.path.join(RUNS, D, sym, 'supervisor.json'))
    if not _ri(S): sys.exit(f'{sym} {D}: no model set in {RUNS}/{D}/{sym}/supervisor.json')
    prob = []
    try: H = history(sym)
    except (subprocess.CalledProcessError, OSError, ValueError) as e: H = []; prob.append(f'git history was not read ({str(e)[:160]}): what moved together before, and what is older, are missing from the list')
    X = Set(S, S.get('as_of') or D, sym, [set(h['inputs']) for h in H if not h['start'] and not all(k.startswith((MULT, 'adjustment')) for k in h['inputs'])])  # not the nightly re-mark
    X.problems += prob; W = (_load()['names'].get(sym) or {}).get('written') or {}
    X.saves = W.get(D) or W.get((_j(os.path.join(RUNS, D, sym, 'update.json')) or {}).get('base')) or {}
    if not X.saves: X.problems.append(f'neither {D} nor its base round is saved in git yet: which inputs are already behind is not known')
    return X


def shared(sym, a):
    """Other places that hold input a."""
    k = a.partition(' ')[2]; M = os.path.join(HERE, 'driver_models'); out = []
    for e in (__import__('shared_json').load(os.path.join(M, 'shared_inputs.json')).get('entries') or {}).values():
        c = e.get('consumers') or {}
        if e.get('owner') == sym and e.get('row') == k: out.append(f"{', '.join(c)} take it from this set (shared_inputs.json)")
        elif k in str((c.get(sym) or {}).get('rows')): out.append(f"built on {e.get('owner')}'s {e.get('row')} (shared_inputs.json)")
        if sym in (e.get('tied') or {}).values() and k.startswith('capex'): out.append(f"part of {e.get('owner')}'s {e.get('row')} (shared_inputs.json)")
    for e in ((_j(os.path.join(M, 'shared_markets.json')) or {}).get('markets') or {}).values():
        s = (e.get('consumers') or {}).get(sym) or {}
        if k == s.get('row') or k in (s.get('uses') or []): out.append(f"on the shared figure for {str(e.get('label')).split(' (')[0]}, also used by {', '.join(x for x in e['consumers'] if x != sym)} (shared_markets.json)")
    f = _j(os.path.join(M, 'shared', f'{k}.json'))
    if f and sym in (f.get('names') or []): out.append(f'values come from driver_models/shared/{k}.json')
    if k == 'hs_self_funded' and sym in ((_j(os.path.join(M, 'shared', 'dc_mor.json')) or {}).get('name_overrides') or {}): out.append('also held in driver_models/shared/dc_mor.json (self_funded)')
    return out


ORDER = ('code', 'cash', 'names', 'formula', 'figure', 'evidence', 'patch', 'before', 'line', 'possible')


@_aside()
def report(X, changed, moved=()):
    """moved: every input the change moves already, when that is more than `changed`."""
    T = {b: w for b, w in X.tied(changed).items() if b not in moved}; P = {b: w for b, w in T.items() if {k for v in w.values() for k, _ in v} == {'possible'}}; T = {b: w for b, w in T.items() if b not in P}
    L = [f"Changing {', '.join(changed)}. {len(T)} other input{'s are' if len(T) != 1 else ' is'} tied to it; move each one or know why it stays, then size:"]
    rank = lambda b: min(ORDER.index(k) for w in T[b].values() for k, _ in w)
    for b in sorted(T, key=lambda b: (rank(b), b)):
        ws = {}
        for a, w in T[b].items():
            for _, s in w: ws.setdefault(s, []).append(a)
        L.append(f'  {b}: ' + '; '.join(s + (f" [{', '.join(a)}]" if len(changed) > 1 else '') for s, a in ws.items()))
    if P: L.append('  Possible, the text does not say: ' + '; '.join(f"{b} {next(iter(w.values()))[0][1]}" for b, w in sorted(P.items())))
    for a in changed:
        for s in shared(X.sym, a): L.append(f'  outside this set, {a}: {s}')
    O = [o for o in older(X, X.saves) if o[0] not in moved]
    if O:
        L.append('Already behind: worked out from an input that has another value now (re-work it in the same build, or know why it stands; multiples are not checked here, the nightly re-marks them):')
        for b, t, W in O:
            ws = {}
            for a, w in W.items(): ws.setdefault(w[0][1], []).append(a)
            L.append(f"  {b}, last set {t[:10]}: " + '; '.join(f"{', '.join(a)} ({k})" for k, a in ws.items()))
    return L + [f'NOT COMPLETE: {p}' for p in dict.fromkeys(X.problems)]


def resolve(S, words):
    """Input names from what was typed: a full name, or the part after its kind; one word must mean one input."""
    I = inputs(S); out = []
    for w in words:
        hit = [k for k in I if k.lower() == w.lower()] or [k for k in I if re.sub(r'#\d+$', '', k.partition(' ')[2]).lower() == w.lower()]
        if len(hit) != 1: sys.exit(f"'{w}' is {'more than one input: ' + ', '.join(hit) if hit else 'not an input of this set'}. Inputs: {', '.join(I)}")
        out += hit
    return list(dict.fromkeys(out))


def moves(S0, S1):
    """(inputs of S0 that S1 changes or drops, inputs S1 adds)."""
    a, b = inputs(S0), inputs(S1); return [k for k in a if k not in b or a[k] != b[k]], [k for k in b if k not in a]


@_aside()
def lists(D, sym, S0, S1, only=None, kept=None):
    """The list for everything S1 changes, drops or adds against S0. What exists is read on S0, where its ties still show; what is new on S1.
    only: list the ties of these, the rest having been listed. kept: a dict that holds the set read from S0 between calls; what is already
    behind in it is said once."""
    ch, new = moves(S0, S1); L = []; pick = lambda v: [k for k in v if only is None or k in only]
    if pick(ch):
        if kept is None or 'X' not in kept: X = _open(D, sym, S0)
        else: X = kept['X']; X.saves = {}
        if kept is not None: kept['X'] = X
        L += report(X, pick(ch), ch + new)
    if pick(new):
        X = _open(D, sym, S1); X.saves = X.saves if not pick(ch) else {}; L += ['New in this set:'] + report(X, pick(new), ch + new)
    return L


def for_build(D, sym, S0, S1):
    """The list for what a build moves, against the set as it was before the build."""
    return lists(D, sym, S0, S1)


def _combos(S, D, sym, alts):
    """[(sorted inputs the alternative's patch moves on S, alternative)]; a patch that does not apply is left out: the sizing itself says so."""
    import judgment_check
    out = []
    for a in alts:
        T = fastcopy.dup(S)
        try: judgment_check.apply_patches(_ri(T), fastcopy.dup(_dicts(a.get('patch'))))
        except Exception: continue
        m = sorted(sum(moves(S, T), []))
        if m: out.append((m, a, T))
    return out


def _alts(S, sym):
    import judgment_check
    minor = judgment_check.minor_drivers(sym)  # never sized
    return [a for it in _dicts(S.get('judgment_alternatives')) if str(it.get('item')) not in minor for k in ('alternatives', 'rejected_alternatives') for a in _dicts(it.get(k))]


@_aside()  # what it lists depends on what it noted as listed before: never loaded from an earlier run
def before_sizing(D, sym, S, patch=None):
    """Lines to print instead of sizing, or []: an alternative (or the candidate `patch`) moves inputs that together were neither sized in the
    round's saved copy nor listed before. What it moves decides, not its `sized` mark: a sized one edited to move one more input is new."""
    import pick_write
    rec = os.path.join(RUNS, D, sym, 'gate', 'linked_inputs.json'); seen = _j(rec) or []; new = []
    C = [c for c in _combos(S, D, sym, [dict(patch=patch)] if patch is not None else _alts(S, sym)) if c[0] not in seen]
    if not C: return []
    try: old = json.loads(_git('show', f'HEAD:./runs/{D}/{sym}/supervisor.json'))
    except (Exception, SystemExit): old = {}  # a round not saved yet: nothing of it was sized before
    done = [m for m, _, _ in _combos(old, D, sym, [a for a in _alts(old, sym) if a.get('sized')])] if old else []
    for m, a, T in C:
        if m in done or m in [k for k, _ in new]: continue
        try: T = pick_write.sized(S, D, sym, a)[0]  # what the sizing values: inputs it moves along by itself are not listed as left behind
        except Exception: pass  # the sizing says why; the list is made from the patch as typed
        new.append((m, T))
    if not new: return []
    L = []
    for m, T in new: L += lists(D, sym, S, T, only=m)
    os.makedirs(os.path.dirname(rec), exist_ok=True); json.dump(seen + [k for k, _ in new], open(rec, 'w'), indent=1)
    return L


def stop_once(D, sym, patch=None):
    """judgment_check.py size and screen from the command line. A build inside `fix` never stops here: fixcheck prints its list. A list that
    cannot be made says so and lets the sizing go on."""
    S = _j(os.path.join(RUNS, D, sym, 'supervisor.json'))
    if not S or os.environ.get('SCOPED_FINISH_ROUND') == f'{D}/{sym}': return
    try: L = before_sizing(D, sym, S, patch)
    except (Exception, SystemExit) as e: print(f'inputs tied to the change NOT LISTED ({type(e).__name__}: {str(e)[:200]}); sizing goes on', file=sys.stderr); return
    if not L: return
    p = os.path.join(RUNS, D, sym, 'gate', 'linked_inputs.txt'); open(p, 'w').write('\n'.join(L) + '\n')  # a caller may show only the end of this output (after_fix.py)
    sys.exit('\n'.join(L) + f'\nNOT SIZED YET: check the inputs above and move those the change makes wrong, then run the same command again; it sizes then. The whole list ({len(L)} lines): {p}')


_ENGINE = dict(on=None, listed={}, busy=False)
def _read(): """Its attribute `d` holds what at_engine has read: big, and no part of what a valuation depends on, so not a global that keep.py would copy into every saved target."""
_read.d = {}


def _round_of(I, names, path):
    """(name, round, its inputs) the valued set I came from. A saved round it equals on every input is that round, unchanged. Else the round
    whose folder the script sits in, else the saved round that holds most of its inputs at the same value (newest first); either must hold
    one of its drivers or constants. An input added, dropped or renamed does not hide it."""
    R = {(s, D): {k: v for k, v in J.items() if k != GROWTH} for s, x in names.items() for D, J in x['rounds'].items()}
    eq = [k for k, J in R.items() if J == I]
    if eq: return (*eq[0], R[eq[0]])
    n = {k: sum(1 for a, v in I.items() if a in J and J[a] == v) for k, J in R.items() if any(a.startswith(('driver', 'constant')) and a in J and J[a] == v for a, v in I.items())}
    if not n: return None
    k = path if path in n else max(n, key=lambda k: (n[k], k[1], k[0]))
    return (*k, R[k])


OWN = ('scoring', 'driver_sensitivity', 'assumption_grades')  # programs that value every model at trial inputs: they made lists nobody read, 3 of the nightly's 5 min of sens.py (2026-12-24)


def _before(key, saved, mine):
    """{input: file} of the inputs of `mine` whose ties an earlier script of this thread was shown on this saved round. A list leaves out what moved
    along with the input, so it stands only while all of that moves here too."""
    r = (_j(LISTED) or {}).get(key) or {}
    return {a: x['file'] for x in (r.get('lists') or [] if r.get('saved') == saved else []) if set(x['moved']) <= mine and os.path.exists(x['file']) for a in x['inputs'] if a in mine}


def _keep_list(key, saved, inputs_, moved, text):
    os.makedirs(LISTS, exist_ok=True); p = os.path.join(LISTS, f"{key.replace(' ', '_')}_{hashlib.md5(text.encode()).hexdigest()[:12]}.txt")
    if not os.path.exists(p): open(p, 'w').write(text + '\n')
    A = _j(LISTED) or {}; r = A.get(key) or {}
    if r.get('saved') != saved: r = dict(saved=saved, lists=[])
    r['lists'].append(dict(inputs=sorted(inputs_), moved=sorted(moved), file=p)); A[key] = r
    q = f'{LISTED}.{os.getpid()}'; json.dump(A, open(q, 'w')); os.replace(q, LISTED)


@_aside()
def at_engine(mi):
    """Called by model_engine.value: a script of a thread's own (a round's build, a study, a typed snippet) that values a changed set gets the
    list before its first valuation, and again for each input it changes after that. Prints, never stops. The project's own programs
    (valuation/*.py, routines/, OWN) are left out: the ones that size a change print the list themselves."""
    E, G = _ENGINE, _read.d
    if E['busy'] or E['on'] is False: return
    if E['on'] is None:
        f = os.path.abspath(getattr(sys.modules.get('__main__'), '__file__', None) or '/').replace('/mnt/attach/project-files', '/mnt/project-files')
        E['on'] = os.path.dirname(f) not in (HERE, *(os.path.join(HERE, d) for d in OWN)) and not f.startswith(os.path.join(os.path.dirname(HERE), 'routines') + os.sep) and not os.path.basename(f).startswith('test_')
        if not E['on']: return
        m = re.match(re.escape(RUNS) + r'/([\d-]+)/(\w+)/', f); G['path'] = (m[2], m[1]) if m else None
    E['busy'] = True
    try:
        if 'names' not in G: G['names'] = refresh()['names']  # once a run: a later commit of the round is what the set is compared with
        I = inputs(dict(model=dict(reconciled_inputs=mi))); at = _round_of(I, G['names'], G.get('path'))
        if not at:
            if not E['listed']: E['listed'][None] = set(); print('LINKED INPUTS: NOT COMPLETE: no saved round has a driver or constant of this set at the same value, so no list was made', file=sys.stderr)
            return
        s, D, J = at
        mine = {k for k in set(I) | set(J) if I.get(k) != J.get(k)}; seen = E['listed'].setdefault((s, D), set())
        if not mine - seen: return
        key = f'{s} {D}'; n = G['names'][s]; saved = hashlib.md5(json.dumps([J, (n.get('written') or {}).get(D)], sort_keys=True, default=str).encode()).hexdigest()
        old = {a: f for a, f in _before(key, saved, mine).items() if a not in seen}
        if old:
            print(f"LINKED INPUTS, {key}: what is tied to {', '.join(sorted(old))} was listed before: {', '.join(sorted(set(old.values())))}", file=sys.stderr); seen |= set(old)
            if not mine - seen: return
        K = G.setdefault('sets', {}).setdefault((s, D), {})
        if 'S0' not in K:
            b = subprocess.run(GIT + ['show', f'HEAD:./runs/{D}/{s}/supervisor.json'], capture_output=True)  # the saved copy: a build may have written its own over the file
            K['S0'] = json.loads(b.stdout) if not b.returncode else _j(os.path.join(RUNS, D, s, 'supervisor.json')) or {}
        S0 = K['S0']; S1 = fastcopy.dup(S0); S1['model']['reconciled_inputs'] = fastcopy.dup(mi)
        t = f'LINKED INPUTS, {key} (linked_inputs.py)\n' + '\n'.join(lists(D, s, S0, S1, mine - seen, K)); print(t, file=sys.stderr)
        try: _keep_list(key, saved, mine - seen, mine, t)
        except OSError as e: print(f'LINKED INPUTS: this list could not be saved ({str(e)[:120]}); the next script makes it again', file=sys.stderr)
        seen |= mine
    except (Exception, SystemExit) as e: print(f'LINKED INPUTS: no list ({type(e).__name__}: {str(e)[:200]})', file=sys.stderr); E['on'] = False
    finally: E['busy'] = False


if __name__ == '__main__':
    import cli_words; cli_words.only('inputs|older D SYM', 'show D SYM TEXT ...')
    c, D, s = sys.argv[1], sys.argv[2], sys.argv[3].upper(); S = _j(os.path.join(RUNS, D, s, 'supervisor.json'))
    if not _ri(S): sys.exit(f'{s} {D}: no model set')
    if c == 'inputs': print('\n'.join(inputs(S)))
    elif c == 'show': print('\n'.join(report(_open(D, s, S), resolve(S, sys.argv[4:]))))
    else:
        X = _open(D, s, S); print('\n'.join(f"{b} (last set {t[:16]}): " + '; '.join(f'{a} ({w[0][1]})' for a, w in W.items()) for b, t, W in older(X, X.saves)) or 'nothing')
