"""Intraday market-leg re-mark for every researched name (Kilian 2026-11-05 18:35Z "change to all researched names", after
"they are supposed to update throughout the session"; before that, 2026-10-29, held names only, when they moved past their
implied move).

    python3 live/remark.py SLICE OUT_DIR

Runs inside live/run.py after live_quotes.py and before review.py. Every run pulls a fresh Cboe option chain for each
researched name: every held name (book.py) and every unheld name in runs/D whose research round has a driver model
(last_print.driver_model; Kilian 2026-11-04: no chain retries for names without one). No move trigger: the implied move
since the name's last market leg (30-day ATM vol x sqrt(sessions since that leg / 252)) is still reported in 'checked'.
One pull per name feeds both the 12-month and the 1-month distribution (a per-run chain folder), pulls are paced, and a
429 is retried once, so ~26 names stay under Cboe's limit of about 40 quick pulls from one IP.
Session rule (2026-11-05, "why are you remarking on yesterday's close, market is already open"): a chain counts only when it
is quoted in the live price's session; before the open (pre-market quotes) or on a stale chain nothing is re-marked from it,
and a name keeps the leg an earlier run pulled this session, if any.
Swap candidates (Kilian 2026-10-30 19:17Z; 19:40Z "only names audited and up-to-date research"): an unheld name whose
research passed the citation audit ('clean', not a pre-gate round), has a driver model, and is dated on or after its last
earnings report (valuation/last_print.py), whose live price is at or below its Entry below at the last close,
(target + a year of dividends) / (1 + rf + beta premium); live/swaps.py scores it, and only on a leg pulled in this run.
Each pulled leg (12-month and 1-month market_dist.py distributions) is kept in OUT_DIR/remark, which the workflow pushes to
live-out and the next session drops. Every name holding a market leg from the live session then has it written over the
slice's priors/D (and its 30-day ATM vol into the slice's newest IV file), and combine.py re-marks it: market leg, page
target, take-profit and stop (the research target (12m) does not move). forecast_log.csv is never written here; the
nightly re-mark logs the day's forecasts and writes the official priors on the official close. The joint steps
(conviction scaling is recomputed by review.py itself; allocate.py and the book Sharpe) stay at the nightly.
Research pushed intraday (Kilian 2026-11-05; live/nightly.sh research SYM, slice.json 'research' {SYM: RDATE}): a model
update finished after the slice date is re-marked on every run with combine.py's research=RDATE, on the session's market
leg if one was pulled, else on the slice's priors/D; the candidate test above then sees its new target.
Tape hold (Kilian 2026-11-05 card 'Tape-triggered news hold'): every run checks QQQ and SMH against the prior close
(valuation/tape_hold.py check on the live session, the day's low or last); a fall of 4% / 7% or more records that day's
event in the slice's data/tape_hold.json, so review.py, run next, holds the exposed names' adds, and those names are not
swap candidates (their chains are still pulled), until each is cleared after its read-through (tape_hold.py clear,
then live/nightly.sh tape).
Failure reasons (Kilian 2026-11-17): every researched name that gets no fresh leg is in 'failed' or 'skipped' with a code
(fetch_http_429, fetch_http_5xx, fetch_http, fetch_network, fetch_bad_json, empty_chain, chain_parse, stale_chain, combine,
research_combine; skipped: no_live_quote, quote_not_in_session, no_prior) and the detail; stale, empty, 429, 5xx and network
failures get one more pull at the end of the run ('retried').
Nasdaq fallback (Kilian 2026-11-30 "this should literally never happen because of the nasdaq chain"; card 2026-11-24
"Nasdaq only when Cboe is stale"): every Cboe failure above (stale, empty, unreadable or a failed fetch) gets one Nasdaq
pull (valuation/nasdaq_chain.py) in the same attempt; a Nasdaq chain quoted in the session is used like a Cboe one (its
legs carry chain_source='nasdaq', the page tags them) and the name is listed in 'nasdaq' with the Cboe failure. Until
then only the nightly had the fallback, so a Cboe chain stuck on Nov 20-23 left 11 names unre-marked all day on 11-30.
Yahoo second fallback (2026-12-19, Nasdaq hanging up on every request and Cboe still frozen for 11 names): a name Nasdaq
also failed is pulled from Yahoo (valuation/yahoo_chain.py) in the same attempt; its legs carry chain_source='yahoo' and it
is listed in 'nasdaq' with source 'yahoo' and Nasdaq's reason. Nasdaq stays the first fallback (Kilian card 2026-11-24).
A name is in 'failed' only when all three sources failed; its code is the Cboe one, 'nasdaq' and 'yahoo' hold their reasons.
No leg is ever built from a chain not quoted in the live session (Yahoo's quotes run 15 minutes behind, so none before 9:45 AM ET), and live.yml's last step turns the run red while any
researched name is left without a fresh chain after both sources (live/verify.py --chains). live/run.py writes all three into the patch and
live/verify.py prints them. A pushed research round whose pull failed is still re-marked on the slice's own leg.
Prints one JSON line."""
import concurrent.futures, datetime as dt, glob, json, math, os, shutil, socket, sys, tempfile, time, urllib.error
from zoneinfo import ZoneInfo


def sessions(a, b):  # weekdays after date a up to and including date b, at least 1
    a, b = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
    return max(1, sum((a + dt.timedelta(d)).weekday() < 5 for d in range(1, (b - a).days + 1)))


def pull(s, chains):  # one Cboe pull per name per run, shared by the 12-month and 1-month legs; paced, one retry on 429
    for wait in (5, None):
        try:
            time.sleep(0.3)
            return market_dist.market_dist(s, chains), market_dist.market_dist(s, chains, 30)
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait is None: raise
            time.sleep(wait)


# Why a name got no fresh leg (Kilian 2026-11-17, after CRDO SNOW TT MOD had none at 9:37 and 10:02am ET): every failure
# is a dict with a code, so the patch itself says why, without the Actions log. RETRY codes get one more pull at the end
# of the run, at least RETRY_GAP seconds after the first (a chain not yet quoting the session, a 429 or a dropped
# connection often clears that fast); at most RETRY_MAX names, so the run stays under Cboe's ~40 quick pulls.
RETRY = {'stale_chain', 'fetch_http_429', 'fetch_http_5xx', 'fetch_network', 'empty_chain'}
RETRY_GAP, RETRY_MAX = 20, 8


def why(e):  # a pull's exception -> (code, detail)
    if isinstance(e, urllib.error.HTTPError):
        return ('fetch_http_429' if e.code == 429 else 'fetch_http_5xx' if e.code >= 500 else 'fetch_http'), f'HTTP {e.code} {e.reason}'
    if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError, socket.timeout)):
        return 'fetch_network', f'{type(e).__name__}: {e}'[:200]
    if isinstance(e, json.JSONDecodeError): return 'fetch_bad_json', str(e)[:200]
    if isinstance(e, SystemExit) and 'no usable expiries' in str(e): return 'empty_chain', str(e)[:200]
    if isinstance(e, (KeyError, TypeError)): return 'chain_parse', f'{type(e).__name__}: {e}'[:200]
    return 'error', f'{type(e).__name__}: {e}'[:200]


def cboe(s, chains, session_date):  # (m12, m1) on Cboe's chain quoted in the live session, else a failure dict
    try:
        m12, m1 = pull(s, chains)
    except (Exception, SystemExit) as e:
        code, detail = why(e)
        return None, dict(code=code, detail=detail)
    if m12['market_date'] != session_date:
        return None, dict(code='stale_chain', detail=f"chain quoted {m12['market_date']}, not {session_date}",
                          chain_date=m12['market_date'])
    return (m12, m1), None


def nasdaq_get(s, session_date):  # Nasdaq's network pull alone (run in a thread): (chain json, None) or (None, reason)
    try: return nasdaq_chain.fetch(session_date, s), None
    except (Exception, SystemExit) as e: return None, f'{type(e).__name__}: {e}'[:200]


def nasdaq_legs(s, chains, session_date, j, src='nasdaq', name='Nasdaq'):  # (m12, m1) from a pulled fallback chain in Cboe format (nasdaq_chain.py, yahoo_chain.py), else the reason
    d = f'{chains}/{src}'
    try:
        dd = j['data']
        if dd['last_trade_time'][:10] != session_date or not dd['options']:
            return None, f"{name} chain last trade {dd['last_trade_time']}, {len(dd['options'])} quotes"
        os.makedirs(d, exist_ok=True); json.dump(j, open(f'{d}/{s}.json', 'w'))
        m12, m1 = market_dist.market_dist(s, d), market_dist.market_dist(s, d, 30)
    except (Exception, SystemExit) as e:
        return None, f'{type(e).__name__}: {e}'[:200]
    if m12['market_date'] != session_date: return None, f"{name} chain quoted {m12['market_date']}, not {session_date}"
    return (m12, m1), None


# 2026-12-19: Nasdaq hangs up on every chain request from the cloud nightly and GitHub runners (TLS completes, then an
# empty reply), and Cboe's free chains for ABT AMAT APP BKNG COHR CRDO DY SNOW T TT VST stay frozen, so those names got no
# intraday leg. Every name both failed is now pulled from Yahoo (valuation/yahoo_chain.py, the nightly's second fallback
# since 12-19), Nasdaq staying first (Kilian card 2026-11-24). One cookie + crumb session per attempt, shared by all the
# names, and YQ_WORKERS pulls at once: 11 parallel crumb requests drew HTTP 429s on the nightly the same day.
YQ_WORKERS = 4
# 2026-12-29: Yahoo stamps a chain with the stock's live time, but its option quotes run 15 minutes behind (12-29 10:02 AM ET: the
# newest option trade was 15 min old on NFLX, AMAT and ABT). So the day's first run, pulling at 9:31, read quotes from before the
# options market opened as this session's: Netflix's forward came out at $1,194.94 with the stock at $64.56, its target at $336.82, and
# the page said to sell 22 of 23 shares until the next run (12-21, 22, 23, 29; 14 shares on 12-28). Until 9:45 a name has no Yahoo chain.
OPEN, YQ_DELAY = dt.time(9, 30), dt.timedelta(minutes=15)


def yahoo_before_open(session_date, now=None):  # why Yahoo's quotes are not from this session yet, else None
    now = (now or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo('America/New_York')); q = now - YQ_DELAY
    # an earlier session's date is no proof: a stock with no trade before the open still carries the last close's stamp while its option
    # quotes are this morning's (DY, 12-30 9:26 AM: implied vol 60.7% against 57.6% at the close). Its stored close chain is kept.
    if q.time() < OPEN and now.weekday() < 5 and session_date <= now.date().isoformat():
        return f'Yahoo option quotes run 15 min behind: at {now:%H:%M} ET they are from {q:%H:%M}, before the open'


def yahoo_all(names, chains, dates):  # {s: ((m12, m1), None) or (None, reason)} from Yahoo's chain
    early = {s: (None, w) for s in names if (w := yahoo_before_open(dates[s]))}
    if early:
        rest = [s for s in names if s not in early]
        return {**early, **(yahoo_all(rest, chains, dates) if rest else {})}
    try: sess = yahoo_chain.session()
    except (Exception, SystemExit) as e:
        return {s: (None, f'session: {type(e).__name__}: {e}'[:200]) for s in names}
    def one(s):
        try: j = yahoo_chain.fetch(dates[s], s, sess)
        except (Exception, SystemExit) as e: return None, f'{type(e).__name__}: {e}'[:200]
        return nasdaq_legs(s, chains, dates[s], j, 'yahoo', 'Yahoo')
    with concurrent.futures.ThreadPoolExecutor(min(YQ_WORKERS, len(names))) as ex:
        return dict(zip(names, ex.map(one, names)))


# 2026-12-17: from about 9:25 AM ET Nasdaq answered each chain pull in 10-95 s (a 90 s timeout on some) instead of a few
# seconds, and the 11 names whose Cboe chain is frozen were pulled one after another, so the run grew from ~1 to 15+ min
# and the job's 15-minute limit killed every run from 10:25 AM ET on; prices on the pages stopped. Now Cboe is pulled
# name by name as before (paced for its rate limit), then every name Cboe failed is pulled from Nasdaq at the same time
# (NQ_WORKERS at once, enough for every Cboe-frozen name), so a slow Nasdaq costs about one pull's time, not the sum.
# Pulling them at once is not what slows Nasdaq: a probe from a GitHub runner at 11:55 AM ET got no answer within 60 s
# for any request, one at a time or three at once, a one-row request or browser headers alike. The end-of-run retry round is skipped
# once the run is RETRY_BY seconds in (failed names keep any leg pulled earlier in the session), so a run always ends
# well inside the job limit.
NQ_WORKERS, RETRY_BY = 12, 360


def attempt_all(names, chains, dates):  # {s: (legs, None) or (None, failure dict)}: Cboe for each name, else Nasdaq, else Yahoo
    out, need = {}, []
    for s in names:
        for f in (f'{chains}/{s}.json', f'{chains}/nasdaq/{s}.json', f'{chains}/yahoo/{s}.json'):  # a retry must not read the first pull's cached chain
            try: os.remove(f)
            except FileNotFoundError: pass
        t = time.time()
        legs, f = cboe(s, chains, dates[s])
        if legs: out[s] = legs, None
        else: need.append((s, f, t))
    if need:
        with concurrent.futures.ThreadPoolExecutor(min(NQ_WORKERS, len(need))) as ex:
            got = list(ex.map(lambda n: nasdaq_get(n[0], dates[n[0]]), need))
        yq = []
        for (s, f, t), (j, nq) in zip(need, got):
            legs = None
            if j is not None: legs, nq = nasdaq_legs(s, chains, dates[s], j)
            if legs:
                for m in legs: m['cboe_failed'] = f
                out[s] = legs, None
            else: yq.append((s, f, t, nq))
        ys = yahoo_all([n[0] for n in yq], chains, dates) if yq else {}
        for s, f, t, nq in yq:
            legs, yr = ys[s]
            if legs:
                for m in legs: m['cboe_failed'], m['nasdaq_failed'] = f, nq
                out[s] = legs, None
            else: out[s] = None, dict(f, nasdaq=nq, yahoo=yr, at=t)
    return out


if __name__ == '__main__':
    T0 = time.time()
    SLICE, OUT = (os.path.abspath(a) for a in sys.argv[1:3])
    V = f'{SLICE}/valuation'; sys.path.insert(0, V); os.chdir(V)
    import book, combine, divs, last_print, market_dist, nasdaq_chain, yahoo_chain
    combine._LOG_OPS = {}  # collect forecast_log.csv rows and drop them
    META = json.load(open(f'{SLICE}/slice.json')); D = META['date']
    PUSHED = {k: v for k, v in (META.get('research') or {}).items() if v > D}  # intraday research rounds (live/nightly.sh research)
    quotes = json.load(open(f'{V}/data/live_quotes.json')).get('quotes') or {}
    held = sorted(p['symbol'] for p in book.load()['positions'] if p.get('shares'))
    R = f'{OUT}/remark'; os.makedirs(R, exist_ok=True)
    session = max([q.get('date') or '' for q in quotes.values()] + [''])
    for f in glob.glob(f'{R}/*.json'):  # a market leg from an earlier session is the nightly's job now
        if json.load(open(f)).get('market_date') != session: os.remove(f)
    pulled, checked, failed, cands, rdm, skipped, retried, nq = [], {}, {}, {}, [], {}, {}, {}  # failed/skipped: {SYM: {code, detail, ...}}
    # Kilian 2026-11-05 card 'Tape-triggered news hold': a QQQ -4% / SMH -7% session records an event in the slice's
    # data/tape_hold.json, so review.py (run next) holds the exposed names' adds and they are no swap candidates
    try: import tape_hold
    except ImportError: tape_hold = None  # a slice pushed before tape_hold.py existed
    TAPE, tape_seen = {}, {}
    if tape_hold and session > D:
        _, tape_seen = tape_hold.check(session)
        TAPE = tape_hold.active(session)
    for s in sorted(PUSHED):  # the new round first, so the Entry below and candidate tests read its target
        try: combine.combine(D, s, PUSHED[s])
        except (Exception, SystemExit) as e: failed[s] = dict(code='research_combine', detail=f'combine on research {PUSHED[s]}: {str(e)[:200]}')
    EM = json.load(open(f'{V}/data/earnings_miss.json'))  # last_report_date per name: research must postdate the last print
    for f in sorted(glob.glob(f'{V}/runs/{D}/*/result.json')):  # swap candidates: unheld, gate-clean, at or below Entry below
        s = f.split('/')[-2]; q = quotes.get(s) or {}; P = q.get('price')
        if s in held or not os.path.exists(f'{V}/priors/{D}/{s}.json'): continue
        r, pr = json.load(open(f)), json.load(open(f'{V}/priors/{D}/{s}.json'))
        if not last_print.driver_model(s, r.get('research_as_of')): continue  # not a researched name: no intraday chain
        if not P or (q.get('date') or '') <= D:  # a researched name the live quotes missed: said so, not dropped silently
            skipped[s] = dict(code='no_live_quote', detail='live_quotes.json has no price') if not P else \
                dict(code='quote_not_in_session', detail=f"live quote dated {q.get('date')}, slice {D}")
            continue
        rdm.append(s)
        last = last_print.last(D, s, EM)  # 2026-11-04: earnings_miss last_report_date alone was stale for unheld names (MTRN)
        if (r.get('citation_gate') or {}).get('status') != 'clean' or not last or (r.get('research_as_of') or '') < last: continue
        E = (r['target'] + divs.dps(s)) / (1 + pr['rf'] + pr['premium'])
        if P <= E and s not in TAPE: cands[s] = dict(price=P, entry_below_close=round(E, 2), target_close=r['target'], research=r.get('research_as_of'),
                                   last_report=last, remarked=False)
    scope = held + sorted(s for s in rdm if s not in held)  # every researched name, every run
    chains = tempfile.mkdtemp(prefix='chains-')
    def keep(s, legs):
        for m in legs: m['intraday'] = dict(pulled_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), move=checked[s])
        json.dump(legs[0], open(f'{R}/{s}.json', 'w'), indent=1); json.dump(legs[1], open(f'{R}/{s}_1m.json', 'w'), indent=1)
        pulled.append(s)
        if legs[0].get('cboe_failed'): nq[s] = dict(cboe=legs[0]['cboe_failed'], spot=legs[0]['spot'], market_date=legs[0]['market_date'],
                                                   source=legs[0].get('chain_source'), **({'nasdaq': legs[0]['nasdaq_failed']} if legs[0].get('nasdaq_failed') else {}))
    for s in scope:
        q = quotes.get(s) or {}; P = q.get('price')
        if not P: skipped[s] = dict(code='no_live_quote', detail='live_quotes.json has no price'); continue
        if (q.get('date') or '') <= D:
            skipped[s] = dict(code='quote_not_in_session', detail=f"live quote dated {q.get('date')}, slice {D}"); continue
        mine = f'{R}/{s}.json'
        if s in cands: os.path.exists(mine) and os.remove(mine)  # a candidate is pulled fresh on every run
        if not os.path.exists(mine) and not os.path.exists(f'{V}/priors/{D}/{s}.json'):
            skipped[s] = dict(code='no_prior', detail=f'no priors/{D}/{s}.json in the slice'); continue
        ref = json.load(open(mine if os.path.exists(mine) else f'{V}/priors/{D}/{s}.json'))
        v30 = (json.load(open(f'{R}/{s}_1m.json'))['atm_iv_1y'] if os.path.exists(mine) else None) \
            or combine.iv30(s, D)[0] or ref['atm_iv_1y']
        n = sessions(ref['market_date'], q['date']) if ref['market_date'] < q['date'] else 1
        move, bar = math.log(P / ref['spot']), v30 * math.sqrt(n / 252)
        checked[s] = dict(price=P, ref_spot=ref['spot'], ref_date=ref['market_date'], move=round(move, 4), implied_move=round(bar, 4))
    dates = {s: quotes[s]['date'] for s in checked}
    for s, (legs_, f) in attempt_all(list(checked), chains, dates).items():
        if legs_: keep(s, legs_)
        else: failed[s] = dict(f, attempts=1)
    again_ = [s for s in sorted(failed, key=lambda x: failed[x].get('at', 0)) if failed[s]['code'] in RETRY][:RETRY_MAX]
    if again_ and time.time() - T0 > RETRY_BY:  # a slow run ends now; the names keep any leg pulled earlier this session
        for s in again_: failed[s]['retry_skipped'] = f'run {round(time.time() - T0)} s in, past {RETRY_BY} s'
        again_ = []
    if again_:
        time.sleep(max(0, failed[again_[-1]]['at'] + RETRY_GAP - time.time()))
        for s, (legs_, f) in attempt_all(again_, chains, dates).items():
            first = {k: v for k, v in failed.pop(s).items() if k not in ('at', 'attempts')}
            if legs_: keep(s, legs_); retried[s] = dict(first=first, ok=True)
            else: failed[s] = dict(f, attempts=2, first=first); retried[s] = dict(first=first, ok=False)
    for s, f in failed.items():  # a name that failed this run may still hold a leg pulled earlier in the session
        f.pop('at', None)
        if f['code'] not in ('research_combine',) and os.path.exists(f'{R}/{s}.json') and s not in cands:
            f['kept_leg_utc'] = (json.load(open(f'{R}/{s}.json')).get('intraday') or {}).get('pulled_utc')
    # every market leg from this session goes into the slice, then combine re-marks those names
    legs = sorted(os.path.basename(f)[:-5] for f in glob.glob(f'{R}/*.json') if not f.endswith('_1m.json'))
    legs = [s for s in legs if s not in cands and os.path.exists(f'{V}/priors/{D}/{s}.json') and json.load(open(f'{R}/{s}.json'))['market_date'] > json.load(open(f'{V}/priors/{D}/{s}.json'))['market_date']] \
        + [s for s in pulled if s in cands]  # a candidate's leg is this run's own (its file was removed before the pull)
    again = [s for s in sorted(PUSHED) if s not in legs and (failed.get(s) or {}).get('code') != 'research_combine']  # pushed research on the slice's own leg: combined above, re-run after the IV patch
    ivf = sorted(f for f in glob.glob(f'{SLICE}/portfolio/data/iv/*.json') if os.path.basename(f)[:-5] <= D)
    iv = json.load(open(ivf[-1])) if ivf else None
    remarked = {}
    for s in legs:
        shutil.copyfile(f'{R}/{s}.json', f'{V}/priors/{D}/{s}.json')
        os.makedirs(f'{V}/priors/{D}/1m', exist_ok=True); shutil.copyfile(f'{R}/{s}_1m.json', f'{V}/priors/{D}/1m/{s}.json')
        if iv is not None:  # combine.iv30 reads the newest IV file on or before D: the stop's noise floor uses today's vol
            iv['symbols'].setdefault(s, {})['atm30'] = json.load(open(f'{R}/{s}_1m.json'))['atm_iv_1y']
    if iv is not None and legs: json.dump(iv, open(ivf[-1], 'w'))
    combine._MEMO.clear()  # the IV file was read before it was patched
    for s in legs + again:
        try:
            r = combine.combine(D, s, PUSHED.get(s))
            remarked[s] = dict(spot=r['spot'], target=r['target'], take_profit=r['take_profit'], stop_loss=r['stop_loss'],
                               market_target=r['market_only']['target'], as_of=r['as_of'],
                               **({'research': PUSHED[s]} if s in PUSHED else {}))
            if s in cands: cands[s]['remarked'] = True
        except (Exception, SystemExit) as e:
            failed[s] = dict(code='combine', detail=str(e)[:200], **({'pull': failed[s]} if s in failed else {}))
    print(json.dumps(dict(session=session, checked=checked, pulled=pulled, remarked=remarked, failed=failed, skipped=skipped, retried=retried, nasdaq=nq, candidates=cands, research=PUSHED,
                          tape_hold=dict(seen=tape_seen, on_hold=sorted(TAPE)))))
