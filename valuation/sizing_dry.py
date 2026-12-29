"""Dry-run the sizing in place: allocate.py and/or review.py on the live files, every write redirected (2026-11-30, Kilian
'how could this have been done faster', thread 'Make sizing levels self-explaining').

    python3 sizing_dry.py D [--set KEY=VALUE ...] [--x X] [--allocate] [--live] [--out DIR] [--diff]

Nothing under the project folder is written. Every file the run writes (runs/D/..., data/vol_target.json, ...) goes to an
overlay folder (OUT, default a fresh temp folder) at the same relative path, and the run reads its own writes back from
there, so allocate.py -> review.py chains as in the nightly. No 60 MB copy to scratch: unchanged inputs are read in place.

  --set KEY=VALUE  change data/review_settings.json for this run only (dotted keys, JSON values), e.g.
                   --set turnover_lambda=0   --set vol_target.mode=off   --set min_trade_noise_band.floor=0.005
                   ai_cap.KEY changes data/ai_cap.json instead: --set ai_cap.cap=0.7
  --x X            size held names at vol-target x = X (review.py VT_X; 1 = normal sizing, no re-sized pass)
  --allocate       run allocate.py D first (new buys; slow, up to ~45 min); default: review.py only, on the live allocation
  --live           LIVE_QUOTES=1 at the live page's own inputs (2026-12-09, thread 'Fix stale quotes in sizing dry runs': the
                   old --live read the data/live_quotes.json on disk, last written 10-28, so review.py kept every held name at
                   D's close and a 6-share NVDA trim printed where the page showed 5): the live-out branch's patch.json
                   (the live job's last run) gives each name's spot and quote time, written as data/live_quotes.json in the
                   overlay, and its remark/ legs re-mark priors/D and combine.py as live/remark.py does (only when the patch's
                   base run is D). REFUSED (exit 2) when a held name has no quote dated after D: never silently the close.
  --live-fetch     as --live, but quotes pulled now with live_quotes.quote (the live job's own pull; no option re-mark, the
                   legs stay the close's, said loudly)
  --diff           print each held name's trim/add rungs, live file vs dry run
  --research-down FILE  JSON {SYM: side vol}: re-spread each name's driver-model research leg to that downside (P10) side vol
                   (upside, base and the rest of the engine file unchanged), then combine.py D SYMS and conviction.py D in the
                   overlay before sizing, to size a downside-width method change (2026-12-02, 'Widen driver-model downside cases')
  --research-up FILE    JSON {SYM: side vol}: the same for the upside (P90) side vol; with --research-down both apply in one
                   re-spread (2026-12-02, 'Make the width floor symmetric')
  --research-shape FILE[:KEY]  JSON {u: [...], KEY: [...]}: replace every unfrozen driver-model research leg's split lognormal by
                   the quantile shape g(u) (P10, median, P90 kept; e.g. wrds/results/fat_tails_1203/shape_2024fit.json:emp or :t),
                   then combine + conviction as above (2026-12-03, 'Fit fat tails to the research distribution')
Environment overrides the scripts already take (SIZING, REVIEW_GAMMA, ...) work as usual.
The result: OUT/valuation/runs/D/sizing_breakdown.json (why each rung sits where it does), review_summary.json, SYM/decider.json.
A guard at the end checks that no file under the project folder changed during the run (exit 1 if one did)."""
import builtins, glob as _glob, io, json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOTS = ('/mnt/attach/project-files', '/mnt/project-files')


def _canon(p):
    try: p = os.path.abspath(os.fspath(p))
    except TypeError: return None
    if not isinstance(p, str): return None
    for r in ROOTS:
        if p == r or p.startswith(r + os.sep): return p[len(r) + 1:] if p != r else ''
    return None  # outside the project folder: untouched


class Overlay:
    def __init__(self, out):
        self.out = os.path.abspath(out); self.gone = set(); self.real = {}

    def path(self, rel): return os.path.join(self.out, rel)

    def install(self):
        R = self.real
        for k, mod, name in (('open', builtins, 'open'), ('io_open', io, 'open'), ('exists', os.path, 'exists'), ('isfile', os.path, 'isfile'),
                             ('getmtime', os.path, 'getmtime'), ('getsize', os.path, 'getsize'), ('replace', os, 'replace'), ('rename', os, 'rename'),
                             ('remove', os, 'remove'), ('unlink', os, 'unlink'), ('makedirs', os, 'makedirs'), ('mkdir', os, 'mkdir'),
                             ('utime', os, 'utime'), ('chmod', os, 'chmod'), ('glob', _glob, 'glob'), ('listdir', os, 'listdir')):
            R[k] = getattr(mod, name)
        ov = self

        def red(p, write=False):  # the path to use for p
            rel = _canon(p) if isinstance(p, (str, os.PathLike)) else None
            if rel is None: return p
            q = ov.path(rel)
            if write:
                ov.gone.discard(rel); R['makedirs'](os.path.dirname(q), exist_ok=True); return q
            if rel in ov.gone: return q  # removed in this run: reads fail as on the real disk
            return q if R['exists'](q) else p

        def _open(file, mode='r', *a, **k):
            return R['open'](red(file, any(c in mode for c in 'wax+')), mode, *a, **k)
        def _io_open(file, mode='r', *a, **k):
            return R['io_open'](red(file, any(c in mode for c in 'wax+')), mode, *a, **k)
        builtins.open = _open; io.open = _io_open
        os.path.exists = lambda p: R['exists'](red(p))
        os.path.isfile = lambda p: R['isfile'](red(p))
        os.path.getmtime = lambda p: R['getmtime'](red(p))
        os.path.getsize = lambda p: R['getsize'](red(p))

        def _mv(fn):
            def f(src, dst, *a, **k): return R[fn](red(src), red(dst, True), *a, **k)
            return f
        os.replace, os.rename = _mv('replace'), _mv('rename')

        def _rm(fn):
            def f(p, *a, **k):
                rel = _canon(p) if isinstance(p, (str, os.PathLike)) else None
                if rel is None: return R[fn](p, *a, **k)
                q = ov.path(rel)
                if R['exists'](q): R[fn](q)
                ov.gone.add(rel)
            return f
        os.remove, os.unlink = _rm('remove'), _rm('unlink')
        os.makedirs = lambda p, *a, **k: (R['makedirs'](ov.path(_canon(p)), exist_ok=True) if _canon(p) is not None else R['makedirs'](p, *a, **k))
        os.mkdir = lambda p, *a, **k: (R['makedirs'](ov.path(_canon(p)), exist_ok=True) if _canon(p) is not None else R['mkdir'](p, *a, **k))
        def _meta(fn):  # utime / chmod: on the overlay copy; never on a live file
            def f(p, *a, **k):
                rel = _canon(p) if isinstance(p, (str, os.PathLike)) else None
                if rel is None: return R[fn](p, *a, **k)
                q = ov.path(rel)
                if R['exists'](q): return R[fn](q, *a, **k)
            return f
        os.utime, os.chmod = _meta('utime'), _meta('chmod')

        def _g(pat, *a, **k):  # real matches (less removed) plus files only the overlay has, as project paths
            res = [p for p in R['glob'](pat, *a, **k) if _canon(p) not in ov.gone]
            rel = _canon(pat)
            if rel is not None:
                base = pat[:len(pat) - len(rel)]
                for q in R['glob'](ov.path(rel), *a, **k):
                    p = base + q[len(ov.out) + 1:]
                    if p not in res: res.append(p)
                res.sort()
            return res
        _glob.glob = _g

        def _ls(p='.'):  # the same for a listing: shared_json.py finds this run's own saves by it
            rel = _canon(p) if isinstance(p, (str, os.PathLike)) else None
            if rel is None: return R['listdir'](p)
            q = ov.path(rel); mine = R['listdir'](q) if R['exists'](q) else None
            try: real = R['listdir'](p)
            except FileNotFoundError:
                if mine is None: raise
                real = []
            return [n for n in dict.fromkeys([*real, *(mine or [])]) if os.path.join(rel, n) not in ov.gone]
        os.listdir = _ls


    def uninstall(self):
        R = self.real
        builtins.open, io.open, _glob.glob = R['open'], R['io_open'], R['glob']
        os.path.exists, os.path.isfile, os.path.getmtime, os.path.getsize = R['exists'], R['isfile'], R['getmtime'], R['getsize']
        for k in ('replace', 'rename', 'remove', 'unlink', 'makedirs', 'mkdir', 'utime', 'chmod', 'listdir'): setattr(os, k, R[k])


def _set(cfg, key, val):
    ks = key.split('.'); d = cfg
    for k in ks[:-1]: d = d.setdefault(k, {})
    try: v = json.loads(val)
    except ValueError: v = val
    d[ks[-1]] = v


def _snapshot(D):
    """mtimes of the files a sizing run writes (runs/D, data/), to prove nothing live changed."""
    out = {}
    for pat in (f'{HERE}/runs/{D}/*.json', f'{HERE}/runs/{D}/*/*.json', f'{HERE}/data/*.json', f'{HERE}/runs/{D}/*.html'):
        for p in _glob.glob(pat):
            try: out[p] = os.stat(p).st_mtime_ns
            except OSError: pass
    return out


sys.path.append(HERE); import settings_repo
LIVE_REPO = settings_repo.url()


def _et_date(t):
    import datetime
    from zoneinfo import ZoneInfo
    return datetime.datetime.fromtimestamp(t, ZoneInfo('America/New_York')).strftime('%Y-%m-%d') if t else None


def quotes_from_patch(p):
    """live-out patch.json -> the data/live_quotes.json shape review.py reads: each name's patched spot and quote time."""
    q = {}
    for path, v in p.get('set') or []:
        if len(path) == 3 and path[0] == 'results' and str(path[1]).startswith('@') and path[2] in ('spot', 'spot_time_utc'):
            q.setdefault(path[1][1:], {})['price' if path[2] == 'spot' else 'time_utc'] = v
    for x in q.values(): x['date'] = _et_date(x.get('time_utc'))
    return dict(as_of=p.get('quotes_as_of'), run_date=(p.get('base') or '').split('|')[0], source=f"live-out patch {p.get('version')}",
                quotes={s: x for s, x in q.items() if x.get('price')})


def stale_held(lq, D, held):
    """Held names review.py would leave at D's close: no price, or a quote not dated after D."""
    qs = lq.get('quotes') or {}
    return {s: (qs.get(s) or {}).get('date') for s in sorted(held)
            if not (qs.get(s) or {}).get('price') or ((qs.get(s) or {}).get('date') or '') <= D}


def legs_to_apply(D, rdir, priors):
    """live/remark.py's rule: a live-out leg replaces priors/D/SYM when its market date is newer than the prior's."""
    out = []
    for f in sorted(_glob.glob(os.path.join(rdir, '*.json'))):
        s = os.path.basename(f)[:-5]
        if s.endswith('_1m') or not os.path.exists(os.path.join(priors, f'{s}.json')) or not os.path.exists(os.path.join(rdir, f'{s}_1m.json')): continue
        if json.load(open(f))['market_date'] > json.load(open(os.path.join(priors, f'{s}.json')))['market_date']: out.append(s)
    return out


def live_inputs(D, fetch=False):
    """Write the live page's quotes (and live-out's re-marked legs) into the overlay; returns (live_quotes dict, note lines).
    Call with the overlay installed: every write lands in it."""
    import shutil, subprocess, datetime
    notes = []
    if fetch:
        import concurrent.futures as cf, live_quotes
        syms = sorted(os.path.basename(os.path.dirname(p)) for p in _glob.glob(f'{HERE}/runs/{D}/*/result.json'))
        qs = {}
        with cf.ThreadPoolExecutor(8) as ex:
            for f in [ex.submit(live_quotes.quote, s) for s in syms]:
                try: s, q = f.result(); qs[s] = q
                except Exception as e: notes.append(f'quote failed: {str(e)[:80]}')
        lq = dict(as_of=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), run_date=D, source='live_quotes.quote now', quotes=qs)
        notes.append('NO OPTION RE-MARK: --live-fetch keeps the close\'s market legs; the live page re-marks them (use --live to match it)')
    else:
        w = tempfile.mkdtemp(prefix='live_out_')
        r = subprocess.run(['git', 'clone', '-q', '--depth', '1', '-b', 'live-out', LIVE_REPO, f'{w}/o'], capture_output=True, text=True)
        if r.returncode: sys.exit(f'sizing_dry --live: could not clone live-out ({r.stderr.strip()[-300:]}); --live-fetch pulls quotes now')
        lq = quotes_from_patch(json.load(open(f'{w}/o/patch.json')))
        if lq['run_date'] != D:
            notes.append(f"LIVE PATCH IS FOR RUN {lq['run_date']}, NOT {D}: quotes used, its option re-marks not applied")
        else:
            pri = f'{HERE}/priors/{D}'; rdir = f'{w}/o/remark'; legs = legs_to_apply(D, rdir, pri)
            ivf = sorted(f for f in _glob.glob(f'{os.path.dirname(HERE)}/portfolio/data/iv/*.json') if os.path.basename(f)[:-5] <= D)
            iv = json.load(open(ivf[-1])) if ivf else None
            for s in legs:
                shutil.copyfile(f'{rdir}/{s}.json', f'{pri}/{s}.json')
                os.makedirs(f'{pri}/1m', exist_ok=True); shutil.copyfile(f'{rdir}/{s}_1m.json', f'{pri}/1m/{s}.json')
                if iv is not None: iv['symbols'].setdefault(s, {})['atm30'] = json.load(open(f'{rdir}/{s}_1m.json'))['atm_iv_1y']
            if iv is not None and legs: json.dump(iv, open(ivf[-1], 'w'))
            import combine
            combine._MEMO.clear()
            for s in legs:
                try: combine.combine(D, s)
                except (Exception, SystemExit) as e: notes.append(f'{s}: re-mark combine failed ({str(e)[:120]})')
            notes.append(f"re-marked from live-out legs: {', '.join(legs) or 'none'}")
        subprocess.run(['rm', '-rf', w])
    json.dump(lq, open(f'{HERE}/data/live_quotes.json', 'w'), indent=1)  # the overlay copy; the file on disk is never written
    return lq, notes


def _chains(p):
    try: j = json.load(builtins.open(p))
    except Exception: return None
    m = j.get('marginal') or {}
    return [(x['price'], x['shares']) for x in m.get('trim', [])], [(x['price'], x['shares']) for x in m.get('add', [])]


def respread(me, down=None, up=None):
    """model_engine.json dict with the supervisor set's downside and/or upside side vol replaced (model_engine.run_set's split
    shape, model_engine.split_t: median b, P10 = b e^(-1.2816 down), P90 = b e^(1.2816 up)); ladder, mean and quantiles
    recomputed, a side not given is kept."""
    import math, copy, model_engine as E
    me = copy.deepcopy(me); st = me['sets']['supervisor']
    if st.get('deal'): raise SystemExit('research re-spread: a deal-mixture set is not re-spread here')
    b = st['median']
    down = st['side_vol']['down'] if down is None else down; up = st['side_vol']['up'] if up is None else up
    st['side_vol'] = dict(st['side_vol'], down=down, up=up)
    P, st['mean'], st['quantiles'] = E.split_t(b, down, up)  # the engine's own shape (split Student-t since 2026-12-03)
    me['model_quantiles'] = st['quantiles']
    for x in (me.get('model_ladder') or {}).get('ladder') or []: x['p'] = round(P(x['K']), 4)
    return me


def reshape(me, u, g):
    """model_engine.json dict with the supervisor set's split lognormal replaced by a shape that keeps its P10, median and P90:
    log(price / median) = side vol x g(U), g a quantile function on the grid u with g(0.1) = -1.2816, g(0.5) = 0, g(0.9) = +1.2816
    (2026-12-03, 'Fit fat tails to the research distribution'). Ladder, mean (grid integral) and quantiles recomputed."""
    import math, copy, bisect
    me = copy.deepcopy(me); st = me['sets']['supervisor']
    if st.get('deal'): raise SystemExit('research re-shape: a deal-mixture set is not re-shaped here')
    b = st['median']; dn, up = st['side_vol']['down'], st['side_vol']['up']

    def G(z):  # CDF of the shape: interpolate u over g
        i = bisect.bisect_left(g, z)
        if i == 0: return u[0] / 2
        if i >= len(g): return 1 - (1 - u[-1]) / 2
        return u[i - 1] + (u[i] - u[i - 1]) * (z - g[i - 1]) / ((g[i] - g[i - 1]) or 1)

    def Q(q):
        i = bisect.bisect_left(u, q); i = min(max(i, 1), len(u) - 1)
        return g[i - 1] + (g[i] - g[i - 1]) * (q - u[i - 1]) / (u[i] - u[i - 1])
    n = len(u)
    st['mean'] = b * sum(math.exp((dn if x < 0 else up) * x) for x in g) / n
    st['quantiles'] = {f'q{int(q * 100)}': b * math.exp(Q(q) * (dn if q < 0.5 else up)) for q in (0.10, 0.25, 0.75, 0.90)}
    st['shape'] = 'fat-tail re-shape (sizing_dry --research-shape)'
    me['model_quantiles'] = st['quantiles']
    for x in (me.get('model_ladder') or {}).get('ladder') or []:
        z = math.log(x['K'] / b); x['p'] = round(1 - G(z / (dn if z < 0 else up)), 4)
    return me


def research_down(D, spec, up_spec=None, shape=None):
    """Overlay-only: re-spread each name's research leg (respread) and/or re-shape it (reshape), then re-run combine + conviction for D."""
    import combine, runpy
    up_spec = up_spec or {}; names = set(spec) | set(up_spec)
    if shape:  # every unfrozen driver-model research leg on page D
        frozen = set(json.load(open(os.path.join(HERE, 'data', 'driver_model_wait.json'))).get('names') or [])
        for p in sorted(_glob.glob(os.path.join(HERE, 'runs', D, '*', 'result.json'))):
            s = p.split(os.sep)[-2]; leg = (json.load(open(p)).get('research_leg') or {})
            if s not in frozen and str(leg.get('file', '')).endswith('model_engine.json'): names.add(s)
    for s in sorted(names):
        r = json.load(open(os.path.join(HERE, 'runs', D, s, 'result.json'))); f = os.path.join(HERE, r['research_leg']['file'])
        dn, up = spec.get(s), up_spec.get(s)
        me = respread(json.load(open(f)), None if dn is None else float(dn), None if up is None else float(up))
        if shape: me = reshape(me, shape['u'], shape['g'])
        json.dump(me, open(f, 'w'), indent=1)
        res = combine.combine(D, s); sv = me['sets']['supervisor']['side_vol']
        print(f"{s:6} research down {sv['down']:.3f} up {sv['up']:.3f}: target {res['target']:.2f}  stop {res['stop_loss']:.2f}  expected {res['expected']:.2f}")
    sys.argv = ['conviction.py', D]; runpy.run_path(os.path.join(HERE, 'conviction.py'), run_name='__main__')


def main(argv):
    if not argv or argv[0].startswith('-'): sys.exit(__doc__)
    D = argv[0]; a = argv[1:]
    sets = [a[i + 1] for i, x in enumerate(a) if x == '--set']
    X = float(a[a.index('--x') + 1]) if '--x' in a else None
    out = os.path.abspath(a[a.index('--out') + 1]) if '--out' in a else tempfile.mkdtemp(prefix=f'sizing_dry_{D}_')
    LIVE = '--live' in a or '--live-fetch' in a
    if LIVE: os.environ['LIVE_QUOTES'] = '1'
    os.environ['SIZING_DRY_RUN'] = ' '.join(argv[1:]) or 'as live'
    os.chdir(HERE); sys.path.insert(0, HERE)
    before = _snapshot(D)
    live_dec = {s: _chains(p) for s, p in ((p.split(os.sep)[-2], p) for p in _glob.glob(f'{HERE}/runs/{D}/*/decider.json'))}
    import fscache; fscache.install()  # same read cache as the nightly scripts; the overlay sits on top of it
    ov = Overlay(out); ov.install()
    if sets:
        rs = os.path.join(HERE, 'data', 'review_settings.json'); cfg = json.load(open(rs))
        for kv in sets:
            k, v = kv.split('=', 1)
            if not k.startswith('ai_cap.'): _set(cfg, k, v); continue
            ac = os.path.join(HERE, 'data', 'ai_cap.json'); c = json.load(open(ac)); _set(c, k[len('ai_cap.'):], v); json.dump(c, open(ac, 'w'), indent=1)  # its own file (2026-12-25)
        json.dump(cfg, open(rs, 'w'), indent=1)  # goes to the overlay; every later read of the settings sees it
    t0 = time.time()
    if LIVE:
        import book
        held = {p['symbol'] for p in book.load()['positions'] if p.get('shares')}
        lq, notes = live_inputs(D, fetch='--live-fetch' in a)
        bad = stale_held(lq, D, held)
        age = ''
        try:
            import datetime
            t = datetime.datetime.strptime(lq['as_of'], '%Y-%m-%dT%H:%MZ').replace(tzinfo=datetime.timezone.utc)
            age = f" ({(datetime.datetime.now(datetime.timezone.utc) - t).total_seconds() / 60:.0f} min ago)"
        except (TypeError, ValueError): pass
        print(f"=== LIVE QUOTES: {lq.get('source')}, as of {lq.get('as_of')}{age}; held at: "
              + ', '.join(f"{s} {lq['quotes'][s]['price']}" for s in sorted(held) if s in lq['quotes']), *notes, sep='\n=== ')
        if bad:
            ov.uninstall()
            print('REFUSED (sizing_dry --live): held names with no quote after the close of ' + D + ' (review.py would size them at '
                  'the close, silently): ' + ', '.join(f'{s} {d or "no quote"}' for s, d in bad.items()))
            sys.exit(2)
    if '--research-down' in a or '--research-up' in a or '--research-shape' in a:
        shape = None
        if '--research-shape' in a:
            sf, key = (a[a.index('--research-shape') + 1].split(':') + ['emp'])[:2]; sj = json.load(open(sf)); shape = dict(u=sj['u'], g=sj[key])
        research_down(D, json.load(open(a[a.index('--research-down') + 1])) if '--research-down' in a else {},
                      json.load(open(a[a.index('--research-up') + 1])) if '--research-up' in a else None, shape)
    if '--allocate' in a:
        sys.argv = ['allocate.py', D]
        import runpy; runpy.run_path(os.path.join(HERE, 'allocate.py'), run_name='__main__')
    import review
    sys.argv = ['review.py', D]
    review.main(D, VT_X=X) if X is not None and X < 1 else review.main(D)
    if X is not None and X >= 1:
        print('note: --x 1 is normal sizing; to switch the vol target off for the whole run use --set vol_target.mode=off')
    ov.uninstall()
    after = _snapshot(D)
    changed = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))
    bk = os.path.join(out, _canon(HERE), 'runs', D)
    print(f'\ndry run done in {time.time() - t0:.0f}s; outputs in {bk}')
    if '--diff' in a:
        for s, lv in sorted(live_dec.items()):
            dr = _chains(os.path.join(bk, s, 'decider.json'))
            if lv and dr and (lv[0] or lv[1] or dr[0] or dr[1]):
                print(f'{s:6} live  trim {lv[0]}  add {lv[1]}\n{"":6} dry   trim {dr[0]}  add {dr[1]}')
    import limits; print('\n' + limits.held_text(D, bk))  # which limits shaped this trial, who set each, how to try it without (2026-12-25)
    if changed:
        print('LIVE FILES CHANGED during the dry run (another process, or a write the overlay missed):', *changed[:20], sep='\n  ')
        sys.exit(1)
    print('no live file changed')


if __name__ == '__main__':
    main(sys.argv[1:])
