"""Build report.html from runs/DATE/*/result.json (plus agent catalysts and names).
Usage: python3 build_report.py DATE [SYM ...] [--archive] [--out PATH]
  no SYMs: the active names (active_names.py: held, planned, candidates, orders, research <= 21 days) -> report.html
  --archive: every other researched name, same layout -> archive.html (2026-10-19: the page was 13.7MB of a 16MB cap);
             since 2026-11-03 one summary row per name, full detail only for names back in reach (ARCH_* below)
  explicit SYMs: exactly those names -> report.html (or archive.html with --archive); --out writes elsewhere"""
import home_guard; home_guard.check(__file__)  # RULES 37: no sizing run from a copy of the project folder (dry runs: sizing_dry.py)
import glob, json, os, re, sys, datetime as dt
try:
    from zoneinfo import ZoneInfo as _ZI; _TODAY_NY = dt.datetime.now(_ZI('America/New_York')).date().isoformat()
except Exception: _TODAY_NY = dt.date.today().isoformat()
import fscache; fscache.install()  # 2026-10-21: read-once cache for the shared network folder (fscache.py; same output)
sys.path.insert(0, '/mnt/project-files/adhoc'); from page_search import inject as add_search  # ticker/company search box (Kilian 2026-10-19)
import book_sync; _tr = book_sync.trades_doc()  # RULES 32: current with every fill on the page, or BOOK-STALE
_HELD = {t['symbol'] for t in (_tr.get('trades', []) if isinstance(_tr, dict) else _tr)}
_HELD_NET = {x for x in _HELD if sum(t['shares'] * (1 if t['side'] == 'buy' else -1) for t in (_tr.get('trades', []) if isinstance(_tr, dict) else _tr) if t['symbol'] == x) > 0}
HERE = os.path.dirname(os.path.abspath(__file__))
if __name__ == '__main__': import cli_words; cli_words.only('D [SYM ...] [--archive] [--out PATH]')
_ARGV = sys.argv[1:]; ARCHIVE = '--archive' in _ARGV; OUT = None
if ARCHIVE: _ARGV.remove('--archive')
if '--out' in _ARGV: _i = _ARGV.index('--out'); OUT = _ARGV[_i + 1]; del _ARGV[_i:_i + 2]
date = _ARGV[0]
_EXPLICIT = [s.upper() for s in _ARGV[1:]]
syms = _EXPLICIT or sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(f'{HERE}/runs/{date}/*/result.json'))
_REMOVED = set(json.load(open(f'{HERE}/data/review_settings.json')).get('removed_names') or [])  # Kilian 2026-10-07: defense names off the page
syms = [s for s in syms if s not in _REMOVED]
# Kilian 2026-10-14 20:24Z "update price targets then, please make this automatic": a full run (supervisor.json + result.json)
# finished after DATE joins the page at once, without waiting for the nightly re-mark: a new name is added, and a name not in
# trades.json shows its newest full run. Held names keep DATE's result (their levels come from review.py at DATE).
_RD = {}
if not _EXPLICIT:
    # only run dates after DATE can qualify, so list just those (the runs folder is on a slow network mount)
    for _d2 in sorted(d for d in os.listdir(f'{HERE}/runs') if date < d <= dt.date.today().isoformat() and os.path.isdir(f'{HERE}/runs/{d}')):
        for _p in sorted(glob.glob(f'{HERE}/runs/{_d2}/*/supervisor.json')):
            _s2 = _p.split('/')[-2]
            if os.path.exists(os.path.dirname(_p) + '/result.json') and _s2 not in _REMOVED and (_s2 not in syms or _s2 not in _HELD_NET):  # 2026-11-02: a name sold to zero (AVGO) is not held; its newer run joins
                _RD[_s2] = _d2
    syms = sorted(set(syms) | set(_RD))
    # 2026-10-19: a held (since 11-24: any active) name whose quotes were stale tonight (no result.json for DATE) stays on the page from its latest
    # earlier run, flagged stale, instead of dropping off (MOD on 2026-10-19: Cboe delayed feed still on 10-16).
    try:
        sys.path.insert(0, HERE); import book as _bk
        _NOW = {p['symbol'] for p in _bk.load()['positions'] if p.get('shares')}  # live book from trades.json
    except Exception: _NOW = set()
    _STALE = {}
    _prev = sorted((d for d in os.listdir(f'{HERE}/runs') if d < date and os.path.isdir(f'{HERE}/runs/{d}')), reverse=True)[:10]
    # 2026-11-24 (Kilian "why are there only 3 names on the bench now"): the same carry for every active name, not only held
    # ones. On 11-23 Cboe's chains for BKNG DY VST KEYS AMBQ were still Friday's, so those five got no result.json and fell
    # off the page (3 of 6 bench names gone). A stale quote never takes an active name (active_names.py) off the page.
    sys.path.insert(0, HERE); import active_names as _an
    try: _CARRY = _NOW | set(_an.active_names(date))
    except Exception as _e: print('active_names failed, carrying held names only:', _e); _CARRY = set(_NOW)
    for _s3 in sorted(_CARRY - set(syms) - _REMOVED):
        for _d3 in _prev:
            if os.path.exists(f'{HERE}/runs/{_d3}/{_s3}/result.json'):
                _RD[_s3] = _STALE[_s3] = _d3; break
    syms = sorted(set(syms) | set(_STALE))
    # 2026-10-19: the main page carries the active names only; --archive builds the rest on archive.html (same layout)
    sys.path.insert(0, HERE); import active_names as _an
    _ACT = set(_an.active_names(date)) | set(_RD)
    _ARCH_N = sum(1 for s in syms if s not in _ACT)
    syms = [s for s in syms if (s not in _ACT) == ARCHIVE]
else: _ARCH_N = None
try: _DEAL_WATCH = set((__import__('shared_json').load(f'{HERE}/data/deal_filings.json').get('watch') or {}).keys())  # deal names with no model (deal_filings.py watch)
except Exception: _DEAL_WATCH = set()
KNOWN = {'AAPL': 'Apple Inc.', 'EL': 'The Estée Lauder Companies', 'GOOGL': 'Alphabet Inc.', 'GPRO': 'GoPro, Inc.', 'META': 'Meta Platforms, Inc.', 'TSLA': 'Tesla, Inc.', 'SPCX': 'SpaceX', 'CRDO': 'Credo Technology Group', 'UUUU': 'Energy Fuels Inc.', 'BE': 'Bloom Energy Corporation', 'AVGO': 'Broadcom Inc.', 'MCHP': 'Microchip Technology Inc.', 'ERO': 'Ero Copper Corp.', 'VST': 'Vistra Corp.', 'VRT': 'Vertiv Holdings Co'}
results, cats, names, agents = [], {}, {}, {}

def memo_md(m):
    """Markdown version of a pitch memo, for the page's download button."""
    src = {x.get('id'): x for x in m.get('sources') or []}
    ref = lambda ids: ''.join(f' [{i}]' for i in (ids or []) if i in src)
    v = m.get('valuation') or {}; t = m.get('trade') or {}
    ttl = re.sub(rf"^{m['symbol']}:\s*", '', m.get('title', ''))
    L = [f"# {m['symbol']}: {ttl}", f"*As of the {m.get('as_of')} close. {m.get('call', '')}: {m.get('call_reason', '')}*", '',
         m.get('one_liner', ''), '', '## Thesis']
    L += [f"{i}. **{x.get('point', '')}** {x.get('evidence', '')}{ref(x.get('source_ids'))}" for i, x in enumerate(m.get('thesis') or [], 1)]
    L += ['', '## Variant view', m.get('variant_view', ''), '', '## Valuation',
          f"Price ${v.get('price')}, target ${v.get('target')} ({v.get('upside_to_target_pct')}%), research target (12m) ${v.get('fair_value')} ({v.get('upside_to_fair_value_pct')}%). {v.get('methods', '')}",
          '', '## Catalysts', '| Date | Event | Why it moves | Dir | Size | Watch |', '|---|---|---|---|---|---|']
    L += [f"| {c.get('date')}{' (est.)' if c.get('date_status') == 'estimated' else ''} | {c.get('event', '')}{ref(c.get('source_ids'))} | {c.get('why_it_moves', '')} | { {'?': 'either'}.get(c.get('direction', ''), c.get('direction', ''))} | {c.get('magnitude', '')} | {c.get('watch', '')} |".replace('\n', ' ')
          for c in m.get('catalysts') or []]
    L += ['', '## Risks'] + [f"- **{x.get('risk', '')}** Signpost: {x.get('signpost', '')}{ref(x.get('source_ids'))}" for x in m.get('risks') or []]
    L += ['', '## Trade', f"- Position: {t.get('position', '')}", f"- Entry: {t.get('entry', '')}", f"- Stop ${t.get('stop')}, take-profit ${t.get('take_profit')}",
          f"- Exit or add: {t.get('exit_or_add', '')}", '', '## What changes our mind'] + [f'- {x}' for x in m.get('what_changes_our_mind') or []]
    L += ['', '## Sources'] + [f"{x.get('id')}. " + (f"[{x.get('title', '')}]({x.get('url', '')})" if str(x.get('url', '')).startswith('http') else x.get('title', '')) + f" {x.get('date', '')}" for x in m.get('sources') or []]
    return '\n'.join(L) + '\n'

_SECTORS = json.load(open(f'{HERE}/data/sectors.json'))
def _lots(sym):  # open FIFO lots from trades.json (Kilian 2026-10-05: entry price on Positions; trims take the oldest lots first, as the tax model does)
    lots = []
    for t in sorted((t for t in (_tr.get('trades', []) if isinstance(_tr, dict) else _tr) if t['symbol'] == sym), key=lambda t: t.get('date', '')):
        if t.get('side', 'buy') == 'buy': lots.append(dict(date=t['date'], shares=t['shares'], price=t['price'], fees=t.get('fees', 0)))
        else:
            q = t['shares']
            while q > 1e-9 and lots:
                take = min(q, lots[0]['shares']); lots[0]['fees'] *= (lots[0]['shares'] - take) / lots[0]['shares']; lots[0]['shares'] -= take; q -= take
                if lots[0]['shares'] <= 1e-9: lots.pop(0)
    n = sum(l['shares'] for l in lots)
    if not n: return None
    px = sum(l['shares']*l['price'] for l in lots) / n
    return dict(shares=n, avg_price=round(px, 4), avg_cost_with_fees=round((sum(l['shares']*l['price'] + l['fees'] for l in lots)) / n, 4), first=lots[0]['date'], lots=lots)
_NOFEE = [  # Kilian 2026-10-13 23:47Z "stop referencing fees": broker-fee wording in older memos is dropped on the page
    (r' ?\(\+\$\d+(?:\.\d+)? fee, cost basis \$[\d,.]+, ', ' ('),
    (r'~\$2,467 after tax and the \$6 fee \(derived: 2,519\.46 - 46\.66 - 6; \$6 fee per decider\.json\)', '~$2,473 after tax (derived: 2,519.46 - 46.66)'),
    (r';? ?\$\d+ fee per trade', ''),
]
def _nofee(o):
    if isinstance(o, dict): return {k: _nofee(v) for k, v in o.items()}
    if isinstance(o, list): return [_nofee(v) for v in o]
    if isinstance(o, str):
        for p, q in _NOFEE: o = re.sub(p, q, o)
    return o
_MEMO_EXTRA = set(json.load(open(f'{HERE}/data/review_settings.json')).get('memo_extra', []))  # unbought names with a memo/model on request
print('no sector for:', [x for x in syms if x not in _SECTORS] or 'none')
sys.path.insert(0, HERE); import book as _bookmod
import combine as _cb
_BOOK_POS = {p['symbol']: p for p in _bookmod.load()['positions'] if p.get('shares')}
_BOOK_NOW = list(_BOOK_POS)
_RM = []
def _live_overlap(s):
    """Correlation of s to each name held today, from the option-calibrated risk model (riskcal.py) at this date."""
    if not _RM:
        import riskcal; _RM.append(riskcal.load(date))
    M = _RM[0]; others = [h for h in _BOOK_NOW if h != s]
    if not M.covered(s): return 'Not in the risk model, so no correlation to the book is shown.'
    rows = sorted(((round(M.corr(s, h), 2), h) for h in others if M.covered(h)), reverse=True)
    if not rows: return 'No other names held.'
    return (f"Correlation to the book held on {date} (risk model): " + ', '.join(f"{h} {c:.2f}" for c, h in rows[:4])
            + (f"; the other {len(rows) - 4} are lower" if len(rows) > 4 else '') + '.')
try: _BSF = json.load(open(f'{HERE}/data/bs_flags.json'))
except Exception: _BSF = {}
try: _LIVE = json.load(open(f'{HERE}/data/live_quotes.json')).get('quotes', {})
except FileNotFoundError: _LIVE = {}
try:  # Kilian 2026-11-09/10: driver sensitivity table replaces the assumption grade (driver_sensitivity/sens.py + review.py)
    # 2026-11-10: loaded from its file under its own name. A plain 'import review' got valuation/review.py in the live job
    # (already imported there), which has no N, and the live build failed; open() also lets live/slice.py trace the file.
    import types as _ty
    _DSR = _ty.ModuleType('ds_review'); _DSR.__file__ = f'{HERE}/driver_sensitivity/review.py'
    sys.path.insert(0, f'{HERE}/driver_sensitivity')
    exec(compile(open(_DSR.__file__).read(), _DSR.__file__, 'exec'), _DSR.__dict__)
    if not hasattr(_DSR, 'N'): _DSR = None
except Exception: _DSR = None
for s in syms:
    rd = f'{HERE}/runs/{_RD.get(s, date)}/{s}'
    r = json.load(open(f'{rd}/result.json'))
    if s in globals().get('_STALE', {}): r['stale_as_of'] = _STALE[s]  # shown as a 'stale' tag on the page
    try:  # Kilian 2026-11-24: tag names whose option chain came from a fallback (Cboe stale): Nasdaq, else Yahoo (12-19)
        _cs = json.load(open(f'{HERE}/priors/{_RD.get(s, date)}/{s}.json')).get('chain_source')
        if _cs in ('nasdaq', 'yahoo'): r['chain_source'] = _cs
    except Exception: pass
    _lq = _LIVE.get(s)  # Kilian 2026-10-08 "it should also be updating last price from the intraday yahoo pulls" (live_quotes.py)
    if _lq and _lq.get('date') and _lq['date'] > date and _lq.get('price'):
        r['close_price'], r['close_date'] = r['spot'], date
        _S = r['spot'] = _lq['price']; r['spot_time_utc'] = _lq['time_utc']
        # Kilian 2026-10-08 "the other columns need to be fixed with it too": everything measured from the price is re-measured
        # from the live Last on the close's distribution (combine.py's own formulas); targets and levels stay from the close
        _lad = r.get('ladder') or []
        if _lad:
            _Ks = [l['K'] for l in _lad]; _sf = _cb.exact_sf(r)  # exact pool since 2026-12-07 (Kilian card 'Exact, off the grid')
            r['p_gain'] = round(_sf(_S), 4)
            if 'market' in _lad[0] and r.get('market_only'): r['market_only']['p_gain'] = round(_cb.exact_sf(r, 'market')(_S), 4)
            try: _T = json.load(open(f'{HERE}/priors/{date}/{s}.json'))['horizon_years']
            except Exception: _T = 1.0
            r['p_touch_tp'] = round(_cb.touch_prob(_S, r['take_profit'], _T, _sf, r['target']), 3) if r['take_profit'] > _S else 1.0
            r['p_touch_sl'] = round(_cb.touch_prob(_S, r['stop_loss'], _T, _sf, r['target']), 3) if r['stop_loss'] < _S else 1.0
        _tq = r.get('take_profit_q75') or r['take_profit']  # reward/risk stays on the 75th percentile (review.py keeps it for the rubric)
        r['reward_risk'] = round((_tq - _S) / (_S - r['stop_loss']), 2) if r['stop_loss'] < _S else None
        if r.get('fair_value_median'): r['fair_value_gap'] = round(r['fair_value_median'] / _S - 1, 4)
    # Kilian 2026-11-17 ("put it in the expected column like the market/research leg split", thread 'Explain why we don't sell
    # more T'): the means of the options and research legs (untilted, like the target's split) and the 12-month expected total
    # return incl. a year of dividends, the number sizing runs on; same integral as review.expectation
    try:
        _lad = r.get('ladder') or []
        if _lad and 'market' in _lad[0] and 'llm_platt' in _lad[0]:
            import math as _m, divs as _dv
            _Ks = [l['K'] for l in _lad]; _S0 = r.get('close_price') or r['spot']
            def _ex(ps):
                sf = _cb.survival_fn(_Ks, [min(max(p, 1e-4), 1 - 1e-4) for p in ps]); g = [_S0 * _m.exp(-4 + 8 * i / 2000) for i in range(2001)]
                return g[0] + sum((sf(g[i]) + sf(g[i - 1])) / 2 * (g[i] - g[i - 1]) for i in range(1, len(g)))
            r['expected_legs'] = dict(market=round(_ex([l['market'] for l in _lad]), 4), research=round(_ex([l['llm_platt'] for l in _lad]), 4))
            r['expected_total_return'] = round(r['expected'] / r['spot'] - 1 + _dv.dy(s, r['spot']), 4)
    except Exception: pass
    r.pop('ladder', None); results.append(r)
    _bp = _BOOK_POS.get(s)  # Kilian 2026-10-07 "move panw back to researched and add amzn": the Holdings tab follows today's fills, not the book at combine time
    if not _bp: r.pop('position', None)
    else:
        _S = r['spot']; _n = _bp['shares']
        r['position'] = dict(shares=_n, cost_basis=round(_bp['cost_basis'], 2), market_value=round(_n*_S, 2), unrealized=round(_n*_S - _bp['cost_basis'], 2),
                             to_target=round(_n*(r['target'] - _S), 2), to_take_profit=round(_n*(r['take_profit'] - _S), 2), to_stop=round(_n*(r['stop_loss'] - _S), 2))
    r['sector'] = _SECTORS.get(s, 'Other')  # data/sectors.json, groups the Researched tab
    try:  # entry level (Kilian 2026-10-21 22:10Z "just discount using the adjusted-capm formula"): required 12-month price return =
        # T-bill + 7.69% x (0.768 + 0.232 beta) (market_dist.premium, French beta deciles) less the trailing dividend yield
        _pr = json.load(open(f'{HERE}/priors/{date}/{s}.json')); import divs
        # 2026-10-27: dividend yield taken at the entry price itself, E = (target + dividends) / (1 + T-bill + premium), the same level
        # review.py's first add uses (VST: the page showed 129.26 with the yield at spot while the add sat at 129.33)
        _b = _pr['rf'] + _pr['premium']; _E = (r['target'] + divs.dps(s)) / (1 + _b)
        r['req_return'] = round(_b - divs.dy(s, _E), 6); r['req_beta'] = _pr.get('beta')
        # 2026-10-29 (Kilian: "how the agents got there" is outdated): the market leg's inputs for "How the target was built"
        r['market_leg'] = {k: _pr.get(k) for k in ('market_date', 'atm_iv_1y', 'vol_mode', 'realized_vol_1y', 'rf', 'beta', 'premium', 'low_confidence')}
    except Exception: pass
    _rl = r.get('research_leg') or {}
    if _rl.get('source') in ('driver_model', 'standard_model') and os.path.exists(f"{HERE}/{_rl.get('file', '')}"):  # the driver model behind the research leg
        try:
            _m = json.load(open(f"{HERE}/{_rl['file']}")); _st = _m['sets']['supervisor']; _bs = _st['base']
            _fin = ((_bs.get('deep') or {}).get('financing') or {}).get('detail') or []
            r['model_how'] = dict(
                quarterly=bool(_bs.get('quarters')), horizon=_bs.get('horizon'), value=_bs.get('horizon_value'),
                legs=[dict(name={'sotp': 'Sum of the parts', 'sotp_parts': 'Sum of the parts', 'dcf': 'DCF'}.get(k, re.sub(r'^(multiple|custom): ', '', k)),
                           value=v.get('value'), weight=(v.get('weight') or 0) / (sum((x.get('weight') or 0) for x in _bs['legs'].values()) or 1),
                           multiple=v.get('multiple')) for k, v in (_bs.get('legs') or {}).items()],  # weights as the engine applies them (sum to 1)
                scenarios=[dict(name={'bear': 'downside', 'bull': 'upside'}.get(k, k), prob=v.get('prob'), pctl=v.get('percentile'), value=v.get('value'), story=(lambda x: x if len(x) <= 260 else x[:257].rstrip() + '…')(re.sub(r'^(\[[^\]]*\]\s*)+', '', v.get('story') or '')))
                           for k, v in sorted((_st.get('scenarios') or {}).items(), key=lambda kv: kv[1].get('percentile', 50))],
                mix_median=_m.get('model_target'), mix_mean=_st.get('mean'),
                width_floor=_st.get('width_floor'), p10_p90=_st.get('p10_p90'), side_vol_model=_st.get('side_vol_model'),  # Kilian 2026-11-01 width floor
                financing=[{k: e.get(k) for k in ('name', 'kind', 'probability', 'by_horizon', 'expected_shares_added', 'expected_net_debt_change')} for e in _fin],
                update_round=os.path.exists(f"{HERE}/runs/{r.get('research_as_of')}/{s}/update.json"))
        except Exception as _e: print(f'{s}: model_how skipped ({str(_e)[:80]})')
    if s in _BSF.get('names', {}): r['bs_flag'] = _BSF['names'][s]  # balance sheet risk flag, information only (bs_flags.py, Kilian 2026-11-01)
    # 2026-12-18: a stale held name is sized by DATE's review from its last re-mark (review.py CARRY), which writes its
    # review/decider in runs/DATE/SYM; read those, not the earlier day's, so its levels match DATE's book and sizing
    _rv = f'{HERE}/runs/{date}/{s}' if s in globals().get('_STALE', {}) and os.path.exists(f'{HERE}/runs/{date}/{s}/review.json') else rd
    if os.path.exists(f'{_rv}/review.json'): r['review'] = json.load(open(f'{_rv}/review.json'))  # trim / hold / add (review.py)
    if os.path.exists(f'{rd}/allocation.json'): r['allocation'] = json.load(open(f'{rd}/allocation.json'))  # names not held
    if os.path.exists(f'{_rv}/decider.json'):  # price-only trim/add levels (review.py)
        r['decider'] = {k: v for k, v in json.load(open(f'{_rv}/decider.json')).items() if k != 'schedule'}
        if _rv != rd and r['decider'].get('spot'): r['spot'] = r['decider']['spot']  # stale carry: last price is DATE's official close, as sized (RULES 54)
        for _x in ((r['decider'].get('marginal') or {}).get('trim') or []) + ((r['decider'].get('marginal') or {}).get('add') or []):
            _x['pct_from_last'] = round(_x['price'] / r['spot'] - 1, 4)  # measured from the live Last when there is one
    try:  # weighted analyst consensus firm list (analyst_weights/)
        aw = json.load(open(f'{HERE}/data/analyst_weighted.json')).get(s)
        clean = lambda d: {k: (None if isinstance(v, float) and v != v else v) for k, v in d.items()}  # NaN is not valid JSON
        if aw: r['analyst_firms'] = dict(clean({k: v for k, v in aw.items() if k != 'firms'}), firms=[clean(f) for f in aw.get('firms') or []])
    except FileNotFoundError: pass
#    if os.path.exists(f'{rd}/news.json'): r['news'] = json.load(open(f'{rd}/news.json'))  # daily news check, held names (agents/news.md)
    _sp = f"{HERE}/runs/{r.get('research_as_of') or date}/{s}/supervisor.json"  # Kilian 2026-10-06: "everything must be cited accurately"
    if os.path.exists(_sp): r['citation_audit'] = json.load(open(_sp)).get('citation_audit')
    _me = f"{HERE}/runs/{r.get('research_as_of') or date}/{s}/model_engine.json"  # the engine's model (Option 1, Kilian 2026-10-13; driver-led since 2026-10-26)
    if os.path.exists(_me):
        _m = json.load(open(_me))
        if _m.get('model_target'):
            r['model_trial'] = dict(target=_m['model_target'], q25=_m['model_quantiles']['q25'], q75=_m['model_quantiles']['q75'],
                                    base_value=_m['model_fair_value'],
                                    agent_values=[v['base']['horizon_value'] for k, v in sorted(_m['sets'].items()) if k.startswith('agent_')],
                                    kind=_cb.model_kind(os.path.join(os.path.dirname(_me), 'supervisor.json')))  # driver_model / standard_model (Kilian 2026-11-14)
    try:  # Kilian 2026-11-16 special situations playbook ("Page"): the deal behind a deal-weighted target (type, p, D, B, dates)
        _dl = (((_m if os.path.exists(_me) else {}).get('sets') or {}).get('supervisor') or {}).get('deal')
        if not _dl and s in _DEAL_WATCH:  # a deal name with no model (LITE): deal_odds.py writes runs/D/SYM/deal_event.json; only
            # names on data/deal_filings.json watch are looked up (each glob costs ~1s on the network mount)
            _dps = sorted(f for f in glob.glob(f'{HERE}/runs/*/{s}/deal_event.json') if f.split('/')[-3] <= date)
            if _dps: _dl = json.load(open(_dps[-1])); _dl.setdefault('as_of', _dps[-1].split('/')[-3])
        if _dl: r['deal'] = {k: _dl.get(k) for k in ('name', 'type', 'consideration', 'ratio', 'cash_per_share', 'acquirer', 'probability', 'probability_source',
                                                     'probability_basis', 'p_mkt', 'price_per_share', 'break_price', 'undisturbed', 'standalone', 'target',
                                                     'announced', 'expected_close', 'provisional', 'stale_standalone', 'market_only', 'acquirer_spot',
                                                     'acquirer_target', 'deal_value_at_market', 'price_per_share_mkt', 'expected_close_text', 'flags', 'as_of', 'why_no_target') if _dl.get(k) is not None}
        if _dl and _dl.get('market_only'):  # no research target (archived, no driver model; rule 11-06): the stored target comes off the page
            r['deal']['stored_target'] = r.get('target')
            for _k in ('target', 'expected', 'take_profit', 'stop_loss', 'fair_value_median', 'p_gain', 'exp_return', 'reward_risk'): r[_k] = None
    except Exception as _e: print(f'{s}: deal line skipped ({str(_e)[:80]})')
    if os.path.exists(f'{rd}/explain.json'): r['explain'] = json.load(open(f'{rd}/explain.json'))  # how the agents got there
    if s in _HELD: r['entry'] = _lots(s)
    _cfg = json.load(open(f'{HERE}/data/review_settings.json'))  # planned buys (Kilian 2026-10-05): open limit orders and staged new names
    _lo = (_cfg.get('limit_orders') or {}).get(s); _st = (_cfg.get('staged_entries') or {}).get(s)
    # 2026-11-02 (Kilian: APP shown as a planned buy counted in the Sharpe test): the planned-buys table lists exactly what
    # allocate.py counts as committed (open limit orders, fixed-share staged new names); a model-sized new name is not one
    if _lo and s not in _HELD: r['plan'] = dict(kind='limit', shares=_lo['shares'], price=_lo['limit'], when=f"{_lo.get('type', 'limit')}, placed {_lo.get('placed', '')}", condition='fills only if the price touches the limit')
    elif isinstance(_st, dict) and _st.get('new_name') and not _st.get('model_sized') and s not in _HELD: r['plan'] = dict(kind='staged', shares=_st['full_shares'], price=None, when=f"after {_st.get('event', '')}", condition=_st.get('condition', ''))
    _ss = (r.get('allocation') or {}).get('supervisor_sizing')
    if isinstance(_ss, dict):  # Kilian 2026-10-07 "the overlaps are wrong/outdated": the supervisor wrote them against the book of its day
        _ss['overlap'] = _live_overlap(s)
        if s in _BOOK_NOW:  # its tranche plan was written for a new buy
            _ss['entry'] = (f"Held. Staged add after {_st.get('event', 'the next print')}, sized then by the model on the $24k book; condition: {_st.get('condition', '')}"
                            if isinstance(_st, dict) and _st.get('full_shares') and (_st.get('after') or '') >= max(date, _TODAY_NY) else "Held, no staged add. Trims and adds follow the levels in the Holdings tab.")
    _show = (r.get('allocation') or {}).get('shares') or s in _HELD or s in _MEMO_EXTRA  # bought or held names, plus names Kilian asked memos for
    # pitch memo (agents/memo.md); looked up only for names that show one (each glob costs ~1s on the network mount)
    mems = sorted(f for f in glob.glob(f'{HERE}/runs/*/{s}/memo.json') if f.split('/')[-3] <= date) if _show else []
    # a memo still in its citation audit stays off the page: MEMO_HOLD=SYM,SYM (no unverified claims, Kilian 2026-10-06)
    if s in (os.environ.get('MEMO_HOLD') or '').upper().split(','): mems = [f for f in mems if f.split('/')[-3] != date]
    if mems and _show:  # memos only for names the book buys (or asked for)
        r['memo'] = json.load(open(mems[-1]))
        r['memo'] = _nofee(r['memo'])
        _t = r['memo'].get('trade')
        if s in _HELD and isinstance(_t, dict) and r.get('take_profit_basis'):  # Kilian 2026-10-06: one upside exit, the sizing rule's
            _t['take_profit'] = round(r['take_profit'], 2); _t['take_profit_note'] = r['take_profit_basis'] + f" (as of {date})"
            if r['take_profit_basis'].startswith(('sizing', 'expected value')) and _t.get('take_profit_q75_memo') is None:
                _t['exit_or_add'] = (_t.get('exit_or_add') or '') + f" [Updated {date}: the one upside exit is now ${r['take_profit']:,.2f}, where the 12-month expected value no longer beats the 4% cash sleeve and the model sells every share; any other take-profit figure in this memo is superseded.]"
        # Kilian 2026-10-07: no .md download on the page; the memo's Google Doc and the model's Google Sheet sit side by side
        try: r['memo_gdoc'] = json.load(open(f'{HERE}/data/memo_gdocs.json')).get(mems[-1].split('/')[-3], {}).get(s)  # Google Docs copy
        except FileNotFoundError: pass
    if True:  # Google Sheets model for every name on the page (Kilian 2026-10-26 12:29Z "add the models for researched names"; was bought names only)
        try: gs = __import__('shared_json').load(f'{HERE}/data/model_sheets.json'); ks = [k for k in sorted(gs) if k <= max(date, dt.date.today().isoformat()) and s in gs[k]]  # a Sheet published today shows on today's page even before tonight's re-mark
        except FileNotFoundError: ks = []
        if ks:
            r['model_sheet'] = gs[ks[-1]][s]
            if any(os.path.exists(f'{HERE}/runs/{ks[-1]}/{s}/{p}_{s}.xlsx') for p in ('driver_model', 'std_model')):  # Kilian 2026-10-13: the Sheet is the engine's model (model_sheet.py; driver_model_ xlsx since 2026-11-14)
                r['model_sheet_std'] = ks[-1]; r['model_sheet_kind'] = _cb.model_kind(f'{HERE}/runs/{ks[-1]}/{s}/supervisor.json')
    # Kilian 2026-11-09 'replace the assumption grade with a driver sensitivity table' (approved 2026-11-10 'ok both look good now'):
    # each row = research target (12m) with that driver's whole forecast path at its range low and high (driver_sensitivity/sens.py);
    # ranges in data/driver_ranges.json, basis label from review.py; shown only for the round it was run on
    _ds = _DSR.N.get(s) if _DSR else None
    if _ds and _ds.get('rows'):
        _rows = []
        for x in sorted((x for x in _ds['rows'] if 'rt_low' in x and x.get('move_pct', 0) >= 0.5), key=lambda x: -x['move_pct']):
            ov = _DSR.R.get(s, {}).get(x['driver'], {})
            _rows.append({'driver': _DSR.NICK.get((s, x['driver']), x['driver']), 'label': x.get('label') or '', 'rt_low': x['rt_low'], 'rt_high': x['rt_high'],
                          'move_pct': x['move_pct'], 'basis': _DSR.basis(s, x, ov), 'why': (ov.get('reason') or '')[:400]})
        r['driver_sensitivity'] = {'round': _ds['round'], 'research_target': _ds['research_target'], 'sigma_target_pct': _ds.get('sigma_target_pct'),
                                   'n_drivers': _ds.get('n_drivers'), 'street': _DSR.ST.get(s), 'rows': _rows,
                                   'stale': _ds['round'] != (r.get('research_as_of') or date)}
    ad = f"{HERE}/runs/{r.get('research_as_of') or date}/{s}"  # agents' research may predate a daily re-mark
    ag = [json.load(open(f)) for f in sorted(glob.glob(f'{ad}/agent_*.json'))]
    seen, cl = set(), []
    for a in ag:
        for c in a.get('catalysts', []):
            k = str(c.get('date', ''))[:10] or str(c.get('event', ''))[:30].lower()
            if k not in seen: seen.add(k); cl.append(c)
    cats[s] = sorted(cl, key=lambda c: str(c.get('date', '')))[:8]
    nm = [a.get('company') or a.get('name') for a in ag if a.get('company') or a.get('name')]
    names[s] = nm[0] if nm else KNOWN.get(s, '')
# 2026-11-03 (Kilian: "make sure everything in this project is easily sustainable and does not just become more bloated over
# time"; archive.html was 12.6 MB of the 16 MB cap): an archived name gets one summary row (every number on its row and the
# card's levels and chart, its Sheet/memo links); the heavy detail (embedded workbook, explain trail, analyst firm list,
# citation audit, full allocation) is kept only for archived names back in reach in the newest swap check (active_names
# REACH). The per-name files in runs/ keep everything. Main page (report.html) unchanged.
ARCH_DROP = ('model_b64', 'explain', 'analyst_firms', 'citation_audit', 'agent_targets')
ARCH_ALLOC_KEEP = ('shares', 'dollars', 'binding', 'target', 'spot', 'beta_bar', 'gate_passed')
ARCH_ROW_BUDGET = 40000   # bytes per summary row (a memo name is ~30 KB); above it the build says which fields grew
ARCH_PAGE_BUDGET = 3e6    # archive.html warning level (artifact cap 16 MB)
if ARCHIVE:
    try: _reach_now = {k: v[0] for k, v in _an._reach(date, [r['symbol'] for r in results]).items()}
    except Exception: _reach_now = {}
    _full = sorted(r['symbol'] for r in results if (_reach_now.get(r['symbol']) is not None and _reach_now[r['symbol']] >= -_an.REACH))
    for r in results:
        if r['symbol'] in _full: r['archive_detail'] = 'full'; continue
        r['archive_detail'] = 'summary'
        for k in ARCH_DROP: r.pop(k, None)
        a = r.get('allocation')
        if isinstance(a, dict):
            ss = a.get('supervisor_sizing') if isinstance(a.get('supervisor_sizing'), dict) else {}
            r['allocation'] = dict({k: a[k] for k in ARCH_ALLOC_KEEP if k in a}, supervisor_sizing={k: ss[k] for k in ('conviction', 'rubric') if k in ss})
        _n = len(json.dumps(r))
        if _n > ARCH_ROW_BUDGET:
            print(f"archive row {r['symbol']} {_n} bytes > {ARCH_ROW_BUDGET}: largest " + ', '.join(f'{k} {len(json.dumps(v))}' for k, v in sorted(r.items(), key=lambda kv: -len(json.dumps(kv[1])))[:3]))
    print(f'archive: {len(results) - len(_full)} summary rows, full detail for {len(_full)} back in reach' + (f" ({', '.join(_full)})" if _full else ''))
def _priced():
    """Every ticker with a result.json in any run folder (same set as globbing runs/*/*/result.json, which takes ~70s on the
    network mount): list each run date, and stat result.json only for tickers not already known to have one."""
    have = {r['symbol'] for r in results}
    for d in sorted((d for d in os.listdir(f'{HERE}/runs') if os.path.isdir(f'{HERE}/runs/{d}')), reverse=True):
        for x in os.listdir(f'{HERE}/runs/{d}'):
            if x not in have and os.path.exists(f'{HERE}/runs/{d}/{x}/result.json'): have.add(x)
    return sorted(have)
# Friday idea round: the newest ideas/<date>/ on or before DATE (screen always; scouts' themes and the ranker's list once written)
idea = None
for d in sorted(glob.glob(f'{HERE}/ideas/*/screen.json'), reverse=True):
    idir = os.path.dirname(d)
    if os.path.basename(idir) > date: continue
    sc = json.load(open(d)); idea = dict(as_of=sc['as_of'], universe=sc.get('priced'), screen={}, themes={})
    keep = ('symbol', 'name', 'market_cap', 'last', 'score', 'mom_12_1', 'mom_3m', 'off_high', 'vol_1y', 'vol_surge')
    for sec, v in sc['sectors'].items():
        idea['screen'][sec] = {k: [{x: n.get(x) for x in keep} for n in v[k]] for k in ('leaders', 'pullbacks')}
    for f in glob.glob(f'{idir}/scout_*.json'):
        try: j = json.load(open(f)); idea['themes'][j.get('sector') or os.path.basename(f)[6:-5]] = j.get('themes', [])
        except Exception: pass
    if os.path.exists(f'{idir}/ideas.json'): idea.update(json.load(open(f'{idir}/ideas.json')))
    idea['priced'] = _priced()
    break
data = dict(bs_flags_meta={k: _BSF.get(k) for k in ('as_of', 'source', 'note', 'backtest_doc', 'peer_universe')} if _BSF else None, score=(json.load(open(f'{HERE}/runs/{date}/score.json')) if os.path.exists(f'{HERE}/runs/{date}/score.json') else None), portfolio=(json.load(open(f'{HERE}/runs/{date}/portfolio.json')) if os.path.exists(f'{HERE}/runs/{date}/portfolio.json') else None), review_summary=(json.load(open(f'{HERE}/runs/{date}/review_summary.json')) if os.path.exists(f'{HERE}/runs/{date}/review_summary.json') else None), ideas=idea, as_of=date,  # the run's close date; a name re-marked intraday carries today's date in its own as_of (2026-10-30)
            research=sorted({r.get('research_as_of') or date for r in results}), horizon=results[0]['horizon'] if results else None, generated=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),  # 11-04: a full build time, so every build has its own live-patch base key (a same-day rebuild shared the date key and took a patch diffed against older data; page went blank)
           
            results=results, catalysts=cats, names=names, agents=agents)
def _scrub(o):  # Kilian 2026-10-07 20:58Z "rtx is still on price targets, remove please": removed names leave every table, not just the ticker list
    if isinstance(o, dict): return {k: _scrub(v) for k, v in o.items() if k not in _REMOVED}
    if isinstance(o, list): return [_scrub(v) for v in o if not (isinstance(v, str) and v in _REMOVED) and not (isinstance(v, dict) and v.get('symbol') in _REMOVED)]
    return o
def _jl(p):
    try: return json.load(open(p))
    except Exception: return None
# 2026-10-19 "Waiting on you": open questions for Kilian (data/decisions.json, filled by the project's sessions); hidden when empty
_dec = _jl(f'{HERE}/data/decisions.json')
_dec = _dec.get('decisions', []) if isinstance(_dec, dict) else (_dec or [])
data['decisions'] = [d for d in _dec if isinstance(d, dict) and d.get('status') == 'open'] if not ARCHIVE else []
# Kilian 2026-11-30 card 'Keep defaults, show on page': fallbacks in use on this run (silent_defaults.py); the page lists them, none = no line
data['silent_defaults'] = ((_jl(f'{HERE}/runs/{date}/silent_defaults.json') or {}).get('items') or []) if not ARCHIVE else []
# 2026-10-19 Scorecard (scoring/scorecard.py): forecast scores, whole-book and invested-cash returns vs SPY / equal weight; the daily
# series and the method text stay in the file
_sc = _jl(f'{HERE}/scoring/scorecard.json')
if isinstance(_sc, dict) and not ARCHIVE:
    _sc = {k: v for k, v in _sc.items() if k != 'method'}
    if isinstance(_sc.get('live_book'), dict): _sc['live_book'] = {k: v for k, v in _sc['live_book'].items() if k != 'daily'}
    data['scorecard'] = _sc
# 2026-11-02 (Kilian: "why the swap doesn't just go there"): the nightly swap test (swap_test.py, step 3b2s) feeds the
# next-share table; the live job's live_swaps (same test at live prices) replaces it on the page
_st = _jl(f'{HERE}/runs/{date}/swap_test.json')
if isinstance(_st, dict) and not ARCHIVE: data['swap_test'] = _st
_em = _jl(f'{HERE}/data/earnings_miss.json')  # big-miss add block (earnings_miss.py, Kilian 2026-10-19 card "Add flag")
if isinstance(_em, dict) and not ARCHIVE:
    data['earnings_miss'] = dict(written_utc=(_em.get('_meta') or {}).get('written_utc'),
                                 blocked=[dict(symbol=k, reason=v.get('reason')) for k, v in sorted(_em.items()) if isinstance(v, dict) and v.get('blocked')],
                                 flagged=[dict(symbol=k, reason=v.get('reason')) for k, v in sorted(_em.items()) if isinstance(v, dict) and v.get('flagged')],
                                 mode=(_em.get('_meta') or {}).get('mode') or 'flag')  # Kilian 2026-10-19 15:21Z: flag and investigate, no block
# 2026-10-20 (Kilian: "can you make the tranches clearer on price targets?"): one row per staged entry plan, with the
# research plan it came from (supervisor sizing.entry), what is bought so far (fills in trades.json), when the next
# tranche is due and on what condition; the page adds the model's size for it at today's price
if not ARCHIVE:
    _cfgT = _jl(f'{HERE}/data/review_settings.json') or {}
    _trs = _tr.get('trades', []) if isinstance(_tr, dict) else _tr
    _resT = {r['symbol']: r for r in results}
    _tl = []
    for _s, _e in (_cfgT.get('staged_entries') or {}).items():
        if _s.startswith('_') or not isinstance(_e, dict): continue
        # 2026-11-02 (Kilian: "the tranche plan is outdated ... for all names"): the plan is rebuilt from today's data every build.
        # A row shows only while its tranche is still ahead (its 'after' date not past); after that the adds follow the
        # next-share table. A new name the model sizes after its print (APP) is not a tranche: its gates show under "Why not bought".
        if (_e.get('after') or '') < max(date, _TODAY_NY): continue
        if _e.get('new_name') and _e.get('model_sized'): continue
        _buys = [dict(date=t['date'], shares=t['shares'], price=t['price']) for t in _trs if t['symbol'] == _s and t['side'] == 'buy']
        _net = sum(t['shares'] * (1 if t['side'] == 'buy' else -1) for t in _trs if t['symbol'] == _s)
        _ra = (_resT.get(_s) or {}).get('research_as_of') or ''; _plan = None
        # a hand-refreshed plan (plan_text) shows only while it is newer than the name's research; otherwise the page writes
        # the plan from today's sizing (target, first add, Entry below); the supervisor's first-buy entry text is no longer shown
        if _e.get('plan_text') and (_e.get('refreshed') or '') >= _ra: _plan = dict(text=_e['plan_text'], run=_e.get('refreshed') or '', by='refreshed')
        _tl.append(dict(symbol=_s, held=_net, buys=_buys, after=_e.get('after'), event=_e.get('event'), condition=_e.get('condition'),
                        event_date=_e.get('event_date'), event_timing=_e.get('event_timing'), event_reported=bool(_e.get('event_reported')),  # staged_dates.py 2026-11-04
                        new_name=bool(_e.get('new_name')), fixed_shares=_e.get('full_shares') if _e.get('new_name') and not _e.get('model_sized') else None, plan=_plan))
    data['tranches'] = sorted(_tl, key=lambda x: x['after'] or '')
_si = _jl(f'{HERE}/data/short_interest.json')  # universe size for the days-to-cover line (short_interest.py)
if isinstance(_si, dict) and _si.get('n_universe'): data['short_interest_n'] = _si['n_universe']
if ARCHIVE: data['archive'] = True
elif _ARCH_N is not None: data['archive_info'] = dict(n=_ARCH_N, url=(_jl(f'{HERE}/data/pages.json') or {}).get('archive_url'))
if not ARCHIVE: data['bench'] = __import__('shared_json').load(f'{HERE}/data/bench.json').get('names')  # Kilian 2026-11-11: the bench replaces the Researched tab
if not ARCHIVE: data['bench_max'] = __import__('shared_json').load(f'{HERE}/data/bench.json').get('max_size')  # card 11-11 19:05Z 'Replace-weakest only'
_lv = [r for r in results if r.get('close_date')]
if _lv: data['live'] = dict(n=len(_lv), time_utc=max(r['spot_time_utc'] for r in _lv))
try:  # Kilian 2026-11-05 card 'Tape-triggered news hold': open events and the names whose buys wait (tape_hold.py)
    import tape_hold; data['tape_hold'] = tape_hold.summary('9999-12-31')
except ImportError: pass
data = _scrub(data)
html = open(f'{HERE}/report_template.html').read().replace('__DATA__', json.dumps(data).replace('</', '<\\/'))
if ARCHIVE: html = html.replace('<title>Price Targets</title>', '<title>Price Targets Archive</title>', 1)
OUT = OUT or f"{HERE}/{'archive' if ARCHIVE else 'report'}.html"
html = add_search(html); open(OUT, 'w').write(html)
if ARCHIVE and len(html.encode()) > ARCH_PAGE_BUDGET: print(f'ARCHIVE PAGE SIZE WARNING: {len(html.encode())/1e6:.1f} MB > {ARCH_PAGE_BUDGET/1e6:.0f} MB budget')
print(os.path.basename(OUT), len(html.encode()), 'bytes,', len(results), 'tickers' + (f', {_ARCH_N} more on archive.html' if _ARCH_N else ''))
