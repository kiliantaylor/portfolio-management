"""publish_pt.py: a publish cut off at any step leaves the page that is up and its live inputs matching, and a rerun finishes it.
A scratch project and a local stand-in for GitHub; no network, nothing published. python3 test_publish_pt.py"""
import json, os, shutil, signal, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
T = tempfile.mkdtemp(); V = f'{T}/root/valuation'; HUB = f'{T}/hub.git'; D = '2026-12-23'
sh = lambda c, **k: subprocess.run(c, shell=True, check=True, capture_output=True, text=True, **k).stdout.strip()
G = 'git -c user.name=t -c user.email=t@t'
# scratch saves only, in a temp folder: the machine's commit signer can't read a trial run's temp files
os.environ.update(GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='commit.gpgsign', GIT_CONFIG_VALUE_0='false')
page = lambda g: ("<html>document.getElementById('live0')" + '<script id="data" type="application/json">' + json.dumps(dict(as_of=D, generated=g, live=None)) + '</script></html>')
key = lambda g: f'{D}|{g}|None'


def put(p, t):
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(t if isinstance(t, str) else json.dumps(t))


for f in ('publish_pt', 'publish_check', 'inpage_stage', 'runlock', 'cli_words', 'settings_repo'): os.makedirs(V, exist_ok=True); shutil.copy(f'{HERE}/{f}.py', V)
put(f'{V}/rules_check.py', 'def size_flags(D): return []\nif __name__ == "__main__": print("{}")\n')
put(f'{V}/step_check.py', 'def unread_live(D): return []\n')  # reads the live sets; publish_check's use of it is tested in test_publish_check.py
GATE = lambda held, ok=None, known=True: put(f'{V}/sizing_gate.py', f'def verdict(D): return dict(held={held}, known={known}, okay={ok!r}, open=dict(a="x", b="y"))\ndef refusal(D, v=None): return "HELD: x; y" if v["held"] else None\ndef used(D): open({V!r} + "/used", "a").write(D)\n')
GATE(False)
put(f'{V}/guards.py', 'import os\ndef session_open(now=None): return bool(os.environ.get("OPEN"))\n')
put(f'{V}/data/trades.json', dict(trades=[])); put(f'{V}/inpage/runtime/r.txt', 'r'); put(f'{V}/report.html', page('g1'))
# the stand-in: live/nightly.sh as it is in the settings repo when it is at hand, else its push step in short
M = f'{T}/m'
put(f'{M}/live/nightly.sh', '''set -euo pipefail
W=$(mktemp -d); git clone -q --depth 1 "$REPO" "$W/main"; git clone -q --depth 1 -b live-data "$REPO" "$W/slice"
python3 - "$W/slice" "$ROOT" <<'P'
import glob, json, os, re, shutil, sys
o, r = sys.argv[1:]; d = json.loads(re.search(r'json">(.*?)</script>', open(r + '/valuation/report.html').read()).group(1))
os.makedirs(o + '/valuation/data', exist_ok=True)
for p in glob.glob(r + '/valuation/data/*.json') + glob.glob((os.environ.get('SLICE_STAMPS') or '/none') + '/*.json'): shutil.copy(p, o + '/valuation/data/')
json.dump(dict(base=f"{d['as_of']}|{d['generated']}|{d['live']}", date=d['as_of']), open(o + '/slice.json', 'w'))
b = r + '/valuation/inpage/bundle.json'; json.dump(dict(id=d['generated'], chunks=[]), open(b, 'w'))
P
cd "$W/slice"; git add -A; git -c user.name=t -c user.email=t@t commit -qm "live inputs"; git push -q "$REPO" HEAD:live-data
''')
put(f'{M}/live/verify.py', 'print(\'{"live_verify": "ok"}\')\n')
sh(f'git init -q --bare {HUB}; cd {M}; git init -q; git checkout -q -b main; git add -A; {G} commit -qm m; git push -q {HUB} main; git -C {HUB} symbolic-ref HEAD refs/heads/main')
put(f'{T}/s/slice.json', dict(base=key('g0'), date=D)); sh(f'cd {T}/s; git init -q; git checkout -q -b live-data; git add -A; {G} commit -qm s; git push -q {HUB} live-data')
put(f'{V}/data/published_page.json', dict(key=key('g0')))
RUN = f'''import sys, os, signal; sys.path.insert(0, {V!r}); sys.argv = ["p"]
import publish_pt as p, publish_check as c, runlock as r
c.REPO = "file://{HUB}"; r.SETTLE = r.CONFIRM = 0; r.POLL = .05
def cut(sig): os.kill(os.getpid(), sig); import time; time.sleep(5)
def after(mod, name, sig):
    f = getattr(mod, name)
    def g(*a, **k): x = f(*a, **k); cut(sig); return x
    setattr(mod, name, g)
def before(mod, name, sig): setattr(mod, name, lambda *a, **k: cut(sig))
'''


def run(code, **env):
    return subprocess.run([sys.executable, '-c', RUN + code], capture_output=True, text=True, env={**os.environ, **env}, timeout=90, cwd=T)


hub = lambda b='live-data': json.loads(sh(f'git -C {HUB} show {b}:slice.json'))['base']
stamp = lambda: json.load(open(f'{V}/data/published_page.json'))['key']
hub_stamp = lambda: json.loads(sh(f'git -C {HUB} show live-data:valuation/data/published_page.json'))['key']
locks = lambda: os.listdir(f'{V}/data/locks')
prep = lambda dest, x='': f'{x}\np.prepare({D!r}, {T + "/" + dest!r}, "why")\n'

# 1. cut before the upload, at every step, politely and outright: the old page keeps its inputs, the rerun is not held up and finishes
n = 0
for step in ('after(c, "check", S)', 'after(c, "stamp_published", S)', 'before(c, "stage_live", S)', 'after(c, "stage_live", S)', 'after(p.inpage_stage, "stage", S)', 'before(r, "hand_off", S)'):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        dest = f'd{n}'; n += 1
        x = run(prep(dest, step.replace('S', str(int(sig))))); assert x.returncode in (143, -9), (step, sig, x.stdout, x.stderr)
        assert hub() == stamp() == key('g0'), (step, sig, hub(), stamp())
        if sig == signal.SIGTERM: assert locks() == [], (step, x.stderr)
        t = time.time(); x = run(prep(dest)); assert x.returncode == 0 and hub() == stamp() == key('g0'), (step, x.stdout, x.stderr)
        assert ('picking up where' in x.stderr) == (step in ('after(c, "stage_live", S)', 'after(p.inpage_stage, "stage", S)', 'before(r, "hand_off", S)') and (step, sig) != ('after(c, "stage_live", S)', sig)), (step, sig, x.stderr)
        x = run(f'r.release({json.load(open(f"{T}/{dest}/publish_pt.json"))["token"]!r})')
# 2. prepared, waiting for the upload: someone else is told so at once, and nothing online has changed
x = run(prep('a')); assert x.returncode == 0 and len(locks()) == 1, x.stderr
x = run(prep('b')); assert x.returncode == 3 and 'WAITING for the lock' in x.stdout and 'waits for its thread to upload it' in x.stdout and '--wait' in x.stdout, x.stdout + x.stderr
# looking at the page is not a publish (what pushed the new inputs on 12-23 at 7:16 PM ET)
x = run(f'c.page_key({V + "/report.html"!r}); c.push_live()'); assert x.returncode == 1 and 'nothing is broken' in x.stderr and hub() == stamp() == key('g0'), x.stderr
x = run('import json; c.live_check(c.published_key())'); assert 'unfinished_publish' in x.stdout and '"live_check": "ok"' in x.stdout, x.stdout + x.stderr
# 3. the page is up: --done cut at every step, then run again
for step in ('after(c, "slice_base", 9)', 'before(c, "_onto", 9)', 'after(c, "finish_live", 9)', 'before(r, "release", 9)'):
    x = run(f'{step}\np.done({T + "/a"!r})'); assert x.returncode == -9, x.stderr
    assert stamp() == key('g1')
x = run(f'p.done({T + "/a"!r})'); assert x.returncode == 0 and hub() == stamp() == hub_stamp() == key('g1') and locks() == [], x.stdout + x.stderr
assert not os.path.exists(f'{V}/data/publish_pending.json')
# 4. the after-publish check, which has read the uploaded file's key, moves the inputs itself; --done then only closes
put(f'{V}/report.html', page('g2')); x = run(prep('c')); assert x.returncode == 0, x.stderr
x = run(f'c.page_key({T + "/c/price_targets.html"!r}); c.push_live()'); assert x.returncode == 0 and hub() == stamp() == key('g2'), x.stdout + x.stderr
x = run(f'p.done({T + "/c"!r})'); assert x.returncode == 0 and 'already there' in x.stdout, x.stdout + x.stderr
# 5. live-data folded into one commit meanwhile (live.yml): moved; new research pushed meanwhile: rebuilt on top, not dropped
fold = f'rm -rf {T}/w; git clone -q -b live-data {HUB} {T}/w; cd {T}/w; git checkout -q --orphan x; {G} commit -qm fold; git push -qf {HUB} HEAD:live-data'
put(f'{V}/report.html', page('g3')); assert run(prep('e')).returncode == 0; sh(fold); x = run(f'p.done({T + "/e"!r})'); assert '"moved"' in x.stdout and hub() == key('g3'), x.stdout + x.stderr
put(f'{V}/report.html', page('g4')); assert run(prep('f')).returncode == 0
sh(f'rm -rf {T}/w; git clone -q -b live-data {HUB} {T}/w; cd {T}/w; echo r > research; git add -A; {G} commit -qm r; git push -q {HUB} HEAD:live-data')
x = run(f'p.done({T + "/f"!r})'); assert 'rebuilt' in x.stdout and hub() == key('g4') and sh(f'git -C {HUB} show live-data:research') == 'r', x.stdout + x.stderr
# the same while more sizing work has opened (Kilian 2026-12-24): only the inputs that passed go up with their page, not today's files; what live-data had taken stays
put(f'{V}/report.html', page('g4b')); put(f'{V}/data/size.json', 'passed'); assert run(prep('f2')).returncode == 0
sh(f'git clone -q -b live-data {HUB} {T}/added; cd {T}/added; echo r > later; echo hold > valuation/data/tape_hold.json')
put(f'{T}/added/slice.json', dict(json.load(open(f'{T}/added/slice.json')), research=dict(AAA='R')))
sh(f'cd {T}/added; git add -A; {G} commit -qm r; git push -q {HUB} HEAD:live-data')
put(f'{V}/data/size.json', 'new'); put(f'{V}/report.html', page('g4c')); show = lambda f: sh(f'git -C {HUB} show live-data:{f}')
GATE(True, known=False); x = run(f'p.done({T + "/f2"!r})'); assert x.returncode == 1 and 'again; until then' in x.stderr and stamp() == key('g4') and show('later') == 'r', x.stdout + x.stderr   # nobody has looked: nothing is overwritten
GATE(True); x = run(f'p.done({T + "/f2"!r})'); GATE(False)   # also when the open work has rebuilt report.html since
assert x.returncode == 0 and 'had taken since' in x.stdout and hub() == stamp() == key('g4b') and show('valuation/data/size.json') == 'passed' and show('valuation/data/tape_hold.json') == 'hold' and show('later') == 'r' and json.loads(show('slice.json'))['research'] == dict(AAA='R'), x.stdout + x.stderr
# a later page is up: an old --done changes nothing. One only prepared later doesn't stop the page that did go up
rel = lambda d: run(f'r.release({json.load(open(f"{T}/{d}/publish_pt.json"))["token"]!r})')
put(f'{V}/report.html', page('h1')); assert run(prep('o')).returncode == 0; rel('o'); time.sleep(1.1)
put(f'{V}/report.html', page('h2')); assert run(prep('n')).returncode == 0; rel('n')
x = run(f'p.done({T + "/o"!r})'); assert x.returncode == 0 and hub() == stamp() == key('h1') and os.path.exists(f'{V}/data/publish_pending.json'), x.stdout + x.stderr
x = run(f'p.done({T + "/n"!r})'); assert x.returncode == 0 and hub() == stamp() == key('h2'), x.stdout + x.stderr
x = run(f'p.done({T + "/o"!r})'); assert x.returncode == 1 and 'already up' in x.stderr and hub() == stamp() == key('h2'), x.stderr
# a token that may not write workflow files: the inputs still go up, without the trigger file
hook = f'{HUB}/hooks/pre-receive'; put(hook, '#!/bin/sh\nread a b c; if git ls-tree -r $b --name-only | grep -q ^.github; then echo "refusing to allow workflow"; exit 1; fi\n'); os.chmod(hook, 0o755)
put(f'{V}/report.html', page('h3')); assert run(prep('w')).returncode == 0
sh(f'cd {T}/w/live_next.git; G="{G}"; b=$(echo x | git hash-object -w --stdin); s=$(printf "100644 blob $b\\ty.yml\\n" | git mktree); t=$( (git ls-tree live-data; printf "040000 tree $s\\t.github\\n") | git mktree); c=$($G commit-tree $t -p refs/was/live-data -m x); git update-ref refs/heads/live-data $c')
x = run(f'p.done({T + "/w"!r})'); assert x.returncode == 0 and 'without the on-slice trigger' in x.stderr and hub() == key('h3') and '.github' not in sh(f'git -C {HUB} ls-tree live-data --name-only'), x.stdout + x.stderr
x = run(f'c.start_next = lambda: print("started") or True\nc.offer_next({T + "/w"!r})'); assert 'started' in x.stdout and x.returncode == 0, x.stderr
x = run(f'c.start_next = lambda: False\nc.offer_next({T + "/w"!r})'); assert x.returncode == 1 and 'can\'t be priced' in x.stderr, x.stderr  # said at once, no 7-minute wait
os.remove(hook)
# 6. market hours: the new page is priced on a branch of its own; the old page's inputs stay until --done; no price, no publish
put(f'{V}/report.html', page('g5'))
fake = f'''
def patch(want, since, branch=None, wait_s=0, max_s=0): assert since; print('asked', max_s); assert branch == "live-out-next" and c.slice_base(branch="live-next") == want and c.slice_base() == {key("h3")!r}; return PATCH
c.fetch_live_patch = patch'''
x = run(prep('h', fake.replace('return PATCH', 'cut(9)')), OPEN='1'); assert x.returncode == -9  # cut while it waits, before it has said so: the next call still says it
x = run(prep('h', 'c.offer_next = None\n' + fake.replace('PATCH', 'None')), OPEN='1'); assert x.returncode == 3 and 'asked 120' in x.stdout and 'tell Kilian now' in x.stdout and hub() == stamp() == key('h3') and len(locks()) == 1, x.stdout + x.stderr
x = run(prep('h', 'c.offer_next = None\n' + fake.replace('PATCH', 'None')), OPEN='1'); assert x.returncode == 1 and 'asked 0' in x.stdout and 'keeps its live prices' in x.stderr and hub() == stamp() == key('h3') and locks() == [], x.stderr
# someone else's ticket shows up only after the first look: said at once too, and no ticket of ours stays
late = f'''
real = r.take
def take(*a, **k): json = __import__("json"); json.dump(dict(token="z", run="other", t=1.0, pid=1, pid_start=1, machine="x", hb=__import__("time").time(), stale_s=10800), open({V!r} + "/data/locks/000000000000001-z.json", "w")); return real(*a, **k)
r.take = take'''
os.makedirs(f'{V}/data/locks', exist_ok=True); x = run(prep('z', late)); assert x.returncode == 3 and '"other"' in x.stdout and '--wait' in x.stdout and 'still waiting' not in x.stdout and len(locks()) == 1, x.stdout + x.stderr
os.remove(f'{V}/data/locks/000000000000001-z.json')
x = run(prep('h', fake.replace('PATCH', f'dict(base={key("g5")!r}, version="v", quotes_as_of="q")')), OPEN='1'); assert x.returncode == 0 and 'picking up' in x.stderr and hub() == stamp() == key('h3'), x.stderr
x = run(f'p.done({T + "/h"!r})', OPEN='1'); assert x.returncode == 0 and hub() == stamp() == key('g5') and json.load(open(f'{V}/data/published_page.json'))['live_patch']['version'] == 'v', x.stdout + x.stderr
# 7. several pieces of sizing work open (Kilian 2026-12-24): refused before anything is built, no lock left; with his okay it goes, and the okay is spent
put(f'{V}/report.html', page('g6')); GATE(True); x = run(prep('s')); assert x.returncode == 1 and 'HELD: x; y' in x.stderr and hub() == stamp() == key('g5') and locks() == [] and not os.path.exists(f'{T}/s/live_next.git'), x.stderr
spent = lambda: open(f'{V}/used').read().count(D); before = spent()
GATE(False, 'ask-1'); x = run(prep('s')); assert x.returncode == 0 and json.load(open(f'{T}/s/publish_pt.json'))['sizing']['okay'] == 'ask-1', x.stderr
x = run(f'c.page_key({T + "/s/price_targets.html"!r}); c.push_live()'); assert x.returncode == 0 and spent() == before + 1, x.stderr   # the after-publish check finished it: spent already, --done or not
x = run(f'p.done({T + "/s"!r})'); assert x.returncode == 0 and hub() == stamp() == key('g6') and spent() == before + 2, x.stdout + x.stderr
shutil.rmtree(T); print('test_publish_pt ok')
