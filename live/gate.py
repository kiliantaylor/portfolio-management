"""Cheap first job of the live workflow: prints run=true when the full refresh is worth its minutes, i.e. the market is
open or the Sheet has fills the live run has not finished with (new, or applied live but not yet in trades.json).
Watchdog (2026-12-17: the Sheet's 30-minute timer never asked GitHub for a run at 1:25 PM ET, so prices sat 42 min with no
run): live.yml also starts on a GitHub schedule every 10 minutes in market hours. A scheduled start runs the refresh only
when no live run (other than itself) has started within STALE_MIN, so it adds nothing while the Sheet's timer works and
fills the gap when a timer tick, a dispatch call or a fill trigger is lost."""
import datetime as dt, json, os, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run import market_open

def pending():
    if not (os.environ.get('SHEET_ID') and os.environ.get('GOOGLE_SA_JSON')): return False
    from sheet import Sheet, DONE
    rows = Sheet(os.environ['SHEET_ID'], os.environ['GOOGLE_SA_JSON']).fills()
    return any(s not in DONE and not s.startswith('rejected') for _, _, _, s in rows)

STALE_MIN = 30  # source: live/apps_script.gs runLive, everyMinutes(30): a gap longer than one timer tick means a tick was lost


def last_start(runs, me):  # newest run_started_at of a live run that started real work (not this run, not cancelled/skipped)
    t = [r['run_started_at'] for r in runs if str(r['id']) != str(me) and r.get('conclusion') not in ('cancelled', 'skipped')
         and r.get('status') in ('in_progress', 'completed') and r.get('run_started_at')]
    return max(t) if t else None


def stale(now, runs, me):  # True when no other live run has started within STALE_MIN
    t = last_start(runs, me)
    return t is None or now - dt.datetime.strptime(t, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc) > dt.timedelta(minutes=STALE_MIN)


def runs():
    req = urllib.request.Request(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/actions/workflows/live.yml/runs?per_page=30",
                                 headers={'Authorization': f"Bearer {os.environ['GITHUB_TOKEN']}", 'Accept': 'application/vnd.github+json'})
    return json.load(urllib.request.urlopen(req, timeout=30))['workflow_runs']


if __name__ == '__main__':
    now = dt.datetime.now(dt.timezone.utc)
    if os.environ.get('EVENT') == 'schedule':  # watchdog: market hours only, and only when the other triggers left a gap
        try: go = market_open(now) and stale(now, runs(), os.environ.get('RUN_ID'))
        except Exception as e: print(f'watchdog could not list runs, running: {e}', file=sys.stderr); go = market_open(now)
        print(f'run={str(go).lower()}'); sys.exit(0)
    go = os.environ.get('FORCE') == 'true' or market_open(now) or pending()
    print(f'run={str(go).lower()}')
