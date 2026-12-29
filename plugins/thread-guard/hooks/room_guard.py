"""Stops a program that floods the project folder with files, at the write itself (Kilian 2026-12-29: "i have told you no less than three times to not let this happen,
pretty sure with code, and you have failed miserably"; 12-24: "man hard enforce that shit stop lying to me about notes").

The platform holds 50,000 files and folders in a project folder. On 2026-12-29 one saver wrote 15,164 in a day, the folder was full, and no thread could save.
install() puts this file and a one-line .pth into every Python here, so each Python program loads it as it starts, whoever starts it. Each NEW file or folder in the
project folder is counted, per machine and UTC day, for the script and for the code file that writes it. A file written again, a temporary file renamed over an old one and a
file removed again by the same process take no place and count for nothing. The write is refused, with the program's name:
  - from CAP new files on;
  - from FEW new files on while fewer than RESERVE places are free, so that ordinary saves, live models and the nightly always find room.
What is free: valuation/kept_store.py count writes usage/room.json; refresh() below runs it in the background when a program passes FEW and the last count is older than FRESH_S.
NOT a size limit: Kilian 2026-12-24 "no limit" is about gigabytes, and none is set here.
Not seen: programs that are not Python (cp, unzip, git) and files a library writes without Python (parquet). A failure in here never stops a write.
Nothing here may import much, or open anything outside /dev/shm: every Python start runs it, and once.py records what a script opens.
Tests: python3 plugins/thread-guard/hooks/test_room_guard.py"""
import os, sys, threading, time

ROOTS = tuple(r.rstrip('/') + '/' for r in ('/mnt/project-files', '/mnt/attach/project-files', os.environ.get('ROOM_ROOT_TOO')) if r)   # ROOM_ROOT_TOO: a test's scratch folder, guarded as well
CAP = 1_000        # new files a day by one script or code file on one machine. Source: the most any one folder got in a day outside the saver was 358 (2026-12-28); the saver wrote 15,164
FEW = 100          # below this a writer is an ordinary save and always goes through. Source: a whole research round is about 100 to 150 files, written by many scripts
RESERVE = 10_000   # places kept for ordinary saves. Source: 100 writers at FEW each, twice the 4,061 files that 2026-12-29 left after bundling
FRESH_S = 600      # a count is good for this long; speed only (a count takes about half a minute)
SHM, TAG = '/dev/shm', 'room_guard_'
LEFT = f'{SHM}/{TAG}left'    # this machine's copy of the last count: "places free"; its time is when the count was made
NEW = os.O_CREAT
_tl, _made, _told = threading.local(), {}, set()


class FolderFlooded(OSError): pass


def _inside(p, dir_fd=None):
    """The whole path when it lies in the project folder, else None."""
    if isinstance(p, int): return None
    p = os.fsdecode(p)
    if not p.startswith('/'):
        base = os.readlink(f'/proc/self/fd/{dir_fd}') if isinstance(dir_fd, int) and dir_fd >= 0 else os.getcwd()
        p = f'{base}/{p}'
    if '/.' in p or '//' in p or p.endswith('/'): p = os.path.normpath(p)
    return p if p.startswith(ROOTS) else None


def _name(f):
    """A program's name: its path in the project folder, or its file name."""
    f = os.path.abspath(f)
    r = next((r for r in ROOTS if f.startswith(r)), None)
    return f[len(r):] if r else os.path.basename(f)


def _writers():
    """(the script, the code file that writes), without what Python and its libraries do for them."""
    f = sys._getframe(2); code = None
    while f:
        n = f.f_code.co_filename
        if n != __file__ and not n.startswith('<frozen') and '/site-packages/' not in n and '/dist-packages/' not in n and '/lib/python3' not in n: code = n; break
        f = f.f_back
    script = next((a for a in sys.orig_argv[1:] if a.endswith('.py')), None)
    return tuple(dict.fromkeys(_name(n) if not n.startswith('<') else 'code typed into a command' for n in (script, code) if n)) or ('code typed into a command',)


def _count_file(who, sign): return f'{SHM}/{TAG}{time.strftime("%Y-%m-%d", time.gmtime())}_{who.replace("/", "%")[-150:]}{sign}'


def _size(p):
    try: return os.stat(p).st_size
    except OSError: return 0


def made_today(who): return _size(_count_file(who, '+')) - _size(_count_file(who, '-'))


def _tick(who, sign):
    fd = os.open(_count_file(who, sign), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o666)   # one byte a file: appends by many processes never get lost
    try: os.write(fd, b'.')
    finally: os.close(fd)


def _spawn(*args):
    import subprocess
    env = {k: v for k, v in os.environ.items() if not k.startswith(('ONCE_', 'KEEP_', 'PYTHON'))}
    subprocess.Popen([sys.executable or 'python3', '-I', __file__, *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, env=env, cwd='/')


def _free():
    """The places free by a count not older than FRESH_S; else None, and a new count begins in the background."""
    try: old = time.time() - os.stat(LEFT).st_mtime
    except OSError: old = None
    if old is None or old > FRESH_S:
        try: asked = time.time() - os.stat(LEFT + '.asked').st_mtime
        except OSError: asked = FRESH_S
        if asked > 120:   # source: more than twice the time a count takes; one at a time
            os.close(os.open(LEFT + '.asked', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o666)); os.utime(LEFT + '.asked'); _spawn('refresh')
        return None
    fd = os.open(LEFT, os.O_RDONLY)
    try: return int(os.read(fd, 20))
    finally: os.close(fd)


def _add(p):
    who = _writers()
    for w in who:
        n = made_today(w)
        if n < FEW: continue
        free = _free() if n < CAP else None
        if n < CAP and (free is None or free >= RESERVE): continue
        why = (f'it has made {n:,} new files there today on this machine, and {CAP:,} is where a program is stopped' if n >= CAP else
               f'only {free:,} places are free there, and below {RESERVE:,} a program that has already made {n:,} new files today gets no more, so that ordinary saves still find room')
        text = (f'STOPPED: {w} may not add another file to the project folder: {why}. Why: the platform holds 50,000 files and folders there, and once they are used up no thread can save '
                f'anything (2026-12-29). Refused: {p}. Nothing saved so far was touched. What to change: put the results into ONE file (a zip, .jsonl or a table), or write them under /tmp and '
                'save one zip at the end. Do not split the job up or rename the script to get past this.')
        if w not in _told:
            _told.add(w); print(f'room_guard.py: {text}', file=sys.stderr, flush=True)   # also seen when the script swallows the error
            try: _spawn('stopped', w, str(n), p)
            except Exception: pass
        raise FolderFlooded(28, text)   # 28: "no space left on device", what the full folder itself would answer
    for w in who: _tick(w, '+')
    _made[p] = who


def _gone(p):
    for w in _made.pop(p, ()): _tick(w, '-')


def _hook(ev, a):
    if ev not in _EVENTS or getattr(_tl, 'busy', False): return
    if ev == 'open' and not (isinstance(a[2], int) and a[2] & NEW): return
    _tl.busy = True
    try:
        if ev == 'open':
            p = _inside(a[0])
            if p and not os.path.lexists(p): _add(p)
        elif ev == 'os.mkdir':
            p = _inside(a[0], a[2])
            if p and not os.path.lexists(p) and os.path.isdir(os.path.dirname(p)): _add(p)   # makedirs asks for the lowest folder first
        elif ev in ('os.remove', 'os.rmdir'):
            if _made: p = _inside(a[0], a[1]); p and _gone(p)
        else:   # os.rename, which os.replace is too
            s, d = _inside(a[0], a[2]), _inside(a[1], a[3])
            if s and d and s in _made:
                if os.path.lexists(d): _gone(s)
                else: _made[d] = _made.pop(s)
            elif s and not d: _gone(s)
            elif d and not s and not os.path.lexists(d): _add(d)
    except FolderFlooded: raise
    except Exception: pass
    finally: _tl.busy = False


_EVENTS = {'open', 'os.mkdir', 'os.remove', 'os.rmdir', 'os.rename'}


def start():
    if not getattr(sys, '_room_guard', False): sys._room_guard = True; sys.addaudithook(_hook)


# ---------------------------------------------------------------- run on its own
PROJECT = '/mnt/project-files'


def refresh():
    """This machine's copy of the last count, counted anew when that is older than FRESH_S."""
    import json, subprocess
    def read():
        try:
            with open(f'{PROJECT}/usage/room.json') as f: return json.load(f)
        except (OSError, ValueError): return {}
    r = read()
    if time.time() - r.get('at', 0) > FRESH_S: subprocess.run([sys.executable, f'{PROJECT}/valuation/kept_store.py', 'count'], capture_output=True, timeout=600); r = read()
    if r:
        t = f'{LEFT}.{os.getpid()}'
        with open(t, 'w') as f: f.write(str(r['left']))
        os.utime(t, (r['at'], r['at'])); os.replace(t, LEFT)
    today = time.strftime('%Y-%m-%d', time.gmtime())
    for n in os.listdir(SHM):
        if n.startswith(TAG + '20') and not n.startswith(TAG + today): os.remove(f'{SHM}/{n}')


def stopped(who, n, path):
    """One line for the morning audit, which tells the coordinator."""
    import json
    with open(f'{PROJECT}/usage/room_stops.jsonl', 'a') as f: f.write(json.dumps(dict(at=int(time.time()), who=who, files=int(n), path=path)) + '\n')


PTH = 'import sys; exec("try:\\n import kilian_room_guard as g; g.start()\\nexcept Exception: pass")\n'


def install(pythons=None):
    """True when every Python of this machine loads this file as it starts."""
    import glob, subprocess
    try:
        with open(__file__, encoding='utf-8') as f: text = f.read()
        done = f'{SHM}/{TAG}installed'; key = f'{hash_of(text)}\n'
        if pythons is None:
            try:
                with open(done) as f: lines = f.read().split('\n')
                if lines[0] + '\n' == key and lines[1:] and all(os.path.isfile(p) for p in lines[1:] if p): return True
            except OSError: pass
        put = []
        for py in pythons or sorted({p for d in ('/usr/bin', '/usr/local/bin') for p in glob.glob(f'{d}/python3.*') if p.rsplit('.', 1)[1].isdigit()}):
            r = subprocess.run([py, '-I', '-c', 'import site; print(site.getsitepackages()[0])'], capture_output=True, text=True, timeout=20)
            if r.returncode: continue
            d = r.stdout.strip(); os.makedirs(d, exist_ok=True)
            for n, t in (('kilian_room_guard.py', text), ('kilian_room_guard.pth', PTH)):
                p = f'{d}/{n}'
                with open(f'{p}.{os.getpid()}', 'w', encoding='utf-8') as f: f.write(t)
                os.replace(f'{p}.{os.getpid()}', p); put.append(p)
        if pythons is None:
            with open(f'{done}.{os.getpid()}', 'w') as f: f.write(key + '\n'.join(put))
            os.replace(f'{done}.{os.getpid()}', done)
        return bool(put)
    except (OSError, ValueError, subprocess.SubprocessError) as e: print(f'room_guard.py: not installed ({e})', file=sys.stderr); return False


def hash_of(text):
    import hashlib
    return hashlib.sha256(text.encode()).hexdigest()


if __name__ == '__main__':
    try: import glob_args   # not there beside the installed copy
    except ImportError: pass
    a = sys.argv[1:]
    if a[:1] == ['refresh']: refresh()
    elif a[:1] == ['stopped']: stopped(*a[1:4])
    else: install()   # the hook: each event, one small read when it is in place
