"""A full nightly is not run a second time for the same day by the same programs (Kilian 2026-12-25, told that a 29-minute rerun repeated
what the real nightly had just saved: "c'mon man stop doing this i beg").

  code_of(here)          {program: hash of its text} for nightly.py and every script it imports or starts, and theirs
  keep(D, code, here)    at the end of a full run: runs/D/nightly_code.json, the programs its saved results came from
  refusal(D, here)       why a full run for D would only repeat saved results (where they are, how to run one step), or None

nightly.py asks at the start of a full run, with --force too, so it holds however the run is started and in any copy that has the day's runs/ folder.
Changed programs run. So do --retry-stale, --after-targets and every step's own command: a result that is missing is made by its step alone.
Tests: python3 valuation/test_saved_run.py"""
import concurrent.futures as cf, hashlib, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
NAMED = re.compile(r'''^[ \t]*(?:import|from)[ \t]+([\w., \t]+)|["']((?:[\w.-]+/)*[\w-]+\.py)["']|;[ \t]*(?:import|from)[ \t]+([\w., \t]+)''', re.M)
FULL = ('all', 'active')  # nightly.py's summary mode for a run of every step


def _names(text):
    out = set()
    for a, p, b in NAMED.findall(text):
        if p: out.add(p)
        for w in re.split(r'[,\s]+', re.split(r'\bimport\b', a or b)[0]): out.add(w.split('.')[0] + '.py') if w else None
    return out


def _read(p):
    try:
        with open(p, 'rb') as f: return f.read()
    except OSError: return None


def code_of(here=HERE, start='nightly.py'):
    """Read side by side: the shared folder answers one file at a time slowly."""
    top = os.path.dirname(here); dirs = [here] + [os.path.join(here, d) for d in ('analyst_weights', 'scoring', 'calendar', 'driver_models')] + [os.path.join(top, d) for d in ('routines', 'revisions_sleeve')]
    have = {}  # base name -> its paths
    for d in dirs:
        try: ls = os.listdir(d)
        except OSError: continue
        for f in ls:
            if f.endswith('.py') and not f.startswith('test_'): have.setdefault(f, []).append(os.path.join(d, f))
    out, todo = {}, [os.path.join(here, start)]
    with cf.ThreadPoolExecutor(32) as ex:
        while todo:
            seen = dict(zip(todo, ex.map(_read, todo)))
            out.update({p: hashlib.sha256(b).hexdigest() for p, b in seen.items() if b is not None})
            want = {os.path.basename(n) for b in seen.values() if b for n in _names(b.decode('utf-8', 'replace'))}
            todo = sorted({p for n in want for p in have.get(n, [])} - set(seen) - set(out))
    return {os.path.relpath(p, top): h for p, h in sorted(out.items())}


def _json(p):
    b = _read(p)
    try: return json.loads(b) if b else None
    except ValueError: return None


def keep(D, code, here=HERE):
    p = os.path.join(here, 'runs', D, 'nightly_code.json')
    with open(p, 'w') as f: json.dump(code, f, indent=1)


def refusal(D, here=HERE, code=None):
    run = os.path.join(here, 'runs', D); s = _json(os.path.join(run, 'nightly_summary.json')) or {}; was = _json(os.path.join(run, 'nightly_code.json'))
    if (s.get('first_run_mode') or s.get('mode')) not in FULL or not was: return None
    if s.get('mode') in FULL and not s.get('names_remarked'): return None  # it priced nothing
    if (code or code_of(here)) != was: return None
    slow = sorted(s.get('steps') or [], key=lambda x: -(x.get('seconds') or 0))[:3]
    return (f'NOT RUN: the full nightly for {D} already ran on exactly these programs, and its results are saved (Kilian 2026-12-25: "c\'mon man stop doing this i beg").\n'
            f'  Results: {run}/ (nightly_summary.json, one folder per name), and every file it wrote is listed in {run}/nightly_save_*.writes\n'
            f'  Longest steps not repeated: ' + ', '.join(f"{x['step']} {x['seconds']:.0f} s" for x in slow if x.get('seconds')) + '\n'
            f'  To compare changed programs: run only the changed ones and compare with those files.\n'
            f'  A result is missing or overwritten: run its step alone; each step\'s own command is in {run}/nightly_log.txt.\n'
            f'  A name has no result: python3 nightly.py {D} --retry-stale    An input changed: python3 nightly.py {D} --after-targets SYM ...')
