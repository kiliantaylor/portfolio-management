"""Errors that a review or audit lists, each with a command that re-checks it (2026-12-16).

Why: the key-drivers review (rev 2, 12-15 ~06:38Z) still listed the Big-4 capex mismatch after it was fixed at 07:13Z,
because nothing re-checked a review once written, and Kilian asked why it was marked an error. Whole class: every error a
review, audit or report lists is recorded here with a re-check command; the nightly re-runs every open one and flags each
error that is already fixed (or whose check broke), and `list` re-runs the checks before it prints anything, so a fixed
error is never listed or relayed as open.

Registry: data/review_errors.json {"errors": {ID: {review, listed, error, recheck, status, checked, fixed_on, struck}}}.
Re-check command: a shell command run from valuation/, read-only, that exits 1 while the error is present and 0 once it is
fixed. Any other exit, or no exit in TIMEOUT seconds, is a broken check: flagged, never counted as fixed.
`add` runs the command first and refuses an error its own check does not reproduce (exit 0) or a check that breaks.

    python3 review_errors.py add ID --review "REVIEW (title or link)" --error "PLAIN TEXT" --recheck "CMD"
    python3 review_errors.py list [REVIEW]    re-check, then print the still-open errors and, apart, the fixed ones
    python3 review_errors.py check            re-check every open error (the nightly runs this); exit 1 if any is fixed
                                              but still unstruck, or broken
    python3 review_errors.py strike ID        the review no longer lists it (kept here: git and this file are the history)
"""
import datetime as dt
import json
import os
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import shared_json

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.environ.get('REVIEW_ERRORS_PATH') or os.path.join(HERE, 'data', 'review_errors.json')
TIMEOUT = 3600  # source: nightly.py Run.sh default step timeout, so one re-check never outlasts a nightly step


def _now():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def load(path=None):
    p = path or PATH
    return shared_json.load(p, {'errors': {}}, depth=2)


def run_check(cmd, timeout=TIMEOUT):
    """'open' (exit 1), 'fixed' (exit 0) or 'broken' (anything else), with the output's last lines."""
    try:
        r = subprocess.run(cmd, shell=True, cwd=HERE, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 'broken', f'no answer in {timeout}s'
    tail = (((r.stdout or '') + (r.stderr or '')).strip().splitlines() or [''])[-1]  # the check's last line says why
    return {0: 'fixed', 1: 'open'}.get(r.returncode, 'broken'), (tail if r.returncode in (0, 1) else f'exit {r.returncode}: {tail}')


def add(i, review, error, recheck, path=None):
    R = load(path)
    if i in R['errors']: sys.exit(f'{i}: already recorded')
    if not (review.strip() and error.strip() and recheck.strip()): sys.exit('review, error and recheck are all required')
    st, out = run_check(recheck)
    if st == 'fixed': sys.exit(f'refused: the re-check exits 0, so it does not see this error now ({out}). Fix the check, or the error is not there.')
    if st == 'broken': sys.exit(f'refused: the re-check is broken ({out})')

    def put(R):
        if i in R['errors']: sys.exit(f'{i}: already recorded')
        R['errors'][i] = dict(review=review, listed=_now(), error=error, recheck=recheck, status='open', checked=_now(),
                              fixed_on=None, struck=False)
        return R['errors'][i]
    return shared_json.update(lambda: load(path), put)


def check(path=None, review=None):
    """Re-run every unstruck error (of one review if given) and record its status. Returns {ID: entry}."""
    R = load(path)
    out = {}
    for i, e in R['errors'].items():
        if e.get('struck') or (review and e['review'] != review): continue
        st, tail = run_check(e['recheck'])
        if st == 'fixed' and e.get('status') != 'fixed': e['fixed_on'] = _now()
        if st == 'open': e['fixed_on'] = None
        e['status'], e['checked'], e['last_output'] = st, _now(), tail
        out[i] = e

    def put(F):  # into the record as it is now, so a write by another thread meanwhile is kept; a check repaired or run later meanwhile is not overwritten
        for i, e in out.items():
            f = F['errors'].get(i)
            if f and f['recheck'] == e['recheck'] and (f.get('checked') or '') <= e['checked']: f.update({k: e[k] for k in ('status', 'checked', 'fixed_on', 'last_output')})
    shared_json.update(lambda: load(path), put)
    return out


def problems(path=None):
    """Plain-English lines for the nightly: errors a review still lists that are fixed, and checks that broke."""
    P = []
    for i, e in check(path).items():
        if e['status'] == 'fixed':
            P.append(f"{e['review']}: lists \"{e['error']}\" as an error, but its re-check now passes (fixed by {e['fixed_on']}). "
                     f"Take it out of the review, then: python3 valuation/review_errors.py strike {i}")
        elif e['status'] == 'broken':
            P.append(f"{e['review']}: the re-check for \"{e['error']}\" is broken ({e['last_output'][:160]}). Repair it in "
                     f"valuation/data/review_errors.json ({i}) so the error can be confirmed or cleared")
    return P


def strike(i, path=None):
    def put(R):
        if i not in R['errors']: sys.exit(f'{i}: not recorded')
        R['errors'][i].update(struck=True, struck_on=_now())
    shared_json.update(lambda: load(path), put)


def listing(review=None, path=None):
    E = check(path, review)
    still = [f"- {e['review']}: {e['error']}" for e in E.values() if e['status'] == 'open']
    fixed = [f"- {e['review']}: {e['error']} (strike {i})" for i, e in E.items() if e['status'] == 'fixed']
    broken = [f"- {e['review']}: {e['error']} ({e['last_output'][:120]})" for e in E.values() if e['status'] == 'broken']
    txt = 'Still open:\n' + ('\n'.join(still) or '- none')
    if fixed: txt += '\nAlready fixed, do not list as errors:\n' + '\n'.join(fixed)
    if broken: txt += '\nCheck broken, status unknown, do not list as confirmed:\n' + '\n'.join(broken)
    return txt


def _opt(a, k):
    return a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else ''


if __name__ == '__main__':
    import cli_words; cli_words.only('add TEXT [--review TEXT] [--error TEXT] [--recheck TEXT]', 'list [TEXT]', 'check', 'strike TEXT')
    a = sys.argv[1:]
    if a[:1] == ['add'] and len(a) >= 2:
        print(json.dumps(add(a[1], _opt(a, '--review'), _opt(a, '--error'), _opt(a, '--recheck')), indent=1))
    elif a[:1] == ['list']: print(listing(a[1] if len(a) > 1 else None))
    elif a[:1] == ['check']:
        P = problems(); print('\n'.join(P) or 'every listed error still reproduces'); sys.exit(1 if P else 0)
    elif a[:1] == ['strike'] and len(a) == 2: strike(a[1])
    else: print(__doc__); sys.exit(1)
