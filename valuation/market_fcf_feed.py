"""Market-wide median forward FCF yield, the anchor of FCF-yield legs for names without usable peers (Kilian card 2026-12-07
"Market median, k 0.9", thread "Find a non-peer leg to pair with P/E"; evidence wrds/results/nonpeer_fcf_leg/README.md: the
market median at k 0.9 ties the peer k-rule overall and in every 'no close peers' slice, and is the only peer-free anchor never
significantly worse than peers, incl. where FCF keeps growing).

Leg (multiple_remark.py mode 'market'): yield = M x (own / M)^0.9, M = this file's median at the close.

Universe   the 1,000 largest US common stocks by market cap (preferreds, depositary shares, notes, warrants, units and rights
           dropped: BAD_NAME), the panel's top-1000 CRSP US common. List: us_list.py since 2026-12-22 (Stock Analysis, US =
           incorporated in the US per SEC); Nasdaq's screener file, which stopped answering on 2026-12-17, only when that refuses.
           Each series entry names its list; a leg compares two nights on the same list (median_on lst, multiple_remark).
Yield      levered NTM FCF / market cap, NTM FCF = filed TTM FCF margin x consensus revenue of the fiscal year covering most of the
           next twelve months (peer_fcf_feed.py's rule, the booked FCF-yield builds' rule):
  margin   (operating cash flow - capex) / revenue over the last four filed quarters, SEC XBRL companyfacts as filed by D, each
           line merged over its standard tags (secfacts.flows' TTM rule; capex also on the 'other PP&E' / oil and gas tags); a
           filer with no standard capex tag over the period is left out (custom tag: 0 would overstate its yield).
           Cached in data/market_fcf/margins.json; re-read when the company has filed a 10-Q/10-K (or amendment) since the last read
           (EDGAR daily form index) or the cached read is over 100 days old.
  revenue  S&P Global consensus via the Stock Analysis forecast page (peer_fcf_feed.parse_sa), refreshed every night;
           data/market_fcf/consensus.json keeps the fiscal years (revenue, EPS) and the page's 'Last updated'.
Valid      FCF margin >= 2% (the study's own-margin floor), consensus revenue in USD, EPS consensus of the current fiscal year > 0
           and of the next > 0 where the page shows it (the panel's FY1 > 0 and FY2 > 0), yield > 0.
Median     of the valid names' yields (= 1 / median FCF multiple, the study's statistic).

Writes data/market_fcf/latest.json (the cross-section) and adds D to data/market_fcf/median.json (series: D -> median, counts).
Refuses (exit 2, series untouched) when no stock list shows itself complete (its own totals; Nasdaq's: total, or two reads agreeing),
when the consensus source is still blocking after its own Retry-After wait, or when no name is valid (Kilian 2026-12-21 "GET RID
OF THEM": the old 500-valid-name floor was never sourced), or when SEC is refusing this client (a margin read failed and the
largest filer's facts, asked after the retries, fail too). A name whose consensus page failed keeps its last good page under the
7-day page-age rule. A filed margin that cannot be read is never replaced by an older one (Kilian 2026-12-21 "no"): the name is
left out tonight, listed, and read again every night until it answers.

  python3 market_fcf_feed.py D [--no-refresh]     nightly (step 2h2b, before multiple_remark)
  python3 market_fcf_feed.py show [D]             print the series entry
"""
import concurrent.futures as cf, datetime as dt, json, os, re, statistics, sys, time, urllib.error, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
import secfacts as S
import peer_fcf_feed as PF
OUT = os.path.join(HERE, 'data', 'market_fcf')
SERIES = os.path.join(OUT, 'median.json')
SCREENER = 'https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=25&download=true'
TOPN, TAU, MARGIN_MAX_AGE = 1000, 0.02, 100
BAD_NAME = re.compile(r'\b(Preferred|Depositary|Notes|Warrants?|Limited Partner(ship)?|Units?|Rights)\b')
SEC_UA = os.environ.get('SEC_UA') or 'valuation-research script admin@example.com'  # $SEC_UA (env) first: sec.gov refuses the placeholder with 403; no personal details in code


def _json(path, default):
    try: return json.load(open(path))
    except Exception: return default


def _dump(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'; json.dump(obj, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def num(x):
    try: return float(str(x).replace('$', '').replace(',', ''))
    except Exception: return 0.0


class Blocked(RuntimeError):
    """The source answered a block (HTTP 403 / 429 / 503, source_snap.BOT_WALL) again after its own Retry-After wait."""


class Incomplete(RuntimeError):
    """A download does not show itself complete by what the source itself says."""


BLOCK = (403, 429, 503)  # source_snap.BOT_WALL; source: RFC 9110 (403 Forbidden, 503 Service Unavailable) and RFC 6585 (429 Too Many Requests), the block answers source_snap.BOT_WALL uses


def retry_after(headers):
    """Seconds the server asks to wait (Retry-After as seconds or an HTTP date); 0 when it names none."""
    v = {str(k).lower(): x for k, x in dict(headers or {}).items()}.get('retry-after')
    if not v: return 0.0
    try: return max(0.0, float(v))
    except ValueError: pass
    try:
        import email.utils
        return max(0.0, email.utils.parsedate_to_datetime(v).timestamp() - time.time())
    except Exception: return 0.0


def http_get(url, headers=None, timeout=90, sleep=time.sleep):
    """requests GET; a block answer is fetched once more after the server's own Retry-After wait (at once when it names none),
    and a block that persists raises Blocked. Any other answer than 200 raises Incomplete."""
    import requests
    h = headers or {'User-Agent': 'Mozilla/5.0 (research script)', 'Accept': 'application/json'}
    r = requests.get(url, headers=h, timeout=timeout)
    if r.status_code in BLOCK:
        sleep(retry_after(r.headers)); r = requests.get(url, headers=h, timeout=timeout)
        if r.status_code in BLOCK: raise Blocked(f"{url}: HTTP {r.status_code} again after the server's Retry-After wait")
    if r.status_code != 200: raise Incomplete(f'{url}: HTTP {r.status_code}')  # source: RFC 9110 (200 OK is the only complete answer)
    return r


def _screener_read(fetch):
    try: d = fetch().json()['data']
    except (Blocked, Incomplete): raise
    except Exception as e: raise Incomplete(f'screener answer is not the expected JSON ({type(e).__name__}: {str(e)[:80]})')
    rows = (d or {}).get('rows')
    if not rows: raise Incomplete('screener answer has no rows')
    return rows, (d or {}).get('totalrecords')


def screener_rows(fetch=None):
    """(rows, how): the Nasdaq screener file, refused (Incomplete / Blocked) unless the answer shows itself complete (Kilian
    2026-12-21 "GET RID OF THEM": the feeds used to refuse below 2,000 / 500 / 300 rows, numbers nobody sourced). Complete =
    HTTP 200, a body that parses (requests / urllib3 2 refuse a body shorter than its Content-Length), and the rows equal the
    answer's own data.totalrecords when it carries one; when it carries none, a second read lists the same symbols (the
    download=true form returns the whole list in one answer, so two complete reads agree)."""
    fetch = fetch or (lambda: http_get(SCREENER))
    rs, total = _screener_read(fetch)
    if total not in (None, ''):
        try: t = int(str(total).replace(',', ''))
        except ValueError: raise Incomplete(f'screener total {total!r} is not a number')
        if len(rs) < t: raise Incomplete(f'screener answer has {len(rs)} rows but says it holds {t}')
        if len(rs) == t: return rs, f"rows equal the answer's own total ({t})"
        # more rows than the stated total: that total counts something else (a page, a filter), so it shows nothing about
        # completeness; fall through to the two-read test (build review 2026-12-21: the download form was not seen live)
    rs2, _ = _screener_read(fetch)
    a, b = {x.get('symbol') for x in rs}, {x.get('symbol') for x in rs2}
    if a != b: raise Incomplete(f'two screener reads differ ({len(a ^ b)} symbols in one only); download not stable')
    return rs, ('the answer carries no total' if total in (None, '') else f'the stated total ({total}) is below the rows, so it counts something else') + '; a second read listed the same symbols'


MIN_CAP = 1e9  # source: the size floor of the two feeds sharing this list (cw_spread.CAP_LO, short_interest.MIN_CAP)
NASDAQ = 'nasdaq'  # the list of every series entry that names none (all before 2026-12-21)


def us_rows(min_cap=MIN_CAP):
    """(rows in the Nasdaq file's shape, how it was shown complete, list name): us_list.py, else Nasdaq's file (2026-12-22).
    Refused only when neither shows itself complete by its own totals (Kilian 2026-12-21 "GET RID OF THEM": no made-up row minimum)."""
    import us_list
    try: rows, how = us_list.rows(min_cap); return rows, how, 'stockanalysis'
    except Exception as e: why = f'{type(e).__name__}: {str(e)[:200]}'
    try: rows, how = screener_rows(); us_list.set_country(rows, min_cap)  # the same US test on either list
    except Exception as e: raise Incomplete(f'no stock list tonight. Stock Analysis / SEC: {why}. Nasdaq: {type(e).__name__}: {str(e)[:120]}')
    return rows, f'{how} (Nasdaq file, used because Stock Analysis / SEC refused: {why})', 'nasdaq, SEC incorporation'


def universe(fetch=None):
    """([(sym, cap, price)] top TOPN US common by market cap, how the list was shown complete, the list's name)."""
    rows, how, lst = us_rows() if fetch is None else (*screener_rows(fetch), NASDAQ)
    U = []
    for x in rows:
        s = x['symbol'].strip().replace('/', '.'); cap, px = num(x.get('marketCap')), num(x.get('lastsale'))  # class shares: BRK/B -> BRK.B
        if x.get('country') != 'United States' or '^' in s or BAD_NAME.search(x.get('name') or '') or cap <= 0 or px <= 0: continue
        U.append((s, cap, px))
    if not U: raise Incomplete('the stock list has no US common rows')
    if lst != NASDAQ and len(U) < TOPN: raise Incomplete(f'only {len(U)} US common stocks in the list, the median needs the {TOPN} largest')
    return sorted(U, key=lambda u: -u[1])[:TOPN], how, lst


def sec_ciks():
    f = os.path.join(S.CACHE, 'company_tickers.json')
    if not (os.path.exists(f) and time.time() - os.path.getmtime(f) < 86400):  # www.sec.gov refuses secfacts' bare User-Agent
        body = urllib.request.urlopen(urllib.request.Request('https://www.sec.gov/files/company_tickers.json', headers={'User-Agent': SEC_UA}), timeout=60).read()
        open(f + '.tmp', 'wb').write(body); os.replace(f + '.tmp', f)
    d = json.load(open(f))
    return {v['ticker'].upper().replace('-', '.'): int(v['cik_str']) for v in d.values()}


def filers_since(day0, D):
    """CIKs with a 10-Q / 10-K (or amendment) in the EDGAR daily form index for days after day0 through D."""
    out, t = set(), dt.date.fromisoformat(day0) + dt.timedelta(days=1)
    while t <= dt.date.fromisoformat(D):
        if t.weekday() < 5:
            q = (t.month - 1) // 3 + 1
            u = f'https://www.sec.gov/Archives/edgar/daily-index/{t.year}/QTR{q}/form.{t:%Y%m%d}.idx'
            try:
                time.sleep(0.15)
                txt = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': SEC_UA}), timeout=60).read().decode('latin-1')
                for ln in txt.split('\n'):
                    if ln[:12].strip() in ('10-Q', '10-K', '10-Q/A', '10-K/A', '10-KT'):
                        m = re.search(r'\s(\d{3,10})\s+\d{8}\s', ln)
                        if m: out.add(int(m.group(1)))
            except Exception as e:
                # a holiday has no index (404); SEC answers 403 for a day's index until it is posted (seen lagging by a
                # week in Dec 2026), so a 403 day is read from EDGAR full-text search instead (same forms, that filing date)
                if '404' in str(e): pass
                elif '403' in str(e): out |= filers_efts(t)
                else: raise
        t += dt.timedelta(days=1)
    return out


def filers_efts(t):
    """CIKs with a 10-Q / 10-K (or amendment) filed on day t, from EDGAR full-text search (efts.sec.gov), paged 100 at a time."""
    import edgar_filings as EF
    out, start, total = set(), 0, None
    while total is None or start < min(total, 10000):
        u = (f'https://efts.sec.gov/LATEST/search-index?forms=10-Q,10-K,10-KT&dateRange=custom'
             f'&startdt={t:%Y-%m-%d}&enddt={t:%Y-%m-%d}&from={start}')
        st, body = EF.http_get(u, timeout=60)
        if st != 200: raise RuntimeError(f'{u}: HTTP {st or "no answer"} {body[:80]}')
        h = json.loads(body)['hits']
        total = h['total']['value']
        if not h['hits']: break
        for x in h['hits']:
            for c in x['_source'].get('ciks', []): out.add(int(c))
        start += len(h['hits'])
        time.sleep(0.15)
    return out


CAPEX = S.C['capex'] + ['PaymentsToAcquireOtherPropertyPlantAndEquipment', 'PaymentsToAcquireOtherProductiveAssets',
                        'PaymentsToAcquireOilAndGasPropertyAndEquipment', 'PaymentsToAcquireOilAndGasProperty']
REVENUE = S.C['revenue'] + ['RevenuesNetOfInterestExpense']


def ttm(cf, names):
    """(TTM value, period end, concepts) from the entries of all the listed concepts merged per period (the first-listed concept
    tagging a period wins: a filer that moved tags between its 10-K and its 10-Qs, ANET's capex, still adds up), by secfacts.flows'
    rule: last FY + YTD - prior-year YTD, or the FY when the annual report is the latest filing; None if nothing current."""
    per, used = {}, {}
    for n in names:
        for tax in ('us-gaap', 'ifrs-full'):
            c = (cf.get('facts') or {}).get(tax, {}).get(n)
            if not c: continue
            for unit, es in c['units'].items():
                if unit != 'USD': continue
                for e in S._dedupe([e for e in es if e.get('form') in S.ANNUAL_FORMS + S.Q_FORMS]):
                    k = (e.get('start'), e['end'])
                    if k not in per: per[k] = e; used[k] = n
    if not per: return None
    f = S.flows({'facts': {'us-gaap': {'X': {'units': {'USD': list(per.values())}}}}}, ['X'])
    if not f or not f['fy']: return None
    a = f['fy'][-1]
    if f['ytd'] and f['ytd_prior'] and f['ytd']['end'] > a['end']:
        y, p = f['ytd'], f['ytd_prior']
        return a['val'] + y['val'] - p['val'], y['end'], sorted({used[(e.get('start'), e['end'])] for e in (a, y, p)})
    return a['val'], a['end'], [used[(a.get('start'), a['end'])]]


EV_TAGS = [t for k in ('cash', 'st_investments', 'debt_total', 'debt_noncurrent', 'debt_current', 'st_borrowings', 'equity') for t in S.B[k]] + PF.SEC_LT \
    + S.C['interest_expense'] + S.NONOP['interest_income'] + S.NONOP['interest_paid'] + ['Assets', 'MinorityInterest', 'PreferredStockValue']


def read_margin(sym, cik, D, facts=None):
    """TTM filed FCF margin as filed by D: (operating cash flow - capex) / revenue from SEC XBRL companyfacts (the SEC ticker
    file's CIK), each line over the same TTM end. A filer with no standard capex tag over that period (a custom tag, NEE) is
    left out: reading it as 0 would overstate its yield. Always asked of SEC, never taken from secfacts' day-old download: a copy from
    before the new filing would give the superseded margin."""
    cf = S.asof_facts(facts or sec_json(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json'), D)
    cfo = ttm(cf, S.C['cfo'])
    if not cfo: return dict(margin=None, why='no filed TTM operating cash flow', read=D, cik=cik)
    rv, cx = ttm(cf, REVENUE), ttm(cf, CAPEX)
    rv = rv if rv and rv[1] == cfo[1] else None; cx = cx if cx and cx[1] == cfo[1] else None
    if not rv or rv[0] <= 0: return dict(margin=None, why=f'no filed TTM revenue to {cfo[1]} (operating cash flow period)', read=D, cik=cik)
    if not cx: return dict(margin=None, why=f'no standard capex tag to {cfo[1]} (custom tag: left out rather than read as 0)', read=D, cik=cik)
    capex = cx[0]
    return dict(margin=(cfo[0] - capex) / rv[0], fcf_ttm=cfo[0] - capex, rev_ttm=rv[0], margin_end=cfo[1], read=D, cik=cik,
                concepts=[rv[2], cfo[2], cx[2]], ev=PF.ev_inputs(cf))


def sec_json(u):
    """One JSON answer straight from data.sec.gov, no cache; any status but 200 raises."""
    time.sleep(0.15)
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': SEC_UA}), timeout=60).read())


class NoFacts(RuntimeError):
    """SEC answers that it holds no XBRL facts for this filer (HTTP 404): an answer, not a failed read."""


def concept_facts(cik):
    """The companyfacts dict for the margin's own tags, one SEC companyconcept call per tag: the second route when the one-file
    download fails. A tag's 404 = the filer does not use it; any other failure raises, so no tag is dropped unseen."""
    facts = {}
    for tax in ('us-gaap', 'ifrs-full'):
        for n in dict.fromkeys(S.C['cfo'] + REVENUE + CAPEX + EV_TAGS):
            u = f'https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/{tax}/{n}.json'
            try: d = sec_json(u)
            except urllib.error.HTTPError as e:
                if e.code == 404: continue  # source: RFC 9110 (404 Not Found)
                raise
            facts.setdefault(tax, {})[n] = dict(units=d['units'])
    if not facts: raise RuntimeError(f'companyconcept: no margin tag answered for CIK {cik}')
    return dict(cik=cik, facts=facts, partial=True)  # only these tags: ev_inputs may not read 'no debt tag' as no debt


def margin_of(sym, cik, D):
    """read_margin, asked twice, then through SEC's other route; raises when none answers, NoFacts when SEC holds none."""
    err = None
    for how in ('companyfacts', 'companyfacts', 'companyconcept'):
        try: return read_margin(sym, cik, D, concept_facts(cik) if how == 'companyconcept' else None)
        except Exception as e:
            if how == 'companyfacts' and getattr(e, 'code', None) == 404: raise NoFacts(str(e))  # source: RFC 9110 (404 Not Found)
            err = e
    raise err


def failed_read(e):
    """The saved margin entry is a read that failed (its reason starts 'filed margin:'), not an answer."""
    return bool(e) and e.get('margin') is None and str(e.get('why', '')).startswith('filed margin:')


def _page(u, sleep=time.sleep):
    """Page text; a block answer is fetched once more after the server's own Retry-After wait, then Blocked."""
    for i in (0, 1):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=PF.UA), timeout=30).read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code not in BLOCK: raise
            if i: raise Blocked(f"{u}: HTTP {e.code} again after the server's Retry-After wait")
            sleep(retry_after(e.headers))


def consensus(sym):
    """Stock Analysis forecast page -> compact snapshot (years with revenue and EPS, currency, 'Last updated')."""
    u = f'https://stockanalysis.com/stocks/{sym.lower().replace(".", "-")}/forecast/'
    html = _page(u)
    p = PF.parse_sa(html)
    i = html.find('table:{annual:{'); seg = html[i:html.find('quarterly:', i)]
    dates = PF._arr(seg, 'dates'); eps = PF._arr(seg, 'adjustedEps') or PF._arr(seg, 'eps')
    e = {d: (float(v) if v is not None else None) for d, v in zip(dates, eps)} if len(eps) == len(dates) else {}
    for y in p['years']: y['eps'] = e.get(y['end'])
    return dict(retrieved_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), url=u, currency=p['currency'],
                last_updated=p['last_updated'], years=p['years'])


def row(sym, cap, px, m, c, D):
    r = dict(cap=cap, price=px)
    if not m or m.get('margin') is None: return dict(r, valid=False, why=(m or {}).get('why', 'no filed margin'))
    r.update(margin=round(m['margin'], 6), margin_end=m.get('margin_end'))
    if not c: return dict(r, valid=False, why='no consensus page')
    if c.get('currency') not in (None, 'USD'): return dict(r, valid=False, why=f"consensus in {c['currency']}")
    y = PF.fy_majority(c['years'], D)
    if not y: return dict(r, valid=False, why='no consensus revenue for the fiscal year covering most of the NTM')
    est = [x for x in c['years'] if x['kind'] == 'estimate']
    r.update(rev=y['revenue'], rev_fy=y['end'], rev_updated=c.get('last_updated'))
    if m['margin'] < TAU: return dict(r, valid=False, why='FCF margin < 2%')
    if not est or est[0].get('eps') is None or est[0]['eps'] <= 0: return dict(r, valid=False, why='current-year EPS consensus missing or <= 0')
    if len(est) > 1 and est[1].get('eps') is not None and est[1]['eps'] <= 0: return dict(r, valid=False, why='next-year EPS consensus <= 0')
    yld = m['margin'] * y['revenue'] / cap
    if yld <= 0: return dict(r, valid=False, why='yield <= 0')
    e = m.get('ev') or dict(error='not read yet'); r.update(yld=round(yld, 6), valid=True)
    f = yld * cap
    if e.get('error'): r['ev_why'] = e['error']
    elif e['unit'] != 'USD': r['ev_why'] = 'balance sheet not in USD'
    elif f + e['net_interest'] <= 0 or cap + e['net_debt'] + e['claims'] <= 0: r['ev_why'] = 'EV or unlevered FCF not positive'
    else: r.update(ev_fcf=round((cap + e['net_debt'] + e['claims']) / (f + e['net_interest']), 4), net_debt=e['net_debt'])
    return r


def run(D, do_refresh=True):
    try: U, how, lst = universe()
    except (Incomplete, Blocked) as e: print(f'market_fcf_feed {D}: {e}; series not written', file=sys.stderr); sys.exit(2)
    ciks = sec_ciks()
    M = _json(os.path.join(OUT, 'margins.json'), {}); C = _json(os.path.join(OUT, 'consensus.json'), {})
    last = _json(SERIES, {}).get('series') or {}
    since = max((k for k in last if k < D), default=None)
    filed = filers_since(since, D) if since and do_refresh else set()
    todo = []
    for s, cap, px in U:
        cik = ciks.get(s.upper())
        if not cik: continue
        e = M.get(s)
        if not e or e.get('cik') != cik or cik in filed or failed_read(e) or (e.get('margin') is not None and 'ev' not in e) or (dt.date.fromisoformat(D) - dt.date.fromisoformat(e['read'])).days > MARGIN_MAX_AGE:
            todo.append((s, cik))
    same = {}  # one read per company, given to each of its tickers (two at once shared one download file and one lost it: MKC, 2026-12-04)
    for s, cik in todo: same.setdefault(cik, []).append(s)
    def get_m(cik):
        try: return cik, margin_of(same[cik][0], cik, D)
        except NoFacts: return cik, dict(margin=None, why='SEC holds no XBRL facts for this filer', read=D, cik=cik)
        except Exception as ex:  # no older margin stands in for it (Kilian 2026-12-21 "no"): out tonight, read again next night
            return cik, dict(margin=None, why=f'filed margin: {str(ex)[:120]}', read=D, cik=cik, error_class=type(ex).__name__)
    if do_refresh or not M:
        with cf.ThreadPoolExecutor(4) as ex:
            left = list(same)
            while left:  # failed reads are asked again while the last pass got at least one back
                for cik, m in ex.map(get_m, left):
                    for s in same[cik]: M[s] = dict(m)
                now = [c for c in left if failed_read(M[same[c][0]])]
                if len(now) == len(left): break
                left = now
        if left:
            # the missing names would be the companies that just filed, a skewed cut: is SEC refusing this client? the largest filer
            # (it has facts) is asked after the retries, as for the consensus source below
            s0 = next(s for s, _, _ in U if s.upper() in ciks)
            try: margin_of(s0, ciks[s0.upper()], D)
            except Exception as ex:
                _dump(M, os.path.join(OUT, 'margins.json'))
                print(f'market_fcf_feed {D}: SEC is refusing this client ({type(ex).__name__}: {str(ex)[:120]}); series not written', file=sys.stderr); sys.exit(2)
    def get_c(s):
        try: return s, consensus(s)
        except Exception as ex: return s, dict(error=str(ex)[:120], error_class=type(ex).__name__)
    def put_c(s, c):
        if 'error' in c and C.get(s, {}).get('years'): C[s]['refresh_error'] = c['error']; C[s]['error_class'] = c['error_class']  # keep the last good page, flagged
        else: C[s] = c
    if do_refresh:
        blocked = []
        with cf.ThreadPoolExecutor(6) as ex:
            for s, c in ex.map(get_c, [u[0] for u in U]):
                if c.get('error_class') == 'Blocked': blocked.append(s)
                put_c(s, c)
        if blocked:
            # Kilian 2026-12-21 "GET RID OF THEM" (no minimum valid count): the largest name's page (it always has one) is asked
            # again, after the server's own Retry-After wait; still blocked means the source is refusing this client, so the
            # night refuses; if it answers, the blocks were per-page and the blocked pages are asked again one at a time.
            s0, c0 = get_c(U[0][0])
            if c0.get('error_class') == 'Blocked':
                _dump(M, os.path.join(OUT, 'margins.json'))
                print(f'market_fcf_feed {D}: the consensus source is blocking this client ({c0["error"]}); series not written', file=sys.stderr); sys.exit(2)
            put_c(s0, c0)
            for s in blocked:
                if s == s0: continue
                s_, c_ = get_c(s); put_c(s_, c_)
                if c_.get('error_class') == 'Blocked':  # still blocked: is the source refusing this client right now? ask the known page again
                    _, cp = get_c(U[0][0])
                    if cp.get('error_class') == 'Blocked':
                        _dump(M, os.path.join(OUT, 'margins.json'))
                        print(f'market_fcf_feed {D}: the consensus source is blocking this client ({cp["error"]}); series not written', file=sys.stderr); sys.exit(2)
                    # the known page answers: the block is on that page alone, which keeps its last good copy (page-age rule)
    rows = {}
    for s, cap, px in U:
        if s.upper() not in ciks: rows[s] = dict(cap=cap, price=px, valid=False, why='no SEC CIK in the ticker file'); continue
        c = C.get(s) if C.get(s, {}).get('years') else None
        if c and (dt.date.fromisoformat(D) - dt.date.fromisoformat(c['retrieved_utc'][:10])).days > 7: c = None  # stale page: not used
        rows[s] = row(s, cap, px, M.get(s), c, D)
    ys = sorted(r['yld'] for r in rows.values() if r.get('valid'))
    why = {}
    for r in rows.values():
        if not r.get('valid'): k = re.sub(r': .*', '', r['why']); why[k] = why.get(k, 0) + 1
    _dump(M, os.path.join(OUT, 'margins.json')); _dump(C, os.path.join(OUT, 'consensus.json'))
    errs = {}
    for s in rows:
        for e in (M.get(s), C.get(s)):
            k = (e or {}).get('error_class')
            if k: errs[k] = errs.get(k, 0) + 1
    coverage = dict(valid=len(ys), dropped=len(rows) - len(ys), screener_complete=how,
                    carried_consensus_pages=sum(1 for s in rows if rows[s].get('valid') and C.get(s, {}).get('refresh_error')),
                    carried_oldest=min((C[s]['retrieved_utc'][:10] for s in rows if rows[s].get('valid') and C.get(s, {}).get('refresh_error')), default=None),
                    margin_reads_failed=sorted(s for s in rows if failed_read(M.get(s))), error_classes=errs)
    if not ys:
        print(f'market_fcf_feed {D}: no valid name; series not written. Reasons: {why}', file=sys.stderr); sys.exit(2)
    med = statistics.median(ys)
    ev = [(r_['ev_fcf'], 1 / r_['yld'], r_['net_debt'] / r_['cap']) for r_ in rows.values() if r_.get('valid') and r_.get('ev_fcf')]
    ew = {}
    for r_ in rows.values():
        if r_.get('valid') and r_.get('ev_why'): k = re.sub(r' at \d.*', '', r_['ev_why']); ew[k] = ew.get(k, 0) + 1
    evs = dict(median_ev_fcf=round(statistics.median(x[0] for x in ev), 4), n_ev=len(ev), ev_missing=ew,
               ev_groups={k: dict(n=len(g), ev_fcf=round(statistics.median(x[0] for x in g), 4), cap_fcf=round(statistics.median(x[1] for x in g), 4))
                          for k, g in split(ev) if g}) if ev else {}
    entry = dict(list=lst, **evs, median_yield=round(med, 6), median_multiple=round(1 / med, 4), n_valid=len(ys), n_universe=len(U), coverage=coverage,
                 p25=round(ys[len(ys) // 4], 6), p75=round(ys[3 * len(ys) // 4], 6), invalid=why,
                 smallest_cap=U[-1][1], screener_fetched=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'))
    full = _json(SERIES, {}); full.setdefault('about', __doc__.split('\n\n')[0]); full.setdefault('series', {})[D] = entry
    full['series'] = dict(sorted(full['series'].items())); _dump(full, SERIES)
    _dump(dict(date=D, **entry, rows=rows), os.path.join(OUT, 'latest.json'))
    print(f"market_fcf_feed {D}: median NTM FCF yield {med:.4%} ({1 / med:.2f}x) over {len(ys)} valid of {len(U)}; invalid {why}")
    return entry


def split(ev):
    """Covered names by net debt / market value: net cash, then the levered ones halved at their own median."""
    d = sorted((x for x in ev if x[2] >= 0), key=lambda x: x[2]); h = len(d) // 2
    return [('net cash', [x for x in ev if x[2] < 0]), ('low debt', d[:h]), ('high debt', d[h:])]


def list_on(D):
    """The stock list the series entry on D was struck on."""
    return ((_json(SERIES, {}).get('series') or {}).get(D) or {}).get('list') or NASDAQ


def median_on(D, exact=False, ev=False, lst=None):
    """(date, median_yield) of the series entry on D, or (exact=False) the latest on or before D; None if none. ev: 1 / the median
    EV / unlevered FCF, from the entries that carry it. lst: only medians struck on that stock list, an entry's by_list included
    (the 2026-12-16 median rebuilt on the new list), so a change of list never reads as a market move."""
    s = (_json(SERIES, {}).get('series') or {})
    if lst: s = {k: x for k, v in s.items() for x in [v if (v.get('list') or NASDAQ) == lst else (v.get('by_list') or {}).get(lst)] if x}
    if ev: s = {k: dict(median_yield=1 / v['median_ev_fcf']) for k, v in s.items() if v.get('median_ev_fcf')}
    if D in s: return D, s[D]['median_yield']
    if exact: return None
    ks = [k for k in s if k <= D]
    return (ks[-1], s[ks[-1]]['median_yield']) if ks else None


if __name__ == '__main__':
    import cli_words; cli_words.only('D [--no-refresh]', 'show [D]')
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == 'show': print(json.dumps((_json(SERIES, {}).get('series') or {}).get(a[1] if len(a) > 1 else max((_json(SERIES, {}).get('series') or {'': 0})), {}), indent=1))
    else: run(a[0], '--no-refresh' not in a)
