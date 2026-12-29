#!/usr/bin/env python3
"""A local copy of the project's code and notes (.py, .md, .sh), so that a search of them takes no time.

The project folder is a network mount: one search of valuation/ took reviewers and threads 12 to 22 s (2026-12-24; 70 of one review's 265 s), and
the same search of a copy on this machine 0.01 s. Kilian 2026-12-24: "nah optimize everything".
  - PreToolUse: a call that names the copy (COPY) brings it up to date first (all of it up to 5 s, about 40 s the first time;
    a call that names one file or folder in it only that part, as the mount lists about 93 folders a second), so a search never reads old text. When that fails, the call is refused: search the folder itself.
  - A Grep or Glob of a whole folder of the project gets a note that names the copy, once in each log (a thread's, a helper's).
  - A Bash search of a large folder of the project, or of the whole machine, by grep -r, rg, find, du or ls -R is refused with the command that does the same
    side by side (valuation/psearch.py): one such search held a helper up 123 of its 263 s and another 126 of its 383 s (2026-12-22 and 23).
  - A full clone of the settings repo from GitHub is refused with the shallow one: its history holds 2.4 GB of study files, 67 s against 0.6 s (2026-12-25).
  - rules_primer.py starts the first copy in the background when a session starts.
What it holds: every .py, .md and .sh file, saved in git or not, outside hidden folders. It does not hold data (json, csv, xlsx); the note says so. A folder that was
never saved and in which no code changed for a day is looked into once a session. It is only read: a file written there is undone at the next use.
Tests: python3 test_code_copy.py
"""
import glob_args  # noqa: F401  (first: drops a second copy's path a glob put in argv)
import concurrent.futures as cf, fcntl, hashlib, json, os, re, shlex, signal, subprocess, sys, time
import settings_repo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = '/mnt/project-files'
ALIASES = ('/mnt/attach/project-files', ROOT)
DAY = 86400   # s; source: one day, so that all of a day's unsaved work is read afresh at each search
LIMIT = 50   # s for a refresh inside a check; source: under the 60 s after which run.py ends the check and lets the call through unanswered
COPY = os.environ.get('THREAD_GUARD_CODE_COPY', '/tmp/thread-guard-code')
KINDS = ('.py', '.md', '.sh')
WORKERS = 64   # source: 32, 64 and 128 took the same 0.2 to 0.3 s on 301 folders (2026-12-24)
NOTE = (f'FASTER: the same search of code and notes (.py, .md, .sh) in {COPY}, the same paths under it as under {ROOT}, takes up to 5 s, and under 1 s for one file or folder named with its whole path, where the project folder takes 12 to 22 s. It is brought up to '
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


def parts(inp, root=ROOT, copy=COPY):
    """{folder: with all below it?} of what a call names in the copy, or None: all of it, as when the shell may go elsewhere from there."""
    text, out = '\n'.join(map(str, inp.values())), {}
    if '..' in text: return None
    for r in re.findall(re.escape(copy) + r'([^\s\'"\\;|&()<>:,`]*)', text):
        if not r.startswith('/'): return None
        m = re.search(r'[*?\[{$]', r)
        if m: cut = r.rfind('/', 0, m.start()); f, deep = r[:cut], not re.fullmatch(r'[^/{$]*\.(?:py|md|sh)', r[cut + 1:])
        elif r.endswith(KINDS): f, deep = os.path.dirname(r), False
        else: f, deep = r, True
        f = f.strip('/')
        if deep and not f or not os.path.isdir(os.path.join(root, f)): return None
        out[f] = out.get(f, False) or deep
    return out or None


def part_now(root, part, quiet, have, ex):
    """{path: (size, change time)} of every code file in these parts; a quiet folder below one stays as it was found."""
    now, todo = {}, dict(part)
    while todo:
        more = {}
        for (f, deep), (files, subs, _) in zip(todo.items(), ex.map(lambda f: listing(root, f), todo)):
            now.update(files)
            for d in subs if deep else ():
                if d in quiet: now.update({p: st for p, st in have.items() if p.startswith(d + '/')})
                else: more[d] = True
        todo = more
    return now


def refresh(root=ROOT, copy=COPY, whole=False, part=None):
    """Make the copy, or these parts of it, what the folder is now, the quiet folders too when whole. Returns (files, files read)."""
    os.makedirs(copy, exist_ok=True)
    with open(copy.rstrip('/') + '.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)   # one refresh at a time: a second caller waits and then finds little to do
        kept = copy.rstrip('/') + '.quiet.json'
        try:
            with open(kept) as f: quiet = set() if whole else set(json.load(f))
        except (OSError, ValueError): quiet, part = set(), None   # no whole copy yet
        with cf.ThreadPoolExecutor(WORKERS) as ex:
            have = {}
            for d, _, _ in os.walk(copy): have.update(listing(copy, os.path.relpath(d, copy) if d != copy else '')[0])
            if part is None: now, quiet = code_now(root, quiet, have, ex)
            else:
                have = {p: st for p, st in have.items() if os.path.dirname(p) in part or any(deep and p.startswith(f + '/') for f, deep in part.items())}
                now = part_now(root, part, quiet, have, ex)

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


# a folder where a search one file at a time takes long; source: find took 6 to 42 s in these on 2026-12-24 and under 5 s in every other one timed
LARGE = {'/', '/mnt', '/mnt/attach', ROOT, *(f'{ROOT}/{d}' for d in ('thread-guard', 'valuation', 'valuation/runs', 'valuation/adhoc', 'valuation/driver_models'))}
ROUNDS = f'{ROOT}/valuation/runs/'   # one round's folder: grep -r 13 s, find under 1 s
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?(?:\n[ \t]*\2(?=\s|$)|\Z)", re.S)
LEAD = {'do', 'then', 'else', 'elif', 'if', 'while', 'until', 'time', 'nohup', 'exec', 'command', '!', '{'}
TAKES = {'grep': set('ABCmefdD'), 'rg': set('ABCmefgtTjM'), 'du': set('dBtX'), 'ls': set('IwT')}   # short options whose value may be the next word
LONG_TAKES = {'--glob', '--type', '--max-count', '--regexp', '--file', '--max-depth', '--context', '--iglob'}


def commands(cmd):
    """[(words, comes after a pipe?)] of each simple command; [] when the shell's quoting can't be read."""
    lex = shlex.shlex(HEREDOC.sub(r' \3\n', cmd).replace('\\\n', ' '), posix=True, punctuation_chars=';|&()\n'); lex.whitespace, lex.whitespace_split, lex.commenters = ' \t\r', True, ''
    out, now, piped = [], [], False
    try: words = list(lex)
    except ValueError: return []
    for w in words + [';']:
        if w and set(w) <= set(';|&()\n'):
            if now: out.append((now, piped))
            now, piped = [], w == '|'
        else: now.append(w)
    return out


def operands(name, args):
    """(options, the words that are none) of a grep, rg, du or ls."""
    opts, rest, i = [], [], 0
    while i < len(args):
        a = args[i]; i += 1
        if a == '--': rest += args[i:]; break
        if a.startswith('--') or a.startswith('-') and len(a) > 1:
            opts.append(a)
            if a in LONG_TAKES or not a.startswith('--') and a[-1] in TAKES[name] and not any(c in TAKES[name] for c in a[1:-1]): i += 1
        elif not re.match(r'\d*[<>]', a): rest.append(a)
    return opts, rest


def slow_search(cmd, cwd=''):
    """The first large folder this command searches one file at a time, with the word that does it; None when it searches none."""
    if not re.search(r'\b(?:grep|rg|find|du|ls)\b', cmd): return None
    here, var = cwd or '/', {}
    for ws, piped in commands(cmd):
        fill = lambda w: re.sub(r'\$\{?(\w+)\}?', lambda m: var.get(m.group(1), m.group(0)), w)
        while ws and (ws[0] in LEAD or re.match(r'\w+=', ws[0]) or ws[0] == 'timeout'):
            if ws[0] == 'timeout': ws = ws[1:]; ws = ws[next((i + 1 for i, w in enumerate(ws) if not w.startswith('-')), len(ws)):]; continue
            if '=' in ws[0]: k, v = ws[0].split('=', 1); var[k] = fill(v)
            ws = ws[1:]
        if not ws: continue
        name, args = os.path.basename(ws[0]), [fill(w) for w in ws[1:]]
        if name == 'cd': here = os.path.join(here, args[0]) if args else '/root'; continue
        if name == 'find':
            n = next((i for i, w in enumerate(args) if w.startswith('-') and w not in ('-L', '-H', '-P') or w in ('(', '!')), len(args)); dirs = [w for w in args[:n] if w not in ('-L', '-H', '-P')]; t = ' '.join(args[n:])
            if re.search(r'-maxdepth [01]\b|-prune\b|-x?mount\b|-xdev\b', t): continue
        elif name in ('grep', 'egrep', 'fgrep', 'rg'):
            opts, dirs = operands('rg' if name == 'rg' else 'grep', args); short = ''.join(o[1:] for o in opts if not o.startswith('--'))
            if name != 'rg' and not re.search('[rR]', re.sub(r'[ABCmefdD].*', '', short) if len(opts) == 1 else short) and not {'--recursive', '--dereference-recursive'} & set(opts): continue
            if not re.search(r'[ef]', short) and not any(o.startswith(('--regexp', '--file=', '--files')) for o in opts): dirs = dirs[1:]
            if not dirs and piped: continue   # it reads what is piped in
        elif name in ('du', 'ls'):
            opts, dirs = operands(name, args)
            if name == 'ls' and not any('R' in o and not o.startswith('--') or o == '--recursive' for o in opts): continue
        else: continue
        for d in dirs or ['.']:
            p = os.path.normpath(os.path.join(here, d))
            for a in ALIASES:
                if a != ROOT and (p == a or p.startswith(a + '/')): p = ROOT + p[len(a):]
            if p in LARGE or name not in ('find', 'du', 'ls') and re.fullmatch(re.escape(ROUNDS) + r'[^/]+(?:/[^/]+)?', p): return name, p
    return None


def full_clone(cmd):
    """Does this command download the settings repo with its whole history?"""
    return 'clone' in cmd and any(
        'clone' in ws and 'git' in map(os.path.basename, ws[:ws.index('clone')]) and any(map(settings_repo.URL.search, ws))
        and not any(w.startswith(('--depth', '--single-branch', '--filter', '--shallow')) for w in ws) for ws, _ in commands(cmd))


def faster(name, p):
    tool, at = f'python3 {ROOT}/valuation/psearch.py', ROOT if p in ('/', '/mnt', '/mnt/attach') else p
    return (f'SLOW SEARCH: {name} goes through {p} one file at a time on a network folder, up to 2 minutes. Send one of these instead:\n'
            f"- code or notes (.py, .md, .sh): the same command on {COPY}, which has the same paths and takes 1 to 5 s\n"
            f"- data: {tool} [-i] [-l] [--name '*.json'] REGEX {at if at.startswith(ROUNDS) else at + '/THE_FOLDER_IT_IS_IN'} (Python regular expression; the same matches, side by side: about 1 s for one round)\n"
            f"- a file by its name: git -C {ROOT} -c safe.directory='*' ls-files '*NAME*' (saved files, under 1 s) or {tool} --files '*NAME*' FOLDER\n"
            "The saved copy of a source page: the brief's list Saved copies, or the round's sources/index.json, which maps links to files.")


def begin():
    """Start the first copy beside the session's start, and valuation/read_ahead.py, which opens the model files once, 64 at a time: the folder takes
    0.085 s for a file's first read and up to 0.012 after it, so a model command took 16 to 24 s in a new thread and 6 on local disk (2026-12-28).
    A test, which sets its own folder, starts neither."""
    if 'THREAD_GUARD_CODE_COPY' in os.environ or not os.path.isdir(ROOT): return
    for c in ([os.path.abspath(__file__), 'refresh'], [os.path.join(ROOT, 'valuation', 'read_ahead.py'), 'session']):
        subprocess.Popen([sys.executable, *c], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def once(log):
    """The first time for this log."""
    mark = os.path.join(os.path.dirname(COPY), f'thread-guard-code-note-{hashlib.sha256(str(log).encode()).hexdigest()[:12]}')
    try: os.close(os.open(mark, os.O_CREAT | os.O_EXCL)); return True
    except FileExistsError: return False


def check(tool, inp, log, cwd=''):
    """(refusal, note) of a call."""
    if COPY in json.dumps(inp) and tool in ('Grep', 'Glob', 'Bash', 'Read'):
        old = lambda why: f'CODE COPY: it could not be brought up to date ({why}), so it may hold old text. Search {ROOT} itself.'
        def late(*_): deny(old(f'not done in {LIMIT} s')); sys.stdout.flush(); os._exit(0)   # at once: leaving in the usual way would wait for the reads that hang
        signal.signal(signal.SIGALRM, late); signal.alarm(LIMIT)
        try: refresh(part=parts(inp))
        except Exception as e: return old(f'{type(e).__name__}: {e}'), None
        finally: signal.alarm(0)
    if tool == 'Bash':
        if full_clone(str(inp.get('command') or '')):
            return 'SLOW CLONE: this repo has 2.4 GB of study files in its history, over a minute to download. Add --depth 1 (one second), or --single-branch when the history of one branch is needed.', None
        slow = slow_search(str(inp.get('command') or ''), cwd)
        if slow: return faster(*slow), None
    elif folder_search(tool, inp) and once(log): return None, NOTE
    return None, None


def deny(why): print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': why}}))


def main():
    if sys.argv[1:] == ['refresh']: return print('%d files, %d read' % refresh(whole=True))
    d = json.load(sys.stdin)
    no, note = check(str(d.get('tool_name') or ''), d.get('tool_input') or {}, d.get('transcript_path'), str(d.get('cwd') or ''))
    if no: deny(no)
    elif note: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': note}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'code_copy error: {e}\n')
