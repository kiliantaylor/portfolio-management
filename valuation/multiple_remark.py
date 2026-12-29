"""Nightly re-mark of spot-derived exit multiples at each close (Kilian 2026-12-02 03:43Z: "my concern with our exit p/e
and other multiple forecasts is that they basically fluctuate with spot, so either re-mark them at each close or find a
better way to forecast multiples"; thread "Forecast exit multiples independent of spot").

Evidence (wrds/results/exit_multiple_anchor/README.md): no spot-free forecast of the 12-month-ahead multiple beats today's
multiple (own 5-year, sector through-cycle and fundamentals fits all lose, book names included), and a month-stale
multiple loses to a fresh one, mostly through stale consensus. So the booked multiple is kept current instead of replaced.

Usage: python3 multiple_remark.py D [SYM ...] [--dry-run] [--no-refresh]

Spec: data/multiple_remark.json, one entry per spot-derived leg (legs built from forecaster or judgment multiples are not
listed and stay as booked). For each live driver-model set (stake_marks.set_file; skipped while a name update is pending):

  X(t)        a price-type multiple per ticker at close t: 'pe' price / calendar-NTM consensus EPS from Yahoo, overseas
              peers too (yahoo_est.py, one dated reading a night; Kilian card 2026-12-29 'Switch to Yahoo', before it
              Zacks), 'ps' price / calendar-NTM consensus revenue ('pe@YYYY-MM-DD': the 12 months from that date, for a
              leg booked on one calendar year, GOOGL's CY2027) (data/estimates snapshots), both refreshed here unless
              --no-refresh, 'pfcf' price / NTM levered FCF = filed TTM FCF margin x consensus revenue of the fiscal year
              covering most of the NTM, both refreshed each night (peer_fcf_feed.py: XBRL as filed by that date, TSM's FS 6-K,
              S&P Global consensus via Stock Analysis), so peer FCF revisions and new filings move FCF legs between
              update rounds (automatic revisions: Kilian 2026-12-07 'can you automate this'; the price-over-FCF form was the
              thread's own choice, not his), 'evfcf' EV / NTM unlevered FCF = (market value + net debt + minorities + preferred)
              / (NTM FCF + after-tax net interest) (peer_fcf_feed.ev_inputs; Kilian 2026-11-17 'yes apply it to tech and
              software as suggested' = a 0.4 EV/FCF leg), 'pe_ttm' price / filed trailing diluted EPS, 'ev' EV with the denominator held (w x price ratio + 1 - w, w = market cap / EV at the
              struck close), 'px' price (denominator held: TTM figures, or no consensus feed). A ticker with no usable
              snapshot falls back to 'px' and is flagged.
  levels      a median compares companies, so every peer in it is in one true unit: 'pe', 'pe@', 'pe_ttm' and 'evfcf' are; any
              other X (price per share over a company total, a price-weighted EV, a raw price) is only good for one ticker's own
              change, so the leg states level0 {ticker: the multiple the round's peer table booked at the struck close} and the
              median is taken over level0 x (X tonight / X struck). A median not in one unit is an error: the leg keeps last
              night's value. A peer under a signed takeover (data/deal_targets.json, class target) leaves both medians from its
              announcement date (Kilian 2026-12-21).
  reference   X at the leg's struck close (the close the booked multiple was set on), consensus from the snapshot of
              the first re-mark (consensus revisions between the struck date and that first night are not captured;
              every later night is). A 'pe' reference struck on Zacks EPS is struck again from the Yahoo reading nearest
              to the day its Zacks figure was read (source, read_near), so no ratio holds both. Stored in
              the leg's remark block, reset whenever the booked value changes
              (a new round or a scoped fix) or the leg's x changes (re-struck on the same booked value).
  multiplier  mode k_rule: (X_own(t) / X_own(ref))^k x (median X_peers(t) / median X_peers(ref))^(1-k), k = the spec's exit_k, or Kilian's own pick for that leg (own_k)
              (0.9, Kilian card 2026-12-02); a leg booked at k_booked != k also takes gap_struck^(k - k_booked), gap_struck =
              own / peer median at its struck close (the booked figures); own null
              holds the own term (NVDA: own multiple kept pre-event, Kilian's event-factor cards); own: k = 1;
              peers: k = 0; follow: another leg's multiplier (follow_part 'peer' takes only its peer ratio); market: as
              k_rule with the peer median replaced by the median FCF multiple of the top-1000 US common (1 / median NTM FCF
              yield, data/market_fcf/median.json by market_fcf_feed.py), for FCF-yield legs of names without usable peers
              (Kilian card 2026-12-07 'Market median, k 0.9'; wrds/results/nonpeer_fcf_leg/README.md).
  value       booked x multiplier for a multiple, booked / multiplier for a yield (FCF yield); with offset o and growth
              factor g (a carded peer median less a fixed discount): ((booked / g + o) x multiplier - o) x g.

Writes the re-marked value into the leg (horizon_multiples[].value or segments[].multiple) with remark {booked_value,
value, date, struck, multiplier, own, peers, ...}, revalues the set (model_engine.py run U SYM) so combine.py reads it,
and writes runs/D/multiple_remark.json. Nightly step 2h3, after buyback_reprice.py.

Judgment alternatives that type a re-marked leg's figure (or a coupled item's) ride the same re-mark (follow_alts: struck_value
= the typed figure on the booked basis, struck_on = that booked figure, value = alt_map of it tonight), so they size their own
method, not the re-mark; alt_problems refuses one that is not (judgment_check.check). Also run by judgment_check.py size.

Coupled items (spec coupled[SYM]): an adjustment (or kind 'segment': a segment's ntm_metric) capitalised at a re-marked leg's
multiple, e.g. GOOGL's Waymo and Isomorphic loss add-backs that cancel the Other Bets loss at the same multiple, is re-marked
with it: value = fixed + sum(coef x the leg's value now). The spec must reproduce the booked item (fixed + coef x booked leg,
within tol, default $0.5M) or the item is left as is and reported; spec_problems refuses a round whose coupled entries do not
reproduce it, or whose loss add-back adjustments are in neither coupled nor held."""
import concurrent.futures as cf, contextlib, copy, datetime as dt, io, json, os, re, statistics, subprocess, sys, threading, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
import same, shared_json, yahoo_day
import yahoo_est
import model_engine as me
from stake_marks import set_file
from buyback_reprice import target
import peer_fcf_feed as PF
SPEC = os.path.join(HERE, 'data', 'multiple_remark.json')
EST = os.path.join(HERE, 'data', 'estimates')
YIELD = ('FCF yield',)
FIRST_REMARK = '2026-12-02'  # source: the first night of this re-mark (this file's docstring); a reference without a dated estimate was struck then or later
_px, _why = {}, {}  # closes by ticker; why a ticker's feed gave no close: {'blank': dates, 'last': last trade day} or {'error': text}
INDEX = {'T': '^N225', 'AS': '^AEX', 'DE': '^GDAXI', 'MC': '^IBEX'}  # each exchange's index: proof that it was closed on a day


def closes(t):
    if t in _px: return _px[t]
    out = {}
    f = os.path.join(HERE, 'data', f'daily_{t}.csv')
    if os.path.exists(f):
        for r in open(f).read().strip().split('\n')[1:]:
            c = r.split(',')
            try: out[c[0]] = float(c[4])
            except Exception: pass
    try:
        u = f'https://query1.finance.yahoo.com/v8/finance/chart/{t}?range=6mo&interval=1d'
        px, blank, last = yahoo_day.closes(json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30))['chart']['result'][0])
        for d, c in px.items(): out.setdefault(d, c)
        _why[t] = dict(blank=blank, last=last)
    except Exception as e: _why[t] = dict(error=f'{type(e).__name__}: {str(e)[:80]}')
    _px[t] = out; return out


def shut(t, D):
    """True when t's exchange held no session on D, on evidence: the exchange calendar for a US ticker; for another exchange its index,
    whose last trade is before D or which has bars on both sides of D and none on it. A currency pair has no exchange day."""
    if t.endswith('=X'): return True
    if '.' not in t: from holdings_stats import sessions; return not sessions(D, D)
    ix = INDEX.get(t.rsplit('.', 1)[1])
    if not ix: return False
    c = closes(ix); w = _why.get(ix) or {}
    if w.get('error') or D in c or D in w.get('blank', ()) or not w.get('last'): return False
    return w['last'] < D or (bool(c) and min(c) < D < max(c))


def close_day(t, D, exact=True):
    """(close, its date): D's official close; the last session before D only when exact is off and the exchange was shut on D. Otherwise it
    raises, naming ticker and day: an older day never stands in for a missing close (Kilian 2026-12-23)."""
    c = closes(t)
    if D in c: return c[D], D
    w = _why.get(t) or {}; fix = f'; take the row from Twelve Data into data/daily_{t}.csv'
    if w.get('error'): raise ValueError(f"no {D} close for {t}: feed failed, {w['error']}{fix}")
    if exact or D in w.get('blank', ()) or not shut(t, D): raise ValueError(f'no {D} close for {t}{fix}')
    ks = [k for k in sorted(c) if k <= D]
    if not ks: raise ValueError(f'no close on or before {D} for {t}')
    return c[ks[-1]], ks[-1]


def close(t, D, exact=True): return close_day(t, D, exact)[0]


def ntm(t, D, key):
    """Calendar-NTM consensus from D (fiscal-year records of data/estimates/t.json, each weighted by its overlap with
    [D, D + 365] / its length): the same window peers.py uses. None if the snapshot does not cover the window. The 'ps' legs' revenue;
    the 'pe' legs' EPS is yahoo_est.ntm."""
    f = os.path.join(EST, f'{t}.json')
    if not os.path.exists(f): return None, None
    d = json.load(open(f)); recs = sorted((r for r in d.get('records', []) if r.get('horizon') == 'fiscal year' and r.get(key) not in (None, '')),
                                          key=lambda r: r['date'])
    t0 = dt.date.fromisoformat(D); t1 = t0 + dt.timedelta(days=365); tot = 0.0; cov = 0
    for r in recs:
        e = dt.date.fromisoformat(r['date']); s = e - dt.timedelta(days=365)
        ov = (min(e, t1) - max(s, t0)).days
        if ov > 0: tot += float(r[key]) * ov / (e - s).days; cov += ov
    return (tot, d.get('retrieved_utc')) if cov >= 360 else (None, d.get('retrieved_utc'))


def X(t, D, kind, w=None, ref=None, exact=True, inp=None, struck=None, near=None):
    """Price-type multiple of ticker t at close D. Returns dict(x, price, basis, ...). near: a 'pe' takes the estimates read nearest to that day."""
    p = close(t, D, exact and '.' not in t)  # a non-US listing takes its last close on or before D (its session ends first)
    if kind.split('@')[0] in ('pe', 'ps'):  # 'pe@2027-01-01': a fixed window from that date (a leg booked on one calendar year)
        start = kind.split('@')[1] if '@' in kind else D; eps = kind.startswith('pe'); src = dict(source='Yahoo') if eps else {}
        v, ret = yahoo_est.ntm(t, start, D, close, near) if eps else ntm(t, start, 'revenue_estimate_average')
        if v and v > 0: return dict(x=p / v, price=p, basis=kind, denom=round(v, 4), snapshot=ret, **src)
        return dict(x=p, price=p, basis='px', flag=f'no usable {kind} consensus snapshot: price only', **src)
    if kind == 'pe_ttm':
        f = {x['key']: x['value'] for x in PF.S.build(t, asof=D)['facts']}; fy = sorted(k for k in f if k.startswith('diluted_shares_wavg_fy'))
        sh = f.get('diluted_shares_wavg_q') if 'net_income_ytd' in f else f.get(fy[-1]) if fy else None  # no 10-Q since the 10-K: the trailing year is the fiscal year
        if sh and f.get('net_income_ttm', 0) > 0: return dict(x=p / (f['net_income_ttm'] / sh), price=p, basis='pe_ttm', denom=round(f['net_income_ttm'] / sh, 4))
        return dict(x=p, price=p, basis='px', out=True, flag='no positive filed trailing EPS')
    if kind == 'evfcf':
        late = []
        def fx(pair):
            c, d = close_day(pair, D, False)
            if d != D: late.append(f'{pair}: no {D} rate, rate of {d}')
            return c
        f = PF.ev_fcf(t, D, p, inputs=inp, struck=struck, fx=fx)
        if f.get('x'): return dict({**f, **({'note': '; '.join(([f['note']] if f.get('note') else []) + late)} if late else {})}, price=p, basis='evfcf')
        return dict(x=p, price=p, basis='px', out=bool(f.get('nonpositive')), flag=f"no peer EV/FCF ({f.get('error')}): price only")
    if kind == 'pfcf':  # price / NTM levered FCF = filed TTM FCF margin x consensus revenue (peer_fcf_feed.py); price over cash flow, never Kilian's pick: he approved EV/FCF, 'evfcf', 2026-11-17
        f = PF.ntm_fcf(t, D)
        if f.get('fcf') and f['fcf'] > 0:
            return dict(x=p / f['fcf'], price=p, basis='pfcf', denom=f['fcf'], margin=round(f['margin'], 6), margin_end=f.get('margin_end'),
                        rev=f['rev'], rev_fy=f['rev_fy'], rev_updated=f.get('rev_updated'))
        return dict(x=p, price=p, basis='px', flag=f"no peer NTM FCF ({f.get('error', 'not positive')}): price only")
    if kind == 'ev':
        return dict(x=w * p + (1 - w) * (ref or p), price=p, basis='ev', w=w)  # EV in units of the struck market cap / w
    return dict(x=p, price=p, basis='px')


def consensus_date(t, kind):
    """Date the consensus figure behind t's multiple was last read: Yahoo's EPS for 'pe', revenue for 'ps', the S&P Global snapshot for the
    cash flow kinds. None for a kind that uses no consensus, or a ticker with no snapshot (figures typed in the leg)."""
    k = kind.split('@')[0]
    if k == 'pe': return yahoo_est.last_day(t)
    f = os.path.join(EST if k == 'ps' else PF.SA, f'{t}.json')
    if k not in ('ps', 'pfcf', 'evfcf') or not os.path.exists(f): return None
    d = json.load(open(f)); r = (d.get('revenue_retrieved_utc') if k == 'ps' else None) or d.get('retrieved_utc')
    return r and r[:10]


def oldest(D, dates):
    """The oldest date before D, or None."""
    return min((x for x in dates if x and x < D), default=None)


MARKET_MAX_AGE = 7  # days: an older market median is not used (the leg keeps last night's value, reported)


TRUE_UNIT = ('pe', 'pe_ttm', 'evfcf')  # units a median may compare across companies as they are ('pe@DATE' counts as 'pe')
TARGETS = os.path.join(HERE, 'data', 'deal_targets.json')
SCAN = os.path.join(HERE, 'data', 'deal_filings.json')


def signed_targets(D):
    """{symbol: announcement date} of the peers under a signed takeover on D (data/deal_targets.json, one row per deal)."""
    try: rows = shared_json.load(TARGETS, dict(deals=[]), depth=1)['deals']
    except FileNotFoundError: return {}
    return {x['symbol']: x['announced'] for x in rows if x['class'] == 'target' and x['announced'] <= D and not (x.get('ended') and x['ended'] <= D)}


def peer_levels(leg, ps, refs, now):
    """(struck levels, tonight's levels, error): every peer's multiple in one true unit at both dates."""
    l0 = leg.get('level0')
    if l0: return [l0[t] for t in ps], [l0[t] * now[t]['x'] / refs[t]['x'] for t in ps], None
    units = {refs[t]['basis'].split('@')[0].split('/')[0] for t in ps}
    if len(ps) > 1 and (len(units) > 1 or not units <= set(TRUE_UNIT)):
        return None, None, (f"peer median mixes units {sorted(units)} ({', '.join(t + ' ' + refs[t]['basis'] for t in ps)}): state level0 (each peer's booked multiple)")
    return [refs[t]['x'] for t in ps], [now[t]['x'] for t in ps], None


def market_ratio(struck, D, ev=False):
    """Mode 'market' (Kilian card 2026-12-07 'Market median, k 0.9'): the anchor ratio = median FCF multiple of the top-1000 US
    common at D / at the struck close = median yield(struck) / median yield(D), from data/market_fcf/median.json
    (market_fcf_feed.py, nightly 2h2b). The struck close needs its own entry; D takes the latest on or before it, flagged when not
    D itself and refused when over MARKET_MAX_AGE days old. Returns (dict(ratio, ...), None) or (None, why)."""
    import market_fcf_feed as MF
    r1 = MF.median_on(D, ev=ev)
    if not r1: return None, f'no market median FCF yield on or before {D}'
    lst = MF.list_on(r1[0])  # both medians from the same stock list (2026-12-22): a change of list is not a market move
    r0 = MF.median_on(struck, exact=True, ev=ev, lst=lst)
    if not r0: return None, f'no market median FCF yield for the struck close {struck} on the {lst} stock list (market_fcf_feed.py {struck})'
    age = (dt.date.fromisoformat(D) - dt.date.fromisoformat(r1[0])).days
    if age > MARKET_MAX_AGE: return None, f'market median FCF yield last written {r1[0]}, {age} days before {D}: market_fcf_feed.py failed'
    flags = [] if r1[0] == D else [f'market median from {r1[0]} (no {D} entry)']
    e = (MF._json(MF.SERIES, {}).get('series') or {}).get(r1[0]) or {}; c = e.get('coverage') or {}; n = c.get('carried_consensus_pages') or 0
    if n: flags.append(f"market median {r1[0]}: {n} of {e['n_valid']} consensus pages carried, oldest {c.get('carried_oldest')}")
    old = r1[0] if r1[0] < D else c.get('carried_oldest') if n and n == e['n_valid'] else None  # every page old, not a share of them
    return dict(ratio=r0[1] / r1[1], median_yield_struck=r0[1], median_yield_now=r1[1], now_date=r1[0], flags=flags, **({'consensus_from': old} if old else {})), None


def ev_weight(t, sym, mi, D_struck):
    if t == sym:
        b = mi.get('balance') or {}; sh = (mi.get('shares') or {}).get('diluted_now')
        cap = close(t, D_struck, False) * sh; oth = (b.get('net_debt') or 0) + (b.get('minorities') or 0) + (b.get('preferred') or 0)
        return cap / (cap + oth)
    import glob
    for f in sorted(glob.glob(os.path.join(HERE, 'runs', '*', '*', 'peers.json')), reverse=True):
        try: pe = next((p for p in json.load(open(f))['peers'] if p['symbol'] == t), None)
        except Exception: continue
        if pe:
            fx = {x['key']: x['value'] for x in pe['facts']}
            if fx.get('mcap') and fx.get('ev'): return fx['mcap'] / fx['ev']
    return 1.0


def locate(mi, leg):
    if leg.get('segment'):
        seg = next((s for s in mi.get('segments') or [] if s['name'].startswith(leg['segment'])), None)
        return (seg, 'multiple') if seg else (None, None)
    if leg.get('sotp'):  # a SOTP part built on a leg's multiple (META's Family of Apps EV/EBIT = core P/E x (1 - tax), 2026-12-10)
        p_ = next((p_ for p_ in (mi.get('sotp') or {}).get('parts') or [] if p_['name'].startswith(leg['sotp']) and 'multiple' in p_), None)
        return (p_, 'multiple') if p_ else (None, None)
    hms =[h for h in mi.get('horizon_multiples') or [] if h['metric'] == leg['metric']]
    j = leg.get('index', 0)
    return (hms[j], 'value') if len(hms) > j else (None, None)


def legkey(leg): return leg.get('segment') or ('sotp:' + leg['sotp'] if leg.get('sotp') else f"{leg['metric']}#{leg.get('index', 0)}")


def remark_value(booked, m, offset=0.0, growth=1.0, yield_leg=False):
    """A leg's live figure from its booked figure and tonight's multiplier: the one formula remark_set, book and the checks use
    (decision_proof.py, 2026-12-21): offset leg ((b / g + o) x m - o) x g; a yield leg b / m; otherwise b x m. Rounded to 6
    places as the live field is written."""
    b = float(booked)
    new = ((b / growth + offset) * m - offset) * growth if offset else (b / m if yield_leg else b * m)
    return round(new, 6)


def remark_set(sym, D, legs, mi, exit_k=0.9, coupled=None):
    """Mutates mi's legs; returns the per-leg report."""
    rep = {}; mults = {}
    for leg in sorted(legs, key=lambda l: l['mode'] == 'follow'):
        node, fld = locate(mi, leg); key = legkey(leg)
        if node is None: rep[key] = dict(error='leg not in the set'); continue
        rm = node.get('remark') or {}
        same = bool(rm) and float(node[fld]) == float(rm.get('value', -1e18))  # the value is still last night's re-mark
        booked = float(rm['booked_value']) if same else float(node[fld])
        fresh = not same or rm.get('struck') != leg['struck'] or rm.get('x') != leg.get('x')  # a new basis (x) re-strikes its references on the booked value
        if leg['mode'] == 'follow':
            src = mults.get(leg['follow'])
            if src is None: rep[key] = dict(error=f"follow: leg {leg['follow']} not re-marked"); continue
            m = follow_multiplier(leg, src['multiplier'], src['peer_ratio'])
            info = dict(follow=leg['follow'], follow_part=leg.get('follow_part', 'multiplier'), **({'equity_share': leg['equity_share']} if leg.get('equity_share') else {}), **({'consensus_from': src['consensus_from']} if src.get('consensus_from') else {}))
        else:
            kind = leg['x']; own = leg.get('own') if leg['mode'] in ('k_rule', 'own', 'market') else None
            k = {'k_rule': leg.get('k', exit_k), 'market': leg.get('k', exit_k), 'own': 1.0, 'peers': 0.0}[leg['mode']]
            refs = {} if fresh else dict(rm.get('ref') or {}); was = dict(refs); near = {t: r['read_near'] for t, r in refs.items() if r.get('read_near')}
            if kind.split('@')[0] == 'pe':  # 2026-12-29 (Kilian card 'Switch to Yahoo'): a reference on Zacks EPS, or on price for want of it, is struck again on Yahoo's
                for t in [t for t, r in refs.items() if r.get('source') != 'Yahoo']:
                    near[t] = (refs.pop(t).get('snapshot') or '')[:10] or max(leg['struck'], FIRST_REMARK)
            peers = leg.get('peers') or [] if leg['mode'] not in ('own', 'market') else []
            now, flags = {}, []; gone = signed_targets(D); IN = leg.get('inputs') or {}
            for t in peers:
                if t in gone: flags.append(f'{t}: under a signed takeover since {gone[t]}: out of both medians')
                elif leg.get('level0') and t not in leg['level0']: flags.append(f'{t}: no booked multiple (level0): out of both medians')
            peers = [t for t in peers if t not in gone and not (leg.get('level0') and t not in leg['level0'])]
            tick = ([own] if own else []) + peers; at = lambda t: {'near': near[t]} if t in near else {}
            for t in tick:
                try:
                    if t not in refs:
                        # a leg booked on its own EV basis (DY's pro-forma EV, 2026-12-10) states that ticker's w in spec w{}
                        w = ((leg.get('w') or {}).get(t) or ev_weight(t, sym, mi, leg['struck'])) if kind == 'ev' else None
                        r0 = X(t, leg['struck'], kind, w, exact=False, inp=IN.get(t), struck=leg['struck'], **at(t)); r0.update(date=leg['struck'], **({'read_near': near[t]} if t in near else {})); refs[t] = r0
                    elif refs[t].get('basis') == 'px' and refs[t].get('flag') and kind != 'px':
                        # 2026-12-07: a reference struck price-only because its consensus was missing (Zacks sales null
                        # 12-06) re-strikes once a snapshot is usable, from that snapshot (the first-re-mark rule above),
                        # instead of price-chaining for good; tonight's ratio is still the price ratio, revisions count after
                        r1 = X(t, leg['struck'], kind, None, exact=False, inp=IN.get(t), struck=leg['struck'], **at(t))
                        if r1['basis'] != 'px':
                            r1['date'] = leg['struck']; r1['restruck'] = D; refs[t] = r1; flags.append(f'{t}: reference re-struck on {kind} (was price only)')
                    r0 = refs[t]
                    n = X(t, D, kind, r0.get('w'), r0.get('price'), inp=IN.get(t), struck=leg['struck'])
                    if n.get('flag') and not r0.get('flag'): flags.append(f"{t}: {n['flag']}")  # consensus missing tonight only
                    if n.get('note'): flags.append(f"{t}: {n['note']}")
                    if '.' in t and (shown := close_day(t, D, False)[1]) != D: flags.append(f'{t}: exchange closed on {D}, close of {shown}')
                    if t != own and not leg.get('level0') and kind.split('@')[0] in TRUE_UNIT and (n.get('out') or r0['basis'] == 'px'):
                        # no multiple to compare (a loss, negative cash flow, or no figure at the struck close): out of BOTH medians;
                        # only a failed read tonight of a peer that has a struck multiple is carried on price
                        flags.append(f"{t}: {n.get('flag') if n.get('out') else r0.get('flag')}: out of both medians"); continue
                    if n['basis'] != r0['basis']:  # a snapshot appeared or vanished: chain on price for this ticker
                        n = dict(x=r0['x'] * n['price'] / r0['price'], price=n['price'], basis=r0['basis'] + '/px-chain'); flags.append(f'{t}: basis changed, price-chained')
                    now[t] = n
                    if r0.get('flag'): flags.append(f"{t}: {r0['flag']}")
                except Exception as e: flags.append(f'{t}: {str(e)[:120]}')
            for t in tick:  # its close or exchange rate failed tonight: the old reference waits, with its date, for the next night
                if t not in refs and t in was: refs[t] = was[t]
            own_ratio = (now[own]['x'] / refs[own]['x']) if own and own in now else 1.0
            if own and own not in now: rep[key] = dict(error=f'own {own} has no close', flags=flags); continue
            ps = [t for t in peers if t in now and t in refs]
            if leg['mode'] not in ('own', 'market') and len(ps) < max(1, (len(peers) + 1) // 2):
                rep[key] = dict(error=f'only {len(ps)} of {len(peers)} peers priced', flags=flags); continue
            if leg['mode'] == 'market':  # Kilian card 2026-12-07 'Market median, k 0.9': the anchor is the top-1000 median (market_fcf_feed.py)
                mk, err = market_ratio(leg['struck'], D, ev=kind == 'evfcf')
                if err: rep[key] = dict(error=err, flags=flags); continue
                peer_ratio = mk['ratio']; flags += mk['flags']
            else:
                a_, b_, err = peer_levels(leg, ps, refs, now) if ps else ([1.0], [1.0], None)
                if err: rep[key] = dict(error=err, flags=flags); continue
                peer_ratio = statistics.median(b_) / statistics.median(a_)
            m = own_ratio ** k * peer_ratio ** (1 - k)
            if leg['mode'] == 'k_rule' and leg.get('k_booked') is not None and leg['k_booked'] != k:  # Kilian card 2026-12-02 'k 0.9':
                m *= leg['gap_struck'] ** (k - leg['k_booked'])  # a leg booked at another k moves to exit_k on its struck own/median gap
            old = oldest(D, [consensus_date(t, kind) for t in ([own] if own else []) + ps if now[t]['basis'] == kind] + ([mk.get('consensus_from')] if leg['mode'] == 'market' else []))
            info = dict(k=k, **({'k_card': leg['k_card']} if leg.get('k_card') else {}), k_booked=leg.get('k_booked'), gap_struck=leg.get('gap_struck'), own=own, own_ratio=round(own_ratio, 5), peer_ratio=round(peer_ratio, 5), ratios=[own_ratio, peer_ratio], peers_used=ps, flags=flags,
                        **({'market': mk} if leg['mode'] == 'market' else {}), **({'median_struck': round(statistics.median(a_), 4), 'median_now': round(statistics.median(b_), 4)} if ps else {}),
                        ref={t: refs[t] for t in tick if t in refs}, now={t: now[t] for t in now}, **({'consensus_from': old} if old else {}))
            mults[key] = dict(multiplier=m, peer_ratio=peer_ratio, consensus_from=old)
        o = leg.get('offset', 0.0)
        g = ((mi.get('comps_summary') or {}).get('growth_term') or {}).get('factor') or leg.get('growth', 1.0)  # the set's own factor (exit_growth.py)
        y = (leg.get('metric') in YIELD)
        new = remark_value(booked, m, o, g, y)
        node[fld] = round(new, 6)
        # the multiplier is stored unrounded (2026-12-21, decision_proof.py): every live figure is remark_value of the stored block
        node['remark'] = as_before(dict(booked_value=booked, value=node[fld], date=D, struck=leg['struck'], multiplier=m, mode=leg['mode'],
                              x=leg.get('x'), by='multiple_remark.py', **({'offset': o, 'growth': g} if o else {}), **info), node.get('remark'))
        rep[key] = dict(booked=booked, value=node[fld], multiplier=round(m, 5), move=round(new / booked - 1, 4), **{k_: v for k_, v in info.items() if k_ not in ('ref', 'now')})
    for c in coupled or []:  # after the legs: a coupled item reads its legs' re-marked values
        rep['coupled:' + c['target']] = remark_coupled(mi, c, D)
    return rep


def leg_node(mi, key):
    """The leg a coupled term names (a legkey: 'P/E#0' or a segment name prefix) -> (node, field)."""
    if '#' in key:
        m, j = key.rsplit('#', 1); return locate(mi, dict(metric=m, index=int(j)))
    return locate(mi, dict(segment=key))


def coupled_node(mi, c):
    if c.get('kind', 'adjustment') == 'adjustment':
        return next((a for a in mi.get('adjustments') or [] if a['name'].startswith(c['target'])), None), 'value'
    return next((s for s in mi.get('segments') or [] if s['name'].startswith(c['target'])), None), 'ntm_metric'


def booked_of(node, fld):
    rm = node.get('remark') or {}
    return float(rm['booked_value']) if rm and float(node[fld]) == float(rm.get('value', -1e18)) else float(node[fld])


def coupled_check(mi, c):
    """None if the coupled spec reproduces the booked item (fixed + sum coef x booked leg value, within tol $M), else why not."""
    node, fld = coupled_node(mi, c)
    if node is None: return f"coupled {c.get('kind', 'adjustment')} {c['target']!r} is not in the set"
    tot = float(c.get('fixed', 0.0))
    for t in c['terms']:
        ln, lf = leg_node(mi, t['leg'])
        if ln is None: return f"coupled {c['target']!r}: leg {t['leg']} is not in the set"
        tot += float(t['coef']) * booked_of(ln, lf)
    b = booked_of(node, fld)
    # the coupled figure printed as the booked one is written, == (RULES 54). An exact tie (43,566.25 at one decimal) was booked by
    # Python's round() as 43,566.2 (half-even) while printed() rounds half-up to 43,566.3: both are that exact figure written to the
    # booked decimals, so either rounding of the tie is the same number (AMZN 12-02 Leo add-back, 2026-12-15). No other gap passes.
    _d = same.decimals(b)
    if not (same.same_printed(tot, b, _d) or same.printed(tot, _d) - same.printed(b, _d) == same.Decimal(1).scaleb(-_d)
            and same._d(tot) * 10 ** (_d + 1) % 10 == 5 and same._d(round(tot, _d)) == same._d(b)):
        return f"coupled {c['target']!r}: fixed + coef x booked leg = {tot:,.1f} but the set books {b:,.1f}: re-state fixed/coef for this round"
    return None


def as_before(new, old):
    """new with the keys old has first, in old's order: every version of this file wrote the block in its own order, and the save refused the nightly's Applied Materials and Credo sets for it (2026-12-28)."""
    if not isinstance(new, dict) or not isinstance(old, dict): return [as_before(a, b) for a, b in zip(new, old)] + new[len(old):] if isinstance(new, list) and isinstance(old, list) else new
    return {k: as_before(new[k], old[k]) if k in old else new[k] for k in [k for k in old if k in new] + [k for k in new if k not in old]}


def remark_coupled(mi, c, D):
    """An item capitalised at a leg's multiple (a loss add-back that cancels a segment's loss) moves with that leg:
    value = fixed + sum(coef x the leg's value now). Left as is, with an error, if the spec does not reproduce the booked item."""
    bad = coupled_check(mi, c)
    if bad: return dict(error=bad)
    node, fld = coupled_node(mi, c); booked = booked_of(node, fld)
    new = float(c.get('fixed', 0.0)); terms = []
    for t in c['terms']:
        ln, lf = leg_node(mi, t['leg']); lb, lv = booked_of(ln, lf), float(ln[lf])
        new += float(t['coef']) * lv; terms.append(dict(leg=t['leg'], coef=t['coef'], leg_booked=lb, leg_now=lv))
    node[fld] = round(new, 4)
    node['remark'] = as_before(dict(booked_value=booked, value=node[fld], date=D, by='multiple_remark.py', coupled=True, fixed=c.get('fixed', 0.0), terms=terms), node.get('remark'))
    return dict(booked=booked, value=node[fld], move=round(new / booked - 1, 4) if booked else None, terms=terms)


# ---- Judgment alternatives follow the re-mark (2026-12-02, COHR optics fix f82cf2d) ----
# An alternative that types a re-marked leg's multiple (horizon_multiples[0].value = 20.07x against the booked 19.54x) was struck
# on the booked basis. Left as typed while the leg re-marks each close, it sizes the re-mark itself (COHR: -12% to -20%), not its
# own method, and can cross the card threshold (RULES 4) by mistake. follow_alts re-bases every typed value patch on a re-marked leg
# or coupled item with the same map the leg took tonight (alt_map), keeping the typed figure as struck_value and the booked figure
# it was struck against as struck_on; alt_problems refuses a patch that is not on tonight's re-mark (judgment_check.check, test).
# Write a new alternative on the booked basis (the leg's remark.booked_value); 'scale' patches follow the leg by themselves.
ALT_KINDS = ('alternatives', 'rejected_alternatives')


def _parent(path):
    """'horizon_multiples[metric=P/E].value' -> ('horizon_multiples[metric=P/E]', 'value'); None for a slice/index ending."""
    if '.' not in path: return None
    a, k = path.rsplit('.', 1)
    return (a, k) if k and '[' not in k else None


def _node(RI, parent):
    import alt_base
    n = alt_base._get(RI, parent)
    return n if isinstance(n, dict) else None


def option_mark(rm, k):
    """The re-mark block once an option deciding k is booked on the leg: the same own and peer moves at that k, with no carry from an older one
    (2026-12-23). No k: the block as it is. Sizing, its check and booking all use it."""
    if k is None or rm.get('coupled') or rm.get('mode') not in ('k_rule', 'market'): return rm
    own, peer = rm.get('ratios') or (rm['own_ratio'], rm['peer_ratio'])  # blocks before 2026-12-23 hold them at 5 places
    new = {x: v for x, v in rm.items() if x != 'k_card'}
    return dict(new, k=k, multiplier=own ** k * peer ** (1 - k), **({'k_booked': k} if rm['mode'] == 'k_rule' else {}))


def follow_multiplier(leg, multiplier, peer_ratio):
    """The multiplier of a leg that follows another: the followed leg's, or its peer part; an EV multiple following a P/E moves on the equity
    part of EV only."""
    m = peer_ratio if leg.get('follow_part') == 'peer' else multiplier
    return leg['equity_share'] * m + 1 - leg['equity_share'] if leg.get('equity_share') else m


def move_followers(mi, sym, spec, leg):
    """After an option changed the k of `leg`: the legs that follow it move with its new multiplier, as the night's re-mark will."""
    src = locate(mi, leg)[0]['remark']
    for l in (spec.get('names') or {}).get(sym) or []:
        if l['mode'] != 'follow' or l.get('follow') != legkey(leg): continue
        n, f = locate(mi, l); rm = live_remark(n, f)
        if rm is None: continue
        rm['multiplier'] = follow_multiplier(l, src['multiplier'], (src.get('ratios') or [0, src['peer_ratio']])[1])
        n[f] = rm['value'] = remark_value(rm['booked_value'], rm['multiplier'], rm.get('offset', 0.0), rm.get('growth', 1.0), l.get('metric') in YIELD)


def live_remark(node, key):
    """The node's remark block when the re-mark is live on node[key] (node[key] == remark.value), else None."""
    rm = (node or {}).get('remark') if isinstance(node, dict) else None
    if not rm or rm.get('by') != 'multiple_remark.py' or not isinstance(node.get(key), (int, float)): return None
    return rm if float(node[key]) == float(rm.get('value', -1e18)) else None


def alt_map(rm, v, spec_leg=None):
    """A figure struck on the booked basis -> the same figure on tonight's re-mark, by the map the leg took (booked -> value):
    coupled item fixed + (v - fixed) x sum(coef x leg now) / sum(coef x leg booked) (the alternative's own capitalised amount
    at the legs' re-marked multiples); offset leg ((v / g + o) x m - o) x g; otherwise v x value / booked (a multiple x m, a
    yield / m: the same ratio)."""
    v = float(v)
    if rm.get('coupled'):
        f = float(rm.get('fixed', 0.0)); sb = sum(t['coef'] * t['leg_booked'] for t in rm['terms']); sn = sum(t['coef'] * t['leg_now'] for t in rm['terms'])
        return f + (v - f) * sn / sb if sb else v
    o = rm.get('offset', (spec_leg or {}).get('offset', 0.0)); g = rm.get('growth', (spec_leg or {}).get('growth', 1.0))
    if o: return remark_value(v, rm['multiplier'], o, g)
    return v * float(rm['value']) / float(rm['booked_value'])


def _alt_patches(d):
    for it in d.get('judgment_alternatives') or []:
        for kind in ALT_KINDS:
            for a in it.get(kind) or []:
                for pt in a.get('patch') or []:
                    yield it, a, pt


def _spec_leg(sym, node, spec):
    if not sym or not spec: return None
    for l in (spec.get('names') or {}).get(sym) or []:
        if l.get('offset') and node.get('metric') == l.get('metric'): return l
    return None


def alt_value(rm, struck_value, leg, k=None, yld=False):
    """The value an alternative's patch takes on a re-marked leg: alt_map stored at 6 places. follow_alts writes it and
    alt_problems checks it with this one function, so the two are identical (RULES 54)."""
    new = option_mark(rm, k)
    return round(alt_map(rm, struck_value, leg), 6) if new is rm else remark_value(struck_value, new['multiplier'], rm.get('offset', 0.0), rm.get('growth', 1.0), yld)


def follow_alts(d, sym=None, spec=None):
    """Re-base every typed value patch on a re-marked leg / coupled item onto tonight's re-mark (in place). Returns the list of
    {item, aid, path, struck_value, value_was, value} it moved. Patches it cannot place (struck on another booked figure) are left
    for alt_problems to refuse."""
    RI = ((d.get('model') or {}).get('reconciled_inputs')) or {}; out = []
    try: spec = spec or json.load(open(SPEC))
    except Exception: spec = {}
    for it, a, pt in _alt_patches(d):
        pk = _parent(pt.get('path', ''))
        if not pk or 'value' not in pt or not isinstance(pt['value'], (int, float)) or isinstance(pt['value'], bool): continue
        node = _node(RI, pk[0])
        if node is None or not isinstance(node.get('remark'), dict) or node['remark'].get('by') != 'multiple_remark.py': continue
        rm = live_remark(node, pk[1]); was = pt['value']
        if rm is None:  # the leg is not re-marked tonight (booked moved since): only a patch struck on the figure booked now is placed
            if 'struck_value' in pt and float(pt.get('struck_on', -1e18)) == float(node[pk[1]]): pt['value'] = pt['struck_value']
            if pt['value'] != was: out.append(dict(item=it.get('item'), aid=a.get('aid'), path=pt['path'], struck_value=pt.get('struck_value'), value_was=was, value=pt['value']))
            continue
        if 'struck_value' not in pt: pt['struck_value'] = pt['value']; pt['struck_on'] = rm['booked_value']
        elif 'struck_on' not in pt: pt['struck_on'] = rm['booked_value']  # COHR f82cf2d stamped struck_value against the booked 19.54x
        if float(pt['struck_on']) != float(rm['booked_value']): continue  # struck on another booked figure: refused, not guessed
        pt['value'] = alt_value(rm, pt['struck_value'], _spec_leg(sym, node, spec), a.get('k'), node.get('metric') in YIELD); pt['remark_date'] = rm.get('date')
        if pt['value'] != was: out.append(dict(item=it.get('item'), aid=a.get('aid'), path=pt['path'], struck_value=pt['struck_value'], value_was=was, value=pt['value']))
    return out


def alt_problems(d, sym=None, spec=None):
    """Refusals (rule alt-remark): a typed value patch on a re-marked leg or coupled item that is not on tonight's re-mark, i.e.
    it would size the re-mark instead of its own method: not stamped (struck_value / struck_on), struck on another booked
    figure than the leg's, or value != alt_map(struck_value)."""
    RI = ((d.get('model') or {}).get('reconciled_inputs')) or {}; V = []
    try: spec = spec or json.load(open(SPEC))
    except Exception: spec = {}
    for it, a, pt in _alt_patches(d):
        pk = _parent(pt.get('path', ''))
        if not pk or 'value' not in pt or not isinstance(pt['value'], (int, float)) or isinstance(pt['value'], bool): continue
        node = _node(RI, pk[0])
        if node is None or not isinstance(node.get('remark'), dict) or node['remark'].get('by') != 'multiple_remark.py': continue
        where = f"{it.get('item')}: {a.get('aid') or (a.get('build') or '')[:50]}: {pt['path']}"
        rm = live_remark(node, pk[1]); cur = float(node[pk[1]])
        if rm is None:
            if 'struck_value' in pt and float(pt.get('struck_on', -1e18)) != cur:
                V.append(dict(rule='alt-remark', where=where, why=f"typed against a booked {pt.get('struck_on')}, but the leg now books {cur}: rebuild the alternative on today's booked figure"))
            continue
        if 'struck_value' not in pt or 'struck_on' not in pt:
            V.append(dict(rule='alt-remark', where=where, why=f"typed {pt['value']} on a leg re-marked {rm['booked_value']} -> {rm['value']} ({rm.get('date')}) with no struck_value/struck_on: it sizes the re-mark, not its own method (multiple_remark.follow_alts places it)"))
            continue
        if float(pt['struck_on']) != float(rm['booked_value']):
            V.append(dict(rule='alt-remark', where=where, why=f"struck on a booked {pt['struck_on']}, but the leg is booked at {rm['booked_value']}: rebuild the alternative on the booked figure"))
            continue
        want = alt_value(rm, pt['struck_value'], _spec_leg(sym, node, spec), a.get('k'), node.get('metric') in YIELD)  # the same function follow_alts writes with (RULES 54)
        if float(pt['value']) != want:  # the struck value IS alt_map's figure (RULES 54)
            V.append(dict(rule='alt-remark', where=where, why=f"value {pt['value']} is not the struck {pt['struck_value']} on the {rm.get('date')} re-mark ({want:.6f}): it sizes the re-mark, not its own method (multiple_remark.follow_alts)"))
    return V


def set_legs(mi):
    """Every multiple-bearing leg key of a set (the keys data/multiple_remark.json uses)."""
    out, seen = [], {}
    for h in mi.get('horizon_multiples') or ([mi['horizon_multiple']] if mi.get('horizon_multiple') else []):
        j = seen.get(h['metric'], 0); seen[h['metric']] = j + 1; out.append(f"{h['metric']}#{j}")
    out += [g['name'] for g in mi.get('segments') or [] if 'multiple' in g]
    out += ['sotp:' + p_['name'] for p_ in (mi.get('sotp') or {}).get('parts') or [] if p_.get('method', 'multiple') == 'multiple']
    return out


def spec_problems(U, sym, mi, spec=None):
    """name_update.py finish refuses a round whose spec entry is stale (Kilian 2026-12-02 thread: a new round must say which of
    its legs re-mark at each close): data/multiple_remark.json rounds[SYM] must be U, every spec leg must exist in the round's
    set, and every other multiple leg of the set must be listed in held[SYM] with why it is not spot-derived."""
    spec = spec or json.load(open(SPEC)); P = []
    if (spec.get('rounds') or {}).get(sym) != U:
        P.append(f"data/multiple_remark.json rounds.{sym} is {(spec.get('rounds') or {}).get(sym)!r}, not this round {U}: re-state this round's legs (struck close, peers, mode) or mark them held")
    legs = (spec.get('names') or {}).get(sym) or []; held = (spec.get('held') or {}).get(sym) or {}
    have = set_legs(mi); covered = set()
    scan = shared_json.load(SCAN, depth=2)
    cand = scan.get('peer_candidates') or []
    mine = {t for l in legs for t in l.get('peers') or []}
    for t, d_ in signed_targets(dt.date.today().isoformat()).items():
        if t in mine: P.append(f'peer {t} is under a signed takeover since {d_}: take it out of names.{sym} peers and re-state the leg (Kilian 2026-12-21)')
    for t in sorted(mine - set(scan.get('first_look') or {})):
        P.append(f'peer {t} has had no first look for a takeover signed before it became a peer: python3 deal_filings.py look {t}')
    for c in cand:
        if c['symbol'] in mine and not c.get('note'): P.append(f"peer {c['symbol']} has an unread takeover lead ({c['form']} {c['key'][:60]}): read it and class it in data/deal_targets.json (target, buyer or neither)")
    for l in legs:
        k = legkey(l); m = [h for h in have if h == k or (l.get('segment') and h.startswith(l['segment']))]
        if not m: P.append(f'spec leg {k} is not in the {U} set')
        covered.update(m)
    for h in have:
        if h not in covered and not any(h == k or h.startswith(k) for k in held):
            P.append(f'set leg {h} is neither re-marked (names.{sym}) nor held with a reason (held.{sym})')
    cps = (spec.get('coupled') or {}).get(sym) or []  # items capitalised at a leg's multiple move with it (GOOGL Waymo / Isomorphic, 2026-12-02)
    for c in cps:
        bad = coupled_check(mi, c)
        if bad: P.append(bad)
    for a in mi.get('adjustments') or []:
        if 'add-back' in (a['name'] + ' ' + (a.get('note') or '')).lower() and not any(a['name'].startswith(c['target']) for c in cps) \
                and not any(a['name'].startswith(k) for k in held):
            P.append(f"adjustment {a['name'][:60]!r} is a loss add-back capitalised at a multiple: list it in coupled.{sym} (fixed + coef x leg) or held.{sym} with why")
    return P


_K = re.compile(r'\bk\s*=?\s*([01](?:\.\d+)?)(?![\d.]*x)')  # 'k = 0.8: 11.94x', 'k 0.9'; not '11.0x' or 'k-rule 13.18x'


def stated_k(label):
    m = _K.search(str(label or '')); return float(m[1]) if m else None


def general_k(spec, leg):
    """(k, when Kilian set it) for every name's legs of this mode, or None for a mode that uses no k."""
    f = {'k_rule': 'exit_k', 'market': 'market_k'}.get(leg['mode']); return (spec[f], spec[f + '_set']) if f else None


def own_k(spec, leg):
    """The k Kilian picked for this one company's leg (leg['pick'], written when his tap is booked), while it is his latest answer
    that covers the leg; a card for all names answered after it covers it too. None otherwise."""
    g = general_k(spec, leg); p = leg.get('pick') or {}
    return p['k'] if g and p.get('k') is not None and p['utc'] > g[1] else None


def with_k(spec, legs):
    """The legs, each with the k it re-marks at: his own for that company's leg, else the general one."""
    out = []
    for l in legs:
        g, p = general_k(spec, l), own_k(spec, l)
        out.append(l if not g else dict(l, k=g[0]) if p is None else dict(l, k=p, k_card=l['pick']['card']))
    return out


def k_says(spec, sym, leg, label, k):
    """What is wrong with an option's statement of the k behind the multiple it writes on this leg, or None. An option that decides the k
    carries it as `k` on the alternative and states it in the label he reads; its figure is typed at that k. Any other option (a level, the
    peers, growth) carries none: it is typed on the booked basis and the leg keeps its k, its carry and his earlier pick."""
    s = stated_k(label); at = f"option '{label}' writes {sym} {legkey(leg)}"
    if s != k: return f"{at}: its `k` is {k} and its label states {s}: an option that decides the k has both, any other has neither (multiple_remark.k_says)"
    if k is None: return f"{at}: it says k-rule and not which k" if re.search(r'\bk[ -]rule', str(label)) else None
    if leg['mode'] == 'k_rule' and not leg.get('gap_struck'): return f'{at}: the leg has no gap_struck (own multiple / peer median at the struck close), so a later k for all names could not be applied to it'


def k_legs(spec, d, sym, alt):
    """The legs with a k whose multiple the alternative's patch writes."""
    mi = d['model']['reconciled_inputs']; at = []
    for pt in (alt or {}).get('patch') or []:
        pk = _parent(str(pt.get('path') or ''))
        if pk: at.append((_node(mi, pk[0]), pk[1]))
    out = []
    for l in (spec.get('names') or {}).get(sym) or []:
        n, f = locate(mi, l)
        if n is not None and general_k(spec, l) and any(m is n and g == f for m, g in at): out.append(l)
    return out


def book_pick(spec, sym, leg, label, k, card, utc):
    """Writes his tap on a leg's multiple into the leg in place: an option that decides the k is booked at it, so no older k is carried."""
    bad = k_says(spec, sym, leg, label, k)
    if bad: raise ValueError(bad)
    if k is None: return
    leg['pick'] = dict(card=card, label=label, utc=utc, k=k)
    if leg['mode'] == 'k_rule': leg['k_booked'] = k


def pick_problems(d, sym, spec):
    """Where the k a leg re-marks at is not the one in his latest answer about k on it: the newest of the set's decided records on the leg that
    decides k (the k its label states)."""
    P = []
    for l in (spec.get('names') or {}).get(sym) or []:
        g = general_k(spec, l); recs = []
        if not g: continue
        for c in d.get('judgment_calls_for_kilian') or []:
            r = c.get('decided'); item = str(c.get('item') or '')
            if not isinstance(r, dict) or not str(r.get('by') or '').startswith('Kilian'): continue
            if (l.get('segment') or l['metric']) not in item or 'weight' in item: continue
            label = r.get('chose') or r.get('choice') or r.get('option'); k = stated_k(label)
            if k is not None: recs.append((str(r.get('utc') or r.get('at') or ''), k, label))
        at, k, label = max(recs, key=lambda x: x[0]) if recs else ('', None, None)
        if at > g[1] and k != own_k(spec, l):
            P.append(f"{sym} {legkey(l)}: Kilian's latest answer on its k is '{label}' ({at}) and the re-mark uses k {next(x['k'] for x in with_k(spec, [l]))}: put his pick on the leg in data/multiple_remark.json (book_pick)")
    return P


def one(sym, D, legs, dry, exit_k=0.9, coupled=None):
    sf, why = set_file(sym, D)
    if not sf: return dict(skipped=why)
    raw = open(sf).read(); d = json.loads(raw); U = sf.split('/')[-3]
    d2 = copy.deepcopy(d)
    try: rep = remark_set(sym, D, legs, d2['model']['reconciled_inputs'], exit_k, coupled)
    except Exception as e: return dict(set=os.path.relpath(sf, HERE), error=f'{type(e).__name__}: {str(e)[:300]}')
    out = dict(set=os.path.relpath(sf, HERE), legs=rep)
    try:
        cur = target(d, U, sym); new = target(d2, U, sym)
        out.update(target_now=round(cur, 2), target_at_close=round(new, 2), move=round(new / cur - 1, 4))
    except me.ModelError as e: return dict(out, error=f'model: {str(e)[:300]}')
    out['alternatives_followed'] = len(follow_alts(d2, sym))  # alternatives typed on a re-marked leg ride the same re-mark (2026-12-02)
    if not dry and (any('value' in r for r in rep.values()) or out['alternatives_followed']):
        ind = len(raw.split('\n', 2)[1]) - len(raw.split('\n', 2)[1].lstrip()) if raw.count('\n') > 1 else 1
        json.dump(d2, open(sf, 'w'), indent=ind or 1)
        r = subprocess.run([sys.executable, 'model_engine.py', 'run', U, sym], cwd=HERE, capture_output=True, text=True)
        out['model_engine'] = 'ok' if r.returncode == 0 else f'failed: {(r.stdout + r.stderr)[-300:]}'
        try: out['model_target'] = round(json.load(open(os.path.join(os.path.dirname(sf), 'model_engine.json')))['model_target'], 2)
        except Exception: pass
    return out


def refresh(spec, D):
    """Yahoo's EPS for every 'pe' ticker, overseas ones too, and nasdaq_est.py for every pe/ps US listing (the 'ps' legs' revenue, and the
    Zacks and S&P figures other steps read) whose snapshot is older than D."""
    ts = sorted({t for legs in spec.values() for l in legs if (l.get('x') or '').split('@')[0] in ('pe', 'ps') for t in ([l.get('own')] if l.get('own') else []) + (l.get('peers') or []) if t and '.' not in t})
    fs = sorted({t for legs in spec.values() for l in legs if l.get('x') in ('pfcf', 'evfcf') for t in ([l.get('own')] if l.get('own') else []) + (l.get('peers') or []) if t and '.' not in t})
    ps_t = {t for legs in spec.values() for l in legs if (l.get('x') or '').split('@')[0] == 'ps' for t in ([l.get('own')] if l.get('own') else []) + (l.get('peers') or [])}
    ys = sorted({t for legs in spec.values() for l in legs if (l.get('x') or '').split('@')[0] == 'pe' for t in ([l.get('own')] if l.get('own') else []) + (l.get('peers') or []) if t})
    pool = cf.ThreadPoolExecutor(1); yahoo = pool.submit(yahoo_est.fill, ys)  # one after another, beside the rest; every time, so a run after midnight takes no night's reading away
    old = []
    for t in ts:
        try: snap = json.load(open(os.path.join(EST, f'{t}.json'))); ret = snap.get('retrieved_utc', '')
        except Exception: snap, ret = {}, ''
        lacking = t in ps_t and not any(r.get('horizon') == 'fiscal year' and r.get('revenue_estimate_average') not in (None, '', 'None') for r in snap.get('records') or [])
        if ret[:10] < D or lacking: old.append(t)  # a 'ps' ticker whose snapshot lacks revenue is refetched even when fresh (2026-12-07)
    import nasdaq_est
    def run(t):  # in this process: a new Python for each of 62 tickers took most of this step (2026-12-24)
        try: nasdaq_est.save(t); return t, 0
        except Exception: return t, 1
    nasdaq_est.ONE_AT_A_TIME = threading.Semaphore(4)  # Stock Analysis is asked by four at once, as the four commands did
    with cf.ThreadPoolExecutor(4) as ex: res = dict(ex.map(run, old))
    def lacks(t):  # a 'ps' leg lives on tonight's revenue; Zacks's EPS is behind no leg here, so its outage fails nothing in this step
        try: return (json.load(open(os.path.join(EST, f'{t}.json'))).get('revenue_retrieved_utc') or '')[:10] < D
        except Exception: return True
    down = [t for t, c in res.items() if c != 0]; no_rev = [t for t in down if t in ps_t and lacks(t)]
    def run_sa(t):  # peer FCF legs: S&P Global revenue consensus via Stock Analysis (peer_fcf_feed.py)
        try:
            ret = json.load(open(os.path.join(PF.SA, f'{t}.json'))).get('retrieved_utc', '')
            if ret[:10] >= D: return t, 0
        except Exception: pass
        try: PF.refresh_consensus(t); return t, 0
        except Exception: return t, 1
    with cf.ThreadPoolExecutor(4) as ex: sa = dict(ex.map(run_sa, fs))
    bad = yahoo.result(); pool.shutdown()
    return dict(refreshed=[t for t, c in res.items() if c == 0], failed=no_rev, yahoo_failed=bad, zacks_not_answering=[t for t in down if t not in no_rev],
                fcf_consensus_failed=[t for t, c in sa.items() if c != 0])


def main(D, dry, only=None, do_refresh=True):
    full = json.load(open(SPEC)); ek = full['exit_k']; cp = full.get('coupled') or {}
    spec = {k: v for k, v in full['names'].items() if not only or k in only}
    spec = {s: with_k(full, legs) for s, legs in spec.items()}  # exit_k or market_k (Kilian cards 2026-12-02, 2026-12-07), or his own pick for that company's leg
    with contextlib.redirect_stdout(io.StringIO()): rf = refresh(spec, D) if do_refresh and not dry else None  # stdout is this command's JSON
    with cf.ThreadPoolExecutor(6) as ex: res = dict(zip(spec, ex.map(lambda s: one(s, D, spec[s], dry, ek, cp.get(s)), spec)))
    out = dict(date=D, consensus_refresh=rf, names=res)
    notes = carried_notes(res)
    if notes: out['data_notes'] = notes
    lost = []
    if not dry:
        os.makedirs(os.path.join(HERE, 'runs', D), exist_ok=True); f = os.path.join(HERE, 'runs', D, 'multiple_remark.json')
        prev = shared_json.load(f)
        if only and prev:  # a run on some names keeps the other names' report for D (RULES 34)
            prev['names'].update(res); prev.setdefault('reruns', []).append(dict(names=sorted(res), consensus_refresh=rf)); out = prev
        else: prev.clear(); prev.update(out)
        lost = shared_json.save(prev)
    print(json.dumps(out, indent=1))
    wrong_k = []
    for s in spec:
        sf, _ = set_file(s, D)
        if sf: wrong_k += pick_problems(json.load(open(sf)), s, full)
    loud = '; '.join(x for x in [consensus_problem(res, rf)] + wrong_k + [f'{p}: not saved in multiple_remark.json, another thread changed it meanwhile; run again' for p in lost] if x)
    if loud and not dry: print(loud, file=sys.stderr); sys.exit(2)


def missing_revenue(res):
    """2026-12-07: lines naming each 'ps' leg ticker left price-only for want of revenue consensus tonight."""
    out = []
    for sym, r in (res or {}).items():
        for key, leg in ((r or {}).get('legs') or {}).items():
            for f in leg.get('flags') or []:
                if 'no usable ps consensus' in f and f'{sym} {key}: {f}' not in out: out.append(f'{sym} {key}: {f}')
    return out


def carried_notes(res):
    """Each market median built partly on pages kept from earlier nights, stated once (it does not fail the step)."""
    return sorted({f for r in (res or {}).values() for leg in ((r or {}).get('legs') or {}).values() for f in leg.get('flags') or [] if 'consensus pages carried' in f})


def consensus_problem(res, rf):
    """One line, or None: consensus older than tonight behind a live leg, a failed refresh, or a leg on price only. A nonzero exit
    in main(), so the nightly records the step FAILED (2026-12-22: three nights ran on Dec 16 EPS and the old text said the legs
    were on price only)."""
    old = {s: min(d) for s, d in ((s, [l['consensus_from'] for l in ((r or {}).get('legs') or {}).values() if l.get('consensus_from')])
                                  for s, r in (res or {}).items()) if d}
    n = sum(len((rf or {}).get(k) or []) for k in ('failed', 'yahoo_failed', 'fcf_consensus_failed')); px = missing_revenue(res); out = []
    if old: out.append(f"ANALYST CONSENSUS IS OLD, from {min(old.values())}, in the legs of {' '.join(sorted(old))}")
    if n: out.append(f'{n} consensus refreshes failed')
    if px: out.append(f"on price only for want of revenue consensus: {', '.join(sorted({x.split(':')[0] for x in px}))}")
    return '; '.join(out) or None


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    import cli_words
    cli_words.check(a, 'python3 multiple_remark.py D [SYM ...] [--dry-run] [--no-refresh]', flags=('--dry-run', '--no-refresh'), symbol=lambda s: s in json.load(open(SPEC))['names'])
    main(a[0], '--dry-run' in a, [x for x in a[1:] if not x.startswith('--')] or None, '--no-refresh' not in a)
