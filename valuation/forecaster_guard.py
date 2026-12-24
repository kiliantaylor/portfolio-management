"""RULES 21: never rerun a forecaster without Kilian's yes, or edit a forecaster's figures.

A forecaster's output is runs/D/SYM/agent_N.json (and round1/agent_N.json in a revision round). Two things count as a rerun
or an edit, and both are refused unless Kilian approved that round:
  EDIT    an update round (runs/D/SYM/update.json) holds an agent_N.json that is not identical (parsed JSON) to the same
          file in its base round, or one its base does not have. name_update.py start copies them unchanged; any change
          after that is an edit of the forecaster's figures, sources included.
  RERUN   a research round (no update.json) with forecaster files for a name that already has research in an earlier
          round (a supervisor.json under an earlier runs/D0/SYM/). A name's first full run is not a rerun.
APPROVAL is Kilian's card answer, recorded per round in data/forecaster_rerun_ok.json:
          {"D/SYM": {"card": "cmsg_...", "option": "<label he tapped>", "decided_utc": "..."}}
          The thread-guard plugin hook forecaster_check.py refuses a write to that file unless the card was posted in the
          same thread, names the ticker and a forecaster rerun, and Kilian tapped the recorded option.

Where it is enforced (no override):
  prep_briefs.py and revise_briefs.py  refuse to write forecaster briefs for a rerun (refuse_briefs)
  name_update.py gate/finish/fix, combine.py --research  refuse a round that fails check() (refuse)
  routines/precommit.py   refuses a commit that adds or changes an agent_N.json failing check()
  routines/nightly_audit.py  fails on any round at or after ROLLOUT that fails check() (scan)
  thread-guard plugin hooks/forecaster_check.py  refuses the write, the brief build or the forecaster agent launch
Rounds before ROLLOUT were made before this check and are not re-judged.

  python3 forecaster_guard.py                 scan: one JSON line {ok, problems}; exit 1 unless ok
  python3 forecaster_guard.py check D SYM     one round
Tests: python3 test_forecaster_guard.py
"""
import glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.path.join(HERE, 'runs')
APPROVALS = os.path.join(HERE, 'data', 'forecaster_rerun_ok.json')
ROLLOUT = '2026-12-01'  # rounds dated before this were made before the check and are not judged
AGENT = re.compile(r'^agent_\d+\.json$')
NEED = ('card', 'option', 'decided_utc')


def approvals(path=None):
    try: d = json.load(open(path or APPROVALS))
    except (OSError, ValueError): return {}
    return {k: v for k, v in (d or {}).items() if isinstance(v, dict) and all(str(v.get(x) or '').strip() for x in NEED)
            and str(v['card']).startswith('cmsg_')}


def approved(d, s, path=None): return f'{d}/{s.upper()}' in approvals(path)


def _load(d, s, name, runs):
    p = os.path.join(runs, d, s, name)
    if os.path.exists(p):
        try: return json.load(open(p))
        except ValueError: return {'__unreadable__': p}
    if runs != RUNS: return None
    try:
        import runs_store
        return runs_store.load_json(d, s, name)
    except Exception: return None


def agent_files(d, s, runs=None):
    rd = os.path.join(runs or RUNS, d, s)
    out = [f for f in sorted(os.listdir(rd)) if AGENT.match(f)] if os.path.isdir(rd) else []
    r1 = os.path.join(rd, 'round1')
    return out + ([f'round1/{f}' for f in sorted(os.listdir(r1)) if AGENT.match(f)] if os.path.isdir(r1) else [])


def earlier_research(d, s, runs=None):
    return sorted(f.split(os.sep)[-3] for f in glob.glob(os.path.join(runs or RUNS, '*', s, 'supervisor.json'))
                  if f.split(os.sep)[-3] < d)


def check(d, s, runs=None, approvals_path=None):
    """Problems of one round: [] when it holds no rerun or edit, or Kilian approved it."""
    runs = runs or RUNS; s = s.upper()
    if d < ROLLOUT: return []
    files = agent_files(d, s, runs)
    if not files or approved(d, s, approvals_path): return []
    up = os.path.join(runs, d, s, 'update.json')
    if os.path.exists(up):
        try: base = json.load(open(up)).get('base')
        except ValueError: base = None
        if not base: return [f'{d}/{s}: update.json names no base round, so its forecaster files cannot be checked against it']
        P = []
        for f in files:
            if f.startswith('round1/'):
                P.append(f'{d}/{s}/{f}: a revision round inside an update round is a forecaster rerun'); continue
            old, new = _load(base, s, f, runs), _load(d, s, f, runs)
            if old is None: P.append(f'{d}/{s}/{f}: base round {base} has no {f}, so this is a new forecaster run')
            elif new != old: P.append(f'{d}/{s}/{f}: differs from base round {base} (a forecaster rerun or an edit of its figures)')
        return P
    prev = earlier_research(d, s, runs)
    if prev: return [f'{d}/{s}: forecaster files in a research round, but {s} already has research ({prev[-1]}): a forecaster rerun']
    return []


def refusal(d, s, **kw):
    P = check(d, s, **kw)
    if not P: return None
    return ('RULES 21 (no forecaster rerun or figure edit without Kilian\'s yes): ' + '; '.join(P) +
            f'. Restore the files from the base round, or card Kilian on rerunning {s.upper()}\'s forecasters for round {d}; '
            f'his tap is recorded in valuation/data/forecaster_rerun_ok.json under "{d}/{s.upper()}". No override.')


def refuse(d, s, **kw):
    r = refusal(d, s, **kw)
    if r: sys.exit(r)


def brief_refusal(d, s, runs=None, approvals_path=None):
    """Forecaster briefs for a name with earlier research (or into an update round) are a rerun unless approved."""
    s = s.upper(); runs = runs or RUNS
    if approved(d, s, approvals_path): return None
    upd = os.path.exists(os.path.join(runs, d, s, 'update.json'))
    prev = earlier_research(d, s, runs)
    if not upd and not prev: return None
    why = 'an update round' if upd else f'{s} already has research ({prev[-1]})'
    return (f'RULES 21 (no forecaster rerun without Kilian\'s yes): forecaster briefs for {d}/{s} would start a rerun ({why}). '
            f'Card Kilian first; his tap is recorded in valuation/data/forecaster_rerun_ok.json under "{d}/{s}". No override.')


def refuse_briefs(d, s, **kw):
    r = brief_refusal(d, s, **kw)
    if r: sys.exit(r)


def scan(runs=None, approvals_path=None):
    runs = runs or RUNS
    problems = []
    for rd in sorted(glob.glob(os.path.join(runs, '*', '*'))):
        d, s = rd.split(os.sep)[-2:]
        if not re.match(r'\d{4}-\d{2}-\d{2}$', d) or d < ROLLOUT or not os.path.isdir(rd): continue
        if not any(AGENT.match(f) for f in os.listdir(rd)) and not os.path.isdir(os.path.join(rd, 'round1')): continue
        problems += check(d, s, runs, approvals_path)
    return dict(ok=not problems, problems=problems)


def main(a):
    if len(a) >= 3 and a[0] == 'check':
        P = check(a[1], a[2]); print(json.dumps(dict(ok=not P, problems=P))); return 1 if P else 0
    r = scan(); print(json.dumps(r)); return 0 if r['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
