"""Reported actuals for the driver sets, pulled by script from SEC XBRL (Kilian 2026-10-28 03:03Z: "yes pull from xbrl by
script"). A quarter's actuals land in the driver set with no agent; agents only touch forward driver values that need judgment.

  python3 xbrl_actuals.py check SYM [...]     each mapped driver's FY base from XBRL vs the live set's base, then every reported
                                              quarter, the net debt and the share count of the live set vs the newest filing
  python3 xbrl_actuals.py pull SYM [...]      quarters and fiscal years per mapped driver -> data/xbrl_actuals/SYM.json
  python3 xbrl_actuals.py roll U SYM          writes the pull into the update round runs/U/SYM (name_update.py start calls it)
  python3 xbrl_actuals.py verify U SYM        gate check by script of the rows the roll changed (run_digest.py gate-update calls it)
  python3 xbrl_actuals.py find SYM VALUE [FY_END]   lists facts in the FY ending FY_END within 3% of VALUE (mapping aid)

Source: the XBRL instance of each 10-K / 10-Q (EDGAR *_htm.xml), not the companyfacts API, because segment and product-line
figures are dimensional facts that companyfacts leaves out. Every value carries its filing (form, accession, folder URL).
Quarters: 10-Q three-month facts; a quarter filed only inside a year-to-date figure (cash-flow items, the fourth quarter)
is the YTD to its end less the YTD to the end of the quarter before (Q4 = fiscal year - nine months); a weighted-average share count is
day-weighted instead (an average, not a sum) and a per-share figure is never derived. Instants (backlog, PP&E, shares issued) are period ends;
a period-end driver (agg end) must map to kind 'instant' on i() facts, or it stays agent-sourced. A map _split {ratio, effective} restates
share counts filed before a split, fact by fact. The quarterly roll refuses a filed value more than 10% from a quarter the set already
had as actual (50% from a forecast quarter, or a sign flip) and leaves it to the modeler.
Map: data/xbrl_driver_map.json, {SYM: {driver_id: {expr, scale, kind, note}}}. expr is arithmetic on facts written
f('Concept', 'Axis=Member', ...), concept without prefix = us-gaap; i('Concept', ...) is the instant at the period end, io(...)
the instant at the period's opening and ia(...) the average of the period's opening and closing instants; scale divides (1e6 for $M, 1e9 for $B); expr may be a list of
alternatives (first that evaluates wins, e.g. old and new segment members); tol_abs allows an absolute gap for a near-zero base. A driver with no
map entry (unit volumes, prices, non-GAAP margins, outside data) stays agent-sourced. A mapped driver whose FY base misses
the set's base by more than TOL is reported as `off` and also stays agent-sourced until its map is fixed.
Reported figures (2026-12-25, NVDA kept its Q3 FY2027 estimates after the 10-Q): `reported` needs no map for the quarters. A
quarterly series of the set (a driver, a constant, a line of driver_build.quarters.reported) that equals one filed line in two or
more quarters IS that line, and every other quarter is compared with it. Map _net_debt {expr, scale} builds the filed net
debt; {why} says why a set's net debt is its own build. `roll` runs it on the update round and the modeler's brief lists what differs.
User-Agent: the contact SEC asks for (privacy rule exception, Kilian 2026-10-22: his email, sec.gov only)."""
import concurrent.futures as cf, datetime as dt, itertools, json, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
import same; from edgar_filings import ua_for  # www.sec.gov refuses a generic User-Agent, so filing pages get $SEC_UA
CACHE = '/tmp/xbrl_inst_cache'; os.makedirs(CACHE, exist_ok=True)
MAP = os.path.join(HERE, 'data', 'xbrl_driver_map.json'); OUT = os.path.join(HERE, 'data', 'xbrl_actuals')
TOL = 0.03; N_FILINGS = 9  # ~two fiscal years of 10-K/10-Q: current-year quarters plus the prior year for YTD pace
J = lambda p: json.load(open(p))


def _get(url, path):
    if os.path.exists(path): return open(path, 'rb').read()
    for k in range(4):
        r = subprocess.run(['curl', '-sS', '-A', ua_for(url), '-o', path + '.tmp', '-w', '%{http_code}', url], capture_output=True, text=True)
        time.sleep(0.15)
        if r.stdout.strip() == '200': os.replace(path + '.tmp', path); return open(path, 'rb').read()
        if r.stdout.strip() in ('403', '404'): break  # source: RFC 9110; refused or not there, and asking again after 1 to 8 s gets the same answer (2026-12-25: 15 s a filing)
        time.sleep(2 ** k)
    raise RuntimeError(f'{url} -> HTTP {r.stdout.strip() or r.stderr.strip()}' + ('' if os.environ.get('SEC_UA') else ' (SEC_UA is not set)'))


def filings(sym, n=N_FILINGS):
    import secfacts
    sym, cik = secfacts.cik_of(sym); sub = secfacts.submissions(cik)['filings']; out = []
    older = (secfacts._get(f"https://data.sec.gov/submissions/{f['name']}", f"{secfacts.CACHE}/{f['name']}") for f in sub.get('files') or [])
    for r in itertools.chain([sub['recent']], older):  # the newest list ends after about 1,000 filings of any form: Meta's held 10 of the 14 asked for
        for i, fm in enumerate(r['form']):
            if fm in ('10-K', '10-Q', '10-K/A', '10-Q/A') and r['primaryDocument'][i].endswith('.htm'):
                out.append(dict(form=fm, filed=r['filingDate'][i], period=r['reportDate'][i], accn=r['accessionNumber'][i],
                                doc=r['primaryDocument'][i], url=secfacts.folder(cik, r['accessionNumber'][i]) + r['primaryDocument'][i], cik=cik))
            if len(out) >= n: return out
    return out


def facts(f):
    """[(concept, start, end, dims, value, unit)] from one filing's instance; start None for instants. dims = sorted ((axis, member)).
    unit: 'shares' (a share count), 'per_share' (a figure per share), 'pure' (a ratio) or '' (money, anything else)."""
    a = f['accn'].replace('-', ''); name = f['doc'].replace('.htm', '_htm.xml')
    x = _get(f"https://www.sec.gov/Archives/edgar/data/{f['cik']}/{a}/{name}", f'{CACHE}/{a}_{name}').decode('utf8', 'ignore')
    ctx = {}
    for m in re.finditer(r'<(?:xbrli:)?context id="([^"]+)">(.*?)</(?:xbrli:)?context>', x, re.S):
        b = m.group(2); st = re.search(r'startDate>([\d-]+)<', b); en = re.search(r'(?:endDate|instant)>([\d-]+)<', b)
        dims = tuple(sorted(re.findall(r'dimension="([^"]+)">\s*([^<\s]+)\s*<', b)))
        if en: ctx[m.group(1)] = (st.group(1) if st else None, en.group(1), dims)
    units = {}
    for m in re.finditer(r'<(?:xbrli:)?unit id="([^"]+)">(.*?)</(?:xbrli:)?unit>', x, re.S):
        ms = [t.split(':')[-1].lower() for t in re.findall(r'measure>\s*([^<\s]+)\s*<', m.group(2))]
        units[m.group(1)] = 'per_share' if len(ms) == 2 and ms[1] == 'shares' else 'shares' if ms == ['shares'] else 'pure' if ms == ['pure'] else ''
    out = []
    for m in re.finditer(r'<([A-Za-z][\w-]*):(\w+)\b([^>]*?)contextRef="([^"]+)"([^>]*)>\s*(-?[\d.]+(?:[eE][-+]?\d+)?)\s*</\1:\2>', x):
        c = ctx.get(m.group(4)); u = re.search(r'unitRef="([^"]+)"', m.group(3) + m.group(5))
        if c: out.append((m.group(1) + ':' + m.group(2), c[0], c[1], c[2], float(m.group(6)), units.get(u.group(1), '') if u else ''))
    return out


def _days(s, e): return (dt.date.fromisoformat(e) - dt.date.fromisoformat(s)).days


def _same_end(a, b): return abs(_days(a, b)) <= 7  # source: 26 CFR 1.441-2, a 52-53-week year ends on a weekday, so an end moves by up to a week
def _is_quarter(s, e): return 84 <= _days(s, e) <= 98  # source: 26 CFR 1.441-2, 13 weeks, or 14 in a 53-week year; 12 when the start moved by its week


class Book:
    """All facts of a name's recent filings; later filings win for the same (concept, period, dims). Values are (value, filing,
    unit). A stock split in the map (SYM._split {ratio, effective}) puts every share count and per-share figure filed before
    the split's effective date on the post-split basis, fact by fact, before any quarter is derived (2026-11-04: BKNG's map
    scaled after the FY - 9M step, mixing a pre-split 10-K year with post-split 10-Q nine months, and landed -19,659)."""
    def __init__(self, sym):
        self.sym = sym; self.fl = filings(sym); self.v = {}; self.h = {}  # h: every filing's value, oldest first
        sp = _map(sym).get('_split') or {}; r = float(sp.get('ratio') or 1); eff = sp.get('effective') or ''
        with cf.ThreadPoolExecutor(4) as ex: got = list(ex.map(facts, reversed(self.fl)))  # source: 4 downloads of over 0.4 s each stay under the SEC's 10 requests a second
        for f, rows in zip(reversed(self.fl), got):  # oldest first, so newer filings overwrite
            pre = r != 1 and f['filed'] < eff
            for c, s, e, d, val, u in rows:
                if pre and u == 'shares': val *= r
                elif pre and u == 'per_share': val /= r
                self.v[(c.lower(), s, e, d)] = hit = (val, f, u); self.h.setdefault((c.lower(), s, e, d), []).append(hit)  # companies re-case custom tags

    def _norm(self, concept): return (concept if ':' in concept else 'us-gaap:' + concept).lower()

    def _dims(self, members):
        out = []
        for m in members:
            ax, mem = m.split('=', 1)
            out.append((ax if ':' in ax else 'srt:' + ax if ax in ('ProductOrServiceAxis', 'StatementGeographicalAxis', 'SegmentsAxis', 'ConsolidationItemsAxis') else 'us-gaap:' + ax, mem))
        return tuple(sorted(out))

    def flow(self, concept, members, s, e, by=None):
        pick = lambda key: self.v[key] if by is None else _as_of(self.h[key], by)
        k = (self._norm(concept), s, e, self._dims(members))
        if k in self.v: return pick(k)
        for (c, s2, e2, d), hit in self.v.items():  # allow a few days' slack on period boundaries (52/53-week years)
            if c == k[0] and d == k[3] and s2 and _same_end(s, s2) and _same_end(e, e2): return pick((c, s2, e2, d))
        return None

    def instant(self, concept, members, at):
        k0 = self._norm(concept); d0 = self._dims(members)
        for (c, s2, e2, d), hit in self.v.items():
            if c == k0 and d == d0 and s2 is None and abs(_days(at, e2)) <= 7: return hit
        return None

    def periods(self):
        """Fiscal years (10-K, ~365 days) and quarters (~91 days) seen in the filings, from the dei/us-gaap revenue-like facts."""
        fy, q = set(), set()
        for (c, s, e, d) in self.v:
            if s is None or d: continue
            n = _days(s, e)
            if 350 <= n <= 380: fy.add((s, e))
            elif 84 <= n <= 98: q.add((s, e))
        for fs, fe in fy:  # fourth quarters have no three-month fact of their own (derived as FY - 9M in evaluate)
            inq = [e for s, e in q if fs <= s and e < fe]
            if inq and 84 <= _days(max(inq), fe) - 1 <= 98:
                q.add(((dt.date.fromisoformat(max(inq)) + dt.timedelta(days=1)).isoformat(), fe))
        return sorted(fy, key=lambda p: p[1]), sorted(q, key=lambda p: p[1])


def evaluate(book, expr, s, e, scale=1.0):
    """Value of a map expr over period (s, e) and the filings it used; None when a fact is missing.
    A quarter that only exists as FY - 9M YTD (fourth quarter) is derived that way."""
    used = []
    def get_flow(concept, members):
        hit = book.flow(concept, members, s, e)
        if hit: used.append(hit[1]); return hit[0]
        if 84 <= _days(s, e) <= 98:  # quarter filed only inside a year-to-date figure (cash flows, Q4): YTD to e - YTD to the day before s
            k0, d0 = book._norm(concept), book._dims(members); prev = (dt.date.fromisoformat(s) - dt.timedelta(days=1)).isoformat()
            for fs in sorted({s2 for (c, s2, e2, d) in book.v if c == k0 and d == d0 and s2 and s2 < s and abs(_days(e, e2)) <= 7}):
                big = book.flow(concept, members, fs, e); small = big and book.flow(concept, members, fs, prev, by=big)  # as it stood when `big` was filed
                if not (big and small): continue
                u = big[2]
                if u in ('per_share', 'pure'): raise KeyError(f'{concept}: a per-share figure or a ratio has no quarter inside a year-to-date one')
                used.extend([big[1], small[1]])
                if u == 'shares':  # a weighted-average count is an average over days, not a sum: day-weight the two periods
                    db, dm = _days(fs, e) + 1, _days(fs, prev) + 1
                    return (big[0] * db - small[0] * dm) / (db - dm)
                return big[0] - small[0]
        raise KeyError(f'{concept} {members} {s}..{e}')
    def f(concept, *members): return get_flow(concept, members)
    def i(concept, *members):
        hit = book.instant(concept, members, e)
        if not hit: raise KeyError(f'{concept} {members} @{e}')
        used.append(hit[1]); return hit[0]
    def io(concept, *members):
        hit = book.instant(concept, members, (dt.date.fromisoformat(s) - dt.timedelta(days=1)).isoformat())
        if not hit: raise KeyError(f'{concept} {members} @open {s}')
        used.append(hit[1]); return hit[0]
    def ia(concept, *members):
        o = book.instant(concept, members, (dt.date.fromisoformat(s) - dt.timedelta(days=1)).isoformat())
        c = book.instant(concept, members, e)
        if not (o and c): raise KeyError(f'{concept} {members} avg {s}..{e}')
        used.extend([o[1], c[1]]); return (o[0] + c[0]) / 2
    err = None
    for ex in (expr if isinstance(expr, list) else [expr]):  # alternatives, e.g. before and after a segment re-cut
        used.clear()
        try: v = eval(ex, {'__builtins__': {}}, dict(f=f, i=i, io=io, ia=ia, abs=abs, min=min, max=max)) / scale; break
        except (KeyError, ZeroDivisionError) as e2: err = str(e2)
    else: return None, err
    src = sorted({(u['form'], u['filed'], u['accn'], u['url']) for u in used}, key=lambda t: t[1])
    return v, [dict(form=a, filed=b, accn=c, url=d) for a, b, c, d in src]


def live_path(sym):
    """The set SYM's live research target reads: research_leg.set_file of the published run's result, or of the last run before it
    that has one. None for a name with no published target."""
    R = os.path.join(HERE, 'runs'); pub = J(os.path.join(HERE, 'data', 'hourly_publish_state.json'))['run_date']
    for D in sorted((x for x in os.listdir(R) if re.fullmatch(r'\d{4}-\d\d-\d\d', x) and x <= pub), reverse=True):
        try: f = (J(os.path.join(R, D, sym, 'result.json')).get('research_leg') or {}).get('set_file')
        except FileNotFoundError: continue
        if f: return os.path.join(HERE, f)
    return None


def live_set(sym):
    """(path, model_inputs) of SYM's live set (2026-12-25: a newer round still being worked on was compared instead); for a name with
    no published target, the newest round holding a driver set."""
    import glob, model_engine as me
    p = live_path(sym)
    if p:
        mi = me.extract(me.load(p))
        return (p, mi) if mi.get('drivers') and mi.get('driver_build') else (None, None)
    fs = sorted(glob.glob(os.path.join(HERE, 'runs', '20*', sym, 'supervisor.json')), reverse=True)
    for p in fs:
        try: mi = me.extract(me.load(p))
        except Exception: continue
        if mi.get('drivers') and mi.get('driver_build'): return p, mi
    return None, None


def _map(sym): return (J(MAP).get(sym) if os.path.exists(MAP) else None) or {}


def _num(v):
    """A filed figure as it is written: 9 decimals drop float noise, and a whole figure has no decimals."""
    v = round(v, 9); return int(v) if v == int(v) else v


class Quarters:
    """The filed lines of a Book quarter by quarter: at(key, start_of_year, end) -> dict(val, total, less, filing) or None. key = (concept,
    dims). A quarter filed only inside a year-to-date figure is that figure less the one before, both as first filed together."""
    def __init__(self, book):
        self.rows = {}; self.memo = {}
        for (c, s, e, d), hits in book.h.items():
            if s: self.rows.setdefault((c, d), []).append((s, e, hits))

    def at(self, key, end):
        k = (key, end)
        if k not in self.memo: self.memo[k] = self._at(self.rows[key], end)
        return self.memo[k]

    def _at(self, rows, end):
        near = [(s, e, h) for s, e, h in rows if _same_end(e, end)]
        q = next(((s, h[-1]) for s, e, h in near if _is_quarter(s, e)), None)
        if q:
            s, hit = q; later = [(e, h[-1]) for s2, e, h in rows if s2 == s and _is_quarter(end, e)]
            for e, big in later:  # a first quarter recast since: the next filing's six months less its second quarter
                nxt = next((h2[-1] for s2, e2, h2 in rows if e2 == e and _is_quarter(s2, e2)), None)
                if hit[2] in ('per_share', 'shares', 'pure') or not nxt or big[1]['filed'] <= hit[1]['filed'] or nxt[1]['accn'] != big[1]['accn']: continue
                if not any(same.parts_add_up(_num(big[0] / z), [_num(hit[0] / z), _num(nxt[0] / z)]) for z in (1e6, 1e3)):
                    return dict(val=big[0] - nxt[0], total=big[0], less=nxt[0], filing=big[1])
            return dict(val=hit[0], total=None, less=None, filing=hit[1])
        for s, e, h in near:
            big = h[-1]
            if _is_quarter(s, e) or big[2] in ('per_share', 'shares', 'pure'): continue
            small = next((by for s2, e2, h2 in rows if s2 == s and _is_quarter(e2, end) for by in [_as_of(h2, big)]), None)
            if small: return dict(val=big[0] - small[0], total=big[0], less=small[0], filing=big[1])
        return None


def _as_of(hits, big):
    """The value on file when `big` was filed: nine months recast a year later don't belong to the year filed before (ABT 2025)."""
    return next((h for h in reversed(hits) if h[1]['filed'] <= big[1]['filed']), hits[-1])


def _agrees(q, x, scale):
    """The set's figure x is the filed one at x's own decimals; a quarter found by subtraction also when the filed totals, as
    rounded by the company, allow x (RULES 54); not for an x written finer than the filing, which is no filed figure."""
    if same.same_rounded(_num(q['val'] / scale), x): return True
    if q['total'] is None: return False
    t, l = _num(q['total'] / abs(scale)), _num(q['less'] / abs(scale))
    return same.decimals(x) <= max(same.decimals(t), same.decimals(l)) and same.parts_add_up(t, [l, x if scale > 0 else -x])


def _series(mi):
    """{name: one value per quarter of the set (None = not held)} of everything the set stores by quarter."""
    Q = mi['quarters']; n = len(Q['ends']); L = Q['labels']; qb = (mi.get('driver_build') or {}).get('quarters') or {}
    out = {f"driver:{x['id']}": x['quarters'] for x in mi['drivers'] if x.get('quarters')}
    out.update({f'constant:{k}': v for k, v in (qb.get('constants') or {}).items()})
    def put(k, j, v):
        if isinstance(v, (int, float)) and not isinstance(v, bool): out.setdefault(k, [None] * n)[j] = v
    for lab, row in (qb.get('reported') or {}).items():
        if lab not in L: continue
        for k, v in row.items():
            if k == 'segments':
                for nm, sg in v.items():
                    for a, b in sg.items(): put(f'reported:{nm} {a}', L.index(lab), b)
            else: put(f'reported:{k}', L.index(lab), v)
    return {k: [_num(x) if isinstance(x, (int, float)) else None for x in v] for k, v in out.items() if len(v) == n}


def _line(book_q, xs, ends, na):
    """(key, scale, quarters that agree) of the filed line a series equals in the most quarters, two different figures at least (one
    alone can be chance), or None."""
    best = None; idx = [j for j in range(na) if xs[j]]
    for key in book_q.rows:
        got = {j: q for j in idx for q in [book_q.at(key, ends[j])] if q and q['val']}
        if len(got) < 2: continue
        for sc in (1, 1e3, 1e6, 1e9, -1, -1e3, -1e6, -1e9):
            ok = [j for j, q in got.items() if _agrees(q, xs[j], sc)]
            if len({xs[j] for j in ok}) < 2: continue
            rank = (-len(ok), len(key[1]), key, sc < 0)
            if best is None or rank < best[0]: best = (rank, key, sc, ok)
    return best and best[1:]


def _src(f): return f"{f['form']} filed {f['filed']}"


def reported(sym, book, mi):
    """Everything the set mi holds as reported against the filings: dict(off=[...], same=N figures, unmatched=[...], notes=[...]). A row of
    off: input, when, set, filed, line, source, url. unmatched: series that are no single filed line (ratios, non-GAAP, outside data)."""
    off, un, notes, n = [], [], [], 0; new = max(book.fl, key=lambda f: (f['period'], f['filed']))
    if mi.get('quarters'):
        Q = mi['quarters']; E, L, na = Q['ends'], Q['labels'], int(Q.get('actual', 0)); bq = Quarters(book)
        if na < len(E) and (new['period'] >= E[na] or _same_end(E[na], new['period'])):
            notes.append(f"{L[na]} is a forecast in the set and is filed ({_src(new)})")
        per = book.periods()[1]; m = _map(sym)
        for name, xs in _series(mi).items():
            hit = _line(bq, xs, E, na); sp = m.get(name.split(':', 1)[1]) if name.startswith('driver:') else None
            if sp:  # the map says how the driver is built (Abbott's diagnostics less its cancer tests): used where it equals more quarters than any one line
                got = {}
                for j, x in enumerate(xs):
                    pq = next((p for p in per if x and _same_end(E[j], p[1])), None)
                    v, src = evaluate(book, sp['expr'], *pq, sp.get('scale', 1.0)) if pq else (None, None)
                    if v is not None: got[j] = (v, src[-1])
                ok = [j for j, (v, _f) in got.items() if j < na and same.same_rounded(_num(v), xs[j])]
                if len({xs[j] for j in ok}) >= 2 and len(ok) > (len(hit[2]) if hit else 0):
                    n += sum(same.same_rounded(_num(v), xs[j]) for j, (v, _f) in got.items())
                    off += [dict(input=name, when=L[j], set=xs[j], filed=round(v, 6), line='the map', source=_src(f), url=f['url']) for j, (v, f) in got.items() if not same.same_rounded(_num(v), xs[j])]
                    continue
            if not hit:
                if any(xs[:na]): un.append(name)
                continue
            key, sc, _ = hit; line = key[0] + (' [' + ', '.join(m.split(':')[-1] for _a, m in key[1]) + ']' if key[1] else '')
            for j, x in enumerate(xs):
                q = bq.at(key, E[j]) if x else None  # a zero is a quarter the set holds nothing for
                if not q: continue
                if _agrees(q, x, sc): n += 1
                else: off.append(dict(input=name, when=L[j], set=x, filed=round(q['val'] / sc, 6), line=line, source=_src(q['filing']) + (', by subtraction' if q['total'] is not None else ''), url=q['filing']['url']))
    b = mi.get('balance') or {}; spec = _map(sym).get('_net_debt') or {}
    if b.get('net_debt') is not None:
        if b.get('as_of') and new['period'] > b['as_of'] and not _same_end(b['as_of'], new['period']): notes.append(f"net debt is dated {b['as_of']}; the newest filed balance sheet is {new['period']} ({_src(new)})")
        if not spec.get('expr'): notes.append(f"net debt {b['net_debt']:,.6g} not compared: {spec.get('why') or 'no _net_debt entry in the map'}")
        else:
            v, src = evaluate(book, spec['expr'], new['period'], new['period'], spec.get('scale', 1.0))
            if v is None: notes.append(f"net debt {b['net_debt']:,.6g} not compared: the newest filing lacks {src}")
            elif same.same_rounded(_num(v), _num(b['net_debt'])): n += 1
            else: off.append(dict(input='net_debt', when=new['period'], set=b['net_debt'], filed=round(v, 6), line=spec.get('note', 'net debt'), source=_src(new), url=new['url']))
    sh = (mi.get('shares') or {}).get('diluted_now')
    if sh is not None:
        dil = {}; cover = {}
        for (c, s, e, d), hits in book.h.items():
            if c == 'us-gaap:weightedaveragenumberofdilutedsharesoutstanding' and not d and s and _is_quarter(s, e): dil[e] = hits[-1]
            if c == 'dei:entitycommonstocksharesoutstanding':
                for v, f, _u in hits: cover.setdefault(f['accn'], [f, 0, e]); cover[f['accn']][1] += v
        now = [(v, f, 'diluted average') for e, (v, f, _u) in dil.items() if _same_end(e, new['period'])]
        cov = [(v, f, 'cover count') for f, v, _e in cover.values()]; now += [x for x in cov if x[1]['accn'] == new['accn']]
        eq = lambda v: any(same.same_rounded(_num(v / z), _num(sh)) for z in (1, 1e3, 1e6))
        said = ', '.join(f'{w} {v / 1e6:,.6g}M' for v, _f, w in now) or 'no quarter count'
        if any(eq(v) for v, _f, _w in now): n += 1
        elif any(eq(v) for v, _f, _u in dil.values()) or any(eq(v) for v, _f, _w in cov):
            off.append(dict(input='shares', when=new['period'], set=sh, filed=said, line='an earlier filing\'s count', source=_src(new), url=new['url']))
        else: notes.append(f"shares {sh:,.6g} are no filed count (as of {mi['shares'].get('as_of')}); {_src(new)}: {said}")
    return dict(off=off, same=n, unmatched=un, notes=notes)


def reported_text(r):
    """The result in lines, for `check` and for the update's brief."""
    f = lambda x: f'{x:,.10g}' if isinstance(x, (int, float)) else str(x)
    out = [f"{len(r['off'])} reported figures differ from the filings, {r['same']} match"]
    out += [f"  DIFFERS {x['input']} {x['when']}: set {f(x['set'])}, filed {f(x['filed'])} ({x['line']}; {x['source']})" for x in r['off']]
    out += [f'  NOTE {t}' for t in r['notes']]
    if r['unmatched']: out.append('  no single filed line, not compared: ' + ', '.join(r['unmatched']))
    return '\n'.join(out)


def check(sym, book=None, quiet=False):
    p, mi = live_set(sym); m = _map(sym)
    if not mi: print(sym, 'no live driver set'); return {}
    book = book or Book(sym); fe = mi['base']['fy_end']
    fy = next(((s, e) for s, e in book.periods()[0] if abs(_days(fe, e)) <= 7), None)
    res = {}
    for d in mi['drivers']:
        spec = m.get(d['id'])
        if not spec: res[d['id']] = dict(status='agent', why='no XBRL tag mapped'); continue
        if not fy: res[d['id']] = dict(status='off', why=f'no FY ending {fe} in the last {N_FILINGS} filings'); continue
        if d.get('agg') == 'end' and (spec.get('kind') != 'instant' or "i('" not in str(spec['expr'])):  # 2026-11-04 (BKNG sh)
            res[d['id']] = dict(status='off', why="period-end driver (agg end) needs a kind 'instant' map built on i() closing instants"); continue
        v, src = evaluate(book, spec['expr'], *fy, spec.get('scale', 1.0))
        if v is None: res[d['id']] = dict(status='off', why=f'missing fact: {src}'); continue
        gap = v / d['base'] - 1 if d['base'] else float('inf')
        ok = same.same_rounded(v, repr(float(d['base'])))  # the filed figure printed as the base is written IS the base (RULES 54, 19)
        res[d['id']] = dict(status='scripted' if ok else 'off', xbrl=round(v, 6), base=d['base'], gap=round(gap, 4) if gap != float('inf') else None, sources=src)
    if not quiet:
        print(f'{sym}  set {os.path.relpath(p, HERE)}  base FY ending {fe}')
        for k, r in res.items(): print(f"  {k:16s} {r['status']:9s}" + (f" xbrl {r['xbrl']:,.6g} vs base {r['base']:,.6g} ({'base is zero' if r['gap'] is None else format(r['gap'], '+.1%')})" if 'gap' in r else f" {r['why']}"))
        print(reported_text(reported(sym, book, mi)))
    return res


def pull(sym, book=None):
    p, mi = live_set(sym)
    if not mi: print(sym, 'no live driver set'); return None
    book = book or Book(sym); chk = check(sym, book, quiet=True); m = _map(sym); fys, qs = book.periods()
    fe = mi['base']['fy_end']; cur = [q for q in qs if q[1] > fe]; base_q = [q for q in qs if q[1] <= fe and _days(q[1], fe) < 300]
    out = dict(symbol=sym, set=os.path.relpath(p, HERE), base_fy_end=fe, pulled=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
               method='SEC XBRL instances of the filings listed per value; YTD-only quarters = YTD - prior YTD', drivers={})
    for d in mi['drivers']:
        c = chk.get(d['id'], {}); row = dict(status=c.get('status', 'agent'), base_check={k: c[k] for k in ('xbrl', 'base', 'gap', 'why') if k in c})
        if c.get('status') == 'scripted':
            spec = m[d['id']]; kind = spec.get('kind', 'flow')
            row['quarters'] = []
            for s, e in base_q + cur:
                v, src = evaluate(book, spec['expr'], s, e, spec.get('scale', 1.0))
                if v is not None: row['quarters'].append(dict(start=s, end=e, fy='base' if e <= fe else 'y1', value=round(v, 6), sources=src))
            yq = [x for x in row['quarters'] if x['fy'] == 'y1']; n = len(yq)
            if n and kind == 'flow' and len(d.get('years') or []) >= 1:  # y1 pace: YTD vs the same quarters of the base year, scaled to the y1 path
                prior = [x for x in row['quarters'] if x['fy'] == 'base'][:n]
                if len(prior) == n and sum(x['value'] for x in prior):
                    ytd = sum(x['value'] for x in yq); pri = sum(x['value'] for x in prior)
                    row['y1_pace'] = dict(quarters=n, ytd=round(ytd, 6), prior_ytd=round(pri, 6), ytd_growth=round(ytd / pri - 1, 4),
                                          path_growth=round(d['years'][0] / d['base'] - 1, 4) if d['base'] else None)
            elif n and kind != 'flow':
                row['latest'] = yq[-1]
            if any(e == fy[1] for fy in fys for (s, e) in cur):
                row['new_fy'] = 'a fiscal year after the base has closed: the base can roll forward (model update)'
        out['drivers'][d['id']] = row
    os.makedirs(OUT, exist_ok=True); json.dump(out, open(os.path.join(OUT, f'{sym}.json'), 'w'), indent=1)
    return out


def summary(o):
    lines = [f"{o['symbol']} (base FY {o['base_fy_end']})"]
    for k, r in o['drivers'].items():
        s = f"  {k:16s} {r['status']:9s}"
        if r.get('y1_pace'): y = r['y1_pace']; s += f" YTD {y['quarters']}Q {y['ytd_growth']:+.1%} y/y vs path {y['path_growth']:+.1%}"
        elif r.get('latest'): s += f" latest {r['latest']['end']} {r['latest']['value']:,.6g}"
        elif r['base_check'].get('gap') is not None: s += f" base gap {r['base_check']['gap']:+.1%}"
        elif r['base_check'].get('why'): s += ' ' + r['base_check']['why'][:80]
        lines.append(s)
    return '\n'.join(lines)


def _kd(x):
    return f"{x.get('label') or x['id']}: {x['base']:,.4g} -> {'/'.join(f'{v:,.4g}' for v in x['years'])} ({x.get('basis')})"


def roll(U, sym):
    """Lands the pull in the update round runs/U/SYM. Every scripted driver gets `actuals` (quarters with their filings, y1
    pace). A flow driver with quarters filed after the base round (new to the set) gets its first projected year moved by
    their surprise against the path: y1 += sum over new quarters of (actual - same quarter a year earlier x y1 / base);
    quarters filed before the base round are already in the modeler's y1. When the year has closed, y1 = the actual. Later
    years are scaled by the same factor, so the path's growth rates stay; its inputs_detail
    row and derivation say so and update.json changed_inputs lists it for the gate. Ratio, level and instant drivers get
    the actuals only: their forward values stay with the modeler. Quarterly sets (model_drivers quarters, 2026-10-29): every
    filed quarter's value replaces the driver's own value for that quarter (any kind); the forecast quarters stay with the
    modeler, who also moves quarters.actual and adds the quarter's reported line items. update.json xbrl_actuals lists scripted
    vs agent drivers."""
    import model_engine as me
    rd = os.path.join(HERE, 'runs', U, sym); sp = os.path.join(rd, 'supervisor.json'); up = os.path.join(rd, 'update.json')
    u = J(up) if os.path.exists(up) else {}; B = u.get('base') or U
    t = J(sp)
    try: mi = me.extract(t)
    except Exception: print(sym, 'no driver set in', sp); return None
    if not mi.get('drivers'): print(sym, 'no driver set in', sp); return None
    book = Book(sym); o = pull(sym, book)
    if not o: return None
    m = _map(sym); rolled, noted = [], []
    det = {r.get('input'): r for r in mi.get('inputs_detail') or []}
    for x in mi['drivers']:
        r = o['drivers'].get(x['id']) or {}
        if r.get('status') != 'scripted': continue
        x['actuals'] = {k: r[k] for k in ('quarters', 'y1_pace', 'latest', 'new_fy') if k in r}
        x['actuals'].update(base_check=r['base_check'], pulled=o['pulled'], map=m[x['id']].get('note', ''))
        noted.append(x['id'])
        if mi.get('quarters') and x.get('quarters'):  # quarterly set (2026-10-29): the filed quarters replace the driver's own values
            E = mi['quarters']['ends']; ch = []; na = int(mi['quarters'].get('actual', 0)); refused = []
            for qq in r.get('quarters') or []:
                j = next((i for i, e in enumerate(E) if abs(_days(e, qq['end'])) <= 20), None)
                if j is None or x['quarters'][j] == qq['value']: continue
                old_v = x['quarters'][j]; lim = 0.10 if j < na else 0.50  # sanity (2026-11-04): a filed value far from the set's is a map error
                if old_v and (old_v * qq['value'] < 0 or abs(qq['value'] / old_v - 1) > lim):  # tol-ok: threshold flags a large jump in a restated quarter for review
                    refused.append(dict(label=mi['quarters']['labels'][j], end=qq['end'], set=old_v, filed=qq['value'],
                                        why=f"{qq['value'] / old_v - 1:+.1%} vs the set's value (limit {lim:.0%} for a quarter the set {'already had as actual' if j < na else 'forecast'})")); continue
                ch.append(dict(label=mi['quarters']['labels'][j], end=qq['end'], old=x['quarters'][j], new=qq['value'],
                               accn=sorted({src['accn'] for src in qq['sources']}))); x['quarters'][j] = qq['value']
            if refused:
                x['actuals']['refused'] = refused
                print(f"{sym} {x['id']}: REFUSED filed quarters (left to the modeler, check the map): " + '; '.join(f"{z['label']} set {z['set']:,.6g} vs filed {z['filed']:,.6g} ({z['why']})" for z in refused))
            if not ch: continue
            why = (f"XBRL actuals {U}: filed quarters set " + '; '.join(f"{c['label']} {c['old']:,.6g} -> {c['new']:,.6g}" for c in ch) +
                   f". Filings: {', '.join(sorted({a for c in ch for a in c['accn']}))} (data/xbrl_actuals/{sym}.json).")
            x['derivation'] = why + ' ' + (x.get('derivation') or '')
            x['actuals']['rolled'] = dict(quarterly=True, changed=ch, quarters_after=list(x['quarters']))
            row = det.get(f"driver:{x['id']}")
            if row is not None: row['derivation'] = x['derivation']
            rolled.append(x['id']); continue
        yq = [q for q in r.get('quarters') or [] if q['fy'] == 'y1']
        prior = [q for q in r.get('quarters') or [] if q['fy'] == 'base']
        new = [j for j, q in enumerate(yq) if max(src['filed'] for src in q['sources']) > B and j < len(prior)]
        p = r.get('y1_pace')
        if not (new and p and m[x['id']].get('kind', 'flow') == 'flow' and x['years'] and x['base']): continue
        old = list(x['years']); n = p['quarters']; rate = old[0] / x['base']
        surprise = sum(yq[j]['value'] - prior[j]['value'] * rate for j in new)
        y1 = p['ytd'] if n >= 4 else old[0] + surprise
        k = y1 / old[0] if old[0] else 1.0
        x['years'] = [round(y1, 6)] + [round(v * k, 6) for v in old[1:]]
        accn = sorted({src['accn'] for q in yq for src in q['sources']})
        nq = ', '.join(f"{yq[j]['end']} {yq[j]['value']:,.6g} vs {prior[j]['value']:,.6g} x {rate:.4f}" for j in new)
        why = (f"XBRL actuals {U}: " + (f"year closed, y1 = actual {y1:,.6g}" if n >= 4 else
               f"y1 {old[0]:,.6g} + surprise of new quarters ({nq}) {surprise:+,.6g} = {y1:,.6g}") +
               f"; later years x {k:.4f}. Filings: {', '.join(accn)} (data/xbrl_actuals/{sym}.json).")
        x['derivation'] = why + ' ' + (x.get('derivation') or '')
        x['actuals']['rolled'] = dict(y1_old=old[0], y1_new=round(y1, 6), scale=round(k, 6), new_quarters=[yq[j]['end'] for j in new], years_after=list(x['years']))
        row = det.get(f"driver:{x['id']}")
        if row is not None:
            row['value'] = _kd(x); row['derivation'] = x['derivation']
            row['source'] = f"{row.get('source') or ''}; SEC XBRL {', '.join(accn)}".lstrip('; ')
        rolled.append(x['id'])
    json.dump(t, open(sp, 'w'), indent=1)
    rep = reported(sym, book, me.extract(t))  # what the roll did not land: unmapped lines, constants, net debt, shares
    if u:
        ci = list(u.get('changed_inputs') or [])
        u['changed_inputs'] = ci + [f'driver:{i}' for i in rolled if f'driver:{i}' not in ci]
        u['xbrl_actuals'] = dict(pulled=o['pulled'], file=f'data/xbrl_actuals/{sym}.json', scripted=noted, y1_rolled=rolled,
                                 agent=[k for k, r in o['drivers'].items() if r['status'] != 'scripted'], reported=rep)
        json.dump(u, open(up, 'w'), indent=1)
    print(summary(o)); print(f'{sym}: actuals on {len(noted)} drivers, y1 re-set on {rolled or "none"} (quarters filed after {B})')
    print(reported_text(rep))
    return dict(scripted=noted, rolled=rolled, reported=reported_text(rep))


def verify(U, sym):
    """Gate check by script (Kilian card 2026-10-28 03:19Z "Script checks XBRL rows"): a driver row the roll changed passes
    when every recorded quarter matches a fresh re-pull from the same filings (0.1%) and the modeler left the rolled years
    and the base as the script wrote them. Rows that fail, or that the modeler changed further, go to the gate agents.
    Returns {passed: [{input, value, filings, note}], to_agents: [{input, why}]}."""
    import model_engine as me
    rd = os.path.join(HERE, 'runs', U, sym); mi = me.extract(J(os.path.join(rd, 'supervisor.json')))
    u = J(os.path.join(rd, 'update.json')); B = u.get('base')
    base_mi = {}
    try: base_mi = {x['id']: x for x in me.extract(J(os.path.join(HERE, 'runs', B, sym, 'supervisor.json'))).get('drivers') or []}
    except Exception: pass
    m = _map(sym); book = None; out = dict(passed=[], to_agents=[])
    for x in mi.get('drivers') or []:
        ro = (x.get('actuals') or {}).get('rolled')
        if not ro: continue
        inp = f"driver:{x['id']}"; why = None
        if ro.get('quarterly'):
            if x.get('quarters') != ro.get('quarters_after'): why = 'modeler changed the quarters after the script roll'
        elif x['years'] != ro.get('years_after'): why = 'modeler changed the years after the script roll'
        elif x['id'] in base_mi and base_mi[x['id']]['base'] != x['base']: why = 'base changed'
        if why: pass
        elif x['id'] not in m: why = 'no XBRL map entry'
        else:
            book = book or Book(sym); spec = m[x['id']]
            for q in x['actuals'].get('quarters') or []:
                v, _ = evaluate(book, spec['expr'], q['start'], q['end'], spec.get('scale', 1.0))
                if v is None or not same.same_rounded(v, repr(float(q['value']))):  # the filed figure as the stored value is written (RULES 54)
                    why = f"quarter {q['end']}: recorded {q['value']} vs re-pull {v}"; break
        if why: out['to_agents'].append(dict(input=inp, why=why)); continue
        fl = sorted({src['url'] for q in x['actuals'].get('quarters') or [] for src in q['sources']})
        out['passed'].append(dict(input=inp, value=_kd(x), filings=fl,
                                  note=f"{len(x['actuals'].get('quarters') or [])} quarters re-pulled and matched; " +
                                       (f"{len(ro['changed'])} filed quarter(s) set from the filings (quarterly set)" if ro.get('quarterly') else
                                        f"y1 {ro['y1_old']} -> {ro['y1_new']} by the roll formula, later years x {ro['scale']}")))
    return out


def find(sym, value, fe=None):
    book = Book(sym); fys = book.periods()[0]; fy = next((p for p in fys if fe and abs(_days(fe, p[1])) <= 7), None) or fys[-1]; hits = []
    for (c, s, e, d), (v, f, _u) in book.v.items():
        ok = (s and abs(_days(fy[0], s)) <= 7 and abs(_days(fy[1], e)) <= 7) or (s is None and abs(_days(fy[1], e)) <= 7)
        if ok and v and abs(v / value - 1) <= 0.03: hits.append(  # tol-ok: threshold search window lists candidate facts for a person to pick
            (abs(v / value - 1), c, s, e, d, v))
    for h in sorted(hits)[:25]: print(f'{h[5]:>18,.0f}  {h[1]}  {"instant" if h[2] is None else "flow"} {h[3]}  {" ".join(f"{a}={m}" for a, m in h[4])}')


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit()
    if a[0] == 'check':
        for s in a[1:]: check(s)
    elif a[0] == 'pull':
        for s in a[1:]:
            o = pull(s)
            if o: print(summary(o))
    elif a[0] == 'roll':
        import cli_words; cli_words.only('roll D SYM')
        roll(a[1], a[2])
    elif a[0] == 'verify': print(json.dumps(verify(a[1], a[2]), indent=1))
    elif a[0] == 'find': find(a[1], float(a[2]), a[3] if len(a) > 3 else None)
    else: print(__doc__)
