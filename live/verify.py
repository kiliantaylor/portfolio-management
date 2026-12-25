#!/usr/bin/env python3
"""Check that the published Price Targets page is actually taking the live patches, instead of assuming it.

    python3 live/verify.py [--root /mnt/project-files] [--since ISO_UTC] [--wait SEC] [--base-only] [SYM ...]

The page applies a patch only when the patch's base equals its own key, as_of|generated|live.time_utc of the data
embedded in the build it shows (report_template.html applyLive). A publish without `live/nightly.sh push` leaves
live-data on the old key, every live run then diffs against the old build, and the page silently ignores every patch
(2026-11-04, 2026-11-11, 2026-11-16: a 7:04am ET republish was never pushed, so AVGO's intraday research push at
11:02am ET was computed, written to the Sheet, and skipped by the page). This checks, in order:
  1. live-data slice.json base == the published page's key (data/published_page.json, else valuation/report.html),
  2. a live run finished after --since (waits up to --wait seconds for it; the push starts one within ~10 s),
  3. that run's patch (branch live-out, the same JSON it wrote to the Sheet's live tab) has the same base,
  4. each SYM (default: every name in slice.json research) is re-marked in that patch, on its pushed research round
     when that round postdates the slice date.
A name missing from the patch is reported with the reason the run recorded (patch remark_failed / remark_skipped, written
by live/remark.py since 2026-11-17: a code such as stale_chain, fetch_http_429, fetch_network, empty_chain, combine, plus
the detail and whether a retry ran). Every result also lists the run's remark_failed names, so a fetch problem on a name
nobody asked about still shows.
With --chains PATCH_JSON (the live workflow's last step, on the patch that run wrote) only one check runs: every
researched name has a chain quoted in the session, from Cboe or the Nasdaq fallback (Kilian 2026-11-30 "this should
literally never happen because of the nasdaq chain"); any name whose chain failed on both sources turns the run red.
Since 2026-12-13 "the published build" is the key valuation/publish_check.py --stamp records in
valuation/data/published_page.json (report.html only when no stamp exists): on 2026-12-10 a 10:23am ET rebuild that never
went up (usage limit) became report.html, the 10:32am ET META research push re-sliced onto it, this check compared against
report.html and passed, and the page ignored every live patch until a manual republish on 12-11.
With --slice-key SLICE (the live workflow's last step, on live-data) only one check runs: slice.json base must equal the
key in SLICE/valuation/data/published_page.json, so a slice that drifted off the page turns the run red in Actions.
Both modes also fail while the market is open when live-data's slice date is older than the prior market day's close
(Kilian 2026-12-10: the page sat on the Dec 9 close; the Dec 10 and Dec 11 nightlies never ran and nothing turned red).
Prints one JSON line; exit 0 when all hold, 1 (with the reason and the fix) when any fails. Run by live/nightly.sh after
every push, research and tape step; anyone can run it to answer "is the page live?".
"""
import datetime as dt, json, os, re, subprocess, sys, tempfile, time
from zoneinfo import ZoneInfo



def own_repo():
    """The address this copy came from. Kilian renamed the repo to portfolio-management (2026-12-24): a thread reaches it only under the name it started with."""
    r = subprocess.run(['git', '-C', os.path.dirname(os.path.abspath(__file__)), 'remote', 'get-url', 'origin'], capture_output=True, text=True)
    m = re.search(r'github\.com[/:]kiliantaylor/(portfolio-management(?:-settings)?|project-management)(?:\.git)?/?$', r.stdout.strip())
    return 'https://github.com/kiliantaylor/' + (m[1] if m else 'portfolio-management-settings')   # not known: GitHub sends the old name on to the new


REPO = os.environ.get('REPO') or own_repo()
ARGS = sys.argv[1:]


def opt(name, default=None):
    if name in ARGS:
        i = ARGS.index(name); v = ARGS[i + 1]; del ARGS[i:i + 2]; return v
    return default


ROOT = opt('--root', '/mnt/project-files')
SINCE = opt('--since', '')
WAIT = int(opt('--wait', '300'))
BASE_ONLY = '--base-only' in ARGS
CHAINS = opt('--chains')
SLICE_KEY = opt('--slice-key')
CHAIN_CODES = {'fetch_http_429', 'fetch_http_5xx', 'fetch_http', 'fetch_network', 'fetch_bad_json', 'empty_chain', 'chain_parse',
               'stale_chain', 'error'}
SYMS = [a.upper() for a in ARGS if a != '--base-only']


def page_key(path):  # same key as publish_check.page_key and live/slice.py base_key
    m = re.search(r'<script id="data" type="application/json">(.*?)</script>', open(path).read(), re.S)
    d = json.loads(m.group(1).replace('<\\/', '</'))
    return f"{d.get('as_of')}|{d.get('generated')}|{(d.get('live') or {}).get('time_utc')}"


def stamped_key(root):  # the key publish_check.py --stamp recorded for the build that is actually up, or None
    try: return json.load(open(os.path.join(root, 'valuation', 'data', 'published_page.json'))).get('key')
    except (OSError, ValueError, AttributeError): return None


def published_key(root):  # the page's key: the stamp, else report.html (a project without stamps yet)
    return stamped_key(root) or page_key(os.path.join(root, 'valuation', 'report.html'))


ET = ZoneInfo('America/New_York')
# NYSE full-day closures (valuation/staged_dates.py HOLIDAYS plus the rest of 2026); extend each December
NYSE_HOLIDAYS = {'2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07',
                 '2026-11-26', '2026-12-25', '2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26', '2027-05-31', '2027-06-18',
                 '2027-07-05', '2027-09-06', '2027-11-25', '2027-12-24'}


def market_day(d): return d.weekday() < 5 and str(d) not in NYSE_HOLIDAYS


def prior_close(now):  # the last market day whose close is before `now`'s session (the close the page must be on)
    d = now.astimezone(ET).date() - dt.timedelta(days=1)
    while not market_day(d): d -= dt.timedelta(days=1)
    return d


def stale_close(slice_date, now=None):
    """Kilian 2026-12-10 "PRICE TARGETS IS STUCK ON THE DEC 9 CLOSE ... CAN NEVER BREAK": while the market is open
    (9:30 AM to 4:00 PM ET on a market day) the page's data must sit on the prior market day's close. Returns the problem
    line, or None. Outside market hours nothing is checked: the nightly for that day's close is still running then."""
    now = now or dt.datetime.now(dt.timezone.utc)
    ny = now.astimezone(ET)
    if not (market_day(ny.date()) and dt.time(9, 30) <= ny.time() <= dt.time(16, 0)): return None
    want = prior_close(now)
    if not slice_date or slice_date < str(want):
        return f'the page is on the {slice_date} close during market hours; it must be on the {want} close'
    return None


def close_fix(want):
    return (f'run the nightly on the {want} close and publish it (cd valuation && python3 nightly.py {want} --all, NIGHTLY.md '
            'step 1-3; publish_pt.py stamps and pushes live-data), then python3 live/verify.py')


def slice_key(slice_dir):  # live.yml's last step: is live-data still measured from the published page?
    try: base = json.load(open(os.path.join(slice_dir, 'slice.json'))).get('base')
    except (OSError, ValueError): base = None
    want = stamped_key(slice_dir)
    if want is None:
        print(json.dumps(dict(live_verify='ok', checked='slice key not checked: the slice has no published_page.json stamp', slice_base=base))); return
    if base != want:
        fail(f'live-data has base {base}, the published page has {want}: the page ignores every live patch until they match',
             'republish the page from report.html with publish_pt.py (it stamps and runs live/nightly.sh push), or, when '
             'report.html is the build that is up, python3 publish_check.py D --stamp in valuation/', page_key=want, slice_base=base)
    try: sdate = json.load(open(os.path.join(slice_dir, 'slice.json'))).get('date')
    except (OSError, ValueError): sdate = None
    why = stale_close(sdate)
    if why: fail(why, close_fix(prior_close(dt.datetime.now(dt.timezone.utc))), page_key=want, slice_date=sdate)
    print(json.dumps(dict(live_verify='ok', checked='slice key, close date', page_key=want)))


def branch_file(branch, name):
    w = tempfile.mkdtemp()
    try:
        r = subprocess.run(['git', 'clone', '-q', '--depth', '1', '-b', branch, REPO, w + '/b'], capture_output=True, text=True, timeout=120)
        if r.returncode: return None
        return json.load(open(f'{w}/b/{name}'))
    except Exception:
        return None
    finally:
        subprocess.run(['rm', '-rf', w])


def reason(s, reasons, old):  # one readable line for why the run left s without a fresh leg
    if old: return 'reason not recorded: this patch predates remark_failed'
    f = reasons.get(s)
    if not f: return 'no failure recorded'
    if isinstance(f, str): return f
    out = f"{f.get('code')}: {f.get('detail')}"
    if f.get('first'): out += f" (after a retry; first try {f['first'].get('code')}: {f['first'].get('detail')})"
    if f.get('nasdaq'): out += f" (Nasdaq fallback: {f['nasdaq']})"
    if f.get('yahoo'): out += f" (Yahoo fallback: {f['yahoo']})"
    if f.get('pull'): out += f" (pull: {f['pull'].get('code')}: {f['pull'].get('detail')})"
    if f.get('kept_leg_utc'): out += f", kept the leg pulled {f['kept_leg_utc']}"
    return out


def fail(why, fix, **kw):
    print(json.dumps(dict(live_verify='FAIL', why=why, fix=fix, **kw)))
    sys.exit(1)


def pre_open(version):  # True when the run's timestamp is a weekday before the 9:30am ET open (the gate starts at 9:25)
    import datetime as dt
    from zoneinfo import ZoneInfo
    try: t = dt.datetime.fromisoformat((version or '').replace('Z', '+00:00')).astimezone(ZoneInfo('America/New_York'))
    except ValueError: return False
    return t.time() < dt.time(9, 30)


def chains(path):  # live.yml's last step: no researched name may be left without a chain quoted in the session
    p = json.load(open(path))
    # Not failures (2026-12-03, every red live run 12-02/12-03 was one of these): a name still holding a leg pulled
    # earlier in the session (remark.py keeps only legs whose market_date is the session, kept_leg_utc), and any run
    # before the 9:30am ET open, when no chain can be quoted in the session yet (both sources quote the prior close).
    early = pre_open(p.get('version'))
    fails = {s: f for s, f in (p.get('remark_failed') or {}).items()
             if f.get('code') in CHAIN_CODES or (f.get('pull') or {}).get('code') in CHAIN_CODES}
    kept = sorted(s for s, f in fails.items() if 'kept_leg_utc' in f or 'kept_leg_utc' in (f.get('pull') or {}))
    bad = {} if early else {s: reason(s, fails, False) for s in sorted(fails) if s not in kept}
    nq = sorted(p.get('remark_nasdaq') or {})
    # 2026-12-23: the swap test failed in the Dec 23 afternoon runs and the Scorecard in every run, and each run was green
    parts = {k: v for k, v in (('swap test', p.get('swap_failed')), ('Scorecard', (p.get('scorecard_live') or {}).get('failed'))) if v}
    if parts:
        fail(f"the live {' and the '.join(parts)} failed; the page keeps its last close for {'them' if len(parts) > 1 else 'it'}",
             'read failed_parts, fix the script it names in valuation/, then live/nightly.sh push', failed_parts=parts, version=p.get('version'), **({'stale': bad} if bad else {}))
    if bad:
        fail(f'{len(bad)} researched name(s) have no option chain quoted in this session from Cboe or Nasdaq; they were not '
             're-marked (never built on a stale chain)', 'read the reasons below; a Nasdaq parse error means nasdaq_chain.py '
             'needs a fix, then live/nightly.sh push', stale=bad, nasdaq_fallback=nq, version=p.get('version'))
    print(json.dumps(dict(live_verify='ok', checked='chains', nasdaq_fallback=nq, version=p.get('version'),
                          **({'pre_open_not_checked': sorted(fails)} if early and fails else {}),
                          **({'kept_session_leg': kept} if kept and not early else {}))))


def main():
    if CHAINS: return chains(CHAINS)
    if SLICE_KEY: return slice_key(SLICE_KEY)
    want = published_key(ROOT)
    sl = branch_file('live-data', 'slice.json') or {}
    if sl.get('base') != want:
        fail(f"live-data has base {sl.get('base')}, the published build has {want}: the page ignores every live patch",
             'run live/nightly.sh push (or python3 publish_check.py D --stamp in valuation/), then this check again',
             page_key=want, slice_base=sl.get('base'))
    why = stale_close(sl.get('date'))
    if why: fail(why, close_fix(prior_close(dt.datetime.now(dt.timezone.utc))), page_key=want, slice_date=sl.get('date'))
    if BASE_ONLY:
        print(json.dumps(dict(live_verify='ok', checked='base only (no live run started)', page_key=want))); return
    research = sl.get('research') or {}
    syms = SYMS or sorted(research)
    t0, patch = time.time(), None
    while True:
        patch = branch_file('live-out', 'patch.json') or {}
        if patch.get('version', '') >= SINCE and patch.get('base') == want: break
        if time.time() - t0 > WAIT: break
        time.sleep(20)
    if patch.get('version', '') < SINCE:
        fail(f"no live run finished after {SINCE} within {WAIT}s (newest patch {patch.get('version')})",
             'check the live workflow runs (Actions tab, workflow "live"); a red run names the failing step',
             page_key=want)
    if patch.get('base') != want:
        fail(f"the newest live patch ({patch.get('version')}) has base {patch.get('base')}, the page has {want}",
             'run live/nightly.sh push, then this check again', page_key=want)
    rem, miss = patch.get('remarked') or {}, []
    rf = patch.get('remark_failed')
    reasons = {**(patch.get('remark_skipped') or {}), **(rf or {})}
    for s in syms:
        r = rem.get(s)
        rd = research.get(s)
        if r is None: miss.append(f'{s}: not re-marked in the patch ({reason(s, reasons, rf is None)})')
        elif rd and rd > sl.get('date', '') and r.get('research') != rd:
            miss.append(f"{s}: re-marked on research {r.get('research')}, pushed {rd}")
    failed = {s: reason(s, reasons, False) for s in sorted(rf or {})}
    if miss:
        fail('; '.join(miss), 'stale_chain / fetch_* clear on a later run (the next one is within 30 min); '
             'empty_chain, chain_parse, combine or no_prior need a look at the name', page_key=want, version=patch.get('version'),
             remark_failed=failed)
    print(json.dumps(dict(live_verify='ok', page_key=want, version=patch.get('version'), remark_failed=failed,
                          nasdaq_fallback=sorted(patch.get('remark_nasdaq') or {}),
                          names={s: {k: rem[s].get(k) for k in ('target', 'research') if rem[s].get(k) is not None} for s in syms})))


if __name__ == '__main__':
    main()
