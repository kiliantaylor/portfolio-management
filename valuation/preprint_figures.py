"""Our figures vs the Street vs the whisper before a print, in one table (Kilian 2026-12-09: "build a pipeline so requests of this
type are instant", after "what are our key figures for avgo earnings vs street and the whisper").

Run this first for any "our numbers vs Street / whisper" question on a name before (or on the day of) its print:

  python3 valuation/preprint_figures.py SYM [SYM ...]      the table, built live in about 2 seconds from the newest model round and
                                                           logs (the nightly cache stands in only if the live build fails)
  python3 valuation/preprint_figures.py --upcoming [--days N]   every name in the cache printing in the next N days (default 7)
  python3 valuation/preprint_figures.py --build D [--days N]    nightly (nightly.py 4f, after preprint_log.py and guide_call_log.py):
                                                           writes data/preprint_figures.json and data/preprint_figures.md for every
                                                           name printing within N days (default 7) after D

No book access (book.load / book_sync are never called), so it runs in any thread. It computes nothing new: every figure is one the
project already files, put side by side.
  EPS (Zacks basis)  ours = the pre-print log's number (routines/preprint_log.py: eps_path.py, the engine's quarter EPS + the Zacks
                     bridge, RULES 27), the night-before row when it exists, else the forward filing; real view (real_view.py);
                     calibrated (calibrate.py, not applied until 40 clean prints); Street = Zacks consensus (Nasdaq.com); whisper =
                     whisper.filed (Street + the usual beat x spot, 50% range), the comparator Kilian chose 2026-12-01.
  Revenue ($M)       ours = the engine's quarter revenue (model_engine.value, the model Sheet's); real view = the guided quarter at
                     guide mid x (1 + usual beat), real_view.py; Street = S&P Global consensus via Stock Analysis
                     (data/consensus_sa/SYM.json, the project's revenue consensus since 2026-12-07); guide = the model's
                     guidance_check for the quarter; usual beat = guide_call_log.usual_beat (median actual vs first guide mid, last 4).
                     There is no revenue whisper in the project's method: guide x usual beat is the bar shown beside it.
  Drivers            the model's quarterly driver rows (driver_models, $M per quarter and fractions) for the quarter, the quarter
                     before and a year before, segment revenue, and every other guidance_check line for the quarter.
  Next quarter       routines/guide_call_log.py's latest filing: ours, real view, the Street (LSEG via Yahoo, company basis) and the
                     guide mid our number implies.
  Also               implied move (night-before row), the expected-miss add hold (data/expected_miss.json), the forward filing's flags.
Tests: python3 valuation/test_preprint_figures.py
"""
import datetime as dt, json, os, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
ROUT = os.path.join(os.path.dirname(HERE), 'routines')
sys.path.insert(0, HERE); sys.path.insert(0, ROUT); import shared_json
DATA = os.path.join(HERE, 'data')
LOG = os.environ.get('PREPRINT_LOG', os.path.join(DATA, 'preprint_log.json'))
GCL = os.path.join(DATA, 'guide_call_log.json')
OUT = os.environ.get('PREPRINT_FIGURES', os.path.join(DATA, 'preprint_figures.json'))
DAYS = 7
REV_M = 1e6


def jl(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def today(): return dt.date.today().isoformat()


def pct(a, b):
    return None if a is None or not b else round(a / b - 1, 4)


def _d(s): return dt.date.fromisoformat(str(s)[:10])


def fq_end(fq):
    """'Oct 2026' -> the last day of that month."""
    import calendar
    m, y = fq.split(); mo = list(calendar.month_abbr).index(m[:3]); y = int(y)
    return dt.date(y, mo, calendar.monthrange(y, mo)[1])


def near(a, b, tol=20): return abs((_d(a) - _d(b)).days) <= tol  # tol-ok: period one fiscal period's end on a 52/53-week calendar


def pick_print(sym, L, D):
    """(row, forward entry) for SYM's next print on or after D: the night-before row (preprint_log rows['SYM DATE']) when it exists,
    and the forward filing for the same quarter (or the next one when there is no row)."""
    rows = [r for r in (L.get('rows') or {}).values() if r.get('symbol') == sym and (r.get('date') or '') >= D]
    row = min(rows, key=lambda r: r['date']) if rows else None
    F = [e for e in (L.get('forward') or {}).values() if e.get('symbol') == sym]
    if row: fwd = next((e for e in F if e.get('fiscal_quarter') == row.get('fiscal_quarter')), None)
    else:
        F = [e for e in F if (e.get('date') or '') >= D]
        fwd = min(F, key=lambda e: e['date']) if F else None
    return row, fwd


def model_quarters(sym):
    """(round, model file, mi, engine quarters) of the live reconciled set, or None (no driver model)."""
    import preprint_log as pl, model_engine as ME
    ms = pl.model_set(sym)
    if not ms: return None
    R, path, mi = ms
    v = ME.value(dict(mi, _allow_long=True), R)
    return R, path, mi, v.get('quarters') or []


def street_rev(sym, qend):
    d = jl(os.path.join(DATA, 'consensus_sa', f'{sym}.json'), {}) or {}
    for q in d.get('quarters') or []:
        if q.get('kind') == 'estimate' and near(q['end'], qend, 10):
            return dict(revenue=round(q['revenue'] / REV_M, 1), n=q.get('analysts'), source=d.get('source'), url=d.get('url'),
                        as_of=d.get('last_updated') or d.get('retrieved_utc'))
    return None


def guides(mi, label):
    """guidance_check lines for the quarter: [{metric, low, high, mid, basis, as_of}]."""
    out = []
    for g in mi.get('guidance_check') or []:
        if str(g.get('fy')) != label: continue
        lo, hi = g.get('guide_low'), g.get('guide_high')
        mid = (lo + hi) / 2 if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) else None
        out.append(dict(metric=g.get('metric'), low=lo, high=hi, mid=mid, basis=g.get('guide_basis'), as_of=g.get('guide_as_of')))
    return out


def drivers(mi, i):
    """Quarterly driver rows at quarter index i, i-1 and i-4 (driver_models layout: drivers[].quarters on quarters.labels)."""
    out = []
    for d in mi.get('drivers') or []:
        q = d.get('quarters') or []
        if len(q) <= i or not isinstance(q[i], (int, float)): continue
        g = lambda k: q[k] if 0 <= k < len(q) and isinstance(q[k], (int, float)) else None
        out.append(dict(id=d.get('id'), label=str(d.get('label') or '')[:70], unit=d.get('unit'), q=g(i), prev=g(i - 1), yago=g(i - 4)))
    return out


def figures(sym, D=None, L=None, G=None):
    """The record for SYM's next print on or after D."""
    D = D or today(); sym = sym.upper()
    L = L if L is not None else jl(LOG, {}) or {}
    G = G if G is not None else shared_json.load(GCL, depth=2)
    row, fwd = pick_print(sym, L, D)
    src = row or fwd
    rec = dict(symbol=sym, built_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), D=D)
    if not src:
        rec['error'] = 'no pre-print log row or forward filing for a print on or after ' + D + ' (preprint_log.py files driver-model names only)'
        return rec
    e = dict(fwd or {}); e.update({k: v for k, v in (row or {}).items() if v is not None or (k in ('street_eps', 'whisper_eps') and row.get('street_off_basis'))})  # none on our number's basis
    fq = e.get('fiscal_quarter')
    rec.update(date=e.get('date'), timing=e.get('timing'), fiscal_quarter=fq, date_source=(fwd or {}).get('date_source') or 'pre-print log row',
               date_estimated=(fwd or {}).get('date_estimated', False), source='night-before row' if row else 'forward filing',
               filed_utc=e.get('ours_utc'), model_date=e.get('ours_model_date'), spot=e.get('spot'))
    st, wh = e.get('street_eps'), e.get('whisper_eps')
    eps = dict(ours=e.get('ours_eps'), real=e.get('ours_real_eps'), cal=e.get('ours_cal_eps'),
               cal_note=(e.get('ours_cal') or {}).get('basis'), street=st, street_source=e.get('street_source'),
               whisper=wh, whisper_range50=e.get('whisper_range50'), whisper_basis=e.get('whisper_basis'),
               whisper_eps_basis=e.get('whisper_eps_basis'), whisper_note=e.get('whisper_note'))
    for k in ('ours', 'real', 'cal'):
        eps[k + '_vs_street'] = pct(eps[k], st); eps[k + '_vs_whisper'] = pct(eps[k], wh)
    eps['whisper_vs_street'] = pct(wh, st)
    rec['eps'] = eps
    rec['flags'] = (fwd or {}).get('flags') or []
    rec['blocking'] = (fwd or {}).get('blocking') or []
    if row and row.get('implied_move') is not None:
        rec['implied_move'] = dict(move=row['implied_move'], expiry=row.get('expiry'), session=row.get('session'))
    em = (jl(os.path.join(DATA, 'expected_miss.json'), {}) or {})
    em = (em.get('records') or em).get(sym) if isinstance(em, dict) else None
    if em and em.get('fiscal_quarter') == fq:
        rec['expected_miss'] = dict(gap_pct=em.get('gap_pct'), hold=bool(em.get('hold') or em.get('block')), computed_D=em.get('computed_D'))
    # revenue, drivers, guide: the live model set
    try: mq = model_quarters(sym)
    except Exception as x: mq = None; rec['model_error'] = str(x)[:200]
    if mq and fq:
        R, path, mi, qs = mq
        fe = fq_end(fq)
        i = next((k for k, q in enumerate(qs) if near(q['end'], fe)), None)
        rec['model'] = dict(round=R, file=path)
        if i is not None:
            q = qs[i]; label = q['label']; rec['quarter_label'] = label
            labels = (mi.get('quarters') or {}).get('labels') or []
            gl = guides(mi, label)
            import guide_call_log as gcl
            ub = gcl.usual_beat(mi, 'revenue')
            g_rev = next((g for g in gl if 'revenue' == str(g['metric']).lower()), None)
            rv = dict(ours=round(q['revenue'], 1), street=None, guide_mid=g_rev and g_rev['mid'], guide_as_of=g_rev and g_rev['as_of'],
                      usual_beat=ub and ub['beat'], usual_beat_periods=ub and ub.get('periods'))
            rv['guide_x_beat'] = round(rv['guide_mid'] * (1 + rv['usual_beat']), 1) if rv['guide_mid'] and rv['usual_beat'] is not None else None
            gq = ((e.get('ours_real') or {}).get('guided') or {})
            rv['real'] = round(gq['q1_rev'], 1) if gq.get('q1_rev') else None
            s = street_rev(sym, q['end'])
            if s: rv.update(street=s['revenue'], street_n=s['n'], street_source=s['source'], street_url=s['url'], street_as_of=s['as_of'])
            for k in ('ours', 'real'):
                rv[k + '_vs_street'] = pct(rv[k], rv['street']); rv[k + '_vs_guide_x_beat'] = pct(rv[k], rv['guide_x_beat'])
            rv['street_vs_guide_x_beat'] = pct(rv['street'], rv['guide_x_beat'])
            rec['revenue'] = rv
            prev = qs[i - 1] if i >= 1 else None; yago = qs[i - 4] if i >= 4 else None
            rec['segments'] = [dict(name=n, q=round(v.get('revenue') or 0, 1),
                                    prev=prev and round(((prev.get('segments') or {}).get(n) or {}).get('revenue') or 0, 1),
                                    yago=yago and round(((yago.get('segments') or {}).get(n) or {}).get('revenue') or 0, 1))
                               for n, v in (q.get('segments') or {}).items()]
            li = labels.index(label) if label in labels else None
            rec['drivers'] = drivers(mi, li) if li is not None else []
            used = set()
            for d in rec['drivers']:   # a guidance line whose metric names the driver ('AI semiconductor revenue' -> ai_rev)
                m = next((g for g in gl if g is not g_rev and d['label'].lower().startswith(str(g['metric']).lower())), None)
                if m and m['mid'] is not None:
                    d.update(guide_mid=m['mid'], vs_guide=pct(d['q'], m['mid'])); used.add(id(m))
            rec['guides'] = [g for g in gl if g is not g_rev and id(g) not in used]
            rec['eps_engine'] = round(q['eps'], 4) if q.get('eps') is not None else None
    # next quarter (guided at this print): guide_call_log
    g = (G.get('rows') or {}).get(f"{sym} {rec['date']}")
    if g and g.get('filings'):
        f = g['filings'][-1]
        fs = next((x for x in reversed(g['filings']) if x.get('street')), {})   # the newest filing that found a Street figure
        fr = next((x for x in reversed(g['filings']) if x.get('ours_real')), {})
        rec['next_quarter'] = dict(quarter=g.get('guided_quarter'), end=g.get('quarter_end'), ours=f.get('ours'), real=fr.get('ours_real'),
                                   street=fs.get('street'), street_utc=fs.get('utc'), usual_beat=(g.get('usual_beat') or {}).get('beat') if isinstance(g.get('usual_beat'), dict) else g.get('usual_beat'),
                                   filed_utc=f.get('utc'), model_date=f.get('model_date'))
        if (f.get('ours') or {}).get('eps_company') is not None and (f.get('ours') or {}).get('eps_basis') != 'company':
            # guide_call_log stamps ours eps_basis='company' once it is on the LSEG Street's basis (2026-12-09, company_eps); an
            # unstamped pair is not like-for-like (guide_call_log --audit fails on it too)
            rec['next_quarter']['eps_basis_mismatch'] = "ours is not stamped on the company basis the LSEG Street uses (guide_call_log.py --fix-basis)"
    return rec


# ---------- text ----------
def f2(x, n=2): return '-' if x is None else f'{x:,.{n}f}'
def fp(x): return '-' if x is None else f'{x * 100:+.1f}%'
def fm(x): return '-' if x is None else f'{x:,.0f}'


def et(utc):
    """'2026-12-08T23:11Z' -> '2026-12-08 6:11 PM ET' (US Eastern, DST by the US rule)."""
    if not utc: return '-'
    try:
        from zoneinfo import ZoneInfo
        t = dt.datetime.strptime(utc, '%Y-%m-%dT%H:%MZ').replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo('America/New_York'))
        return t.strftime('%Y-%m-%d %-I:%M %p ET')
    except Exception: return utc


def text(rec):
    s = rec['symbol']
    if rec.get('error'): return f"## {s}\n{rec['error']}\n"
    out = [f"## {s}: prints {rec.get('date')} {rec.get('timing') or '(time not given)'}"
           f"{' (date ESTIMATED)' if rec.get('date_estimated') else ''}, fiscal quarter {rec.get('quarter_label') or rec.get('fiscal_quarter')}",
           f"Our numbers: model round {rec.get('model_date') or (rec.get('model') or {}).get('round')}, filed {et(rec.get('filed_utc'))} "
           f"({rec.get('source')}); spot ${f2(rec.get('spot'))}. Built {et(rec.get('built_utc'))}."]
    e = rec['eps']
    try: import eps_path as _EP; co = _EP.company_scored(s)  # 2026-12-09: labels follow the name's scoring basis (AVGO card)
    except Exception: co = False
    out += ['', '**EPS (company non-GAAP basis)**' if co else '**EPS (Zacks basis)**', '| | EPS | vs Street | vs whisper |', '|---|---|---|---|',
            f"| Ours (model) | {f2(e['ours'], 3)} | {fp(e['ours_vs_street'])} | {fp(e['ours_vs_whisper'])} |",
            f"| Ours, real view | {f2(e['real'], 3)} | {fp(e['real_vs_street'])} | {fp(e['real_vs_whisper'])} |",
            f"| Ours, calibrated | {f2(e['cal'], 3) if e['cal'] is not None else 'not applied'} | {fp(e['cal_vs_street'])} | {fp(e['cal_vs_whisper'])} |",
            f"| Street ({'LSEG consensus' if co else 'Zacks consensus'}) | {f2(e['street'], 3)} | | {fp(pct(e['street'], e['whisper']))} |",
            f"| Whisper | {f2(e['whisper'], 3)} (50% range {'-'.join(f2(x, 2) for x in e['whisper_range50'] or []) or '-'}) | {fp(e['whisper_vs_street'])} | |"]
    if e.get('whisper_basis'): out.append(f"Whisper: {e['whisper_basis']}" + (f"; {e['whisper_note']}" if e.get('whisper_note') else ''))
    if e['cal'] is None and e.get('cal_note'): out.append(f"Calibrated: {e['cal_note']}")
    r = rec.get('revenue')
    if r:
        out += ['', '**Revenue ($M)**', '| | Revenue | vs Street | vs guide x usual beat |', '|---|---|---|---|',
                f"| Ours (model) | {fm(r['ours'])} | {fp(r['ours_vs_street'])} | {fp(r['ours_vs_guide_x_beat'])} |",
                f"| Ours, real view | {fm(r['real'])} | {fp(r['real_vs_street'])} | {fp(r['real_vs_guide_x_beat'])} |",
                f"| Street (S&P Global{', ' + str(r.get('street_n')) + ' analysts' if r.get('street_n') else ''}) | {fm(r['street'])} | | {fp(r['street_vs_guide_x_beat'])} |",
                f"| Company guide mid ({r.get('guide_as_of') or 'no guide on file'}) | {fm(r['guide_mid'])} | {fp(pct(r['guide_mid'], r['street']))} | |",
                f"| Guide x usual beat ({fp(r['usual_beat'])}, median of last 4) | {fm(r['guide_x_beat'])} | {fp(pct(r['guide_x_beat'], r['street']))} | |"]
        if r.get('street_url'): out.append(f"Street revenue: {r['street_url']} (as of {str(r.get('street_as_of'))[:10]}). No revenue whisper in our method.")
    if rec.get('segments'):
        out += ['', '**Segments, ours ($M)**', '| Segment | This quarter | Prior quarter | Year ago | YoY |', '|---|---|---|---|---|']
        out += [f"| {g['name']} | {fm(g['q'])} | {fm(g['prev'])} | {fm(g['yago'])} | {fp(pct(g['q'], g['yago']))} |" for g in rec['segments']]
    if rec.get('drivers'):
        out += ['', '**Key drivers, ours**', '| Driver | Unit | This quarter | Company guide | vs guide | Prior quarter | Year ago |',
                '|---|---|---|---|---|---|---|']
        for d in rec['drivers']:
            fr = 'fraction' in str(d['unit']).lower()
            v = (lambda x: '-' if x is None else f'{x * 100:.1f}%') if fr else fm
            out.append(f"| {d['label']} | {d['unit']} | {v(d['q'])} | {v(d.get('guide_mid'))} | {fp(d.get('vs_guide'))} | {v(d['prev'])} | {v(d['yago'])} |")
    if rec.get('guides'):
        out += ['', '**Other guidance for the quarter**'] + [f"- {g['metric']}: {g['low']}-{g['high']} ({g['basis']}, {g['as_of']})" for g in rec['guides']]
    n = rec.get('next_quarter')
    if n:
        o, rl, st = n.get('ours') or {}, n.get('real') or {}, n.get('street') or {}
        out += ['', f"**Next quarter {n.get('quarter') or ''} (guided at this print; company basis EPS)**",
                '| | Revenue $M | EPS |', '|---|---|---|',
                f"| Ours (model) | {fm(o.get('revenue'))} | {f2(o.get('eps_company'), 3)} |",
                f"| Ours, real view | {fm(rl.get('revenue'))} | {f2(rl.get('eps_company'), 3)} |",
                f"| Street ({st.get('source') or 'none on file'}{', ' + et(n.get('street_utc')) if n.get('street_utc') else ''}) | {fm(st.get('revenue'))} | {f2(st.get('eps_company'), 3)} |",
                f"| Guide mid our number implies | {fm(o.get('implied_guide_revenue'))} | |"]
        if o.get('revenue') and st.get('revenue'):
            bm = n.get('eps_basis_mismatch')
            out.append(f"Ours vs Street: revenue {fp(pct(o['revenue'], st['revenue']))}, EPS "
                       + (f"not like-for-like: {bm}." if bm else f"{fp(pct(o.get('eps_company'), st.get('eps_company')))}."))
    im = rec.get('implied_move')
    extra = []
    if im: extra.append(f"options imply a {im['move'] * 100:.1f}% move to the {im.get('expiry')} expiry")
    if rec.get('expected_miss'): extra.append(f"expected-miss gap {rec['expected_miss']['gap_pct']}% ({'adds held' if rec['expected_miss']['hold'] else 'no add hold'})")
    if rec.get('flags'): extra.append('model flags: ' + ', '.join(rec['flags']))
    if rec.get('blocking'): extra.append('BLOCKING basis checks: ' + ', '.join(rec['blocking']))
    if rec.get('model_error'): extra.append('model not read: ' + rec['model_error'])
    if extra: out += ['', 'Also: ' + '; '.join(extra) + '.']
    return '\n'.join(out) + '\n'


# ---------- cache ----------
def load_cache(): return jl(OUT, {}) or {}


def build(D, days=DAYS):
    L = shared_json.load(LOG, depth=2); G = shared_json.load(GCL, depth=2)
    end = (_d(D) + dt.timedelta(days=days)).isoformat()
    syms = sorted({e['symbol'] for e in list((L.get('forward') or {}).values()) + list((L.get('rows') or {}).values())
                   if e.get('symbol') and D < (e.get('date') or '') <= end})
    recs = {}
    for s in syms:
        try: recs[s] = figures(s, (_d(D) + dt.timedelta(days=1)).isoformat(), L, G)
        except Exception as x: recs[s] = dict(symbol=s, error=f'build failed: {str(x)[:200]}')
    out = dict(note='Our figures vs Street vs whisper for names printing within days after D; valuation/preprint_figures.py.',
               D=D, days=days, built_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), names=recs)
    json.dump(out, open(OUT, 'w'), indent=1, default=str)
    md = [f"# Pre-print figures: prints {D} to {end} (built {et(out['built_utc'])})", '']
    md += [text(r) for r in sorted(recs.values(), key=lambda r: (r.get('date') or '9', r['symbol']))] or ['No prints in the window.']
    open(OUT[:-5] + '.md', 'w').write('\n'.join(md))
    return out


def lookup(sym):
    """Built live (about 2 seconds, so it always reads the newest model round and logs); the nightly cache only when that fails."""
    sym = sym.upper()
    try: return figures(sym, today())
    except Exception as x:
        c = (load_cache().get('names') or {}).get(sym)
        if c: c = dict(c); c['model_error'] = f'live build failed ({str(x)[:120]}); nightly cache built {c.get("built_utc")}'; return c
        raise


def main(a):
    if not a or a[0] in ('-h', '--help'): print(__doc__); return 0
    days = int(a[a.index('--days') + 1]) if '--days' in a else DAYS
    if a[0] == '--build':
        o = build(a[1], days)
        print(f"preprint_figures: {len(o['names'])} names printing within {days} days after {a[1]}: {', '.join(o['names']) or 'none'}")
        return 0
    if a[0] == '--upcoming':
        c = load_cache(); end = (dt.date.today() + dt.timedelta(days=days)).isoformat()
        rs = [r for r in (c.get('names') or {}).values() if today() <= (r.get('date') or '') <= end]
        print('\n'.join(text(r) for r in sorted(rs, key=lambda r: (r['date'], r['symbol']))) or f'No cached prints through {end}.')
        return 0
    for s in [x for x in a if not x.startswith('--') and not x.isdigit()]:
        print(text(lookup(s)))
    return 0


if __name__ == '__main__':
    import cli_words; cli_words.only('--build D [--days N]', '--upcoming [--days N]', 'SYM ...')
    sys.exit(main(sys.argv[1:]))
