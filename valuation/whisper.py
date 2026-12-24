"""Whisper EPS: the Street consensus plus the beat the market expects.

Method (Kilian's whisper rule; estimator chosen by the 2026-11-02 study, wrds/code/whisper_test*.py, results wrds/work/whisper/):
    beat s of a past report = (reported EPS - consensus EPS) / close at the month-end before the report month   (share of price)
    own    = median s over the name's last 4 usable reports (needs 3; with fewer, own is left out and the sector beat stands alone)
    sector = median s over every report of the names we track in the same GICS sector, reported in the 4 calendar quarters before
             today's quarter (needs 12 reports, else every tracked name is pooled)
    beat   = 1/2 own + 1/2 sector                       (own only when it exists; else sector)
    whisper EPS = Street + beat x current share price
    range  = whisper + z x spread x price, spread = mean |s - own| over the same 4 reports (floor 0.05% of price);
             z = -0.895 / +0.810 (50% range), -2.061 / +2.080 (80% range), fitted 2005-2014 on I/B/E/S
Usable = not on another basis (EPS more than 50% off a positive consensus) and not listed as a one-off in data/whisper_exclusions.json.
Why: out of sample (I/B/E/S 2013-2025, our names) this cut the whisper's error vs reported EPS 16% vs the Street alone and 32% vs
the old mean of the last 4 % beats, and beat the old method in all 13 years. Beats in % of Street blow up when the consensus is near
zero, a mean lets one odd quarter dominate, and a name's own 4 beats are noisy, so half the weight goes to the sector's usual beat.

Data: data/earnings_history.json (Nasdaq.com earnings surprise table, Zacks consensus; earnings_miss.py keeps it, Nasdaq shows the
last four reports) and data/gics_sector.json. `--refresh` pulls Nasdaq for names whose history is missing or stale.

ONE BASIS on stock-comp names (2026-12-01, RULES 27; the expected_miss.py fix a0ba2aa applied to the whisper): where the Zacks bridge
deducts stock comp (sbc_names: CRDO COHR KEYS SNOW AMBQ MRVL; not VST, whose Zacks measure is GAAP), Zacks REPORTS 'non-GAAP less SBC' but its
CONSENSUS mixes analysts on both bases (CRDO Oct 2026: Zacks 1.03 vs LSEG 1.2835), so both the Street level and the past beats were
mixed. On those names:
    beats   = company-basis actual vs the LSEG consensus (Yahoo earningsHistory, kept in data/earnings_history_company.json so it grows
              past Yahoo's last 4; report dates from the Zacks rows of the same quarter). They also stand in for the name in sector pools.
    whisper = LSEG company-basis Street + beat x spot, then put on the filed basis (the one our filed EPS and the scored Zacks actual
              are on) with the bridge's own SBC rows: whisper_eps = whisper_company + sum(bridge sbc per share)  (filed(); the same rows
              expected_miss.sbc_basis takes off ours, so ours - whisper is the same on either basis). No LSEG number or no bridge -> no
              whisper (never the mixed Zacks consensus).

  python3 whisper.py SYM [SYM ...] [--street EPS] [--spot PX] [--date D] [--refresh]    prints the whisper with its parts
Library: whisper(sym, street, spot, D=None) -> dict (None fields when Street or spot is missing); filed(sym, street, spot, D, ours, det)
-> the whisper on our filed EPS's basis (stock-comp names: company basis + bridge, above).
"""
import datetime as dt, json, os, statistics, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
HIST = os.path.join(HERE, 'data', 'earnings_history.json')
GICS = os.path.join(HERE, 'data', 'gics_sector.json')
EXCL = os.path.join(HERE, 'data', 'whisper_exclusions.json')
CHIST = os.path.join(HERE, 'data', 'earnings_history_company.json')
ZB = os.path.join(HERE, 'data', 'zacks_basis.json')
W_OWN, N_OWN, N_OWN_MIN, N_SECTOR_MIN = 0.5, 4, 3, 12
SPREAD_FLOOR = 0.0005
Z50, Z80 = (-0.895, 0.810), (-2.061, 2.080)
UA = {'User-Agent': 'Mozilla/5.0'}
_px = {}


def _note(what, e):
    """Names the failure when a scoring step is running (scoring/step_ok.py); otherwise nothing."""
    if 'step_ok' in sys.modules: sys.modules['step_ok'].note(what, e)


def jl(p, d):
    try:
        with open(p) as f: return json.load(f)
    except FileNotFoundError: return d
    except Exception as e: _note(p, e); return d


def off_basis(r):
    c = r.get('consensus') or 0
    return c > 0 and abs(r.get('eps', 0) / c - 1) > 0.5  # tol-ok: threshold flags an off-basis report (EPS half off the consensus basis)


def month_end_close(sym, date):
    """Close at the last trading day of the month before the report month: local daily file, else Yahoo daily chart."""
    import earnings_miss
    x = earnings_miss.month_end_close(sym, date)
    if x: return x[1]
    first = dt.date.fromisoformat(date[:8] + '01')
    if sym not in _px:
        try:
            p2 = int(dt.datetime.now(dt.timezone.utc).timestamp()); p1 = p2 - 86400 * 365 * 4
            u = f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1={p1}&period2={p2}&interval=1d'
            r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30))['chart']['result'][0]
            closes = r['indicators'].get('adjclose', [{}])[0].get('adjclose') or r['indicators']['quote'][0]['close']
            _px[sym] = sorted((dt.datetime.fromtimestamp(t, dt.timezone.utc).date(), c) for t, c in zip(r['timestamp'], closes) if c)
        except Exception as e: _px[sym] = []; _note(f'{sym}: price at the month end before a report (Yahoo)', e)
    prev = [c for d, c in _px[sym] if d < first]
    return prev[-1] if prev else None


COMPANY_ITEMS = {'sbc', 'da'}  # bridges made only of these are 'company non-GAAP less stock comp' (AMBQ: model + D&A = company basis)


def sbc_names(zb=None):
    """Names whose Zacks measure is the company's non-GAAP EPS less stock comp (data/zacks_basis.json: an 'sbc' item and no other item
    than COMPANY_ITEMS): their Zacks consensus mixes bases. VST (GAAP with marks and one-offs; Yahoo's actual is GAAP too) is not one."""
    zb = jl(ZB, {}) if zb is None else zb
    return {k for k, v in zb.items() if not k.startswith('_') and (it := {i.get('item') for i in v.get('items') or []}) and 'sbc' in it and it <= COMPANY_ITEMS}


def qlabel(end):
    """Zacks' fiscal-quarter label of a quarter end ('Oct 2026'); a 52/53-week end early in a month is the month before."""
    e = dt.date.fromisoformat(end); m = e - dt.timedelta(days=e.day) if e.day < 15 else e
    return m.strftime('%b %Y')


def company_rows(sym, hist=None, chist=None):
    """{date_reported: row} on the company basis (LSEG consensus) for a stock-comp name, dated from the Zacks row of the same quarter."""
    hist = jl(HIST, {}) if hist is None else hist
    chist = jl(CHIST, {}) if chist is None else chist
    by_fq = {r.get('fiscal_quarter'): r['date_reported'] for r in (hist.get(sym) or {}).values() if r.get('date_reported')}
    out = {}
    for end, c in (chist.get(sym) or {}).items():
        d = by_fq.get(qlabel(end))
        if d and c.get('eps') is not None and c.get('consensus') is not None:
            out[d] = dict(date_reported=d, fiscal_quarter=qlabel(end), eps=c['eps'], consensus=c['consensus'], basis='company (LSEG)')
    return out


def reports(sym, hist=None, excl=None, chist=None, sbc=None):
    """Past reports of sym, oldest first, each with s (beat as share of price) and why it is unusable (None when usable).
    Stock-comp names: the company-basis rows only (the Zacks pair mixes bases, 2026-12-01)."""
    hist = jl(HIST, {}) if hist is None else hist
    excl = jl(EXCL, {}) if excl is None else excl
    sbc = sbc_names() if sbc is None else sbc
    rows = company_rows(sym, hist, chist) if sym in sbc else (hist.get(sym) or {})
    out = []
    for d, r in sorted(rows.items()):
        if r.get('eps') is None or r.get('consensus') is None: continue
        px = month_end_close(sym, r['date_reported'])
        why = (excl.get(sym) or {}).get(r['date_reported'])
        why = f'one-off: {why}' if why else ('other EPS basis (>50% off consensus)' if off_basis(r) else None)
        if not px: why = why or 'no month-end price'
        out.append(dict(date=r['date_reported'], fq=r.get('fiscal_quarter'), eps=r['eps'], consensus=r['consensus'],
                        s=(r['eps'] - r['consensus']) / px if px else None, unusable=why))
    return out


def qidx(d):
    d = dt.date.fromisoformat(d); return d.year * 4 + (d.month - 1) // 3


def sector_beat(sym, D, hist=None, excl=None, chist=None, sbc=None):
    gics = jl(GICS, {}); sec = gics.get(sym); q = qidx(D)
    hist = jl(HIST, {}) if hist is None else hist
    chist = jl(CHIST, {}) if chist is None else chist
    sbc = sbc_names() if sbc is None else sbc
    pool_sec, pool_all = [], []
    for n in hist:
        if n.startswith('_'): continue
        for r in reports(n, hist, excl, chist, sbc):
            if r['unusable'] or r['s'] is None or not (q - 4 <= qidx(r['date']) <= q - 1): continue
            pool_all.append(r['s'])
            if sec and gics.get(n) == sec: pool_sec.append(r['s'])
    names = jl(GICS, {}).get('_meta', {}).get('sectors', {})
    if len(pool_sec) >= N_SECTOR_MIN:
        return statistics.median(pool_sec), len(pool_sec), names.get(sec, sec)
    if len(pool_all) >= N_SECTOR_MIN:
        return statistics.median(pool_all), len(pool_all), 'all tracked names' + (f' ({names.get(sec, sec)} has {len(pool_sec)} reports)' if sec else '')
    return None, len(pool_all), None


def whisper(sym, street, spot, D=None, hist=None, excl=None, chist=None, sbc=None):
    D = D or dt.date.today().isoformat()
    chist = jl(CHIST, {}) if chist is None else chist
    sbc = sbc_names() if sbc is None else sbc
    R = [r for r in reports(sym, hist, excl, chist, sbc) if r['date'] < D]
    use = [r for r in R if not r['unusable']][-N_OWN:]
    own = statistics.median(r['s'] for r in use) if len(use) >= N_OWN_MIN else None
    sec, n_sec, sec_name = sector_beat(sym, D, hist, excl, chist, sbc)
    if own is not None and sec is not None: beat, basis = W_OWN * own + (1 - W_OWN) * sec, f'1/2 own median of {len(use)} + 1/2 {sec_name} beat'
    elif sec is not None: beat, basis = sec, f'{sec_name} beat only (own needs {N_OWN_MIN} usable reports, has {len(use)})'
    elif own is not None: beat, basis = own, 'own median only (no sector pool)'
    else: beat, basis = None, 'no beat history: Street stands in'
    spread = max(statistics.mean(abs(r['s'] - own) for r in use), SPREAD_FLOOR) if own is not None else None
    out = dict(sym=sym, date=D, street_eps=street, spot=spot, own_beat=own, own_reports=[(r['date'], round(r['s'], 5)) for r in use],
               dropped=[(r['date'], r['unusable']) for r in R[-(N_OWN + 4):] if r['unusable']],
               sector_beat=sec, sector_reports=n_sec, sector=sec_name, beat=beat, basis=basis, spread=spread,
               whisper_eps=None, beat_pct_of_street=None, range50=None, range80=None)
    if street is None or spot is None: return out
    if beat is None:
        out['whisper_eps'] = street; return out
    w = street + beat * spot
    out.update(whisper_eps=round(w, 4), beat_pct_of_street=round(100 * (w / street - 1), 2) if street else None)
    sc = (spread if spread is not None else SPREAD_FLOOR * 2) * spot
    out['range50'] = (round(w + Z50[0] * sc, 4), round(w + Z50[1] * sc, 4))
    out['range80'] = (round(w + Z80[0] * sc, 4), round(w + Z80[1] * sc, 4))
    return out


SBC_ITEMS = ('sbc', 'basic_shares')  # = expected_miss.SBC_ITEMS: the bridge rows between the company basis and Zacks' measure


def filed(sym, street, spot, D, ours=None, det=None, hist=None, excl=None, chist=None, sbc=None, company_street=None, sbc_adj=None, basis=None):
    """The whisper on the basis of our filed EPS and the scored Zacks actual. Other names: whisper() on the Zacks consensus as before.
    Stock-comp names (sbc_names): whisper() on the LSEG company-basis Street (det['checks']['street'], the Yahoo entry eps_checks
    fetches) with company-basis beats, plus the bridge's SBC rows per share (det['bridge']['items'], the rows our filed number carries).
    Missing LSEG Street or bridge: whisper_eps None and whisper_note says why (no fallback to the mixed Zacks consensus).
    company_street / sbc_adj override both (a scored row filed before the bridge existed: the LSEG consensus at the print and the
    reported Zacks actual less the company actual, Yahoo earningsHistory).
    basis: the basis our number was filed on ('zacks', 'company', 'gaap'); None = no number yet, the name's setting."""
    sbc = sbc_names() if sbc is None else sbc
    co = (jl(ZB, {}).get(sym) or {}).get('score') == 'company'
    why = ('our number is GAAP EPS and no source states a GAAP consensus' if basis == 'gaap' else
           "our number is on Zacks' measure and no Zacks consensus is kept for a company-scored name" if basis == 'zacks' and co else None)
    if why:
        w = whisper(sym, None, None, D, hist, excl, chist, sbc); w.update(eps_basis=basis, whisper_note=f'{why}: no whisper'); return w
    if basis == 'company' or (basis is None and co):
        # 2026-12-21 Kilian ("why are you still tracking it if they are on a diff basis"): a company-scored name's whisper is the LSEG
        # company-basis Street + company-basis beats x spot; no Zacks consensus or bridge rows (CRDO/SNOW fell to the Zacks path before)
        y = next((x for x in ((det or {}).get('checks') or {}).get('street') or []
                  if str(x.get('source', '')).startswith('Yahoo') and x.get('mean') is not None), None)
        cst = company_street if company_street is not None else float(y['mean']) if y else street
        w = whisper(sym, cst, spot, D, hist, excl, chist, set(sbc) | {sym})
        w.update(eps_basis='company', street_company_eps=cst, whisper_company_eps=w['whisper_eps'],
                 whisper_note=f"company basis: LSEG Street {cst} + beat x spot = {w['whisper_eps']} (scored on the company's non-GAAP EPS)")
        return w
    if sym not in sbc: return dict(whisper(sym, street, spot, D, hist, excl, chist, sbc), eps_basis='zacks')
    rows = ((det or {}).get('bridge') or {}).get('items') or []
    y = next((x for x in ((det or {}).get('checks') or {}).get('street') or []
              if str(x.get('source', '')).startswith('Yahoo') and x.get('mean') is not None), None)
    cst = company_street if company_street is not None else float(y['mean']) if y else None
    adj = sbc_adj if sbc_adj is not None else sum(r.get('per_share') or 0.0 for r in rows if r.get('item') in SBC_ITEMS) if any(r.get('item') == 'sbc' for r in rows) else None
    w = whisper(sym, cst if adj is not None else None, spot, D, hist, excl, chist, sbc)
    w.update(eps_basis='filed (company basis + bridge SBC rows)', street_zacks_eps=street, street_company_eps=cst,
             street_company_source='given' if company_street is not None else y['source'] if y else None, sbc_per_share=None if adj is None else round(adj, 4), whisper_company_eps=w['whisper_eps'])
    if cst is None or adj is None:
        w.update(whisper_eps=None, range50=None, range80=None, beat_pct_of_street=None,
                 whisper_note=('no company-basis (LSEG) Street' if cst is None else 'no stock-comp row in the Zacks bridge') +
                 ': the Zacks consensus mixes bases on stock-comp names (2026-12-01), no whisper')
        return w
    if w['whisper_eps'] is None: return w
    w['whisper_eps'] = round(w['whisper_eps'] + adj, 4)
    for k in ('range50', 'range80'):
        if w[k]: w[k] = (round(w[k][0] + adj, 4), round(w[k][1] + adj, 4))
    w['whisper_note'] = (f"company basis: LSEG Street {cst} + beat x spot = {w['whisper_company_eps']}, {adj:+.4f} bridge stock comp a share "
                         f"-> {w['whisper_eps']} on the filed (Zacks-measure) basis; the Zacks consensus {street} mixes bases")
    return w


_ysess = []


def fetch_company(sym, tries=4):
    """Yahoo earningsHistory (LSEG): [(quarter end, company-basis actual, consensus)] for the last 4 reports. One cookie + crumb per
    process (a crumb per name draws 429s), retried with backoff."""
    import http.cookiejar, time
    for i in range(tries):
        try:
            if not _ysess:
                op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())); op.addheaders = list(UA.items())
                try: op.open('https://fc.yahoo.com', timeout=15)
                except Exception: pass
                _ysess.append((op, op.open('https://query2.finance.yahoo.com/v1/test/getcrumb', timeout=15).read().decode()))
            op, crumb = _ysess[0]
            u = f'https://query2.finance.yahoo.com/v10/finance/quoteSummary/{sym}?modules=earningsHistory&crumb={crumb}'
            h = json.load(op.open(u, timeout=20))['quoteSummary']['result'][0]['earningsHistory']['history']
            return [(x['quarter']['fmt'], (x.get('epsActual') or {}).get('raw'), (x.get('epsEstimate') or {}).get('raw')) for x in h if x.get('quarter')]
        except Exception:
            if i == tries - 1: raise
            if i: _ysess.clear()
            time.sleep(3 + 5 * i)


def refresh_company(syms, max_age_days=95, stated=False):  # source: the 95 is this function's default from before 2026-12-22; only stated is new
    """Merge Yahoo earningsHistory into data/earnings_history_company.json for stock-comp names (never drops a row; first_seen kept).
    stated: a number on file for these names is on the company basis, whatever their setting is today."""
    c = jl(CHIST, {}); now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'); add = {}
    zb = jl(ZB, {}); own = sbc_names(zb) | {k for k, v in zb.items() if isinstance(v, dict) and v.get('score') == 'company'}  # 2026-12-22: CRDO and SNOW have no sbc item
    for s in [s for s in dict.fromkeys(syms) if stated or s in own]:
        if c.get(s) and (dt.date.today() - dt.date.fromisoformat(max(c[s]))).days <= max_age_days: continue
        try: got = fetch_company(s)
        except Exception as e: print(f'{s}: company-basis history failed: {str(e)[:100]}', file=sys.stderr); continue
        for end, a, e in got:
            if a is not None and e is not None:
                add.setdefault(s, {})[end] = dict(eps=a, consensus=round(e, 4), source='Yahoo earningsHistory (LSEG)', first_seen=now)
    if add:
        c = jl(CHIST, {})  # re-read: another job may have written meanwhile
        for s, rows in add.items():
            for end, r in rows.items(): c.setdefault(s, {}).setdefault(end, r)
        tmp = CHIST + '.tmp'
        with open(tmp, 'w') as f: json.dump(c, f, indent=1, sort_keys=True)
        os.replace(tmp, CHIST)
    return c


def refresh(syms, max_age_days=95):
    """Pull the Nasdaq table (8 at a time) for names with no stored report in the last max_age_days and merge it into
    earnings_history.json. The nightly pre-print log calls it for every tracked name so the sector pools stay current."""
    import earnings_miss, concurrent.futures as cf
    hist = jl(HIST, {}); now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    stale = [s for s in dict.fromkeys(syms) if not hist.get(s) or (dt.date.today() - dt.date.fromisoformat(max(hist[s]))).days > max_age_days]
    if not stale: refresh_company(syms, max_age_days); return hist
    with cf.ThreadPoolExecutor(8) as ex: got = dict(zip(stale, ex.map(earnings_miss.fetch, stale)))
    hist = jl(HIST, {}); changed = False                      # re-read: another job may have written meanwhile
    for s, (rows, _, err) in got.items():
        for r in rows:
            if r.get('source') != earnings_miss.YSRC and r['date_reported'] not in (hist.get(s) or {}):  # Zacks' rows only
                hist.setdefault(s, {})[r['date_reported']] = dict(r, first_seen=now); changed = True
        if err: print(f'{s}: {err}', file=sys.stderr)
    if changed:
        tmp = HIST + '.tmp'
        with open(tmp, 'w') as f: json.dump(hist, f, indent=1)
        os.replace(tmp, HIST)
    refresh_company(syms, max_age_days)
    return hist


def main(a):
    def opt(k):
        if k in a:
            i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return v
    street, spot, D = opt('--street'), opt('--spot'), opt('--date')
    do_refresh = '--refresh' in a; a = [x for x in a if x != '--refresh']
    if do_refresh: refresh(a)
    for s in a:
        print(json.dumps(whisper(s, float(street) if street else None, float(spot) if spot else None, D), indent=1))


if __name__ == '__main__':
    sys.path.insert(0, HERE); main(sys.argv[1:])
