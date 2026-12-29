"""The book is never behind the fills (RULES 32; Kilian 2026-11-30, after a sizing thread worked on a book missing five
fills: "you have the outdated book after I explicitly said to never let that happen", "don't let this happen again").

Fills entered on the Price Targets page land as fills/<id>.json on main of the settings repo
within a minute (the Sheet's checkFills trigger starts live.yml, which commits them). Until 2026-11-30 they reached
data/trades.json only at the nightly fold, so every session in between read a stale book. Now:

    trades()            every reader of the book calls this (book.load() does): it folds any fill on main that
                        trades.json lacks (same fill_intake.py checks and row format as the live job and the nightly),
                        mirrors a fill removed on the page after it was folded here, and returns trades.json's trades.
                        It raises StaleBookError ("BOOK-STALE: ...") when it cannot confirm the book is current: GitHub
                        unreachable, or a fill on the page that fill_intake rejects. No override.
    python3 book_sync.py          fold now, print {"logged", "removed", "pending", "trades_sha256"}; exit 1 on BOOK-STALE
    python3 book_sync.py --check  same, as the hook runs it

A check younger than TTL seconds on an unchanged trades.json is reused (data/book_sync.json), so a burst of scripts makes
one GitHub call. Skipped only where the book is current by construction: the live job's slice (slice.json beside
valuation/) and the page's Pyodide run, which fold the same fills themselves.
Tests: python3 test_book_sync.py"""
import base64, datetime as dt, hashlib, json, os, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
TRADES = os.path.join(HERE, 'data', 'trades.json')
STAMP = os.path.join(HERE, 'data', 'book_sync.json')
sys.path.append(HERE); import settings_repo
REPO = settings_repo.repo()
TTL = 60
TAG = 'book_sync'  # rows folded here carry folded_by = TAG; the nightly fold later finds them already in trades.json


class StaleBookError(RuntimeError):
    pass


def record():
    """trades.json as saved, with every thread's saves in and each page fill once. Raises when an edit by hand waits for an answer."""
    import shared_json
    D = shared_json.load(TRADES)
    if D.held: raise StaleBookError(f'BOOK-STALE: trades.json was edited by hand and the edit is not answered: {json.dumps(D.held)}. '
                                    f'python3 {os.path.join(HERE, "shared_json.py")} take (it was meant) or discard (an old copy) {TRADES} CODE')
    seen, out = set(), []
    for t in D['trades']:  # two machines can add the same fill at the same moment
        k = t.get('fill_id')
        if k and k in seen: continue
        seen.add(k); out.append(t)
    if len(out) != len(D['trades']): D['trades'] = out
    return D


def _sha():
    return hashlib.sha256(open(TRADES, 'rb').read()).hexdigest()


def exempt():
    return sys.platform == 'emscripten' or os.path.exists(os.path.join(os.path.dirname(HERE), 'slice.json'))


def _gh(path):
    r = subprocess.run(['gh', 'api', '-H', 'Accept: application/vnd.github+json', path], capture_output=True, text=True, timeout=30)
    if r.returncode: raise StaleBookError(f'BOOK-STALE: cannot read the page fills on GitHub ({path}): {r.stderr.strip()[-300:]}')
    return json.loads(r.stdout)


def fetch_fills():
    """{fill_id: doc} for every fill waiting on main's fills/ (the page's fills not yet folded by the nightly)."""
    try:
        listing = _gh(f'repos/{REPO}/contents/fills?ref=main')
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:
        raise StaleBookError(f'BOOK-STALE: cannot read the page fills on GitHub: {e}')
    out = {}
    for f in listing:
        if not f['name'].endswith('.json'): continue
        blob = _gh(f"repos/{REPO}/git/blobs/{f['sha']}")
        out[f['name'][:-5]] = json.loads(base64.b64decode(blob['content']))
    return out


def removed_on_page(fid):
    """True when the newest commit touching fills/<fid>.json is the live job's (a row removed on the page), not the
    nightly's 'Fold fills into trades.json' (a folded file cleared after the fold)."""
    c = _gh(f'repos/{REPO}/commits?path=fills/{fid}.json&sha=main&per_page=1')
    return bool(c) and not c[0]['commit']['message'].startswith('Fold fills into trades.json')


def fold(fills, had):
    """Fold fills into trades.json with fill_intake.py (checks and row format shared with the live job and nightly).
    had: the fill ids in trades.json before fills was read from the page. Only those can have been removed on the page: a fill that is
    in the book now and in neither was folded by another run from a newer list (2026-12-23). Returns (logged ids, removed ids)."""
    book = record(); have = {t.get('fill_id') for t in book['trades']}
    new = {k: v for k, v in fills.items() if k not in have}
    logged = []
    if new:
        with tempfile.TemporaryDirectory() as tmp:
            docs = []
            for fid, doc in sorted(new.items()):
                q = os.path.join(tmp, f'{fid}.json'); json.dump({'id': fid, 'data': {**doc, 'status': 'new', 'folded_by': TAG}}, open(q, 'w')); docs.append(q)
            r = subprocess.run([sys.executable, os.path.join(HERE, 'fill_intake.py'), *docs], capture_output=True, text=True)
            if r.returncode: raise StaleBookError(f'BOOK-STALE: fill_intake.py failed: {r.stderr[-500:]}')
            res = json.loads(r.stdout)
        if res['rejected']:
            raise StaleBookError('BOOK-STALE: fills on the page that fill_intake rejects (fix them on the page): '
                                 + ', '.join(f"{x['id']} {x['why']}" for x in res['rejected']))
        logged = res['logged']
    # mirror a page removal of a fill folded here earlier
    import shared_json; gone = {}

    def put(book):
        removed, keep, settled = [], [], False
        for t in book['trades']:
            if t.get('folded_by') == TAG and t.get('fill_id') in had and t['fill_id'] not in fills:
                k = t['fill_id']
                if k not in gone: gone[k] = removed_on_page(k)
                if gone[k]: removed.append(k); continue
                t['folded_by'] = TAG + ', kept by the nightly fold'; settled = True  # checked once, never again
            keep.append(t)
        book['trades'] = keep; return removed, settled
    removed, settled = shared_json.update(record, put)  # row by row: a fill another machine added meanwhile stays
    if logged or removed or settled:
        commit(f'book_sync: fold page fills {logged}' + (f', remove {removed} (removed on the page)' if removed else ''))
    return logged, removed


def commit(msg):
    """Commit data/trades.json alone on top of the project's HEAD (the book's history is git; Kilian 2026-11-30 'that data is
    critical'). Built in a private index and set with a compare-and-swap on HEAD, so another thread's staged work and a commit
    landing meanwhile are left alone (it retries). Never fails the sync; the nightly's data_commit commits it too."""
    try:  # 2026-12-03: valuation/safe_commit.py (private index from HEAD, this path only, compare-and-swap on HEAD with retries)
        sys.path.insert(0, HERE); import safe_commit
        r = safe_commit.commit(['valuation/data/trades.json'], msg, root=os.path.dirname(HERE))
        if not r['ok']: print(f"book_sync: trades.json commit refused: {r['problems']}", file=sys.stderr)
    except Exception as e:
        print(f'book_sync: trades.json commit skipped: {e!r}', file=sys.stderr)


def sync(force=False):
    """Make trades.json current with the page's fills. Returns a report dict; raises StaleBookError."""
    try: st = json.load(open(STAMP))
    except (OSError, ValueError): st = {}
    if not force and st.get('trades_sha256') == _sha() and time.time() - st.get('checked_ts', 0) < TTL:
        return {'logged': [], 'removed': [], 'pending': [], 'trades_sha256': st['trades_sha256'], 'cached': True}
    had = {t.get('fill_id') for t in record()['trades']}  # before the page is read: see fold
    fills = fetch_fills()
    logged, removed = fold(fills, had)
    have = {t.get('fill_id') for t in record()['trades']}
    pending = sorted(set(fills) - have)
    if pending: raise StaleBookError(f'BOOK-STALE: page fills still missing from trades.json after the fold: {pending}')
    sha = _sha()
    tmp = STAMP + '.tmp'
    json.dump({'checked_at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'checked_ts': time.time(),
               'trades_sha256': sha, 'page_fills': sorted(fills), 'logged': logged, 'removed': removed}, open(tmp, 'w'), indent=1)
    os.replace(tmp, STAMP)
    return {'logged': logged, 'removed': removed, 'pending': [], 'trades_sha256': sha, 'cached': False}


_DONE = False


def trades():
    """trades.json's trades, current with every fill on the page. Raises StaleBookError."""
    global _DONE
    if not _DONE and not exempt():
        sync(); _DONE = True
        try:  # 2026-12-01: install the project pre-commit hook on this machine (routines/git_hooks.py; .git/hooks can't hold it)
            sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'routines')); import git_hooks; git_hooks.ensure()
        except Exception: pass
    return record()['trades']


def trades_doc():
    """The whole trades.json dict (for readers that keep its other keys), current as trades()."""
    trades(); return dict(record())


if __name__ == '__main__':
    import cli_words; cli_words.only('', '--check')
    try:
        print(json.dumps(sync(force='--check' not in sys.argv)))
    except StaleBookError as e:
        print(str(e), file=sys.stderr); sys.exit(1)
