"""Should the hourly watch republish Price Targets? Skips the multi-MB publish when nothing a reader acts on has moved.

python3 publish_check.py D           -> prints {"publish": true|false, "why": [...]} for the build at run date D
python3 publish_check.py D --stamp   -> records what was just published (run right after every Price Targets publish)

Publish when any of: no stamp yet or the stamp is for an earlier run date; trades.json changed; a name's action,
trade_shares, trim_above / add_below or next trim / add (price, shares) in runs/D/*/review.json changed; a name's spot
moved more than MOVE since the last publish; the last publish is older than MAX_AGE_H hours.
State: data/hourly_publish_state.json.
"""
import glob, hashlib, json, math, os, re, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, 'data', 'hourly_publish_state.json')
MOVE = 0.02       # 2% move in a name's price since the last publish
MAX_AGE_H = 3.0   # republish at least this often while the market is open

def trades_sha():
    return hashlib.sha256(open(os.path.join(HERE, 'data', 'trades.json'), 'rb').read()).hexdigest()

def snapshot(D):
    names = {}
    for p in glob.glob(os.path.join(HERE, 'runs', D, '*', 'review.json')):
        try: r = json.load(open(p))
        except (OSError, ValueError): continue
        dec = r.get('decider') or {}
        lv = lambda k: [(dec.get(k) or {}).get('price'), (dec.get(k) or {}).get('shares')]
        names[r.get('symbol') or os.path.basename(os.path.dirname(p))] = dict(
            act=[r.get('action'), r.get('trade_shares'), r.get('trim_above'), r.get('add_below'), lv('next_trim'), lv('next_add')],
            spot=r.get('spot'))
    return dict(run_date=D, trades_sha256=trades_sha(), names=names, at=time.time())

def check(D):
    import subprocess  # Kilian 2026-11-05: never publish a build that breaks a rule rules_check.py can see
    rc = subprocess.run([sys.executable, os.path.join(HERE, 'rules_check.py'), D], capture_output=True, text=True, cwd=HERE)
    if rc.returncode:
        try: v = json.loads(rc.stdout)['violations']
        except ValueError: v = [dict(rule='rules_check', why=(rc.stderr or rc.stdout).strip()[-300:])]
        return dict(publish=False, blocked=True, why=['BLOCKED %s %s: %s' % (x['rule'], x.get('symbol', ''), x['why']) for x in v])
    _bp = os.path.join(HERE, 'runs', D, 'sizing_breakdown.json')  # Kilian 2026-12-02: no due trade under one lot (sub_lot_check.py)
    if os.path.exists(_bp):
        import sub_lot_check
        _sl = sub_lot_check.problems(json.load(open(_bp)))
        if _sl: return dict(publish=False, blocked=True, why=['BLOCKED sub-lot trade: ' + x for x in _sl])
    now = snapshot(D)
    try: old = json.load(open(STATE))
    except (OSError, ValueError): return dict(publish=True, why=['no stamp yet'])
    why = []
    if old.get('run_date') != D: why.append('new run date %s' % D)
    if old.get('trades_sha256') != now['trades_sha256']: why.append('trades.json changed')
    age = (now['at'] - old.get('at', 0)) / 3600
    if age > MAX_AGE_H: why.append('last publish %.1f h ago' % age)
    on = old.get('names', {})
    for s, v in sorted(now['names'].items()):
        o = on.get(s)
        if o is None: why.append(s + ' new on the page'); continue
        if o.get('act') != v['act']: why.append(s + ' trade or level changed')
        if o.get('spot') and v['spot'] and abs(math.log(v['spot'] / o['spot'])) > MOVE:
            why.append('%s moved %+.1f%%' % (s, 100 * (v['spot'] / o['spot'] - 1)))
    return dict(publish=bool(why), why=why)

def page_key(path):  # the live-patch base key the page computes from its embedded data (report_template.html LIVE)
    import re
    m = re.search(r'<script id="data" type="application/json">(.*?)</script>', open(path).read(), re.S)
    d = json.loads(m.group(1).replace('<\\/', '</'))
    return f"{d.get('as_of')}|{d.get('generated')}|{(d.get('live') or {}).get('time_utc')}"

def push_live(verify_bg=None):
    """2026-11-04: publish and live push are one step. Every build has its own live-patch key, so a publish without
    the push leaves the page on the close until someone pushes. --stamp now runs live/nightly.sh push itself (up to 3
    tries) and checks that live-data's slice.json carries this page's key; it exits 1 loudly if not.
    verify_bg=DIR (publish_pt.py, 2026-11-30 Kilian "it takes you too long to publish to pt"): the push skips its
    live/verify.py wait (about 2 min for the live run it starts); publish_pt.py --done runs the same check after the
    Artifact publish (DIR/verify_since.json), so the upload and the live run overlap."""
    import subprocess, tempfile, time as _t
    want = published_key() or page_key(os.path.join(HERE, 'report.html'))
    repo = 'https://github.com/kiliantaylor/portfolio-management-settings'
    since = _t.strftime('%Y-%m-%dT%H:%M:%SZ', _t.gmtime())
    for i in range(3):
        w = tempfile.mkdtemp()
        env = {**os.environ, 'VERIFY': '0'} if verify_bg else None
        r = subprocess.run(f'git clone -q --depth 1 {repo} {w}/m && bash {w}/m/live/nightly.sh push', shell=True, capture_output=True, text=True, cwd=w, env=env)
        got = subprocess.run(f'git clone -q --depth 1 -b live-data {repo} {w}/s && cat {w}/s/slice.json', shell=True, capture_output=True, text=True, cwd=w)
        subprocess.run(['rm', '-rf', w], cwd='/')
        try: base = json.loads(got.stdout).get('base')
        except ValueError: base = None
        if base == want:
            if verify_bg:  # publish_pt.py --done runs live/verify.py --since this (a background process dies with the shell)
                json.dump(dict(since=since), open(os.path.join(os.path.abspath(verify_bg), 'verify_since.json'), 'w'))
            print(json.dumps(dict(live_push='ok', base=base, verify='at publish_pt --done' if verify_bg else 'done'))); return
        print(json.dumps(dict(live_push='retry', attempt=i + 1, want=want, live_data=base, err=((r.stderr or '') + (got.stderr or ''))[-300:])), file=sys.stderr)
        _t.sleep(5 * (i + 1))
    print(json.dumps(dict(live_push='FAILED', want=want, live_data=base)) + '  <- live prices stay off the page until live/nightly.sh push succeeds', file=sys.stderr)
    sys.exit(1)

PUBLISHED = os.path.join(HERE, 'data', 'published_page.json')
# Scripts and settings the page is built from: their sha256 is recorded with every publish stamp, so routines/go_live_check.py
# knows exactly which page code is not on the published page (no file change times).
PAGE_FILES = ['combine.py', 'model_engine.py', 'market_dist.py', 'allocate.py', 'review.py', 'build_report.py', 'swap_test.py',
              'vol_target.py', 'conviction.py', 'explain.py', 'divs.py', 'ai_cap.py', 'optimize.py', 'momentum.py', 'tape_hold.py',
              'earnings_miss.py', 'expected_miss.py', 'staged_dates.py', 'regt.py', 'bench.py', 'buyback_reprice.py',
              'data/review_settings.json', 'data/multiple_vol.json', 'data/ai_cap.json', 'report_template.html']


def page_file_hashes(val=None):
    """{file: sha256} of the PAGE_FILES that exist under val (the valuation folder)."""
    out = {}
    for f in PAGE_FILES:
        try: out[f] = hashlib.sha256(open(os.path.join(val or HERE, f), 'rb').read()).hexdigest()
        except OSError: pass
    return out

# ---------- market hours: the page goes up already live (Kilian 2026-12-01: "you reset the page to yesterday's close that
# shouldn't even be possible"). Every build has a new live key and the page applies only a patch for its own key, so a
# midday publish drew the close until the live run started by the push wrote a patch for the new key (~1 min). In market
# hours a Price Targets file must carry that patch itself (<script id="live0">, applied before the first draw by
# report_template.html LIVE); publish_pt.py embeds it and every publish path refuses a file without it (RULES 33).
LIVE0_RX = re.compile(r'<script id="live0" type="application/json">(.*?)</script>\n?', re.S)


def in_session(now=None):
    import guards
    return guards.session_open(now)


def live0_of(path):
    m = LIVE0_RX.search(open(path).read())
    if not m: return None
    try: return json.loads(m.group(1).replace('<\\/', '</'))
    except ValueError: return None


def embed_live(path, patch):
    """Put the live patch into the page file, just before its data, replacing any earlier one."""
    html = LIVE0_RX.sub('', open(path).read())
    tag = '<script id="live0" type="application/json">' + json.dumps(patch, separators=(',', ':')).replace('</', '<\\/') + '</script>\n'
    i = html.index('<script id="data" type="application/json">')
    open(path, 'w').write(html[:i] + tag + html[i:])


def live_gate(path, now=None):
    """None when the file may be published now, else why not. Outside market hours (guards.session_open) any file passes;
    in them the file must carry a live patch for its own key with live quotes."""
    if not in_session(now): return None
    key = page_key(path); p = live0_of(path)
    if "getElementById('live0')" not in open(path).read():
        return (f'REFUSED (RULES 33, live publish): market is open and {os.path.basename(path)} was built from a template that cannot '
                'apply an embedded live patch; rebuild the page (build_report.py through nightly.py D --after-targets), then publish_pt.py.')
    if not p:
        return (f'REFUSED (RULES 33, live publish): market is open and {os.path.basename(path)} carries no live patch, so the page '
                'would draw the last close until the next live run. Publish only through `python3 valuation/publish_pt.py D DEST "why"`, '
                'which waits for the live run and embeds its patch.')
    if p.get('base') != key:
        return (f'REFUSED (RULES 33, live publish): the embedded live patch is for build {p.get("base")}, this file is {key}; the page '
                'would ignore it and draw the last close. Rerun publish_pt.py for this build.')
    if not p.get('quotes_as_of'):
        return 'REFUSED (RULES 33, live publish): the embedded live patch has no live quotes (quotes_as_of); rerun publish_pt.py.'
    return None


def live_runs_open(since):
    """Live workflow runs created at or after `since` minus a minute (the push's run may be created just before the stamp)
    that have not finished (queued, waiting, pending, in progress); None when GitHub can't be asked."""
    import datetime as _dt, subprocess
    s = (_dt.datetime.strptime(since, '%Y-%m-%dT%H:%M:%SZ') - _dt.timedelta(minutes=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    r = subprocess.run(['gh', 'api', 'repos/kiliantaylor/portfolio-management-settings/actions/workflows/live.yml/runs?per_page=20',
                        '--jq', f'[.workflow_runs[] | select(.created_at >= "{s}" and .status != "completed")] | length'],
                       capture_output=True, text=True, timeout=60)
    try: return int(r.stdout.strip()) if r.returncode == 0 else None
    except ValueError: return None


LIVE_WAIT_S = 420  # source: the 7-min live-patch wait already in publish_pt.py (RULES 33, Kilian 2026-12-01)
LIVE_JOB_S = 15 * 60  # source: .github/workflows/live.yml in the settings repo, timeout-minutes: 15


def fetch_live_patch(want, since, wait_s=LIVE_WAIT_S, max_s=2 * LIVE_JOB_S, runs_open=None, get_patch=None, sleep=None, clock=None):  # source for max_s: live.yml concurrency group live, one run ahead then the push's own
    """Wait for the live run the push started: live-out's patch.json with base == want and version >= since.
    2026-12-17: a fixed 7-minute wait expired while the push's run still sat queued behind another (runs took 7-10 min
    that day), so Credo's republish was refused with its run on the way. Now the wait follows the live workflow's own
    runs: past wait_s it gives up only once no live run started since the push is still queued or running (or GitHub
    can't be asked), and never past max_s: two live runs at GitHub's 15-minute job limit, the one ahead and the push's own."""
    import subprocess, tempfile, time as _t
    runs_open, sleep, clock = runs_open or live_runs_open, sleep or _t.sleep, clock or _t.time
    def _patch():
        w = tempfile.mkdtemp()
        subprocess.run(f'git clone -q --depth 1 -b live-out https://github.com/kiliantaylor/portfolio-management-settings {w}/o',
                       shell=True, capture_output=True, text=True, cwd=w)
        try: p = json.load(open(f'{w}/o/patch.json'))
        except (OSError, ValueError): p = {}
        subprocess.run(['rm', '-rf', w], cwd='/')
        return p
    get_patch = get_patch or _patch
    t0 = clock()
    while True:
        p = get_patch()
        if p.get('base') == want and p.get('version', '') >= since: return p
        el = clock() - t0
        if el > max_s: return None
        if el > wait_s and not runs_open(since): return None  # 0 open runs, or GitHub can't say: the old fixed wait
        sleep(15)

VALUE_FIELDS = ('symbol', 'spot', 'target', 'fair_value_median', 'take_profit', 'stop_loss')


def page_values(path):
    """What the stored-value lookup (thread-guard hooks/stored_answer.py) reads from a page: its key's parts and, per name,
    VALUE_FIELDS. Stored with the key, so a chat with no GitHub can read them after report.html is rebuilt and not published."""
    import re
    m = re.search(r'<script id="data" type="application/json">(.*?)</script>', open(path).read(), re.S)
    d = json.loads(m.group(1).replace('<\\/', '</'))
    return dict(as_of=d.get('as_of'), generated=d.get('generated'), live=dict(time_utc=(d.get('live') or {}).get('time_utc')),
                results=[{k: r.get(k) for k in VALUE_FIELDS} for r in d.get('results') or []])


def stamp_published(page=None):
    """2026-11-19 (Kilian: "the live job always be accurate during market hours"): record the key of the build that was
    actually published, so the live chain (live/slice.py, live/nightly.sh, live/verify.py) measures against the page, not
    against whatever report.html was rebuilt to later. On 11-19 a 9:56 PM ET rebuild that was never published moved
    live-data's base off the page, and the page ignored every live patch the next day."""
    rep = os.path.join(HERE, 'report.html')
    key = page_key(page or rep)
    if page and key != page_key(rep):
        sys.exit(f'publish_check --stamp: the published file {page} has key {key} but report.html has {page_key(rep)}; '
                 'the live push slices report.html, so publish report.html itself (copy it, then publish), then stamp')
    rec = dict(key=key, stamped_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), page_files=page_file_hashes(), values=page_values(page or rep))
    lp = live0_of(page) if page else None
    if lp: rec['live_patch'] = dict(base=lp.get('base'), version=lp.get('version'), quotes_as_of=lp.get('quotes_as_of'))
    elif not page:  # 2026-12-09: a bare re-stamp of the build already up keeps the live patch publish_pt recorded for it
        try: prev = json.load(open(PUBLISHED))
        except (OSError, ValueError): prev = {}
        if prev.get('key') == key and (prev.get('live_patch') or {}).get('base') == key: rec['live_patch'] = prev['live_patch']
    json.dump(rec, open(PUBLISHED, 'w'))
    return key

def published_key():
    try: return json.load(open(PUBLISHED)).get('key')
    except (OSError, ValueError): return None

NYSE_HOLIDAYS = {'2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07',
                 '2026-11-26', '2026-12-25', '2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26', '2027-05-31', '2027-06-18',
                 '2027-07-05', '2027-09-06', '2027-11-25', '2027-12-24'}  # same set as live/verify.py; extend each December

def stale_close(page_date, now=None):
    """Kilian 2026-12-10 "PRICE TARGETS IS STUCK ON THE DEC 9 CLOSE ... CAN NEVER BREAK": while the market is open the
    published page must sit on the prior market day's close (the Dec 10 and Dec 11 nightlies never ran and every check
    passed). Returns (problem line, wanted close) or None; outside market hours nothing is checked."""
    import datetime as dt
    from zoneinfo import ZoneInfo
    ny = (now or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo('America/New_York'))
    mday = lambda d: d.weekday() < 5 and str(d) not in NYSE_HOLIDAYS
    if not (mday(ny.date()) and dt.time(9, 30) <= ny.time() <= dt.time(16, 0)): return None
    d = ny.date() - dt.timedelta(days=1)
    while not mday(d): d -= dt.timedelta(days=1)
    if not page_date or page_date < str(d):
        return f'the page is on the {page_date} close during market hours; it must be on the {d} close', str(d)
    return None

def live_check(slice_base=None, now=None):
    """Market-hours check (HOURLY step 2b): live-data's slice base must equal the published page's key, or the page
    ignores every live patch. slice_base: pass it when read another way (GitHub connector); else live-data is cloned."""
    import subprocess, tempfile
    want, rep = published_key(), page_key(os.path.join(HERE, 'report.html'))
    if slice_base is None:
        w = tempfile.mkdtemp()
        got = subprocess.run(f'git clone -q --depth 1 -b live-data https://github.com/kiliantaylor/portfolio-management-settings {w}/s && cat {w}/s/slice.json',
                             shell=True, capture_output=True, text=True)
        subprocess.run(['rm', '-rf', w])
        try: slice_base = json.loads(got.stdout).get('base')
        except ValueError: slice_base = None
    out = dict(published=want, slice_base=slice_base, report_html=rep)
    sc = stale_close((want or '').split('|')[0] or None, now)  # now: a fixed clock for tests (default the wall clock)
    if sc:
        out.update(live_check='FAIL', why=sc[0], fix=f'run the nightly on the {sc[1]} close and publish it now (python3 nightly.py '
                   f'{sc[1]} --all, NIGHTLY steps 1-3), then this check again')
        print(json.dumps(out)); return 1
    if want and slice_base == want:
        out['live_check'] = 'ok'
        if rep != want: out['note'] = 'report.html is a newer unpublished build; the page and live data still agree'
        print(json.dumps(out)); return 0
    out['live_check'] = 'FAIL'
    out['why'] = 'live data is measured from a build the page does not show, so the page ignores every live patch'
    out['fix'] = ('report.html is the published build: run push_live() (publish_check.py D --stamp) now' if rep == want else
                  'report.html is not the published build: run rules_check, publish report.html, then publish_check.py D --stamp')
    print(json.dumps(out)); return 1

if __name__ == '__main__':
    import cli_words; cli_words.only('D', 'D <--stamp> [--page PATH] [--no-push] [--verify-bg PATH]', '--live-check [PATH]')
    if sys.argv[1] == '--live-check':
        sys.exit(live_check(sys.argv[2] if len(sys.argv) > 2 else None))
    D = sys.argv[1]
    if ('--stamp' in sys.argv and in_session() and '--page' not in sys.argv
            and published_key() != page_key(os.path.join(HERE, 'report.html'))):  # a re-push of the page already up is fine
        sys.exit('REFUSED (RULES 33, live publish): market is open; a bare --stamp means a page went up without its live patch. '
                 'Publish Price Targets only through valuation/publish_pt.py (it embeds the live patch, then stamps).')
    if '--stamp' in sys.argv and '--page' in sys.argv:
        why = live_gate(sys.argv[sys.argv.index('--page') + 1])
        if why: sys.exit(why)
    if '--stamp' in sys.argv:
        page = sys.argv[sys.argv.index('--page') + 1] if '--page' in sys.argv else None
        json.dump(snapshot(D), open(STATE, 'w')); stamp_published(page); print(json.dumps(dict(stamped=D)))
        if '--no-push' not in sys.argv:
            push_live(sys.argv[sys.argv.index('--verify-bg') + 1] if '--verify-bg' in sys.argv else None)
    else:
        print(json.dumps(check(D)))
