"""Third fallback option chain: Yahoo's chain pulled from a GitHub runner, for names whose Cboe chain is stale and whose Nasdaq
and Yahoo pulls failed from the cloud container.

Why (2026-12-21): Yahoo answers the containers' crumb request with HTTP 429 (every try in the 12-18 nightly, again 12-21), so
TT and VST kept their Dec 16 option legs on the Price Targets page. A probe run on a GitHub runner the same evening got Yahoo's
crumb and TT's chain at once (Nasdaq still timed out there). So this pushes a request (date, names, id), yahoo_chain.py and the
workflow (runner_chains.yml) to branch runner-chains; the push starts the runner job, which runs yahoo_chain.py and commits
out/<id>/chains/yahoo/D/*.json back; this waits for them and copies them to chains/yahoo/D/, where market_dist.py reads them
exactly like a local Yahoo pull (chain_source 'yahoo').

  python3 runner_chain.py D SYM [SYM ...]    exit 1 if any name came back without a chain (or the job did not answer in WAIT s)
"""
import json, os, shutil, subprocess, sys, tempfile, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
REPO = 'https://github.com/kiliantaylor/portfolio-management-settings'
BRANCH = 'runner-chains'
WAIT = 420   # seconds; source: the 12-21 probe job finished in under 1 min after its push (runner start included), 7x headroom
POLL = 15    # seconds between fetches of the branch; source: own pacing, about 28 fetches in WAIT


def run(D, syms):
    rid = f'{D}-{uuid.uuid4().hex[:8]}'
    tmp = tempfile.mkdtemp(); w = os.path.join(tmp, 'rc')
    git = lambda *c: subprocess.run(['git', '-c', 'user.name=nightly', '-c', 'user.email=noreply@anthropic.com', *c], cwd=w, capture_output=True, text=True, timeout=120)
    os.makedirs(os.path.join(w, '.github', 'workflows'))
    git('init', '-q'); git('checkout', '-q', '--orphan', BRANCH)
    json.dump(dict(D=D, names=syms, id=rid), open(os.path.join(w, 'request.json'), 'w'))
    for f in ('yahoo_chain.py', 'cli_words.py'): shutil.copyfile(os.path.join(HERE, f), os.path.join(w, f))  # the second reads the first's command line
    shutil.copyfile(os.path.join(HERE, 'runner_chains.yml'), os.path.join(w, '.github', 'workflows', 'runner_chains.yml'))
    git('add', '-A'); git('commit', '-qm', f'request {rid}')
    p = git('push', '-q', '-f', REPO, f'HEAD:{BRANCH}')  # one snapshot per request: the branch never grows
    if p.returncode: return {s: f'push to {BRANCH} failed: {(p.stderr or p.stdout)[-200:]}' for s in syms}, None  # source: the nightly's 200-character reason tail
    t0, done = time.time(), None
    while time.time() - t0 < WAIT:
        time.sleep(POLL)
        if git('fetch', '-q', '--depth', '1', REPO, BRANCH).returncode: continue
        if git('cat-file', '-e', f'FETCH_HEAD:out/{rid}/done.json').returncode == 0:
            git('checkout', '-q', '-f', 'FETCH_HEAD'); done = json.load(open(os.path.join(w, 'out', rid, 'done.json'))); break
    res, dst = {}, os.path.join(HERE, 'chains', 'yahoo', D)
    if done is None:
        shutil.rmtree(tmp, ignore_errors=True)
        return {s: f'GitHub runner job did not answer within {WAIT}s' for s in syms}, None
    os.makedirs(dst, exist_ok=True)
    for s in syms:
        f = os.path.join(w, 'out', rid, 'chains', 'yahoo', D, f'{s}.json')
        if os.path.exists(f): shutil.copyfile(f, os.path.join(dst, f'{s}.json')); res[s] = None
        else: res[s] = 'no chain from the runner: ' + ' | '.join(l for l in done.get('log', '').splitlines() if s in l)[-200:]  # source: the nightly's 200-character reason tail
    shutil.rmtree(tmp, ignore_errors=True)
    return res, done


if __name__ == '__main__':
    import cli_words; cli_words.only('D SYM ...')
    a = sys.argv[1:]
    if len(a) < 2: raise SystemExit(__doc__)
    res, done = run(a[0], [x.upper() for x in a[1:]])
    if done: print('runner log:', done.get('log', '')[-1500:])  # source: the nightly log's 1500-character tail per step
    for s, e in res.items(): print(s, 'OK (GitHub runner Yahoo chain)' if e is None else f'FAILED {e}')
    sys.exit(1 if any(res.values()) or (done and done.get('rc')) else 0)
