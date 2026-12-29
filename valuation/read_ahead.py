"""Reads the files a run will need before it needs them, side by side, so that no step waits for the shared folder.

Why (2026-12-28, Kilian: "if something runs slow, figure it out and speed it up"): the shared folder answers a file nobody on this machine has opened in 0.085 s,
and the same file again in 0.0003 to 0.012. The nightly's steps open about 3,000 files one after another: stock_price.py took 31 s there and 3 on local disk.
64 at once, the whole list takes about half a minute, which the nightly spends waiting for the run lock anyway.

  start(D)         begins reading, in the background, the files the last full run read. What is read is thrown away: only this machine's own copy of
                   the shared folder is filled, so every step still opens the file itself and gets what is in it then. Never fails a run.
  keep(D, log)     at the end of a full run: the files its steps read (write_log.py notes them), kept in data/nightly_reads.json for the next one.
  python3 read_ahead.py session     the same for a thread, begun in the background when it starts (thread-guard rules_primer.py): the kept list and the round
                   folders in it, gate and fixes included. A model command took 16 to 24 s in a new thread and 6 on local disk (name_update.py fixcheck VST, 2026-12-28).
Tests: python3 valuation/test_read_ahead.py"""
import concurrent.futures as cf, datetime as dt, json, os, re, sys, threading

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
AT_ONCE = 64  # source: pack_repo.py READERS, timed on this folder 2026-12-22; speed only


def _file(here): return os.path.join(here, 'data', 'nightly_reads.json')


def _day_before(D, here):
    """The newest day before D that has a run: its folders are what the last run called today."""
    try: ds = sorted(d for d in os.listdir(os.path.join(here, 'runs')) if re.fullmatch(r'\d{4}-\d\d-\d\d', d) and d < D and os.path.exists(os.path.join(here, 'runs', d, 'portfolio.json')))
    except OSError: ds = []
    return ds[-1] if ds else None


def paths(D, here=HERE):
    """What to read for a run of D: the kept list, with the folders of the day it was made for ({last}) now those of the last run before D."""
    try:
        with open(_file(here)) as f: L = json.load(f)['files']
    except (OSError, ValueError, KeyError, TypeError): return []
    last = _day_before(D, here); top = os.path.dirname(here)
    return [os.path.join(top, p.replace('{last}', last or '')) for p in L if last or '{last}' not in p]


def _read(p):
    try:
        with open(p, 'rb') as f:
            n = 0
            while b := f.read(1 << 20): n += len(b)  # source: 1 MiB, the largest read the mount passes on at once (max_read)
            return n
    except OSError: return 0


def start(D, here=HERE):
    """Begin; returns the thread (a daemon: a run that ends first does not wait for it)."""
    def go():
        try:
            with cf.ThreadPoolExecutor(AT_ONCE) as ex: list(ex.map(_read, paths(D, here)))
        except Exception: pass  # reading ahead is a help, never a reason to stop
    t = threading.Thread(target=go, daemon=True); t.start(); return t


def keep(D, log, here=HERE):
    """log: write_log.py's list of what was read. Returns how many files are kept. Files of D are kept as {last}: the next run reads them as the day before's."""
    import write_log
    top = os.path.realpath(os.path.dirname(here)); out = set()
    P = [p for p in write_log.read(log) or () if p.startswith(top + os.sep)]
    with cf.ThreadPoolExecutor(AT_ONCE) as ex: there = list(ex.map(os.path.isfile, P))  # one at a time this took 112 s
    for r in (os.path.relpath(p, top) for p, ok in zip(P, there) if ok):
        if not r.startswith(('.git' + os.sep, 'usage' + os.sep)) and not r.endswith('.tmp'): out.add(r.replace(f'runs/{D}/', 'runs/{last}/'))
    if not out: return 0
    q = _file(here); t = f'{q}.{os.getpid()}.tmp'
    with open(t, 'w') as f: json.dump(dict(made_for=D, files=sorted(out)), f, indent=0)
    os.replace(t, q); return len(out)


def rounds(P):
    """Every file in the round folders whose model set is in P, and in the folders inside them (gate, fixes): what model commands open."""
    def look(d):
        try:
            with os.scandir(d) as it: es = [(e.path, e.is_dir()) for e in it if e.name != '__pycache__']
        except OSError: return [], []
        return [p for p, sub in es if not sub], [p for p, sub in es if sub]
    todo, out = sorted({os.path.dirname(p) for p in P if os.path.basename(p) == 'supervisor.json'}), []
    with cf.ThreadPoolExecutor(AT_ONCE) as ex:
        while todo:
            got = list(ex.map(look, todo)); out += [p for f, _ in got for p in f]; todo = [d for _, s in got for d in s]
    return out


def session(here=HERE):
    P = paths((dt.date.today() + dt.timedelta(days=1)).isoformat(), here)  # tomorrow: the last run may be today's
    with cf.ThreadPoolExecutor(AT_ONCE) as ex:
        n = sum(1 for x in ex.map(_read, P) if x); more = sorted(set(rounds(P)) - set(P)); return n + sum(1 for x in ex.map(_read, more) if x)


if __name__ == '__main__':
    if sys.argv[1:] != ['session']: sys.exit(__doc__)
    session()
