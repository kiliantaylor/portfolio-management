"""shared_log.py: shared row logs in valuation/data never lose or split a row when several threads write at once (2026-12-10:
plain appends from two containers broke sec_text_fetches.jsonl lines 513 and 652-653 and unopenable_log.jsonl line 33).
Checks: concurrent writers each get a shard file and every row reads back whole; readers merge base + shards in order;
a half-written (.tmp) shard is not read; compact folds shards into the base (keeping unparseable lines, applying guards' prune)
and leaves later shards; guards.log and secfacts' registry go through it; no valuation module appends to a shared log with
open(..., 'a') any more.  python3 test_shared_log.py"""
import json, multiprocessing as mp, os, re, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import shared_log as SL

fails = 0
def check(name, ok):
    global fails
    if not ok: fails += 1; print('FAIL', name)


def writer(path, i, n):
    for k in range(n): SL.append(path, dict(w=i, k=k, pad='x' * (300 + 41 * i)))


if __name__ == '__main__':
    T = tempfile.mkdtemp(); P = f'{T}/log.jsonl'
    open(P, 'w').write(json.dumps(dict(w=-1, k=0)) + '\n' + 't; a tail left by an old broken append", "bypass": false}\n')
    ps = [mp.Process(target=writer, args=(P, i, 40)) for i in range(8)]
    [p.start() for p in ps]; [p.join() for p in ps]
    R = SL.rows(P)
    check('every concurrent row reads back whole', sorted((r['w'], r['k']) for r in R if r['w'] >= 0) == sorted((i, k) for i in range(8) for k in range(40)))
    check('base file untouched by appends', len(open(P).readlines()) == 2)
    check('base rows come first', R[0] == dict(w=-1, k=0))
    check('rows skip a line that does not parse', len(R) == 321 and len(SL.lines(P)) == 322)
    check('one shard per row', len(os.listdir(SL.shard_dir(P))) == 320)
    for w in range(8):
        ks = [r['k'] for r in R if r['w'] == w]
        check(f'writer {w} rows in time order', ks == sorted(ks))
    open(f'{SL.shard_dir(P)}/99999999T999999.999999-h-1-x.tmp', 'w').write('{"half": ')
    check('a .tmp shard is not read', len(SL.lines(P)) == 322)
    check('compact folds every shard', SL.compact(P) == 320)
    check('after compact: same lines, in the base', len(open(P).readlines()) == 322 and SL.lines(P) == open(P).readlines())
    check('after compact: no .jsonl shard left', not [f for f in os.listdir(SL.shard_dir(P)) if f.endswith('.jsonl')])
    check('unparseable line kept by compact', any(l.startswith('t; a tail') for l in open(P)))
    SL.append(P, dict(utc='2020-01-01T00:00Z', w=-2)); SL.append(P, dict(utc='2099-01-01T00:00Z', w=-3))
    SL.compact(P, keep=lambda r: r.get('utc', '9') >= '2026')
    ws = {r['w'] for r in SL.rows(P)}
    check('keep drops pruned rows only', -2 not in ws and {-3, -1, 7} <= ws)
    check('unparseable line survives the prune', any(l.startswith('t; a tail') for l in open(P)))
    try: SL.append(P, 'a\nb'); check('two-line row refused', False)
    except ValueError: pass

    import guards
    guards.LOG = f'{T}/rule_overrides.jsonl'
    guards.log('sec-tagged-fetch', 'test why', symbol='ZZZ', update='2026-12-13')
    check('guards.log writes a shard, not the base', not os.path.exists(guards.LOG) and len(SL.rows(guards.LOG)) == 1)
    check('guards.bypasses reads the shard', len(guards.bypasses('ZZZ', '2026-12-13')) == 1)
    check('guards.keep_row prunes past KEEP_DAYS', not guards.keep_row(dict(utc='2020-01-01T00:00Z')) and guards.keep_row(dict(utc='2099-01-01T00:00Z')))
    import secfacts
    check('secfacts registry is a shared log', 'shared_log.rows(FETCH_LOG)' in open(f'{HERE}/secfacts.py').read())

    LOG_NAMES = r'(LOG|rule_overrides|sec_text_fetches|unopenable_log|edgar_log|absence_log)'
    bad = []
    for f in sorted(os.listdir(HERE)):
        if not f.endswith('.py') or f.startswith('test_') or f == 'shared_log.py': continue
        src = open(os.path.join(HERE, f), encoding='utf-8', errors='replace').read()
        for m in re.finditer(r"open\(([^\n]*)\)", src):
            if re.search(LOG_NAMES, m.group(1)) and re.search(r"""['"]a\+?b?['"]""", m.group(1)): bad.append(f'{f}: {m.group(0)[:90]}')
    check('no module appends to a shared log with open(.., "a"): ' + '; '.join(bad), not bad)
    print('ok' if not fails else f'{fails} failed'); sys.exit(1 if fails else 0)
