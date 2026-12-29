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
if HERE not in sys.path: sys.path.insert(0, HERE)  # the plugin's hooks load this file by path: sizing_gate.py must be found then too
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

def sizing(D):
    import sizing_gate
    v = sizing_gate.verdict(D)
    return dict(v, text=sizing_gate.refusal(D, v))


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
    import step_check  # Kilian 2026-12-24 (Broadcom's November build): a live set changed on disk by a cut, raise or jump nobody has held against its source
    _st = step_check.unread_live(D)
    if _st: return dict(publish=False, blocked=True, why=[f'BLOCKED {p}: {t}' for p, T in _st for t in T])
    v = sizing(D)  # Kilian 2026-12-24: no publish while several pieces of sizing work are open, without his okay (sizing_gate.py)
    if v['held']: return dict(publish=False, blocked=True, held=True, sizing=v, why=[v['text']])
    now = snapshot(D)
    try: old = json.load(open(STATE))
    except (OSError, ValueError): return dict(publish=True, why=['no stamp yet'], sizing=v)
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
    return dict(publish=bool(why), why=why, sizing=v)

_KEYS_READ = set()  # pages whose key this process asked for (push_live: the plugin's after-publish check reads the uploaded file's key first)


def page_key(path):  # the live-patch base key the page computes from its embedded data (report_template.html LIVE)
    _KEYS_READ.add(os.path.realpath(path))
    m = re.search(r'<script id="data" type="application/json">(.*?)</script>', open(path).read(), re.S)
    d = json.loads(m.group(1).replace('<\\/', '</'))
    return f"{d.get('as_of')}|{d.get('generated')}|{(d.get('live') or {}).get('time_utc')}"

sys.path.append(HERE); import settings_repo
REPO = settings_repo.url()
PENDING = os.path.join(HERE, 'data', 'publish_pending.json')
# A PUBLISH THAT STOPS HALFWAY LEAVES THE OLD PAGE WORKING (2026-12-24). The page takes only live prices made for its own build,
# and publish_pt.py used to stamp and push the new build's live inputs before the page went up: a run cut off in between
# left the old page with no live prices (2026-12-23, 4:36 to 5:55 PM and about 7:16 to 7:20 PM ET). Now:
#   stage_live()    builds the new inputs in DEST/live_next.git; nothing online changes
#   offer_next()    market hours only: puts them on branch live-next, where a live run makes the new page's first patch
#                   (branch live-out-next); the old page keeps live-data, live-out and the Sheet
#   finish_live()   after the upload: writes the stamps and moves live-data to the new inputs, one push of a few seconds
# data/publish_pending.json names the publish that is staged and not finished, until --done.


def _git(*a, cwd='/', check=True):
    import subprocess
    r = subprocess.run(['git', '-c', 'safe.directory=*', '-c', 'user.name=nightly', '-c', 'user.email=41898282+github-actions[bot]@users.noreply.github.com', *a],
                       capture_output=True, text=True, cwd=cwd)
    if check and r.returncode: raise RuntimeError(f'git {a[0]} failed: {(r.stderr or r.stdout).strip()[-300:]}')  # source: the last 300 characters of git's own words, for reading
    return r.stdout.strip() if check else r


def pending():
    try: return json.load(open(PENDING))
    except (OSError, ValueError): return None


def slice_base(repo=None, branch='live-data'):
    """The build key the live inputs on that branch were made for; None when it can't be read."""
    import subprocess, tempfile
    w = tempfile.mkdtemp()
    try:
        _git('clone', '-q', '--depth', '1', '-b', branch, repo or REPO, f'{w}/s')
        return json.load(open(f'{w}/s/slice.json')).get('base')
    except (RuntimeError, OSError, ValueError): return None
    finally: subprocess.run(['rm', '-rf', w], cwd='/')


def stage_live(dest, want):
    """Build the live inputs for report.html (key `want`) into DEST/live_next.git with live/nightly.sh push itself, pointed at that
    local copy, and with DEST/stamps as the stamps they carry. Nothing online changes."""
    import subprocess, tempfile
    bare = os.path.join(dest, 'live_next.git'); subprocess.run(['rm', '-rf', bare], cwd='/')
    _git('init', '-q', '--bare', bare)
    _git('fetch', '-q', '--depth', '1', REPO, 'live-data:live-data', 'main:main', cwd=bare); _git('symbolic-ref', 'HEAD', 'refs/heads/main', cwd=bare)
    _git('update-ref', 'refs/was/live-data', 'live-data', cwd=bare); _git('update-ref', 'refs/was/main', 'main', cwd=bare)
    w = tempfile.mkdtemp()
    try:
        _git('clone', '-q', f'file://{bare}', f'{w}/m')
        r = subprocess.run(['bash', f'{w}/m/live/nightly.sh', 'push'], capture_output=True, text=True, cwd=w,
                           env={**os.environ, 'VERIFY': '0', 'REPO': f'file://{bare}', 'ROOT': os.path.dirname(HERE), 'SLICE_STAMPS': os.path.join(dest, 'stamps')})
    finally: subprocess.run(['rm', '-rf', w], cwd='/')
    got = slice_base(f'file://{bare}')
    if r.returncode or got != want: sys.exit(f'publish_check: the live inputs for {want} could not be built (got {got}): {(r.stderr or r.stdout)[-1500:]}')  # source: the last 1,500 characters of the job's own words, for reading


def _onto(bare, branch):
    """The staged inputs as a commit on top of the branch's tip online, so the push is a plain fast-forward; (commit, tip)."""
    r = _git('fetch', '-q', '--depth', '1', REPO, f'+{branch}:refs/online/{branch}', cwd=bare, check=False)
    if r.returncode and "couldn't find remote ref" not in r.stderr: raise RuntimeError(f'could not read {branch}: {r.stderr.strip()[-300:]}')  # source: as above, for reading
    tip = None if r.returncode else _git('rev-parse', f'refs/online/{branch}', cwd=bare)
    return _git('commit-tree', 'live-data^{tree}', *(['-p', tip] if tip else []), '-m', f'live inputs {time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())} ({os.urandom(4).hex()})', cwd=bare), tip  # never the same commit twice: two in one second were, and git refused the second as cut history


def _push(bare, new, branch):
    """Fast-forward the branch to the commit: True, 'no trigger' or False when GitHub refuses. A token that may not write workflow files gets the same inputs
    without the file that starts a live run at once (as live/nightly.sh push does): prices then wait for the next 30-minute run.
    A refused push stops the publish, since the page would go up without live prices (RULES 33)."""
    r = _git('push', '-q', REPO, f'{new}:refs/heads/{branch}', cwd=bare, check=False)
    bare_of_trigger = bool(r.returncode) and 'workflow' in r.stderr
    if bare_of_trigger:
        tree = '\n'.join(l for l in _git('ls-tree', new, cwd=bare).splitlines() if not l.endswith('\t.github'))
        import subprocess
        t = subprocess.run(['git', '-c', 'safe.directory=*', '-C', bare, 'mktree', '--missing'], input=tree + '\n', capture_output=True, text=True, check=True).stdout.strip()
        new = _git('commit-tree', t, '-p', _git('rev-parse', f'{new}^', cwd=bare), '-m', 'live inputs, no trigger', cwd=bare)
        print('pushed without the on-slice trigger (workflow scope refused)', file=sys.stderr)
        r = _git('push', '-q', REPO, f'{new}:refs/heads/{branch}', cwd=bare, check=False)
    if r.returncode: print(f'push to {branch} refused: {r.stderr.strip()[-300:]}', file=sys.stderr)  # source: as above, for reading
    return False if r.returncode else 'no trigger' if bare_of_trigger else True


def start_next():
    """Start live.yml for live-next by hand; False when GitHub refuses."""
    import subprocess
    return not subprocess.run(['gh', 'api', '-X', 'POST', f'repos/{settings_repo.repo()}/actions/workflows/live.yml/dispatches',
                               '-f', 'ref=main', '-f', 'inputs[force]=true', '-f', 'inputs[next]=true'], capture_output=True, text=True, timeout=60).returncode


def offer_next(dest):
    """Put the staged inputs on branch live-next: the push starts a live run that writes the new build's patch to live-out-next.
    Returns the time from which that run counts. Stops when no run can be started: in market hours a page never goes up without live prices (RULES 33)."""
    bare = os.path.join(dest, 'live_next.git'); since = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    new, tip = _onto(bare, 'live-next')
    if not tip: new = _onto(bare, 'live-data')[0]  # first use of the branch: start it from the live one
    ok = _push(bare, new, 'live-next')
    if ok == 'no trigger' and not start_next(): sys.exit('publish_check: this session may neither push the file that starts a live run nor start one, so the new page can\'t be priced; the page that is up keeps its live prices. Publish from another session, or after the close.')
    if not ok: sys.exit('publish_check: GitHub refused the push of the new inputs to live-next; the page that is up keeps its live prices. Rerun.')
    return since


def keep_added(bare):
    """Lay what live-data took since the page was prepared (a tape hold, research: both passed the gate then) over the staged inputs, which stay as they
    passed otherwise. Only when live-data still holds the page this publish replaces."""
    show = lambda c: json.loads(_git('show', f'{c}:slice.json', cwd=bare))
    tip, was, ours = show('refs/online/live-data'), show('refs/was/live-data'), show('live-data')
    if tip.get('base') != was.get('base'): return
    _git('read-tree', 'live-data', cwd=bare)
    for row in _git('diff-tree', '-r', '--diff-filter=d', '--no-renames', 'refs/was/live-data', 'refs/online/live-data', cwd=bare).splitlines():
        (_, mode, _, blob, _), f = row.split('\t')[0].split(), row.split('\t')[1]
        if f == 'slice.json':
            if tip.get('research') == was.get('research'): continue
            t = os.path.join(bare, 'slice.merged')
            with open(t, 'w') as h: json.dump(dict(ours, research=tip.get('research')), h)
            blob = _git('hash-object', '-w', t, cwd=bare)
        _git('update-index', '--add', '--cacheinfo', f'{mode},{blob},{f}', cwd=bare)
    _git('update-ref', 'refs/heads/live-data', _git('commit-tree', _git('write-tree', cwd=bare), '-p', 'live-data', '-m', 'staged inputs with what live-data took since', cwd=bare), cwd=bare)


def finish_live(dest):
    """The page is up: write its stamps, then move live-data to its inputs. Safe to run again after a cut at any point."""
    st = json.load(open(os.path.join(dest, 'publish_pt.json'))); want, bare = st['key'], os.path.join(dest, 'live_next.git')
    with open(os.path.join(dest, 'stamps', 'published_page.json')) as f: mine = json.load(f)
    try: up = json.load(open(PUBLISHED))
    except (OSError, ValueError): up = {}
    if up.get('key') != want and (up.get('stamped_utc') or '') > mine['stamped_utc']:  # the stamp is written only once a page is up; one merely prepared later doesn't count
        sys.exit(f'publish_check: not finishing the publish of {want}: a later page ({up["key"]}) is already up. Nothing was changed.')
    import sizing_gate; sizing_gate.used(want.split('|')[0])  # the page is up: his okay for this publish, if it needed one, is spent, whoever finishes it and however far it gets
    def trees():
        new, tip = _onto(bare, 'live-data')
        return (new, *(_git('rev-parse', f'{c}^{{tree}}', cwd=bare) for c in (tip, 'refs/was/live-data', 'live-data')))
    def held():  # Kilian 2026-12-24: today's files may not follow the page up while several pieces of sizing work are open
        v = sizing(want.split('|')[0])
        if v['held'] and not v['known']: sys.exit(f"publish_check: live-data has taken something else since this page was prepared. {v['text']} Then run publish_pt.py --done {dest} again; until then the new page has no live prices.")
        return v['held']
    new, there, was, ours = trees()
    if there not in (ours, was) and slice_base() != want and not held() and page_key(os.path.join(HERE, 'report.html')) != want:
        sys.exit(f'publish_check: live-data has taken new research since this page was prepared, and report.html is no longer that page ({want}): publish again with publish_pt.py. Nothing was changed.')
    for f, p in (('hourly_publish_state.json', STATE), ('published_page.json', PUBLISHED)):
        with open(os.path.join(dest, 'stamps', f)) as a, open(p, 'w') as b: b.write(a.read())
    since = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    how = 'moved'
    for i in range(3):  # another push can land between the read and ours
        if i: new, there, was, ours = trees()
        if there == ours or there != was and slice_base() == want: return 'already there'
        if there != was and held():
            how = 'moved: sizing work is open, so the inputs that passed went up, with the research and holds live-data had taken since'
            keep_added(bare); new, there, was, ours = trees()
        elif there != was:  # moving ours would drop what was added
            push_live(verify_bg=dest); return 'rebuilt: live-data had taken new research or a hold since the page was prepared'
        if _push(bare, new, 'live-data'): break
    if slice_base() != want: sys.exit(f'publish_check: live-data did not take the inputs for {want}; run publish_pt.py --done {dest} again')
    json.dump(dict(since=since), open(os.path.join(dest, 'verify_since.json'), 'w'))
    if _git('rev-parse', 'main', cwd=bare) != _git('rev-parse', 'refs/was/main', cwd=bare):  # fills now in trades.json leave fills/; refused when main moved: the next nightly removes them
        _git('push', '-q', REPO, 'main:main', cwd=bare, check=False)
    return how


def push_live(verify_bg=None):
    """2026-11-04: publish and live push are one step. Every build has its own live-patch key, so a publish without
    the push leaves the page on the close until someone pushes. --stamp now runs live/nightly.sh push itself (up to 3
    tries) and checks that live-data's slice.json carries this page's key; it exits 1 loudly if not.
    verify_bg=DIR (publish_pt.py, 2026-11-30 Kilian "it takes you too long to publish to pt"): the push skips its
    live/verify.py wait (about 2 min for the live run it starts); publish_pt.py --done runs the same check after the
    Artifact publish (DIR/verify_since.json), so the upload and the live run overlap."""
    import subprocess, tempfile, time as _t
    pend = pending()
    if pend and not verify_bg and published_key() != pend['key'] == page_key(os.path.join(HERE, 'report.html')):
        # a publish is staged and not marked finished. The plugin's after-publish check calls this: it has read the uploaded file's key
        # when a page did go up, and only report.html's when it merely saw the page being looked at (that pushed on 12-23 at 7:16 PM ET)
        if os.path.realpath(os.path.join(pend['dest'], 'price_targets.html')) in _KEYS_READ: print(json.dumps(dict(live_push='ok', how=finish_live(pend['dest'])))); return
        print(unfinished(pend), file=sys.stderr); sys.exit(1)
    want = published_key() or page_key(os.path.join(HERE, 'report.html'))
    repo = REPO
    since = _t.strftime('%Y-%m-%dT%H:%M:%SZ', _t.gmtime())
    for i in range(3):
        w = tempfile.mkdtemp()
        env = {**os.environ, 'REPO': repo, 'ROOT': os.path.dirname(HERE), **({'VERIFY': '0'} if verify_bg else {})}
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


def unfinished(p):
    return (f'A publish of Price Targets ({p["why"]}) was prepared at {p["at"]} and not marked finished. If its page went up, run python3 publish_pt.py --done '
            f'{p["dest"]} (or publish again if that folder is gone). If it did not, nothing is broken: the page that is up keeps its live prices.')


def live_runs_open(since):
    """Live workflow runs created at or after `since` minus a minute (the push's run may be created just before the stamp)
    that have not finished (queued, waiting, pending, in progress); None when GitHub can't be asked."""
    import datetime as _dt, subprocess
    s = (_dt.datetime.strptime(since, '%Y-%m-%dT%H:%M:%SZ') - _dt.timedelta(minutes=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    r = subprocess.run(['gh', 'api', f'repos/{settings_repo.repo()}/actions/workflows/live.yml/runs?per_page=20',
                        '--jq', f'[.workflow_runs[] | select(.created_at >= "{s}" and .status != "completed")] | length'],
                       capture_output=True, text=True, timeout=60)
    try: return int(r.stdout.strip()) if r.returncode == 0 else None
    except ValueError: return None


LIVE_WAIT_S = 420  # source: the 7-min live-patch wait already in publish_pt.py (RULES 33, Kilian 2026-12-01)
LIVE_JOB_S = 15 * 60  # source: .github/workflows/live.yml in the settings repo, timeout-minutes: 15


def fetch_live_patch(want, since, wait_s=LIVE_WAIT_S, max_s=2 * LIVE_JOB_S, runs_open=None, get_patch=None, sleep=None, clock=None, branch='live-out'):  # source for max_s: live.yml concurrency group live, one run ahead then the push's own
    """Wait for the live run the push started: live-out's patch.json with base == want and version >= since.
    2026-12-17: a fixed 7-minute wait expired while the push's run still sat queued behind another (runs took 7-10 min
    that day), so Credo's republish was refused with its run on the way. Now the wait follows the live workflow's own
    runs: past wait_s it gives up only once no live run started since the push is still queued or running (or GitHub
    can't be asked), and never past max_s: two live runs at GitHub's 15-minute job limit, the one ahead and the push's own."""
    import subprocess, tempfile, time as _t
    runs_open, sleep, clock = runs_open or live_runs_open, sleep or _t.sleep, clock or _t.time
    def _patch():
        w = tempfile.mkdtemp()
        subprocess.run(f'git clone -q --depth 1 -b {branch} {REPO} {w}/o',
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


def stamp_published(page=None, out=None):
    """2026-11-19 (Kilian: "the live job always be accurate during market hours"): record the key of the build that was
    actually published, so the live chain (live/slice.py, live/nightly.sh, live/verify.py) measures against the page, not
    against whatever report.html was rebuilt to later. out: write the stamp there (publish_pt.py, before the page is up). On 11-19 a 9:56 PM ET rebuild that was never published moved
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
    json.dump(rec, open(out or PUBLISHED, 'w'))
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
        got = subprocess.run(f'git clone -q --depth 1 -b live-data {REPO} {w}/s && cat {w}/s/slice.json',
                             shell=True, capture_output=True, text=True)
        subprocess.run(['rm', '-rf', w])
        try: slice_base = json.loads(got.stdout).get('base')
        except ValueError: slice_base = None
    out = dict(published=want, slice_base=slice_base, report_html=rep)
    pend = pending()
    if pend and pend['key'] != want: out['unfinished_publish'] = unfinished(pend)
    sc = stale_close((want or '').split('|')[0] or None, now)  # now: a fixed clock for tests (default the wall clock)
    hold = sizing(sc[1]) if sc else None
    if sc and hold['known']: out['held'] = f"{sc[0]}. {hold['text']}"  # the newer close waits for him; the live prices are still checked below
    elif sc:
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
    if '--stamp' in sys.argv and '--page' not in sys.argv and pending() and published_key() != pending()['key'] == page_key(os.path.join(HERE, 'report.html')):
        print(unfinished(pending())); sys.exit(0)  # stamping it here would claim a page that may not be up
    if '--stamp' in sys.argv:
        page = sys.argv[sys.argv.index('--page') + 1] if '--page' in sys.argv else None
        json.dump(snapshot(D), open(STATE, 'w')); stamp_published(page); print(json.dumps(dict(stamped=D)))
        if '--no-push' not in sys.argv:
            push_live(sys.argv[sys.argv.index('--verify-bg') + 1] if '--verify-bg' in sys.argv else None)
    else:
        print(json.dumps(check(D)))
