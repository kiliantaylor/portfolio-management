#!/usr/bin/env python3
"""A local copy of the project's code and notes (.py, .md, .sh), so that a search of them takes no time.

The project folder is a network mount: one search of valuation/ took reviewers and threads 12 to 22 s (2026-12-24; 70 of one review's 265 s), and
the same search of a copy on this machine 0.01 s. Kilian 2026-12-24: "nah optimize everything".
  - PreToolUse: a call that names the copy (COPY) brings it up to date first (1 to 5 s, about 40 s
    the first time), so a search never reads old text. When that fails, the call is refused: search the folder itself.
  - A Grep or Glob of a whole folder of the project gets a note that names the copy, once in each log (a thread's, a helper's).
  - rules_primer.py starts the first copy in the background when a session starts.
What it holds: every .py, .md and .sh file, saved in git or not, outside hidden folders. It does not hold data (json, csv, xlsx); the note says so. A folder that was
never saved and in which no code changed for a day is looked into once a session. It is only read: a file written there is undone at the next use.
Tests: python3 test_code_copy.py
"""
import glob_args  # noqa: F401  (first: drops a second copy's path a glob put in argv)
import concurrent.futures as cf, fcntl, hashlib, json, os, re, signal, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = '/mnt/project-files'
ALIASES = ('/mnt/attach/project-files', ROOT)
DAY = 86400   # s; source: one day, so that all of a day's unsaved work is read afresh at each search
LIMIT = 50   # s for a refresh inside a check; source: under the 60 s after which run.py ends the check and lets the call through unanswered
COPY = os.environ.get('THREAD_GUARD_CODE_COPY', '/tmp/thread-guard-code')
KINDS = ('.py', '.md', '.sh')
WORKERS = 64   # source: 32, 64 and 128 took the same 0.2 to 0.3 s on 301 folders (2026-12-24)
NOTE = (f'FASTER: the same search of code and notes (.py, .md, .sh) in {COPY}, the same paths under it as under {ROOT}, takes 1 to 5 s where the project folder takes 12 to 22 s. It is brought up to '
        'date each time a call names it. Search the project folder itself only for data (json, csv, xlsx). A folder that was never saved and had no code change for a day is as it was when the session started. Read and edit files at their real paths.')


def saved_folders(root):
    r = subprocess.run(['git', '-c', 'safe.directory=*', 'ls-files', '-z', '--', *('*' + k for k in KINDS)], cwd=root, capture_output=True, check=True)
    return {os.path.dirname(p) for p in os.fsdecode(r.stdout).split('\0') if p}


def listing(top, folder):
    """({path under top: (size, change time)} of one folder's code files, its folders, does it hold anything?); nothing when it is gone. Any other failure is raised."""
    try:
        with os.scandir(os.path.join(top, folder)) as it: es = [e for e in it if not e.name.startswith('.') and e.name != '__pycache__']
    except (FileNotFoundError, NotADirectoryError): return {}, [], False
    out, subs = {}, []
    for e in es:
        p = os.path.join(folder, e.name)
        if e.is_dir(follow_symlinks=False): subs.append(p); continue
        if not e.name.endswith(KINDS) or not e.is_file(): continue
        try: st = e.stat()
        except FileNotFoundError: continue   # removed since it was listed
        out[p] = (st.st_size, st.st_mtime_ns)
    return out, subs, bool(es)


def code_now(root, quiet, have, ex):
    """{path: (size, change time)} of every code file, and the quiet folders: never saved, and with no code or none that changed in the last day.
    There are over a thousand of those and listing them takes 20 s, so they are looked into once, when the session starts, and stay as they were found."""
    folders, now, still, may, day = {''}, {}, set(), [], (time.time() - DAY) * 1e9
    for f in saved_folders(root):
        while f: folders.add(f); f = os.path.dirname(f)
    todo, seen = sorted(folders), set(folders)
    while todo:
        more = []
        for f, (files, subs, any_) in zip(todo, ex.map(lambda f: listing(root, f), todo)):
            now.update(files)
            if f not in folders and any_ and all(t < day for _, t in files.values()): may.append((f, subs))
            more += [d for d in subs if d not in seen]
        seen.update(more)
        for d in [d for d in more if d in quiet]:   # not looked into, nor what lies below it
            still.add(d); now.update({p: st for p, st in have.items() if p.startswith(d + '/')})
        todo = [d for d in more if d not in quiet]
    for f, subs in reversed(may):   # from the lowest up: quiet only when all below it is
        if all(d in still for d in subs): still.add(f)
    return now, still


def refresh(root=ROOT, copy=COPY, whole=False):
    """Make the copy what the folder is now, the quiet folders too when whole. Returns (files, files read)."""
    os.makedirs(copy, exist_ok=True)
    with open(copy.rstrip('/') + '.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)   # one refresh at a time: a second caller waits and then finds little to do
        kept = copy.rstrip('/') + '.quiet.json'
        try:
            with open(kept) as f: quiet = set() if whole else set(json.load(f))
        except (OSError, ValueError): quiet = set()
        with cf.ThreadPoolExecutor(WORKERS) as ex:
            have = {}
            for d, _, _ in os.walk(copy): have.update(listing(copy, os.path.relpath(d, copy) if d != copy else '')[0])
            now, quiet = code_now(root, quiet, have, ex)

            def fetch(p):
                to = os.path.join(copy, p); os.makedirs(os.path.dirname(to), exist_ok=True)
                try:
                    with open(os.path.join(root, p), 'rb') as f: b = f.read()
                except FileNotFoundError: return gone(p)
                tmp = to + '.new'
                with open(tmp, 'wb') as f: f.write(b)
                os.utime(tmp, ns=(now[p][1], now[p][1])); os.replace(tmp, to)   # whole or not at all: a search beside it never reads half a file

            def gone(p):
                try: os.remove(os.path.join(copy, p))
                except FileNotFoundError: pass
            new = [p for p, s in now.items() if have.get(p) != s]
            list(ex.map(fetch, new)); list(ex.map(gone, [p for p in have if p not in now]))
            with open(kept + '.new', 'w') as f: json.dump(sorted(quiet), f)
            os.replace(kept + '.new', kept)
        return len(now), len(new)


def folder_search(tool, inp):
    """Is this a search through a whole folder of the project that may be looking at code? One file, or data files only, is not."""
    if tool not in ('Grep', 'Glob'): return False
    path = str(inp.get('path') or '').rstrip('/')
    pat = str(inp.get('pattern') or '')
    if tool == 'Glob' and not path: path = pat.split('*')[0].rstrip('/')
    if not any(path == a or path.startswith(a + '/') for a in ALIASES) or os.path.splitext(path)[1]: return False
    kinds = str(inp.get('glob') or '') + ' ' + str(inp.get('type') or '') if tool == 'Grep' else pat
    return not re.search(r'\b(json|jsonl|csv|xlsx|txt|html|idx|gz|parquet)\b', kinds)


def begin():
    """Start the first copy beside the session's start. A test, which sets its own folder, starts none."""
    if 'THREAD_GUARD_CODE_COPY' not in os.environ and os.path.isdir(ROOT):
        subprocess.Popen([sys.executable, os.path.abspath(__file__), 'refresh'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def once(log):
    """The first time for this log."""
    mark = os.path.join(os.path.dirname(COPY), f'thread-guard-code-note-{hashlib.sha256(str(log).encode()).hexdigest()[:12]}')
    try: os.close(os.open(mark, os.O_CREAT | os.O_EXCL)); return True
    except FileExistsError: return False


def check(tool, inp, log):
    """(refusal, note) of a call."""
    if COPY in json.dumps(inp) and tool in ('Grep', 'Glob', 'Bash', 'Read'):
        old = lambda why: f'CODE COPY: it could not be brought up to date ({why}), so it may hold old text. Search {ROOT} itself.'
        def late(*_): deny(old(f'not done in {LIMIT} s')); sys.stdout.flush(); os._exit(0)   # at once: leaving in the usual way would wait for the reads that hang
        signal.signal(signal.SIGALRM, late); signal.alarm(LIMIT)
        try: refresh()
        except Exception as e: return old(f'{type(e).__name__}: {e}'), None
        finally: signal.alarm(0)
    elif folder_search(tool, inp) and once(log): return None, NOTE
    return None, None


def deny(why): print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': why}}))


def main():
    if sys.argv[1:] == ['refresh']: return print('%d files, %d read' % refresh(whole=True))
    d = json.load(sys.stdin)
    no, note = check(str(d.get('tool_name') or ''), d.get('tool_input') or {}, d.get('transcript_path'))
    if no: deny(no)
    elif note: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': note}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'code_copy error: {e}\n')
