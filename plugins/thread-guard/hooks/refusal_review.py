#!/usr/bin/env python3
"""Every refusal any session hits is judged the same day, without anyone asking (Kilian 2026-12-17: "these are false
positives i already told you to handle these without me asking").

Before this, a refusal was judged only when a pull request changed its check, so sessions reworded around wrongful refusals
and the false block stayed until Kilian saw a stilted post. This step, run every two hours by a scheduled task in the thread
that owns the checks, takes every refused attempt in the shared record (SHARED/refusals/<UTC day>/*.jsonl, all sessions):
  - attempts the replay can re-run (posts, hand-offs, commands) are replayed through the checks as they are now; one the
    current code lets through needs no verdict (already fixed); one it still refuses is an item, keyed exactly as the merge
    gate keys it (check, attempt, check code version), so a verdict here also counts at the gate and the reverse;
  - every other refusal (the turn-level nudges, card, commit and plugin checks) is an item keyed the same way on the
    refusing module, so it is judged too and drops out once that module's code changes.
Items with no verdict in the ledger go to an independent reviewer as a batch (the gate's format); its verdicts are read
from its own record. Every wrongful item still refused is handed to the coordinator for a fix thread, once.

    python3 refusal_review.py batch [--since ISO]   # write the unjudged items as a batch; prints JSON
    python3 refusal_review.py record                # take reviewer verdicts from this container's session records
    python3 refusal_review.py open [--since ISO]    # wrongful items still refused and not yet handed on; prints JSON
    python3 refusal_review.py handed KEY ...        # mark items as handed to a fix thread
Default window: the last 26 hours.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_refusal_review.py
"""
import datetime as dt, glob, json, os, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass  # a copy of this one file alone (tests)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import replay_verdicts as RV

REFUSED = re.compile(r'^refused by ([\w-]+)\.py:\s*', re.S)
BY_MODULE = {v: k for k, v in RV.MODULES.items()}


def _shared(): return os.environ.get('THREAD_GUARD_SHARED', RV.ROOT)


def _handed_path(): return os.path.join(_shared(), 'refusal_review', 'handed.json')


def _last_open_path(): return os.path.join(_shared(), 'refusal_review', 'last_open.json')


# 12-17 (5:14 PM ET review re-listed 25 fixed refusals): a refusal the replay cannot re-run is keyed on its check's code, so
# any later change to that code gave every fixed one a new key, and the reviewer, who judges the attempt against the rule,
# called it wrongful again. An attempt already handed to a fix thread (by its attempt id, any check version) is re-run on
# its refusing hook, and drops out if that passes now. Attempts never handed on still go to the reviewer.
def passes_now(mod, tool, inp):
    """Whether the refusing hook module lets this attempt through now (run as a hook, in a scratch log and shared folder).
    A module that is not a runnable hook, crashes or times out counts as still refusing."""
    f = os.path.join(HERE, (mod or '') + '.py')
    if not re.fullmatch(r'\w+', mod or '') or not os.path.exists(f): return False
    with tempfile.TemporaryDirectory(prefix='review-rerun-') as tmp:
        env = dict(os.environ, THREAD_GUARD_LOG_DIR=tmp, THREAD_GUARD_SHARED=tmp, THREAD_GUARD_GATE='1')
        ev = {'hook_event_name': 'PreToolUse', 'tool_name': tool, 'tool_input': inp, 'session_id': 'review', 'transcript_path': ''}
        try:
            r = subprocess.run([sys.executable, f], input=json.dumps(ev), capture_output=True, text=True, env=env, timeout=60, cwd=HERE)
        except subprocess.TimeoutExpired:
            return False
    return r.returncode == 0 and '"deny"' not in r.stdout and '"block"' not in r.stdout


def _since(a):
    if '--since' in a: return a[a.index('--since') + 1]
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=26)).strftime('%Y-%m-%dT%H:%M:%SZ')


def files(since, shared=None):
    import replay
    day = replay.when(since).strftime('%Y-%m-%d')
    d = os.path.join(shared or _shared(), 'refusals')
    return sorted(p for p in glob.glob(os.path.join(d, '*', '*.jsonl'))
                  if os.path.basename(os.path.dirname(p)) >= day and not os.path.basename(p).startswith('test'))


def _canon(tool, inp): return json.dumps([tool, inp], sort_keys=True)


def raw_refusals(paths, since):
    """[{tool, input, text, check, why, at}] for each refused attempt in the shared record at or after since."""
    import replay
    lo = replay.when(since)
    out = []
    for p in paths:
        uses = {}
        for d in replay._lines(p):
            for b in (d.get('message') or {}).get('content') or []:
                if not isinstance(b, dict): continue
                if b.get('type') == 'tool_use': uses[b.get('id')] = b
                elif b.get('type') == 'tool_result' and b.get('is_error'):
                    u = uses.get(b.get('tool_use_id'))
                    t = b.get('content') if isinstance(b.get('content'), str) else json.dumps(b.get('content'))
                    m = REFUSED.match(t or '')
                    if not u or not m: continue
                    at = replay.when(d.get('timestamp') or '')
                    if at and lo and at < lo: continue
                    mod = m.group(1)
                    check = BY_MODULE.get(mod, mod)
                    inp = u.get('input') or {}
                    out.append(dict(tool=u.get('name') or '?', input=inp, text=json.dumps(inp)[:4000], check=check,
                                    why={check: t[m.end():][:1500]}, at=d.get('timestamp') or '', src=p, mod=mod))
    return out


def replay_rows(paths, since):
    """The replay's rows for the refused attempts, judged by the checks as they are now."""
    if not paths: return []
    with tempfile.TemporaryDirectory(prefix='gate-review-') as tmp:
        for s in ('logs', 'shared'): os.makedirs(os.path.join(tmp, s))
        env = dict(os.environ, THREAD_GUARD_LOG_DIR=os.path.join(tmp, 'logs'), THREAD_GUARD_SHARED=os.path.join(tmp, 'shared'),
                   THREAD_GUARD_GATE='1')
        env.pop('PYTHONPATH', None)
        out = os.path.join(tmp, 'rows.json')
        r = subprocess.run([sys.executable, os.path.join(HERE, 'replay.py'), *paths, '--json', out, '--since', since],
                           cwd=HERE, capture_output=True, text=True, timeout=900, env=env)
        if r.returncode: raise RuntimeError('replay failed: ' + (r.stderr or r.stdout).strip()[-300:])
        return json.load(open(out))


def covered(check, tool, why=''):
    """Whether the replay re-runs this check on this kind of attempt (replay.verdicts; the figure check needs the session's
    history, which the shared record does not keep, and the gate's merge refusal is not re-run)."""
    import replay as RP
    if check == 'wording': return tool in RP.POSTS
    if check in ('weak-spot', 'relay-choices'): return True
    if check in ('rule', 'kilian-log'): return tool == 'Bash'
    if check == 'check-change': return tool == 'Bash' and why.startswith('ALLOW-TESTS')
    if check == 'found-work': return tool in RP.HANDOFFS
    return False


def items(since, shared=None):
    """[(key, check, row)] for every refusal in the window that the current code still makes."""
    paths = files(since, shared)
    rows = replay_rows(paths, since)
    found = RV.refusals(rows, HERE)
    seen = {_canon(r['tool'], r.get('input')) for r in rows}
    fixed = set(handed()['attempts'])
    vers = {}
    for r in raw_refusals(paths, since):
        c = r['check']
        if covered(c, r['tool'], r['why'][c]) and _canon(r['tool'], r['input']) in seen:
            continue   # the replay re-ran this check on it: refused now (above) or already fixed
        if c not in vers: vers[c] = RV.check_version(c, HERE)
        if attempt_id(c, r) in fixed and passes_now(r.get('mod') or c, r['tool'], r['input']):
            continue   # handed to a fix thread under older code, and the refusing hook lets it through now
        found.append((RV.item_key(c, r['tool'], r['input'], vers[c]), c, r))
    uniq = {}
    for k, c, r in found: uniq.setdefault(k, (k, c, r))
    return list(uniq.values())


def handed():
    """{'keys': set, 'attempts': {attempt id: UTC time handed}} (an old file is a plain list of keys)."""
    try: d = json.load(open(_handed_path()))
    except (OSError, ValueError): d = {}
    if isinstance(d, list): d = {'keys': d}
    return {'keys': set(d.get('keys') or []), 'attempts': dict(d.get('attempts') or {})}


def attempt_id(check, row):
    """The attempt without the check's code version: the same refused post, judged again after its check changed, is the
    same work for a fix thread, so it is handed on once a day, not once per check version."""
    return RV.item_key(check, row['tool'], row.get('input') or row.get('text'), '')


def main(a):
    cmd = a[0] if a else 'batch'
    shared = _shared()
    ledger = os.path.join(shared, 'replay_verdicts.jsonl')
    pending = os.path.join(shared, 'replay_review')
    if cmd == 'record':
        logs = sorted(glob.glob(os.path.join(os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log'), '*.jsonl')))
        known = RV.ledger(ledger)
        fresh = {k: v for k, v in RV.reviewed(logs, pending).items() if known.get(k) != v}
        RV.record(fresh, ledger)
        print(json.dumps({'recorded': len(fresh), 'wrongful': sorted(k for k, v in fresh.items() if v == 'wrongful')}))
        return
    if cmd == 'handed':
        h = handed()
        try: last = {x['key']: x['attempt_id'] for x in json.load(open(_last_open_path()))['open']}
        except (OSError, ValueError, KeyError): last = {}
        now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        h['keys'] |= set(a[1:])
        h['attempts'].update({last[k]: now for k in a[1:] if k in last})
        os.makedirs(os.path.dirname(_handed_path()), exist_ok=True)
        json.dump({'keys': sorted(h['keys']), 'attempts': h['attempts']}, open(_handed_path(), 'w'))
        print(json.dumps({'handed': len(h['keys'])}))
        return
    since = _since(a)
    found = items(since, shared)
    known = RV.ledger(ledger)
    if cmd == 'batch':
        todo = [x for x in found if x[0] not in known]
        if not todo:
            print(json.dumps({'batch': None, 'refusals': len(found)})); return
        b, p = RV.write_batch(todo, pending)
        print(json.dumps({'batch': b, 'path': p, 'verdicts_file': p[:-5] + '.verdicts.txt', 'items': len(todo), 'refusals': len(found)}))
    elif cmd == 'open':
        h = handed()
        day = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=24)).strftime('%Y-%m-%dT%H:%M:%SZ')
        recent = {i for i, t in h['attempts'].items() if t >= day}
        wrong = [{'key': k, 'attempt_id': attempt_id(c, r), 'check': c, 'tool': r['tool'].split('__')[-1],
                  'attempt': (r.get('text') or '')[:600], 'refusal': str((r.get('why') or {}).get(c))[:400]}
                 for k, c, r in found if known.get(k) == 'wrongful' and k not in h['keys']]
        wrong = [x for x in wrong if x['attempt_id'] not in recent]   # a fix thread has it (handed in the last 24 hours)
        os.makedirs(os.path.dirname(_last_open_path()), exist_ok=True)
        json.dump({'open': wrong}, open(_last_open_path(), 'w'))
        print(json.dumps({'open': wrong}, indent=1))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
