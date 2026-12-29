"""Model freeze (Kilian 2026-11-30: "didnt i say nothing until i say it gets a driver"; "all you had to do was block tt and
be model work like i asked"; 2026-12-23, after an audit's scripts ran both models in memory: "the point is you don't do work on
those that has to be a hard block"). A name in data/driver_model_wait.json `names` is FROZEN: no model engine run, no driver-model
or Sheet rebuild, no update round, no new target publish for it, until Kilian okays its driver model and the name is removed
from that file. No override, no --why. The nightly's plain re-mark (combine.py D with no --research, at the existing model)
keeps running; `nightly.py D --after-targets SYM` and `combine.py --research` for a frozen name are refused.

  check(sym, what)   the command line programs call it first: exits with the refusal
  guard(...)         the engine's own functions call it (model_engine.load, extract, value, project ...; model_drivers.resolve), so any
                     program that reaches a frozen model is refused, however it got there and whether or not it names the name. The name
                     comes from the symbol, the file's path or its `symbol`, else from the company figures the inputs carry (prints).
The PreToolUse hook model_work_check.py (settings repo) refuses the same commands before they start.
Tests: python3 test_model_freeze.py
"""
import glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'data', 'driver_model_wait.json')
RUNS = os.path.join(HERE, 'runs')
STORE = os.path.join(HERE, 'data', 'frozen_sets.json')  # {names, prints: {SYM: [figure, ...]}}: read from the saved sets, never valued
PROGRAMS = os.path.join(HERE, 'data', 'standing_programs.json')  # the project's own programs, which may read a frozen name's saved set (the plain re-mark checks its form)
DEFAULT = ('BE', 'TT')  # used only if the file cannot be read: fail closed
_KNOWN = {}


class Frozen(Exception): pass


def frozen():
    try: return {str(x).upper() for x in (json.load(open(FILE)).get('names') or [])}
    except (OSError, ValueError): return set(DEFAULT)


def refusal(s, what):
    return (f'REFUSED (model freeze, Kilian 2026-11-30): {s} is frozen; {what} does not run for it until Kilian says it '
            f'gets a driver model (data/driver_model_wait.json). No override. Tell Kilian in chat instead.')


def check(sym, what):
    """Exit with a refusal when SYM is frozen. Call before any model work on SYM."""
    s = str(sym or '').upper()
    if s in frozen(): sys.exit(refusal(s, what))


def marks(mi):
    """The company figures model inputs carry: base year end with base revenue, each segment's name with its base revenue, each driver's id, label and base value."""
    if not isinstance(mi, dict): return set()
    b = mi.get('base'); b = b if isinstance(b, dict) else {}; sb = mi.get('segment_build'); sb = sb.get('segments') if isinstance(sb, dict) else sb
    rows = [('base', b.get('fy_end'), b.get('revenue'))] + [('segment', s.get('name'), s.get('base_revenue')) for s in sb or []]
    rows += [('driver', x.get('id'), x.get('label'), x.get('base')) for x in mi.get('drivers') or []]
    return {r[:-1] + (float(r[-1]),) for r in rows if isinstance(r[-1], (int, float)) and r[-1]}  # no figure, or 0, tells no company apart


def _inputs(d):
    m = d.get('model') if isinstance(d.get('model'), dict) else {}
    return [x for x in (d.get('model_inputs'), m.get('reconciled_inputs')) if isinstance(x, dict)]


def _read(names):
    """({SYM: figures of all its saved sets}, every file was read)."""
    out, whole = {}, True
    for s in sorted(names):
        got = out[s] = set()
        for n in ('supervisor.json', 'agent_*.json'):
            for f in glob.glob(os.path.join(RUNS, '*', s, n)) + glob.glob(os.path.join(RUNS, '*', s, '*', n)):
                try: d = json.load(open(f))
                except (OSError, ValueError) as e: whole = False; print(f'model_freeze: {f} not read ({e}): its figures are not recognised', file=sys.stderr); continue
                for mi in _inputs(d) if isinstance(d, dict) else []: got |= marks(mi)
    return out, whole


def prints(names):
    """{figure: SYM} of the frozen names, kept in STORE so that only the first program after a change to the freeze list reads the sets."""
    key = (FILE, STORE, tuple(sorted(names)))
    if key not in _KNOWN:
        try: st = json.load(open(STORE))
        except (OSError, ValueError): st = {}
        if st.get('names') == sorted(names): P = {s: {tuple(x) for x in v} for s, v in st['prints'].items()}
        else:
            had = {s: {tuple(x) for x in v} for s, v in (st.get('prints') or {}).items() if s in names}  # a frozen name gets no new set, so what is kept of it stands
            P, whole = _read(names - set(had)); P.update(had)
            if whole:
                try:
                    tmp = f'{STORE}.{os.getpid()}.tmp'
                    with open(tmp, 'w') as f: f.write(json.dumps(dict(names=sorted(names), prints={s: sorted(map(list, v), key=str) for s, v in P.items()}), indent=1) + '\n')
                    os.replace(tmp, STORE)
                except OSError as e: print(f'model_freeze: {STORE} not written ({e}): the figures are read again next time', file=sys.stderr)
        _KNOWN[key] = {x: s for s, v in P.items() for x in v}
    return _KNOWN[key]


def standing():
    """Is the running program one of PROGRAMS? A session's own script is not, so the engine loads no frozen set for it. True too when the list cannot be read: the re-mark must not stop, and valuing is refused all the same."""
    main = getattr(sys.modules.get('__main__'), '__file__', None)
    try: L = json.load(open(PROGRAMS))['programs']
    except (OSError, ValueError, KeyError, TypeError): return True
    real = lambda p: os.path.realpath(p).replace('/mnt/attach/project-files', '/mnt/project-files', 1)
    return bool(main) and os.path.relpath(real(main), os.path.dirname(real(HERE))) in L


def guard(what, mi=None, sym=None, path=None, d=None, err=Frozen, reads=False):
    """Raise err when the name is frozen: by symbol, by the file's path, by the file's own `symbol`, or by the figures in its inputs.
    reads: the call only reads a saved set and works nothing out, which the project's standing programs may do."""
    fz = frozen_now()
    if not fz or reads and standing(): return
    m = re.search(r'(?:runs/[^/]+|driver_models)/([A-Za-z][A-Za-z.\-]*)/', str(path).replace(os.sep, '/')) if path else None
    for s in (sym, m and m[1], d.get('symbol') if isinstance(d, dict) else None):
        if s and str(s).upper() in fz: raise err(refusal(str(s).upper(), what))
    P = prints(fz)
    for x in [mi] + (_inputs(d) if isinstance(d, dict) else []):
        for k in marks(x):
            if k in P: raise err(refusal(P[k], what) + f' Recognised by: {" ".join(map(str, k))}.')


_AT = [None, None]


def frozen_now():
    """frozen(), read again only when the list's file has changed: value() runs thousands of times in a study."""
    try: t = (FILE, os.stat(FILE).st_mtime_ns)
    except OSError: return set(DEFAULT)
    if _AT[0] != t: _AT[:] = t, frozen()
    return _AT[1]


if __name__ == '__main__':
    print(' '.join(sorted(frozen())))
