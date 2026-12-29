"""Nightly re-mark, mechanical part (REFRESH.md "Every weekday" steps 0-4), in one command (2026-10-19).

Usage (from anywhere):  python3 nightly.py [D] [--all] [--dry-run] [--force]
                        python3 nightly.py D --after-targets SYM [SYM ...]
                        python3 nightly.py D --retry-stale
  D            market date of the close being re-marked. Omitted: the market date of the latest close (Yahoo SPY bar).
               Given and different from the latest close's date (a market holiday): stops quietly.
  --all        the active names (active_names.py), which include every driver-model name; archived names are no longer re-marked
               (Kilian 2026-11-06); add --archived-too to re-mark the whole universe
  --force      re-mark even when every name already has runs/D/<SYM>/result.json (default: treat that as done/holiday); a full run of
               a day these same programs already ran in full is refused, with or without it (saved_run.py)
  --dry-run    print the plan and exit
  --retry-stale  late pass (Cboe refreshes some names' delayed chains hours after the close): re-fetch chains for names
               with no runs/D/<SYM>/result.json, then combine + joint steps + pages for those now quoted from D; writes
               runs/D/nightly_summary_retry.json (still_stale lists the rest)
  --after-targets SYM...  after the model has updated data/analyst_targets.json (step 2): re-run combine/explain/model
               for those names, then the joint steps (conviction, allocate, score, review) and the pages for D.

Runs, in REFRESH order, each with cwd set explicitly (steps after combine once lost their cwd):
  0   daily_<SYM>.csv rows for the re-marked names (valuation/data; Yahoo daily bars, the same feed
      divs.py/live_quotes.py use; names it cannot fill are listed under skipped for Twelve Data)
  1   market_dist.py SYM (one process per name, 6 at a time; a failure skips that name)
  2b  analyst_weights: fetch_history.py SYMS, fetch_current.py, build_current.py (Fridays: fetch_history.py and score.py first)
  2f  ../revisions_sleeve/live_scores.py on the month's last weekday, after any active name's print (Kilian 2026-10-22), and on the next night when a month-end run failed
  2g  short_interest.py (FINRA days to cover; a cheap probe unless a new settlement is out; non-fatal)
  2h  stake_marks.py D (listed stakes in held names' sets at D's close, data/listed_stakes.json; revalues the set)
  2h2a stock_price.py D (sets with shares.stock_price: stock pay turned into shares, tax and borrowing at D's close, Kilian 2026-12-23)
  2h2 buyback_reprice.py D (sets with shares.buyback: buybacks re-marked to D's close every night, Kilian 2026-11-24)
  2h2b market_fcf_feed.py D (median NTM FCF yield of the top-1000 US common, anchor of 'market' FCF-yield legs;
      Kilian card 2026-12-07 'Market median, k 0.9'; evidence wrds/results/nonpeer_fcf_leg/README.md)
  2h3 multiple_remark.py D (spot-derived exit multiples in data/multiple_remark.json re-marked to D's close, consensus
      refreshed with nasdaq_est.py; Kilian 2026-12-02; evidence wrds/results/exit_multiple_anchor/README.md)
  2i  momentum.py D (12-1 momentum vs the S&P 500, data/momentum.json; bottom fifth gets combine.py's -3% tilt; non-fatal)
  2j  cw_spread.py D (call-put IV spread across $1-5B names, data/cw_spread/D.json, refreshed every 6 days; $1-5B names get
      combine.py's 0.85%-per-sd tilt; non-fatal, a failure keeps the old file until it is 10 days old)
  2k  deal_filings.py D (EDGAR deal filings for held + bench + watch names, data/deal_filings.json; Kilian 2026-11-16
      special situations playbook; non-fatal; hits to read and fetch misses go to model_todo)
  3   combine.py D SYMS (then one_target.py check D: page, engine and stored target agree; sheet_sync.py push D + check D: every Google model Sheet gets its engine; review_errors.py check: errors a review lists that are now fixed)   3a explain.py D   3b divs.py SYMS, 3b0d driver_sensitivity/sens.py run [SYMS], conviction.py D, 3b0 earnings_miss.py D, 3b0t tape_hold.py check D, allocate.py D   3b1 score.py D
  3a0 scoring/std_model_log.py D, scoring/llm_view.py log D + --score D (frozen research-day views, 12-07), scoring/target_calibration.py D (hit rate by upside vs Street, 12-08), scoring/score_live.py, then scoring/scorecard.py D   3a1 scoring/attribution.py D   3b2 review.py D   (3b3 book_track.py retired 2026-10-19)
  4f  ../routines/preprint_log.py D (pre-print log, 2026-11-17; was a brief step) + its audit at the top of model_todo;
      guide_call_log.py D; preprint_figures.py --build D (ours vs Street vs whisper, prints in the next 7 days)
  4   build_report.py D (active names -> report.html); Fridays / --all also build_report.py D --archive (archive.html);
      sync_fills.py --check: if trades.json changed, sync_fills.py (review, page, dashboard), else sync_fills.py --stamp D
      news_page.py D; every night ../routines/event_flags.py --build-only D and calendar/build_calendar.py D (RULES 38)
One run at a time (2026-10-21): the nightly run, a --retry-stale pass and the --after-targets runs that research threads
start all rewrite the same joint files (forecast_log.csv, portfolio.json, the pages), so each takes data/nightly.lock
first and waits (up to 90 min, checking every 30s) while another run holds it; a lock older than 3 hours is treated as
left over from a crash and removed.
It does NOT run the model steps (2 analyst targets via WebFetch, 2c news agents, 2d Morgan Stanley via Drive, 2e capex,
5b re-research, publishing, messages). It ends with one JSON summary (also runs/D/nightly_summary.json) that lists what
the model still has to do; the full step log is runs/D/nightly_log.txt."""
import concurrent.futures as cf, datetime as dt, glob, hashlib, json, os, re, shutil, signal, subprocess, sys, threading, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
PY = sys.executable or 'python3'
T0 = time.time()
UA = {'User-Agent': 'Mozilla/5.0'}


def wrote(p):
    """This run wrote p: exact, from the run's write record (write_log.py, 2026-12-17; was a file-time comparison before
    and after). False when no record is kept (dry run)."""
    import write_log
    log = os.environ.get(write_log.ENV); w = write_log.read(log) if log else None
    return bool(w) and os.path.realpath(p) in w


def jload(p, default=None):
    try:
        with open(p) as f: return json.load(f)
    except Exception: return default


IDLE_LOOK_S = 60  # source: runlock.HB_EVERY, the minute this run already shows signs of life on


def activity(pid):
    """What a process and everything under it has done so far: processor time, bytes read and written, and which processes there are.
    Two equal answers mean nothing happened in between."""
    kids, cpu = {}, {}
    for n in os.listdir('/proc'):
        if not n.isdigit(): continue
        try: f = open(f'/proc/{n}/stat').read().rsplit(')', 1)[1].split()
        except (OSError, IndexError): continue
        kids.setdefault(int(f[1]), []).append(int(n)); cpu[int(n)] = tuple(f[11:15])
    out, todo = [], [pid]
    while todo:
        p = todo.pop(); todo += kids.get(p, [])
        try: io = open(f'/proc/{p}/io').read()
        except OSError: io = ''
        out.append((p, cpu.get(p), io))
    return sorted(out, key=lambda x: x[0])


def runlock_notice(text, key):
    import runlock; runlock.notice(text, key)


def watch_idle(step, p):
    """Said while it lasts (Kilian 2026-12-24: "you should be telling me about this at the time/fixing immediately"): the step used no
    processor time and read and wrote nothing for a whole minute. A step that is merely slow says nothing."""
    was, said = activity(p.pid), False
    while True:
        try: p.wait(IDLE_LOOK_S); break
        except subprocess.TimeoutExpired: pass
        now = activity(p.pid)
        if now == was and not said:
            said = True; line = f'STALLED STEP (tell Kilian now, in one plain line, and find out why): {step} has done nothing for {IDLE_LOOK_S:g} s (no processor time, nothing read or written)'
            print(line, file=sys.stderr, flush=True); runlock_notice(line, p.pid)
        elif now != was and said: said = False; runlock_notice(None, p.pid)
        was = now
    if said: runlock_notice(None, p.pid)


def end_tree(p):
    """Stop a step at its time limit with everything it started: a child left behind would hold the step's output open, and the run would
    wait for it in silence. Each process is halted before its children are listed, so none can start another meanwhile."""
    seen, todo = [], [p.pid]
    while todo:
        n = todo.pop()
        try: os.kill(n, signal.SIGSTOP)
        except OSError: continue
        seen.append(n); todo += [k for k, *_ in activity(n) if k != n and k not in seen and k not in todo]
    for n in seen:
        try: os.kill(n, signal.SIGKILL)
        except OSError: pass


class Run:
    def __init__(self, D, dry):
        self.D, self.dry, self.errors, self.skipped, self.steps = D, dry, [], [], []
        self.cmds, self.before = [], []  # every command and in-process check run here, as (step, words); the errors of the earlier run whose summary this one replaces
        self.nasdaq_chain = []  # names re-marked on the Nasdaq fallback chain (Cboe stale), Kilian 2026-11-24
        self.log_path = os.path.join(HERE, 'runs', D, 'nightly_log.txt')
        self.writes = None  # (write log, its copy beside the save record): copied at every log line, so a run that dies keeps it

    def log(self, text):
        if self.dry: return
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        with open(self.log_path, 'a') as f: f.write(text if text.endswith('\n') else text + '\n')
        if self.writes:
            try: shutil.copyfile(*self.writes)
            except OSError as e: print(f'write record not copied: {e}', file=sys.stderr)

    def sh(self, step, cmd, cwd=HERE, timeout=3600, fatal=False):
        """Run one command in cwd; log its output; record a failure. Returns (ok, stdout)."""
        return self.finish(self.begin(step, cmd, cwd, timeout, wait=True), fatal)

    def lanes(self, *lanes):
        """Lists of steps run side by side, each list in its own order, recorded in the order given. A step is (step, cmd) or
        (step, cmd, dict(cwd=, timeout=, after=)), after: a step of another list that has to end first. Returns {step: (ok, stdout)}."""
        ended = {s[0]: threading.Event() for steps in lanes for s in steps}
        def go(steps):
            out = []
            for s, c, *k in steps:
                k = dict(k[0]) if k else {}
                if k.get('after'): ended[k['after']].wait()
                k.pop('after', None)
                try: out.append(self.begin(s, c, wait=True, **k))  # a failure is kept in what it returns, so the list always goes on
                finally: ended[s].set()
            return out
        with cf.ThreadPoolExecutor(len(lanes)) as ex: jobs = [j for js in ex.map(go, lanes) for j in js]
        return {j['step']: self.finish(j) for j in jobs}

    def begin(self, step, cmd, cwd=HERE, timeout=3600, wait=False):
        """Start one command, beside the ones after it unless wait. Nothing is recorded until finish(), so the log, the step list and
        the errors keep the order of the finish() calls. A command may only run beside others when none of them touches a file another writes."""
        line = f"[{dt.datetime.now(dt.timezone.utc):%H:%M:%SZ}] {step}: (cd {os.path.relpath(cwd, HERE) if cwd != HERE else '.'}) {' '.join(cmd)}"
        print(line, file=sys.stderr, flush=True)
        done = cf.Future()
        def go():
            try: done.set_result(None if self.dry else self._run(cmd, cwd, timeout, step))
            except BaseException as e: done.set_exception(e)
        if wait or self.dry: go()
        else: threading.Thread(target=go).start()
        return dict(step=step, cmd=cmd, cwd=cwd, line=line, done=done)

    @staticmethod
    def _run(cmd, cwd, timeout, step=None):
        t = time.time()
        with subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as p:
            look = threading.Thread(target=watch_idle, args=(step, p), daemon=True)
            if step: look.start()
            try:
                out, err = p.communicate(timeout=timeout); ok = p.returncode == 0
            except subprocess.TimeoutExpired:
                end_tree(p); ok, err = False, f'timed out after {timeout}s'
                import runlock
                try: out, _ = p.communicate(timeout=runlock.STOP_S)
                except subprocess.TimeoutExpired as e: out = (e.output or b'').decode(errors='replace')  # a process that had cut itself loose still holds the output: go on with what was read
            except BaseException: p.kill(); raise
            finally:
                if step: p.wait(); look.join()
        return ok, out, err, time.time() - t

    def finish(self, job, fatal=False):
        """Wait for a begun command; log its output; record a failure. Returns (ok, stdout)."""
        step, cmd = job['step'], job['cmd']; got = job['done'].result()
        if got is None: self.steps.append(dict(step=step, cmd=' '.join(cmd), cwd=job['cwd'])); return True, ''
        ok, out, err, secs = got
        self.cmds.append((step, list(cmd)))
        self.steps.append(dict(step=step, seconds=round(secs, 1), ok=ok))
        self.log(f"{job['line']}  ({secs:.1f}s, {'ok' if ok else 'FAILED'})\n{out[-20000:]}{err[-5000:]}")  # source: the tail lengths this log has always kept (git 51d54abb), not a cutoff
        if not ok:
            self.errors.append(dict(step=step, cmd=' '.join(cmd), error=(err.strip() or out.strip())[-600:]))
            if fatal: raise SystemExit(f'{step} failed')
        return ok, out


def watched(cmd, timeout):
    """One pull or re-mark of step 1, run and watched like every other step: a hang is said while it lasts. A time-out is a failure
    whose last line says so, so the next source is tried."""
    ok, out, err, _ = Run._run(cmd, HERE, timeout, '1 ' + ' '.join(cmd[1:]))
    return subprocess.CompletedProcess(cmd, 0 if ok else 1, out, err)


def last_month_end(D):
    """The last weekday of the month before D's (ISO): the month-end revision scores due by then."""
    d = dt.date.fromisoformat(D).replace(day=1) - dt.timedelta(days=1)
    return (d - dt.timedelta(days=max(0, d.weekday() - 4))).isoformat()  # source: Python datetime docs: weekday() 4 is Friday, 5 and 6 the weekend


def ran_again(e, cmds, univ):
    """True when a command in cmds repeats the step of error e on everything e's command covered: the same words, and its tickers
    take in e's. No ticker means every name, so `sens.py run` is repeated only by another all-names run."""
    def split(w): return {x for x in w if x in univ}, [x for x in w if x not in univ]
    n, rest = split(str(e.get('cmd') or '').split())
    return any(st == e.get('step') and r2 == rest and (not n2 or (n and n <= n2)) for st, (n2, r2) in ((st, split(w)) for st, w in cmds))


EARLIER = 'earlier run, not run again since: '


def kept_errors(run, before, univ):
    """Errors in the summary this run is about to replace that it did not run again (2026-12-22: an --after-targets run wrote only its
    own errors, so the failed consensus refreshes of Dec 18 and 21 were gone before the morning audit read the list)."""
    out = []
    for e in before:
        if ran_again(e, run.cmds, univ): continue
        t = str(e.get('error') or '')
        out.append(dict(e, error=t if t.startswith(EARLIER) else EARLIER + t, from_run='earlier'))
    return out


def wait_momentum(run, D, timeout=180):
    """2026-11-04 (Kilian: "fix it so that doesn't happen again"): wait until data/momentum.json is readable on the shared
    mount (dated D when momentum.py succeeded) before combine reads it. The 11-03 nightly's combine started while the
    file was still landing and dropped the -3% momentum tilt for 21 names. Logs how long it waited; never fatal."""
    if run.dry: return
    f = os.path.join(HERE, 'data', 'momentum.json'); t0 = time.time(); d = None
    while time.time() - t0 < timeout:
        try:
            d = json.load(open(f))
            if (d.get('as_of') or '') >= D: break
        except Exception: d = None
        time.sleep(3)
    msg = (f"momentum.json ready (as_of {d.get('as_of')}) after {time.time() - t0:.0f}s" if d else
           f"momentum.json MISSING after {timeout}s")
    run.log(f"[{dt.datetime.now(dt.timezone.utc):%H:%M:%SZ}] 2i wait: {msg}")
    run.cmds.append(('2i momentum', 'wait for data/momentum.json'.split()))
    if not d: run.errors.append(dict(step='2i momentum', cmd='wait for data/momentum.json', error=msg))


def momentum_missing(D, syms):
    """Names whose runs/D/SYM/result.json was written without the momentum file (combine.momentum_tilt reason)."""
    out = []
    for s in syms:
        r = jload(os.path.join(HERE, 'runs', D, s, 'result.json'), {}) or {}
        if r.get('special_situation') or (r.get('method') or {}).get('special_situation'): continue
        m = r.get('momentum')
        if r and (m is None or 'MISSING' in (m.get('reason') or '')): out.append(s)
    return out


def take_lock(run, what):
    """Hold data/nightly.lock for this run (runlock.py); waits while another run or a page publish holds it."""
    import runlock
    tok = runlock.take(what, D=run.D, wait_s=5400, stale_s=10800, log=run.log, heartbeat=True)  # 2026-11-02: frees within 10 min if this run dies
    return lambda: runlock.release(tok)


def latest_close():
    """Date of the latest finished daily bar (Yahoo SPY, regular market time in New York)."""
    u = 'https://query1.finance.yahoo.com/v8/finance/chart/SPY?range=5d&interval=1d'
    m = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30))['chart']['result'][0]['meta']
    d = dt.datetime.fromtimestamp(m['regularMarketTime'] + m.get('gmtoffset', -14400), dt.timezone.utc).date().isoformat()
    # 2026-11-02: during the session regularMarketTime is now, so today counted as a finished close and midday runs with
    # D=today re-marked a half-empty book (base Sharpe 0). Before 4:15pm ET on a session day the latest close is the
    # previous bar's date.
    try:
        from zoneinfo import ZoneInfo
        now = dt.datetime.now(ZoneInfo('America/New_York'))
    except Exception: now = dt.datetime.now(dt.timezone(dt.timedelta(seconds=m.get('gmtoffset', -14400))))
    if d == now.date().isoformat() and (now.hour, now.minute) < (16, 15):
        u2 = 'https://query1.finance.yahoo.com/v8/finance/chart/SPY?range=10d&interval=1d'
        r = json.load(urllib.request.urlopen(urllib.request.Request(u2, headers=UA), timeout=30))['chart']['result'][0]
        off = r['meta'].get('gmtoffset', -14400)
        days = sorted({dt.datetime.fromtimestamp(t + off, dt.timezone.utc).date().isoformat() for t in r.get('timestamp') or []})
        prev = [x for x in days if x < d]
        if prev: d = prev[-1]
    return d


def yahoo_bars(sym, since):
    u = f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=3mo&interval=1d'
    import yahoo_day; r = yahoo_day.fill(json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30))['chart']['result'][0])  # late in the evening Yahoo blanks the newest close
    off = r['meta'].get('gmtoffset', -14400); q = r['indicators']['quote'][0]
    out = []
    for i, ts in enumerate(r.get('timestamp') or []):
        d = dt.datetime.fromtimestamp(ts + off, dt.timezone.utc).date().isoformat()
        row = [q[k][i] for k in ('open', 'high', 'low', 'close', 'volume')]
        if d > since: out.append((d, None if None in row else row))
    return out


def step0(run, syms):
    """Append missing daily rows (after the file's last row, up to D) to valuation/data/daily_<SYM>.csv."""
    D, done, todo = run.D, [], []
    for s in syms:
        f = os.path.join(HERE, 'data', f'daily_{s}.csv')
        if not os.path.exists(f): continue  # names without a valuation/data file use portfolio/data (dashboard routine)
        last = open(f).read().rstrip('\n').rsplit('\n', 1)[-1].split(',')[0]
        if last < D: todo.append((s, f, last))
    if run.dry: return dict(to_update=[s for s, _, _ in todo])

    def one(a):
        s, f, last = a
        try: bars = [b for b in yahoo_bars(s, last) if b[0] <= D]
        except Exception as e: return s, None, f'Yahoo failed: {e}'
        if not bars or bars[-1][0] != D: return s, None, f'no {D} bar (last {bars[-1][0] if bars else last})'
        if (hole := [d for d, row in bars if row is None]): return s, None, f"blank bar on {', '.join(hole)}"  # appending past it would leave that day out for good
        with open(f, 'a') as fh:
            for d, (o, h, l, c, v) in bars: fh.write(f'{d},{o:.5f},{h:.5f},{l:.5f},{c:.5f},{int(v)}\n')
        return s, len(bars), None
    with cf.ThreadPoolExecutor(4) as ex:
        for s, n, why in ex.map(one, todo):
            if why: run.skipped.append(dict(sym=s, step='0', reason=why + '; take the row from Twelve Data'))
            else: done.append(s)
    run.log(f'step 0: appended rows for {done}')
    return dict(updated=done)


def step1(run, syms):
    """market_dist.py per name (the CLI exactly as REFRESH step 1 runs it). A name whose chain is unusable or whose quotes
    are not from D keeps no prior for D and is skipped from the re-mark (unless a prior for D already exists)."""
    D, t = run.D, time.time()
    if run.dry: run.sh('1', ['python3', 'market_dist.py', '<each SYM>']); return syms
    def one(s):
        p = os.path.join(HERE, 'priors', D, f'{s}.json')
        r = watched([PY, 'market_dist.py', s], 600); rc, out = r.returncode, (r.stdout + r.stderr).strip()
        return s, rc, out, rc == 0 and os.path.exists(p) and wrote(p), os.path.exists(p)
    ok = []
    def fallback(names, ex):
        """{name: (re-marked, log)} for names whose Cboe chain is stale or unusable. Kilian 2026-11-24 card "Nasdaq only when Cboe is stale":
        one try from Nasdaq's chain (nasdaq_chain.py); the prior then carries chain_source='nasdaq' and the page tags it. 2026-12-19: Nasdaq
        closes every connection from the cloud nightly and GitHub runners since 12-17, so a name whose Nasdaq pull fails gets one try from
        Yahoo's chain (yahoo_chain.py, chain_source='yahoo'). Each source is asked for all names in one command: name by name, each waited
        30 s on Nasdaq in turn, 270 of this step's 364 s (2026-12-24)."""
        src, why = {}, {s: [] for s in names}
        for where in ('nasdaq', 'yahoo'):
            ask = [s for s in names if s not in src]
            if not ask: break
            r = watched([PY, f'{where}_chain.py', D, *ask], 600); said = (r.stdout + r.stderr).strip()  # source: the time a price pull of all names gets below
            for s in ask:
                if wrote(os.path.join(HERE, 'chains', where, D, f'{s}.json')): src[s] = where
                else: why[s].append(f"{where}: " + ([l for l in said.splitlines() if l.startswith(f'{s} ')] or [said])[-1][-150:])  # source: the 2026-11-24 300-character message tail, split between the two sources
        def mark(s):
            if s not in src: return s, (False, ' | '.join(why[s]))
            p = os.path.join(HERE, 'priors', D, f'{s}.json')
            r = watched([PY, 'market_dist.py', s, '--chains', os.path.join(HERE, 'chains', src[s], D)], 600)
            return s, (r.returncode == 0 and os.path.exists(p) and wrote(p), (r.stdout + r.stderr).strip()[-300:])  # source: the 300-character message tail is unchanged from the 2026-11-24 code (only the wrote check is new)
        return dict(ex.map(mark, names))
    left = []  # (s, rc, out, have) whose Cboe, Nasdaq and local Yahoo pulls all failed
    stale = {}
    with cf.ThreadPoolExecutor(6) as ex:
        for s, rc, out, fresh, have in ex.map(one, syms):
            run.log(f'market_dist {s}: rc={rc} fresh={fresh}\n{out[-1500:]}')
            if fresh: ok.append(s)
            else: stale[s] = (s, rc, out, have)
        for s, (nq_ok, nq_out) in fallback(list(stale), ex).items():
            run.log(f'nasdaq fallback {s}: ok={nq_ok}\n{nq_out}')
            if nq_ok: ok.append(s); run.nasdaq_chain.append(s)
            else: left.append(stale[s])
    if left:  # 2026-12-21: Yahoo answers the cloud's crumb request with HTTP 429 but answers GitHub runners, so the names left get
        # one batch pull of Yahoo's chain on a runner (runner_chain.py), read by market_dist exactly like a local Yahoo pull
        names = [x[0] for x in left]
        try: r = watched([PY, 'runner_chain.py', D, *names], 600); rlog = (r.stdout + r.stderr).strip()
        except Exception as e: rlog = f'runner_chain failed: {e}'
        run.log(f'GitHub runner Yahoo fallback {names}:\n{rlog[-1500:]}')  # source: the 1500-character log tail market_dist uses above
        for s, rc, out, have in left:
            p = os.path.join(HERE, 'priors', D, f'{s}.json')
            if f'{s} OK (GitHub runner' in rlog:
                r2 = watched([PY, 'market_dist.py', s, '--chains', os.path.join(HERE, 'chains', 'yahoo', D)], 600)
                if r2.returncode == 0 and os.path.exists(p) and wrote(p): ok.append(s); run.nasdaq_chain.append(s); continue
                run.log(f'runner chain {s}: market_dist failed\n{(r2.stdout + r2.stderr).strip()[-300:]}')  # source: the 300-character tail used above
            reason = (out.splitlines() or [''])[-1][:200] if rc else 'quotes not from ' + D + ' (stale)'  # source: the 200-character reason unchanged from the code above
            if have:
                ok.append(s); run.skipped.append(dict(sym=s, step='1', reason=f'{reason}; reused the prior already saved for {D}'))
            else: run.skipped.append(dict(sym=s, step='1', reason=f'{reason}; Cboe, Nasdaq, Yahoo and the GitHub runner all failed; not re-marked'))
    run.steps.append(dict(step='1 market_dist', seconds=round(time.time() - t, 1), ok=True, n=len(ok)))
    return sorted(ok)


def prev_run_date(D):
    ds = sorted(d for d in os.listdir(os.path.join(HERE, 'runs')) if len(d) == 10 and d < D and os.path.exists(os.path.join(HERE, 'runs', d, 'portfolio.json')))
    return ds[-1] if ds else None


def review_changes(D, prev):
    """REFRESH 3b2: suggested trades that changed since the previous day, and names ahead of schedule."""
    out = []
    for f in sorted(glob.glob(os.path.join(HERE, 'runs', D, '*', 'review.json'))):
        s = f.split(os.sep)[-2]; a = jload(f, {}); b = jload(os.path.join(HERE, 'runs', prev or '', s, 'review.json'), {}) if prev else {}
        ka, kb = (a.get('action'), a.get('trade_shares')), (b.get('action'), b.get('trade_shares'))
        if b and ka != kb: out.append(f"{s}: {kb[0]} {kb[1] or ''} -> {ka[0]} {ka[1] or ''}".replace('  ', ' '))
        if a.get('ahead_of_schedule'): out.append(f'{s}: ahead of schedule')
    return out


def joint_and_pages(run, syms, all_names, friday, summary, sens_syms=None, preprint=False):
    D = run.D
    # 3b0d driver sensitivity (2026-11-30, coordinator: the page's table went stale because nothing re-ran it after updates;
    # Kilian 11-30 "automate anything possible"): before conviction (reads sigma_target) and build_report (the table).
    # Full nightly: every driver-model name; --after-targets: those names only (sens.py keeps the others). Non-fatal.
    # 3b0 earnings_miss waits on Yahoo for about half a minute: beside these four since 2026-12-28. It reads the names, prices and results, all written by now,
    # and none of the four reads or writes its files; expected_miss, its first reader, waits for it
    em_job = run.begin('3b0 earnings_miss', ['python3', 'earnings_miss.py', D], timeout=900)  # big-miss add block; a failed fetch keeps the stored history (Yahoo fills; source_gate bounds a dead feed, 2026-12-21)
    run.sh('3b0d driver_sensitivity', ['python3', 'driver_sensitivity/sens.py', 'run'] + list(sens_syms or []))
    # 3a explain.py D (every result for D), 3b dividends, conviction, joint allocation
    run.sh('3a explain', ['python3', 'explain.py', D])
    run.sh('3b divs', ['python3', 'divs.py'] + syms)
    # 2026-12-23: rule coverage, the longest step, runs beside others. It tests the check code and takes no name. It reads results, dividends and the
    # model sets, all written by now, and no file that a step from here to attribution writes; none of them reads what it writes (every file each step opens was
    # listed on 2026-12-28). It ends before review starts writing the run's files; it is recorded at 4r below, where it used to run
    rc_job = run.begin('4r rule_coverage', ['python3', '../routines/rule_coverage.py'])
    try: scoring(run, D, summary, em_job)
    finally: cf.wait([rc_job['done']])
    run.sh('3b2 review', ['python3', 'review.py', D])
    # the pre-print logs wait on web pages for about a minute: beside the pages since 2026-12-28. Neither reads a file the other writes; both end before sync_fills,
    # which can run review again
    with cf.ThreadPoolExecutor(1) as ex:
        pre = ex.submit(preprint_step, side := beside(run), D, run.dry) if preprint else None
        try: pages(run, D, all_names, friday, summary, rc_job)
        finally:
            if pre: cf.wait([pre])
    ok, out = run.sh('4 sync_fills --check', ['python3', 'sync_fills.py', '--check'])
    stale = ok and '"stale": true' in out
    if stale: run.sh('4 sync_fills', ['python3', 'sync_fills.py'], timeout=3600)  # review + page + dashboard, writes the stamp
    else: run.sh('4 sync_fills --stamp', ['python3', 'sync_fills.py', '--stamp', D])
    summary['trades_changed_dashboard_synced'] = bool(stale)
    _, out = run.sh('4r rules_check flags', ['python3', 'rules_check.py', D])  # after sync_fills, which can re-run review.py (Kilian 2026-12-23: a size no order can reach)
    if not run.dry:
        try: summary['size_flags'] = json.loads(out[out.index('{'):])['flags']
        except (ValueError, KeyError): summary['size_flags'] = [dict(symbol='', why='rules_check.py printed no flags: ' + out.strip()[-300:])]  # source: the log tail kept for rules_violations above
    if pre:
        for k in ('steps', 'cmds', 'errors'): getattr(run, k).extend(getattr(side, k))
        run.log(''.join(side.said)); summary['preprint'] = pre.result()


def beside(run):
    """A Run for steps in a thread beside run's own: what it records is kept apart until it is added to run's in one piece."""
    side = Run(run.D, run.dry); side.said = []; side.log = lambda text: side.said.append(text if text.endswith('\n') else text + '\n')
    return side


def scoring(run, D, summary, em_job):
    run.sh('3b conviction', ['python3', 'conviction.py', D])
    run.finish(em_job)  # begun beside 3b0d driver_sensitivity
    run.sh('3b0x expected_miss', ['python3', 'expected_miss.py', D], timeout=1200)  # Kilian 2026-10-30: adds wait before a print our model expects to miss by 5%+
    run.sh('3b0t tape_hold', ['python3', 'tape_hold.py', 'check', D])  # Kilian 2026-11-05: a QQQ -4% / SMH -7% day holds exposed names' buys until its news is traced
    run.sh('3b0s staged_dates', ['python3', 'staged_dates.py', D])  # Kilian 2026-11-04: tranche dates from the 8-K / company release, never a typed guess
    run.sh('3b allocate', ['python3', 'allocate.py', D], timeout=10800)  # 2026-10-21: rubric gate off, ~70 more names in the joint solve (48 min on 10-20)
    run.sh('3b1 score', ['python3', 'score.py', D])
    run.sh('3a0 std_model_log', ['python3', 'scoring/std_model_log.py', D])  # model-target logger, standard model from 10-13 then driver models (refreshes rows until the next open)
    run.sh('3a0 llm_view', ['python3', 'scoring/llm_view.py', 'log', D])  # Kilian 2026-12-07: each round's own view, frozen (no re-mark), write-once
    run.sh('3a0 llm_view score', ['python3', 'scoring/llm_view.py', '--score', D], timeout=1800)
    run.sh('3a0 target_calibration', ['python3', 'scoring/target_calibration.py', D], timeout=1800)  # Kilian 2026-12-08: our target hit rate by upside vs the Street's
    run.sh('3a0 score_live', ['python3', 'scoring/score_live.py'])
    sc = os.path.join(HERE, 'scoring', 'scorecard.py')
    summary['scorecard_cmd_ran'] = os.path.exists(sc) and run.sh('3a0 scorecard', ['python3', 'scoring/scorecard.py', D])[0]
    run.sh('3a1 attribution', ['python3', 'scoring/attribution.py', D])  # Kilian 2026-11-11: monthly PM attribution on the scorecard


def pages(run, D, all_names, friday, summary, rc_job):
    run.sh('3b2s swap_test', ['python3', 'swap_test.py', D], timeout=1800)  # Kilian 2026-11-02: a winning swap goes into the next-share table (same test as live/swaps.py)
    # 3b3 scoring/book_track.py retired 2026-10-19 (scorecard.py live_book uses the real fills)
    # 3c model_xlsx.py (Excel workbook) deleted 2026-11-30: no Excel since Kilian 2026-11-24; the model is the Claude Sheet
    # 4 pages
    run.sh('4a bs_flags', ['python3', 'bs_flags.py', D])  # balance sheet risk flag, information only (Kilian 2026-11-01); a failure keeps the old file
    run.sh('4a silent_defaults', ['python3', 'silent_defaults.py', D])  # Kilian 2026-11-30 card 'Keep defaults, show on page'
    run.sh('4 build_report', ['python3', 'build_report.py', D])
    if friday or all_names: run.sh('4 build_report --archive', ['python3', 'build_report.py', D, '--archive'])
    ok, out = run.sh('4r rules_check', ['python3', 'rules_check.py', D])  # Kilian 2026-11-05: Reg T, buy gates, official close, shared drivers
    if not ok and not run.dry:
        try: summary['rules_violations'] = json.loads(out[out.index('{'):])['violations']
        except ValueError: summary['rules_violations'] = [dict(rule='rules_check', why=out.strip()[-300:])]
    # Kilian 2026-11-30 ("what do i need to do to force you to actually do stuff when i say it"): every RULES.md rule and standing
    # memory rule names the code that enforces it; a rule with none (or a cited check that does not exist) fails this step
    ok_rc, out_rc = run.finish(rc_job)  # begun beside 3b conviction
    if not run.dry:
        try: summary['rule_coverage'] = json.loads(out_rc[out_rc.index('{'):])
        except ValueError: summary['rule_coverage'] = dict(ok=False, error=out_rc.strip()[-300:])


def preprint_step(run, D, dry):
    """NIGHTLY 4f: routines/preprint_log.py D (snapshots the next business day's prints, files our EPS, scores past prints) and its
    audit. Returns the short result for the summary; a failure or audit problem is put at the top of model_todo by work()."""
    if dry: run.sh('4f preprint_log', ['python3', '../routines/preprint_log.py', D]); run.sh('4f guide_call_log', ['python3', '../routines/guide_call_log.py', D]); run.sh('4f preprint_figures', ['python3', 'preprint_figures.py', '--build', D]); return None
    ok, out = run.sh('4f preprint_log', ['python3', '../routines/preprint_log.py', D], timeout=2400)
    try: o = json.loads(out[out.index('{'):])
    except ValueError: o = None
    if o is None: return dict(ok=False, audit=[f'preprint_log.py {D} failed: see runs/{D}/nightly_log.txt step 4f'])
    # next-quarter guide calls (Kilian 2026-12-01 "build it"): routines/guide_call_log.py files our next-quarter revenue/EPS vs the
    # Street for every confirmed upcoming print and scores past ones against the company guide (x usual beat) and the reaction
    _, gout = run.sh('4f guide_call_log', ['python3', '../routines/guide_call_log.py', D], timeout=1800)
    try: g = json.loads(gout[gout.index('{'):])
    except ValueError: g = None
    gaudit = (g or {}).get('audit') or ([] if g is not None else [f'guide_call_log.py {D} failed: see runs/{D}/nightly_log.txt step 4f'])
    # pre-print figures (Kilian 2026-12-09 "build a pipeline so requests of this type are instant"): ours vs Street vs whisper for
    # every name printing in the next 7 days, from the two logs above, so a thread answers from data/preprint_figures.json at once
    fok, _ = run.sh('4f preprint_figures', ['python3', 'preprint_figures.py', '--build', D], timeout=900)
    if not fok: gaudit = gaudit + [f'preprint_figures.py --build {D} failed: see runs/{D}/nightly_log.txt step 4f']
    return dict(ok=True, snapshots=o.get('snapshots'), auto_ours=o.get('auto_ours'), scored=o.get('scored'), need_ours=o.get('need_ours'),
                guide_calls=dict(scored=(g or {}).get('scored'), warnings=(g or {}).get('warnings') or []),
                warnings=o.get('warnings') or [], audit=(o.get('audit') or []) + gaudit,
                failed=(o.get('failed') or []) + ((g or {}).get('failed') or []),  # each also ended its step with an error, so it is in the run's error list
                sec_contact=bool(os.environ.get('SEC_UA') or os.path.exists(os.path.join(HERE, 'data', 'sec_contact.txt'))))


def in_session_refusal(dry, after, D, session_open, today):
    """RULES 23: the refusal text for a past-close run during market hours, or None. --after-targets and dry runs pass."""
    if dry or after or not session_open or D >= today: return None
    return (f'REFUSED (RULES 23): market is open; nightly.py {D} would re-mark and rebuild the page on the {D} close. To change a '
            f'target midday use nightly.py {D} --after-targets SYM (then the publish sequence), or live/nightly.sh research SYM; '
            'the full run waits for tonight (after 4:15pm ET). No override.')


def hold_page(todo, D):
    """Kilian 2026-12-24: several pieces of sizing work open and no okay of his (sizing_gate.py): the list says not to publish Price Targets, and
    everything else on it goes on. Returns the reason, or None. Not looked at yet (the project's threads can't be read from here): the publish stays on, with that first."""
    import sizing_gate
    v, at = sizing_gate.verdict(D), '4 publish report.html to Price Targets'
    hold = sizing_gate.refusal(D, v)
    if hold and not v['known']: todo[:] = [f'4 first: {hold} Then{x[1:]}' if x.startswith(at) else x for x in todo]; return None
    if hold:
        i = next(i for i, x in enumerate(todo) if x.startswith(at))
        rest = todo[i][len(at):].lstrip(' ,').removeprefix('and ')
        todo[i] = f'4 DO NOT publish report.html to Price Targets. {hold} Every other page and step goes on as usual' + (f': publish {rest}' if rest else '')
    return hold


def live_size_flags(summary, F):
    """Sizes no order could reach on a price update and not yet told to Kilian (rec_log.untold), added to tonight's own flags; a size still out of reach that is already there is not repeated."""
    have = [x['symbol'] for x in summary.get('size_flags') or []]
    summary['size_flags'] = (summary.get('size_flags') or []) + [dict(symbol=x['symbol'], why=f"{x['why']} (on the page {'on and off ' if x['spells'] > 1 else ''}from {x['first']} to {x['last']}, " + (f"{x['end'][1]} since {x['end'][0]})" if x['end'] else 'still so)'))
                                                                 for x in F if x['end'] or x['symbol'] not in have]


def main():
    a = sys.argv[1:]
    if '--resave' in a:
        r = resave(a[a.index('--resave') + 1], a[a.index('--resave') + 2:]); print(json.dumps(r, indent=1)); sys.exit(0 if r['ok'] else 1)
    why = ''
    if '--why' in a: i = a.index('--why'); why = a[i + 1] if i + 1 < len(a) else ''; del a[i:i + 2]
    import cli_words
    cli_words.check(a, 'python3 nightly.py [D] [--all] [--dry-run] [--force] [--retry-stale] [--archived-too] [--why TEXT] [--after-targets SYM ...]', date_optional=True,
                    flags=('--all', '--dry-run', '--force', '--retry-stale', '--archived-too'), names_after='--after-targets', symbol=cli_words.researched)
    dry, force, alln = '--dry-run' in a, '--force' in a, '--all' in a
    after = None
    if '--after-targets' in a:
        i = a.index('--after-targets'); after = [s.upper() for s in a[i + 1:] if not s.startswith('--')]; a = a[:i]
        import model_freeze
        for _s in after: model_freeze.check(_s, 'nightly.py --after-targets')
    retry = '--retry-stale' in a
    pos = [x for x in a if not x.startswith('--')]
    try: close = latest_close()
    except Exception as e: close = None; print('latest close unknown:', e, file=sys.stderr)
    D = pos[0] if pos else close
    if not D: raise SystemExit('no market date: pass D')
    friday = dt.date.fromisoformat(D).weekday() == 4
    summary = dict(D=D, mode=None, names_remarked=0, skipped=[], errors=[], held_news_needed=[], pages={}, scorecard_cmd_ran=False)
    if pos and close and close < D and not force:  # D given but no close for it yet: holiday (or run before the close)
        summary.update(mode='holiday', note=f'latest close is {close}, not {D}: nothing to re-mark'); print(json.dumps(summary, indent=1)); return
    import guards  # Kilian 2026-11-05 ("why are you remarking on yesterday's close, market is already open"): during the session
    # the live job prices at live quotes and the intraday push carries new targets; a nightly for a past close waits for tonight
    # RULES 23, no override (Kilian card: remove the --why, keep go-live publishes): --after-targets (a finished target going
    # live now, RULES 33) is the one past-close run allowed in market hours
    if in_session_refusal(dry, after, D, guards.session_open(), guards.ny_now().date().isoformat()):
        sys.exit(in_session_refusal(dry, after, D, True, guards.ny_now().date().isoformat()))
    import saved_run  # Kilian 2026-12-25 ("c'mon man stop doing this i beg"): a full run is not repeated on the programs that already saved this day's results
    code = None if dry or retry or after is not None else saved_run.code_of()
    if code is not None:
        saved = saved_run.refusal(D, code=code)
        if saved: sys.exit(saved)
    run = Run(D, dry)
    if not dry: import read_ahead; read_ahead.start(D)  # while the lock's own wait of a minute runs
    release = (lambda: None) if dry else take_lock(run, ' '.join(sys.argv[1:])[:200])
    # 2026-12-17 (Kilian "there has to be a better way"): the save takes exactly the data files this run wrote (write_log.py
    # records each write here and in every step it starts), minus files that already held another thread's unsaved changes
    # 2026-12-21: that starting list goes to disk first (runs/D/nightly_save_*.json), so a refused save can be re-run (--resave)
    record = None if dry else start_record(D)
    import tempfile, write_log
    written_log = None if dry else write_log.start(tempfile.mkstemp(prefix=f'nightly_writes_{D}_', suffix='.log')[1])
    if record: run.writes = (written_log, record[:-len('.json')] + '.writes')
    unsaved = None
    try: work(run, D, dry, force, alln, after, retry, friday, summary, code)
    finally:
        import runlock
        if code and not runlock.CUT:
            try: read_ahead.keep(D, written_log + write_log.READS)
            except Exception as e: print(f'files to read ahead not kept: {e!r}', file=sys.stderr)  # the next run only starts slower
        if not dry and not runlock.CUT:  # under the run lock: fold each shared log's shard files into it before the data commit (shared_log.py)
            run.cmds.append(('shared-log fold', ['shared_log.compact_all()']))
            try:
                import shared_log; run.log(f'shared logs folded (shards per log): {shared_log.compact_all()}')
            except Exception as e: run.errors.append(dict(step='shared-log fold', cmd='shared_log.compact_all()', error=f'{type(e).__name__}: {e}'))
            run.cmds.append(('shared-record fold', ['shared_json.fold_all()']))
            try:  # the same for the records several threads change (shared_json.py). A held item is filed under the command that ran, so the next run's list replaces it (kept_errors); an overlap is told once, so it keeps its own words and is carried
                import shared_json; fr = shared_json.fold_all(); run.log(f'shared records folded: {json.dumps({k: {a: b for a, b in v.items() if b} for k, v in fr.items() if v}, default=str)}')
                run.errors += [dict(step='shared-record fold', cmd=k, error=f"{o['entry']}: two threads changed it at the same moment; the later change was kept, check the other: {json.dumps(o['replaced'], default=str)[:300]}") for k, v in fr.items() for o in (v or {}).get('overlaps', [])]
                run.errors += [dict(step='shared-record fold', cmd='shared_json.fold_all()', error=f"{k} was edited by hand where saves have changed it, held until answered: {h}. Meant: python3 valuation/shared_json.py take {k} {c}   An old copy: discard instead of take") for k, v in fr.items() for c, h in (v or {}).get('held', {}).items()]
            except Exception as e: run.errors.append(dict(step='shared-record fold', cmd='shared_json.fold_all()', error=f'{type(e).__name__}: {e}'))
            unsaved = final_errors(run, summary, retry)
        release()
        if runlock.CUT: run.log(f'CUT OFF by a stop signal; the lock is free. Run it again; or, if its files are whole, save them: python3 valuation/nightly.py --resave {record}')
        if not dry and not runlock.CUT: data_commit(D, written_log=written_log, record=record)  # a stopped run's last file may be half written
        if unsaved: raise SystemExit(unsaved)  # last, so the lock is free and the data saved: a summary without its failed steps reads as a clean run


FAILED = 'STEPS FAILED, fix the cause and rerun each before publishing: '


def with_failed(todo, errors):
    """The to-do list with every failed step first. 2026-12-23: the swap test failed, was named under errors, and nobody was sent to it,
    because the list was built from other parts of the summary only."""
    line = [FAILED + '; '.join(f"{e['step']} ({e['cmd']}): {' '.join(str(e.get('error') or '').split())}" for e in errors)] if errors else []
    return line + [t for t in todo or [] if not str(t).startswith(FAILED)]


def final_errors(run, summary, retry):
    """The shared-log fold runs after work() wrote the summary: put the settled error list in the file (a failed fold never reached it)."""
    f = os.path.join(HERE, 'runs', run.D, 'nightly_summary_retry.json' if retry else 'nightly_summary.json')
    if 'runtime_s' not in summary: return  # work() died before writing it
    try:
        import active_names as an
        errs = run.errors + kept_errors(run, run.before, set(an.universe(run.D))); d = json.load(open(f))
        if d.get('errors') != errs: d['errors'] = errs; d['model_todo'] = with_failed(d.get('model_todo'), errs); json.dump(d, open(f, 'w'), indent=1)
    except Exception as e: return f'final error list not written to {f}: {e!r}'


DATA_PATHS = [':(glob)valuation/runs/*/*/result.json', ':(glob)valuation/runs/*/*/supervisor.json', ':(glob)valuation/runs/*/*/agent_[0-9].json',
              ':(glob)valuation/runs/*/*/driver_model_*.xlsx', ':(glob)valuation/runs/*/*/sheet_route.json',  # each round's Claude Sheet (Kilian 2026-11-30)
              ':(glob)valuation/runs/*/*/model_engine.json',  # 2026-12-17: the engine run that values each re-marked supervisor.json goes in with it (precommit engine_stale refused the 12-15/12-16 saves without it)
              'valuation/forecast_log.csv', 'valuation/data/preprint_log.json', 'valuation/data/guide_call_log.json', 'valuation/data/preprint_calendar.json', 'valuation/data/earnings_history_company.json',
              'valuation/data/rule_overrides.jsonl', 'valuation/data/market_fcf/median.json', 'valuation/data/trades.json', 'valuation/data/book.json', ':(glob)valuation/scoring/*.json', ':(glob)valuation/scoring/*.csv']  # trades.json, book.json: the book (RULES 32)


def dirty_data_paths(root='/mnt/project-files'):
    """Data files (DATA_PATHS) on disk that differ from HEAD or are not in it yet, i.e. unsaved work. None when git fails.
    2026-12-23: git looks for files it does not track one folder at a time, 38 s of a 55 s listing on the shared folder, so those are
    listed here, 32 folders at once. 2026-12-28: git also asked for the size and time of each tracked file one at a time (38 to 66 s in all); the
    listing holds both, so git compares only the files whose size or time is not its index's (pack_repo.py status does the same).
    Same set as `git status --untracked-files=all`."""
    g = ['git', '-C', root, '-c', 'safe.directory=*']
    try:
        import pack_repo
        with cf.ThreadPoolExecutor(3) as ex:
            seen = ex.submit(data_files, root); held = ex.submit(tracked_data, root)
            staged = ex.submit(pack_repo.git, root, 'diff', '--cached', '--name-only', '--no-renames', '-z')
            fresh = int(os.path.getmtime(os.path.join(pack_repo.git(root, 'rev-parse', '--absolute-git-dir').strip(), 'index')))  # a file as new as the index may have changed in the same second
            seen, held, staged = seen.result(), held.result(), set(staged.result().split('\0'))
        new = untracked_data(root, g, set(seen) - set(held))
        ask = sorted(p for p in held if p in seen and (seen[p] != held[p] or held[p][0] >= fresh or p in staged))
        return new | {e[3:] for e in pack_repo.asked(root, ask) if len(e) > 3 and e[:2] != ' D' and e[0] != 'D' and os.path.isfile(os.path.join(root, e[3:]))}  # source: git status --porcelain v1 entry = 2 status letters, a space, the path
    except Exception: return None


def tracked_data(root):
    """{data file git tracks: (second it changed, size) in git's index}"""
    import pack_repo
    return {p: v for p, v in pack_repo.index(root).items() if is_data(p)}


def data_gone(root):
    """Data files git tracks that are off disk and not marked so yet: `git ls-files --deleted`, which asked for each file alone (48 s, 2026-12-28)."""
    import pack_repo
    seen = data_files(root); miss = [p for p in tracked_data(root) if p not in seen]
    if not miss: return []
    marked = {l[2:] for l in pack_repo.git(root, 'ls-files', '-v', '-z').split('\0') if l[:1] in 'Ss'}  # source: git-ls-files -v: S is skip-worktree, small when also assume-unchanged
    return [p for p in miss if p not in marked and not os.path.lexists(os.path.join(root, p))]


def data_files(root):
    """{file on disk that a DATA_PATHS pattern names: (second it changed, size)}, each folder listed once, 32 side by side."""
    def look(d):
        try:
            with os.scandir(os.path.join(root, d)) as it: return [(f'{d}/{e.name}', e.is_dir(follow_symlinks=False), e) for e in it]
        except (FileNotFoundError, NotADirectoryError): return []
    def size(e):
        try: s = e.stat(follow_symlinks=False)
        except FileNotFoundError: return None  # removed since the listing
        return int(s.st_mtime), s.st_size
    found = {}
    with cf.ThreadPoolExecutor(32) as ex:  # source: fscache.py's count on this folder; 16, 32 and 64 took the same time (2026-12-23)
        at = {}  # folder pattern -> the folders it names, each listed once
        for d in {os.path.dirname(p.removeprefix(':(glob)')) for p in DATA_PATHS}:
            here = ['']
            for part in d.split('/'):
                key = tuple(here), part
                if key not in at:
                    if '*' in part: at[key] = [p for x in ex.map(look, here) for p, is_dir, _ in x if is_dir]
                    else: at[key] = [f'{h}/{part}'.lstrip('/') for h in here]
                here = at[key]
            if (d, 'files') not in at: at[d, 'files'] = {p: v for x in ex.map(look, here) for p, is_dir, e in x if not is_dir and is_data(p) and (v := size(e))}
            found |= at[d, 'files']
    return found


def untracked_data(root, g, found):
    """Which of found (data files git does not track) git does not ignore either. Raises when git fails."""
    if not found: return set()
    r = subprocess.run(g + ['check-ignore', '-z', '--stdin'], input='\0'.join(sorted(found)) + '\0', capture_output=True, text=True, timeout=900)
    if r.returncode not in (0, 1): raise RuntimeError(r.stderr)  # source: git-check-ignore exit status: 0 some ignored, 1 none, 128 failed
    return {p for p in found - set(r.stdout.split('\0')) if os.path.isfile(os.path.join(root, p))}


def is_data(p):
    """p (relative to the project) is one of DATA_PATHS (exact paths and ':(glob)' patterns, where * stays inside one folder)."""
    return any(re.fullmatch(re.escape(d.removeprefix(':(glob)')).replace(r'\*', '[^/]*').replace(r'\[0\-9\]', '[0-9]'), p) for d in DATA_PATHS)


def shas(root, paths):
    """{path: sha256 of the file on disk} (None when it cannot be read)."""
    def one(p):
        try:
            with open(os.path.join(root, p), 'rb') as f: return hashlib.sha256(f.read()).hexdigest()
        except OSError: return None
    paths = sorted(paths)
    with cf.ThreadPoolExecutor(8) as ex: return dict(zip(paths, ex.map(one, paths)))


def write_record(path, rec):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f: json.dump(rec, f, indent=1)
    os.replace(tmp, path)


def carried_paths(root, unsaved):
    """Files unsaved now that an earlier run of ours wrote, did not get into git, and nobody has touched since: the newest save
    record naming the file lists it as kept, not saved, with the sha256 it has now. They are ours, not another thread's."""
    out, seen = {}, set()
    recs = [p for p in glob.glob(os.path.join(root, 'valuation', 'runs', '*', 'nightly_save_*.json'))]
    for p in sorted(recs, key=os.path.basename, reverse=True):
        rec = jload(p) or {}
        for f, h in (rec.get('kept') or {}).items():
            if f in seen: continue
            seen.add(f)
            if h and f not in (rec.get('saved') or {}) and unsaved.get(f) == h: out[f] = h
    return out


def start_record(D, root='/mnt/project-files'):
    """Write the save's starting list before any work: every data file already unsaved, with its sha256. Returns the record's path."""
    dirty = dirty_data_paths(root)
    before = None if dirty is None else shas(root, dirty)
    now = dt.datetime.now(dt.timezone.utc)
    path = os.path.join(root, 'valuation', 'runs', D, f'nightly_save_{now:%Y%m%dT%H%M%S%f}Z.json')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write_record(path, dict(D=D, started=f'{now:%Y-%m-%dT%H:%M:%SZ}', unsaved_before=before, carried=carried_paths(root, before or {})))
    return path


def own_data_paths(root, written, unsaved_before, carried=None):
    """2026-12-17 (the 12-15/12-16 saves picked up another thread's unsaved INTC 12-09 round edit): the nightly saves exactly
    the data files it wrote (written: real paths from write_log.py). A file that already held unsaved changes when the run
    started is another thread's work and is left out, even if the run wrote to it too (the two can't be told apart; the owner's
    save carries both), unless an earlier run of ours wrote it (carried, 2026-12-21); a carried file this run did not write must
    still have the content it started with. Returns (paths to save, left out)."""
    if unsaved_before is None: raise RuntimeError('the list of files already unsaved at the start is unknown (git status failed): nothing saved')
    now = dirty_data_paths(root)
    if now is None: raise RuntimeError('could not list unsaved data files (git status failed): nothing saved')
    real = os.path.realpath(root); carried = carried or {}
    still = shas(root, [p for p in now if p in carried])
    keep, left = [], []
    for p in sorted(now):
        wrote_it = os.path.realpath(os.path.join(real, p)) in written
        ours = (wrote_it or still[p] == carried[p]) if p in carried else (wrote_it and p not in unsaved_before)
        (keep if ours else left).append(p)
    return keep, left


def unit_of(p):
    """What is saved or held together: a round set's folder (its engine run is judged with its set), else the file itself."""
    m = re.match(r'(valuation/runs/[^/]+/[^/]+)/', p)
    return m.group(1) if m else p


def whole_sets(ready, unsaved):
    """(files to save, files that wait): never half a round set. A unit with any unsaved file that is not ready (another thread's work, or
    changed since) waits whole. The one rule for the nightly's save and --resave."""
    blocked = {unit_of(p) for p in set(unsaved) - set(ready)}
    return [p for p in ready if unit_of(p) not in blocked], [p for p in ready if unit_of(p) in blocked]


def save_units(paths, commit, saved, held):
    """Commit paths (commit(paths, dry) -> safe_commit's result), holding back only units the commit check refuses on their own.
    The refusal's text only picks which units to check alone first; it also quotes innocent files. When no unit it names is refused
    alone, the units are halved. A refusal with nothing staged (Kilian's stop, HEAD kept moving) ends the save: never retried."""
    units = {}
    for p in paths: units.setdefault(unit_of(p), []).append(p)
    if not units: return
    def go(ps, dry):
        r = commit(ps, dry)
        if not r['ok'] and not r.get('changed'): raise RuntimeError('; '.join(r['problems'])[:600])
        return r
    r = go(paths, False)
    if r['ok']: saved.update({p: r['sha'] for p in paths}); return
    why = '\n'.join(r['problems'])
    if len(units) == 1: held.update({p: why for p in paths}); return
    bad = set()
    for u, ps in units.items():
        if not any(p in why for p in ps): continue
        x = go(ps, True)
        if not x['ok']: bad.add(u); held.update({p: '\n'.join(x['problems']) for p in ps})
    names = [u for u in units if u not in bad]
    for part in ([names] if bad else [names[:len(names) // 2], names[len(names) // 2:]]):
        save_units([p for u in part for p in units[u]], commit, saved, held)


def save_paths(D, root, paths, rec, record=None):
    """Save paths and write what happened to the record: before the first commit, and after the last. Returns the record."""
    sys.path.insert(0, HERE); import safe_commit, decision_proof
    # Kilian 2026-12-21 ("you started lying anyways"): a round set holding a decision record this container cannot prove is left
    # out of the save (it stays on disk; its thread commits it once proven), so it is never committed unproven and never stops
    # the save. The whole round set stays out, so git never holds an engine run without the set it valued
    bad = decision_proof.unproven_sets(root); units = {unit_of(b) for b in bad}
    if bad: print(f'data_commit {D}: left out {len(bad)} round sets with decision records not proven here: {bad[:10]}', file=sys.stderr)
    paths = [p for p in paths if unit_of(p) not in units]
    rec.setdefault('kept', {}).update(shas(root, paths)); rec['unproven'] = bad
    saved, held = rec.setdefault('saved', {}), {}
    put = lambda: write_record(record, rec) if record else None
    put()
    msg = f'data: forecast and scoring files after nightly {D}'
    try: save_units(paths, lambda ps, dry: safe_commit.commit(ps, msg, root=root, dry=dry), saved, held)
    finally: rec['held'] = held; put()
    if held:
        print(f'data_commit {D}: HELD BACK {len(held)} files the commit check refused; the other {len(paths) - len(held)} are saved:', file=sys.stderr)
        for p, why in held.items(): print(f'  {p}: {why[:400]}', file=sys.stderr)
    return rec


def data_commit(D, root='/mnt/project-files', written_log=None, unsaved_before=None, record=None):
    """Commit the forecast and scoring data (.gitignore allowlist: runs/*/*/result.json, supervisor.json, agent_N.json, forecast_log.csv,
    preprint_log.json, scoring/*.json|csv ...) after every run (Kilian 2026-11-30 "do it", after name drops deleted untracked forecast data).
    2026-11-30: git is the store for these files (Kilian "just fix it so stuff reads git"); runs_archive.py takes old ones off
    disk and runs_store.py reads them back from HEAD. So a file missing from disk is NEVER committed as a deletion: the commit goes
    through safe_commit.py (private index from HEAD + `add --ignore-removal`, unsaved DATA_PATHS files only), and another thread's staged
    code is left alone. 2026-12-21: one refused file is held back alone (save_units); record (start_record) holds the starting list, the
    write list, each file's sha256 and what was saved or held, so `nightly.py --resave RECORD` repeats the save. Never fails the run."""
    g = ['git', '-C', root, '-c', 'safe.directory=*', '-c', 'user.name=Claude', '-c', 'user.email=noreply@anthropic.com']
    try:
        # 2026-12-03: built by valuation/safe_commit.py (private index from HEAD, these paths only, never a deletion, compare-and-swap
        # on HEAD with a rebuild when another thread's commit lands meanwhile; the old copy-index-then-commit refused or could revert)
        sys.path.insert(0, HERE)
        import write_log
        rec = (jload(record) if record else None) or dict(D=D, unsaved_before=None if unsaved_before is None else dict.fromkeys(unsaved_before))
        written = None if written_log is None else write_log.read(written_log)
        if written_log is not None and written is None: raise RuntimeError(f'write record {written_log} unreadable: nothing saved')
        if written is None:
            paths = dirty_data_paths(root)
            if paths is None: raise RuntimeError('could not list unsaved data files (git status failed): nothing saved')
            paths, left = sorted(paths), []
        else:
            real = os.path.realpath(root)
            rec['written'] = sorted(os.path.relpath(p, real) for p in written if p.startswith(real + os.sep))
            before, carried = rec['unsaved_before'], rec.get('carried') or {}
            if before is not None:  # before any git call that can fail: which files are this run's, and their content
                rec['kept'] = shas(root, [p for p in rec['written'] if is_data(p) and (p not in before or p in carried)])
            if record: write_record(record, rec)
            paths, left = own_data_paths(root, written, rec['unsaved_before'], rec.get('carried'))
            paths, wait = whole_sets(paths, paths + left)
            if wait:  # ours stay in kept and carry to the next run
                print(f'data_commit {D}: {len(wait)} files wait for the rest of their round set: {wait[:10]}', file=sys.stderr)
            left = left + wait
        rec['left_out'] = left
        if left: print(f'data_commit {D}: left out {len(left)} data files this run did not write or that held another thread\'s '
                       f'unsaved changes when it started (their owners save them): {left[:10]}', file=sys.stderr)
        with cf.ThreadPoolExecutor(1) as ex:
            gone = ex.submit(data_gone, root)  # beside the save, which never takes a file off disk
            save_paths(D, root, paths, rec, record); gone = gone.result()
        for k in range(0, len(gone), 200):  # off disk but in git (runs_archive, or anything else): read via runs_store, not a deletion
            subprocess.run(g + ['update-index', '--skip-worktree', '--'] + gone[k:k + 200], check=True, capture_output=True, timeout=600)
        if gone: print(f'data_commit {D}: {len(gone)} forecast data files are off disk and read from git: {gone[:5]}', file=sys.stderr)
    except Exception as e: print(f'data_commit {D} failed: {e!r}', file=sys.stderr)
    if record: print(f'data_commit {D}: to repeat this save: python3 valuation/nightly.py --resave {record}', file=sys.stderr)


def resave(record, named=(), root='/mnt/project-files', lock=True):
    """Repeat a save from its own record: the files it kept and did not save whose content is still what it recorded. Another thread
    may have edited one since, so a changed file (or one with no recorded sha256: the run died first) is saved only when named, and
    only if the run wrote it; until then its whole round set stays out. ok only when nothing of the run's is left unsaved.
    Returns {ok, saved, held, changed_since, no_sha256, left_with_them, write_list_incomplete}."""
    rec = jload(record)
    if not rec: raise SystemExit(f'{record}: no save record')
    if rec.get('written') is None:  # the run died before its save: the copy kept beside the record, which can lack the last step's files
        import write_log
        w = write_log.read(record[:-len('.json')] + '.writes'); real = os.path.realpath(root)
        rec['written'] = sorted(os.path.relpath(p, real) for p in w or () if p.startswith(real + os.sep)); rec['write_list_incomplete'] = True
    named = [os.path.relpath(os.path.realpath(p), os.path.realpath(root)) if os.path.isabs(p) else p for p in named]
    alien = [p for p in named if p not in rec['written']]
    if alien: raise SystemExit(f'not written by that run, so not its to save: {alien}')
    release = take_lock(Run(rec['D'], False), 'resave') if lock else (lambda: None)
    try:
        now = dirty_data_paths(root)
        if now is None: raise SystemExit('could not list unsaved data files (git status failed): nothing saved')
        kept, done = rec.get('kept') or {}, rec.get('saved') or {}
        theirs = set(rec.get('unsaved_before') or {}) - set(rec.get('carried') or {})
        todo = [p for p in sorted(now) if p not in done and (p in kept or p in named or (p in rec['written'] and p not in theirs))]
        have = shas(root, todo)
        no_sha = [p for p in todo if not kept.get(p) and p not in named]
        changed = [p for p in todo if kept.get(p) and have[p] != kept[p] and p not in named]
        go, wait = whole_sets([p for p in todo if p not in no_sha + changed], now)
        rec = save_paths(rec['D'], root, go, rec, record)
    finally: release()
    saved = [p for p in go if p in rec['saved']]
    return dict(ok=len(saved) == len(todo) and not rec.get('write_list_incomplete'), saved=saved, held=rec['held'], changed_since=changed,
                no_sha256=no_sha, left_with_them=wait, write_list_incomplete=bool(rec.get('write_list_incomplete')))


def work(run, D, dry, force, alln, after, retry, friday, summary, code=None):
    run.log(f'\n===== nightly.py {" ".join(sys.argv[1:])} started {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M:%SZ}')
    sys.path.insert(0, HERE); import active_names as an, book
    cfg = jload(os.path.join(HERE, 'data', 'review_settings.json'), {})
    held = sorted(p['symbol'] for p in book.load().get('positions') or [] if p.get('shares'))
    prev = prev_run_date(D)

    if retry and after is None:  # Cboe refreshes each symbol's delayed chain at its own time, some hours after the close:
        # re-fetch the names that have no result for D yet and re-mark the ones whose quotes are now from D (2026-10-20)
        summary['mode'] = 'retry-stale'
        act_ = set(an.active_names(D))  # 2026-11-06: archived names are not re-marked, so they are not retried either
        stale = [s for s in an.universe(D) if s in act_ and not os.path.exists(os.path.join(HERE, 'runs', D, s, 'result.json'))]
        summary['retried'] = stale
        fresh = step1(run, stale) if stale else []
        summary['still_stale'] = sorted(set(stale) - set(fresh))
        if not fresh:
            summary['steps'] = run.steps; summary['skipped'] = run.skipped; summary['nasdaq_chain'] = run.nasdaq_chain
            if not dry: json.dump(summary, open(os.path.join(HERE, 'runs', D, 'nightly_summary_retry.json'), 'w'), indent=1)
            print(json.dumps(summary, indent=1)); return
        after = fresh
    if after is not None:  # step 2 updated some analyst targets: re-mark those names, then the joint steps and pages
        summary['mode'] = summary['mode'] or 'after-targets'
        # 2026-12-02: an --after-targets run rewrites runs/D/nightly_summary.json; keep the night's own 4f result (and
        # its first run's mode) so nightly_audit still sees that the pre-print log ran (the 12-01 CRDO rerun dropped it)
        _prev = os.path.join(HERE, 'runs', D, 'nightly_summary.json')
        if not retry and os.path.exists(_prev):
            try:
                _p = json.load(open(_prev))
                if _p.get('preprint') is not None and summary.get('preprint') is None: summary['preprint'] = _p['preprint']
                summary['first_run_mode'] = _p.get('first_run_mode') or _p.get('mode')
                if _p.get('data_notes'): summary['data_notes'] = _p['data_notes']
                run.before = _p.get('errors') or []
            except Exception: pass
        run.sh('3 combine', ['python3', 'combine.py', D] + after)
        lost = momentum_missing(D, after)  # 2026-11-04: same guard as the full run
        run.cmds.append(('3 combine', ['momentum', 'tilt'] + after))
        if lost:
            wait_momentum(run, D)
            run.sh('3 combine (momentum retry)', ['python3', 'combine.py', D] + lost)
            lost = momentum_missing(D, lost)
            if lost: run.errors.append(dict(step='3 combine', cmd='momentum tilt ' + ' '.join(lost), error=f"MOMENTUM TILT MISSING for {' '.join(lost)}: data/momentum.json absent at combine time"))
        joint_and_pages(run, after, alln, friday and False, summary, sens_syms=after)
        syms = after
    else:
        all_names = alln or friday
        # Kilian 2026-11-14 (thread "Auto-bench formerly held names"): a fully sold name joins the bench (bench.auto_add;
        # AMZN excluded; same max-8 replace-weakest rule) before the active list is read, so it is re-marked tonight
        try:
            import bench; summary['bench_auto'] = bench.auto_add(D, dry=dry)
        except Exception as e: run.errors.append(dict(step='0 bench auto-add', cmd='bench.auto_add', error=repr(e)))
        univ = an.universe(D)
        act = an.active_names(D)
        # Kilian 2026-11-06 ("you don't need to remark archived names without a driver model"): --all and Fridays re-mark the
        # active names only (a driver-model name is always active, active_names.py); archived names keep their last mark and
        # show on the archive page as stored. --archived-too re-marks the whole universe as before.
        syms = univ if (all_names and '--archived-too' in sys.argv) else act
        summary.update(mode='all' if all_names else 'active', universe=len(univ), active=len(act), archive=len(univ) - len(act))
        if not force and not dry and syms and all(os.path.exists(os.path.join(HERE, 'runs', D, s, 'result.json')) for s in syms):
            summary.update(mode='done', note=f'every name already has runs/{D}/<SYM>/result.json (holiday or already run); pass --force to re-mark')
            print(json.dumps(summary, indent=1)); return
        summary['step0'] = step0(run, sorted(set(syms)))
        syms = step1(run, syms)
        # 2 (model): analyst targets via WebFetch. 2b weighted consensus (mechanical):
        aw = os.path.join(HERE, 'analyst_weights')
        try: import yfinance  # noqa: F401
        except ImportError: run.sh('2b pip yfinance', ['python3', '-m', 'pip', 'install', '-q', 'yfinance'])
        if friday:
            run.sh('2b fetch_history (Friday, all)', ['python3', 'fetch_history.py'], cwd=aw)
            run.sh('2b score (Friday)', ['python3', 'score.py'], cwd=aw)
        nxt = dt.date.fromisoformat(D) + dt.timedelta(days=3 if friday else 1)
        # 2f month's last weekday, and (Kilian 2026-10-22 18:53Z "obviously refresh revision tilts after earnings") any night
        # an active name has reported on or after the newest snapshot's date (earnings_miss.json last_report_date)
        _snaps = sorted(glob.glob(os.path.join(HERE, '..', 'revisions_sleeve', 'snapshots', '*.csv')))
        _last = os.path.basename(_snaps[-1])[:10] if _snaps else ''
        try: _em = json.load(open(os.path.join(HERE, 'data', 'earnings_miss.json')))
        except Exception: _em = {}
        _printed = sorted(x for x in syms if isinstance(_em.get(x), dict) and (_em[x].get('last_report_date') or '') >= _last)
        analysts = [
            ('2b fetch_history', ['python3', 'fetch_history.py'] + syms, dict(cwd=aw)),
            ('2b fetch_current', ['python3', 'fetch_current.py'], dict(cwd=aw)),
            ('2b build_current', ['python3', 'build_current.py'], dict(cwd=aw)),
        ]
        if nxt.month != dt.date.fromisoformat(D).month or _printed or _last < last_month_end(D):  # the last: a month-end run that failed is taken on the next night (2026-12-22)
            analysts.append(('2f live_scores' + (f" (prints since {_last}: {' '.join(_printed)})" if _printed else ''), ['python3', '../revisions_sleeve/live_scores.py']))
        # Side by side since 2026-12-24 (they took 7 of the run's 29 min one after another). No list reads a file another one writes; the models'
        # own re-marks stay in their order, because each reads the sets the one before it wrote.
        done = run.lanes(analysts, [
            ('2h stake_marks', ['python3', 'stake_marks.py', D], dict(timeout=900)),  # listed stakes at D's close (Kilian 2026-10-30)
            ('2h2 buyback_reprice', ['python3', 'buyback_reprice.py', D], dict(timeout=900)),  # Kilian 2026-11-05 / 11-24: research buybacks re-marked to D's close every night (no threshold)
            ('2h2a stock_price', ['python3', 'stock_price.py', D], dict(timeout=900)),  # Kilian 2026-12-23: new shares from stock pay, the tax on them and the borrowing follow every close
            ('2h3 multiple_remark', ['python3', 'multiple_remark.py', D], dict(timeout=1800, after='2h2b market_fcf_feed')),  # Kilian 2026-12-02: spot-derived exit multiples re-marked to D's close with consensus refreshed (data/multiple_remark.json)
        ], [  # about 40 s of web pages, beside the re-marks since 2026-12-28: it reads and writes only its own files under data/market_fcf and data/us_list
            ('2h2b market_fcf_feed', ['python3', 'market_fcf_feed.py', D], dict(timeout=2400)),  # Kilian card 2026-12-07 'Market median, k 0.9': top-1000 median NTM FCF yield, the anchor of 'market' FCF-yield legs (data/market_fcf/median.json)
        ], [
            # 2k Kilian 2026-11-16 special situations playbook (Detection 2): EDGAR deal filings (8-K 1.01/1.02 with deal language,
            # SC TO-T, SC 14D9, PREM14A/DEFM14A, S-4, 425, Form 10, 13D) for held + bench + data/deal_filings.json watch names; non-fatal
            ('2k deal_filings', ['python3', 'deal_filings.py', D], dict(timeout=600)),
            ('2j cw_spread', ['python3', 'cw_spread.py', D], dict(timeout=900)),  # call-put IV spread, $1-5B cross-section (Kilian 2026-11-12); weekly refresh, a no-op on other nights; non-fatal
            ('2i momentum', ['python3', 'momentum.py', D], dict(timeout=900)),  # 12-1 momentum vs the S&P 500 (Kilian 2026-10-30); non-fatal, a failure keeps the old file
        ], [
            ('2g short_interest', ['python3', 'short_interest.py'], dict(timeout=600)),  # FINRA days to cover; refetches only on a new settlement
        ])
        summary['data_notes'] = (jload(os.path.join(HERE, 'runs', D, 'multiple_remark.json'), {}) or {}).get('data_notes') or []
        ok_, out_ = done['2k deal_filings']
        try: summary['deal_filings'] = {k: v for k, v in json.loads(out_).items() if k in ('to_read', 'misses')} if ok_ and not dry else None
        except Exception: summary['deal_filings'] = None
        wait_momentum(run, D)  # 2026-11-04: the write can land on the shared mount after the step ends (11-03 lost 21 tilts)
        # 3 combine (one process: it rewrites forecast_log.csv for each name)
        ok, out = run.sh('3 combine', ['python3', 'combine.py', D] + syms, timeout=7200)
        lost = momentum_missing(D, syms)
        if lost:  # a missing file at combine time: wait again and re-run those names once, then flag what is still missing
            wait_momentum(run, D)
            run.sh('3 combine (momentum retry)', ['python3', 'combine.py', D] + lost, timeout=7200)
            lost = momentum_missing(D, lost)
            if lost: run.errors.append(dict(step='3 combine', cmd='momentum tilt ' + ' '.join(lost), error=f"MOMENTUM TILT MISSING for {' '.join(lost)}: data/momentum.json absent at combine time; re-run python3 nightly.py {D} --after-targets {' '.join(lost)}"))
        for l in out.splitlines():
            if l.startswith('BLOCKED'): run.skipped.append(dict(sym=None, step='3', reason=l[:300]))
        import one_target  # 2026-12-16: one research target (12m) per name: page, engine and the set's stored figure agree at cents
        for e_ in one_target.problems(D): run.errors.append(dict(step='3 one target', cmd=f'python3 one_target.py check {D}', error=e_))
        import sheet_sync  # 2026-12-16: every Sheet holds its current engine: verified workbooks go to the Google Sheets job (RULES 17)
        for e_ in sheet_sync.push(D): run.errors.append(dict(step='3 sheet push', cmd=f'python3 sheet_sync.py push {D}', error=e_))
        for e_ in sheet_sync.problems(D): run.errors.append(dict(step='3 sheet sync', cmd=f'python3 sheet_sync.py check {D}', error=e_))
        if not dry:  # 2026-12-16: errors a review lists are re-checked nightly; a fixed one is flagged before anything lists it again
            import review_errors
            try: summary['review_errors'] = review_errors.problems()
            except Exception as e: summary['review_errors'] = [f'review_errors.py check failed: {type(e).__name__}: {e}']
        joint_and_pages(run, syms, alln, friday, summary, preprint=True)  # with 4f in it, beside the pages
        # 4f pre-print log (2026-11-17): was a brief-only step and the 11-16 session skipped it, so held NVDA printed 11-17 with no
        # row. Now mechanical, after 3b0 earnings_miss refreshed the calendar; its own audit result goes to the top of model_todo.
    # news page (2c's agents write news.json later; re-run news_page.py after them), Friday calendar
    run.sh('2c news_page', ['python3', 'news_page.py', D])
    # RULES 38: every night (was Fridays only): earnings for every held and covered name, macro dates, then the Catalyst Calendar
    if after is None:
        run.sh('events', ['python3', '../routines/event_flags.py', '--build-only', D])
        run.sh('calendar', ['python3', 'calendar/build_calendar.py', D])
        # every buy and sell the page recommended, for the followed book in holdings_stats.py: GitHub may not keep old page versions
        if not dry:
            ok, out = run.sh('recommendation record', ['python3', 'rec_log.py', 'sizes'])  # updates the record, then prints the sizes no order can reach
            try: live_size_flags(summary, json.loads(out[out.index('['):]))
            except ValueError: live_size_flags(summary, [dict(symbol='', first='?', last='?', spells=1, end=None, why='rec_log.py sizes printed no list: ' + out.strip()[-300:])])  # source: the log tail kept above
    remarked = [s for s in syms if not dry and wrote(os.path.join(HERE, 'runs', D, s, 'result.json'))]
    summary['names_remarked'] = len(remarked)
    missing_held = [s for s in held if not os.path.exists(os.path.join(HERE, 'runs', D, s, 'result.json'))]
    if missing_held: summary['held_missing_from_page'] = missing_held
    summary['held_news_needed'] = held
    summary['news_args'] = {s: dict(FROM=prev, RESEARCH_DATE=(jload(os.path.join(HERE, 'runs', D, s, 'result.json'), {}) or {}).get('research_as_of')) for s in held}
    for p in ('report.html', 'archive.html', 'news.html', 'calendar/calendar.html'):
        f = os.path.join(HERE, p)
        if os.path.exists(f) and wrote(f): summary['pages'][f] = os.path.getsize(f)
    summary['review_changes'] = review_changes(D, prev) if not dry else []
    cap = jload(os.path.join(HERE, 'data', 'ai_capex.json'), {}) or {}
    todo = [f"2 analyst targets: WebFetch stockanalysis.com forecast pages for the re-marked names (GPRO has none), update data/analyst_targets.json; if any changed: python3 nightly.py {D} --after-targets SYM...",
            f"2c news agents for {', '.join(held)} (agents/news.md, FROM={prev}; RESEARCH_DATE per news_args), verify material items, then python3 news_page.py {D} and publish Held-Name News; also every other driver-model name from python3 ../routines/driver_news.py args {D} (fetch cap 3) and one sector agent (agents/driver_readthrough.md), then NIGHTLY 4e0 driver_news.py check {D}",
            "2d Morgan Stanley: Drive search of the broker folder, broker_digests.py pending/brief/check",
            "4 publish report.html to Price Targets" + (" and archive.html to the archive page (set data/pages.json archive_url)" if (friday or alln) and after is None else "")
            + (", and the dashboard (trades.json changed)" if summary.get('trades_changed_dashboard_synced') else '')]
    held_pt = hold_page(todo, D)
    if held_pt: summary['price_targets_held'] = held_pt
    dfl = summary.get('deal_filings') or {}
    if dfl.get('to_read') or dfl.get('misses') or (after is None and not dry and summary.get('deal_filings') is None):
        todo.insert(0, '2k deal filings (special situations playbook): ' + ('; '.join(
            (['read ' + ', '.join(dfl['to_read']) + ' (data/deal_filings.json hits): set the playbook type T1..T8; a deal on a held name starts the fast lane (provisional deal_events entry, review at the live quote), one line in the thread naming type, source and tier'] if dfl.get('to_read') else [])
            + ([f"EDGAR fetch failed for {', '.join(m['sym'] for m in dfl['misses'])}: check those names' filings by hand, a miss is not 'nothing filed'"] if dfl.get('misses') else []))
            or 'deal_filings.py failed: check runs/D/nightly_log.txt and scan EDGAR for held and bench names by hand'))
    if cap.get('refresh_after') and cap['refresh_after'] <= D: todo.append(f"2e AI capex refresh due (data/ai_capex.json refresh_after {cap['refresh_after']})")
    if summary['review_changes']: todo.append('3b2 one line in the thread: ' + '; '.join(summary['review_changes']))
    if after is None: todo.append(f'4h publish calendar/calendar.html (rebuilt tonight) to the Catalyst Calendar, then python3 calendar/build_calendar.py --published (RULES 38: the morning audit fails without it)')
    todo.append('5b if a held name\'s news is material: re-research it tonight (price-target-agents), then re-run combine..build and republish')
    if summary.get('data_notes'): todo.insert(0, 'DATA NOTE: ' + '; '.join(summary['data_notes']))
    if summary.get('review_errors'):
        todo.insert(0, 'REVIEW ERRORS TO CLEAR (a review lists these as errors, but they are fixed or their check broke): ' + '; '.join(summary['review_errors']))
    if summary.get('size_flags'):
        todo.insert(0, 'SIZE CONTRADICTS THE ORDERS, trace and report before publishing: ' + '; '.join(f"{v['symbol']}: {v['why']}" for v in summary['size_flags'])
                    + '; once told to Kilian: python3 rec_log.py sizes --posted SYM ... (names rec_log.py sizes lists)')
    if summary.get('rules_violations'):
        todo.insert(0, 'DO NOT PUBLISH Price Targets: rules_check.py found ' + '; '.join(f"{v['rule']} {v.get('symbol', '')}: {v['why']}" for v in summary['rules_violations'])
                    + '. Fix the cause and rebuild; publish_check.py refuses until it passes.')
    pp = summary.get('preprint')
    if after is None and not retry and not dry:
        if pp is None: pp = summary['preprint'] = dict(ok=False, audit=['4f preprint_log did not run (nightly.py ended before it)'])
        if not pp.get('ok') or pp.get('audit'):
            todo.insert(0, 'PRE-PRINT LOG (4f) PROBLEM, fix before publishing the evening color: ' + '; '.join(pp.get('audit') or []))
        if pp.get('ok') and not pp.get('sec_contact') and pp.get('snapshots'):
            todo.append('4f no SEC contact (env SEC_UA unset): release/slides guide scan skipped (guide_unchecked); Kilian sets SEC_UA in the cloud environment, never type it')
        if pp.get('snapshots') or pp.get('need_ours') or any('guide_unchecked' in w or 'flagged' in w for w in pp.get('warnings') or []):
            todo.append('4f pre-print log ran (snapshots: ' + (', '.join(pp.get('snapshots') or []) or 'none') + '): hand steps per NIGHTLY 4f'
                        + (f" - file our EPS by hand for {', '.join(pp['need_ours'])}" if pp.get('need_ours') else '')
                        + ' - read warnings in summary.preprint (guide_unchecked, perimeter, tax, sell-side for sales rows)')
    try:
        import expected_miss as xm; wait = xm.unread(json.load(open(xm.OUT)))
        if wait: todo.append('3b0x judge each EPS gap to the Street yourself, no set size (Kilian 2026-12-25; a big one usually means our model is wrong): ' + ', '.join(wait) + '; NIGHTLY 3b0x')
    except Exception as e: todo.append(f'3b0x EPS gaps to judge could not be listed: {str(e)[:120]}')
    summary['skipped'], summary['errors'] = run.skipped, run.errors + kept_errors(run, run.before, set(an.universe(D)))
    summary['model_todo'] = with_failed(todo, summary['errors'])
    summary['nasdaq_chain'] = sorted(set(summary.get('nasdaq_chain', [])) | set(run.nasdaq_chain))
    summary['runtime_s'] = round(time.time() - T0, 1)
    summary['steps'] = run.steps
    if not dry: json.dump(summary, open(os.path.join(HERE, 'runs', D, 'nightly_summary_retry.json' if retry else 'nightly_summary.json'), 'w'), indent=1)
    if code: import saved_run; saved_run.keep(D, code)
    print(json.dumps(summary, indent=1))


TOLD = b'(tell Kilian now'  # in every WAITING and STALLED STEP line (runlock._waiting, watch_idle)


def own_session():
    """Run main() in a process of its own that a time limit on the calling command can't stop (2026-12-24: 8 of 18 locks left behind in Nov
    and Dec were runs cut off at a command's 10-minute limit). This process passes its output and exit code on. It ends early, with exit 3
    and the command to follow the run, when the run waits or stalls: a thread that waits for a background command hears nothing until it
    ends (Kilian 2026-12-24: "you should be telling me about this at the time"). The run itself goes on."""
    import signal, tempfile
    d = os.environ.pop('NIGHTLY_OWN', None)
    if d:
        code = 1
        try: main(); code = 0
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 0 if e.code is None else 1
            raise
        finally:
            with open(os.path.join(d, 'code'), 'w') as f: f.write(str(code))
        return
    if '--dry-run' in sys.argv: return main()
    names = lambda: [os.path.join(d, n) for n in ('out.txt', 'err.txt')]
    if sys.argv[1:2] == ['--follow'] and len(sys.argv) == 3:  # source: the words of this command: script, --follow, folder
        d = sys.argv[2]; pid = int(open(os.path.join(d, 'pid')).read()); at = json.load(open(os.path.join(d, 'read'))); p = None
    else:
        d = tempfile.mkdtemp(prefix='nightly_run_'); at = [0, 0]; files = [open(n, 'wb') for n in names()]
        p = subprocess.Popen([sys.executable, os.path.abspath(__file__), *sys.argv[1:]], stdin=subprocess.DEVNULL, stdout=files[0], stderr=files[1],
                             start_new_session=True, env={**os.environ, 'NIGHTLY_OWN': d}); pid = p.pid
        with open(os.path.join(d, 'pid'), 'w') as f: f.write(str(pid))
    def leave(code, why):
        with open(os.path.join(d, 'read'), 'w') as f: json.dump(at, f)
        os.write(2, f'\n{why}, the run was not stopped: it goes on as process {pid}. Don\'t start it again. Follow it in the background: '
                    f'python3 {os.path.abspath(__file__)} --follow {d}\nOnly to end the run itself: kill {pid}\n'.encode())
        os._exit(code)
    for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT): signal.signal(s, lambda sig, frame: leave(128 + sig, 'This command was stopped'))
    def going():
        if p: return p.poll() is None
        try: return open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()[0] != 'Z'
        except (OSError, IndexError): return False
    while True:
        over, told = not going(), False
        for k, (n, o) in enumerate(zip(names(), (sys.stdout, sys.stderr))):
            with open(n, 'rb') as f: f.seek(at[k]); b = f.read()
            if b and not over: b = b[:b.rfind(b'\n') + 1]  # whole lines, so a notice is never split between two looks
            if b: o.buffer.write(b); o.flush(); at[k] += len(b); told = told or k == 1 and TOLD in b
        if over:
            try: code = int(open(os.path.join(d, 'code')).read())
            except (OSError, ValueError): code = 1  # killed outright: it never wrote one
            if p and p.returncode: code = p.returncode if p.returncode > 0 else 128 - p.returncode
            sys.exit(code)
        if told: leave(3, 'This command ends here so that you can tell Kilian the line above now')
        time.sleep(0.2)


if __name__ == '__main__':
    own_session()
