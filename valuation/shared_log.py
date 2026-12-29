"""The only way to write a shared row log in valuation/data (.jsonl) and to read one back.

Why (2026-12-10): threads in different containers appended to the same file with open(path, 'a'). This mount writes an
append at the end of the file as the writer's container last saw it, so two appends from two containers within the propagation
delay land on the same offset: the shorter row overwrites the start of the longer one (data/sec_text_fetches.jsonl line 513,
data/unopenable_log.jsonl line 33: tails whose starts were written over), one row is split around another (sec_text_fetches
lines 652-653), or a row is overwritten whole and leaves no trace. A lock file cannot fix it: O_EXCL is not exclusive between
containers here (runlock.py, 2026-10-21).

So a writer never touches a file another container writes. append(path, row) writes the row to a new file of its own,
<path>.d/<UTC time>-<host>-<pid>-<random>.jsonl (written under a .tmp name, then renamed, so no reader sees half a row), and
lines(path) / rows(path) read the base file followed by every shard in name (= time) order. compact(path, keep) folds the
shards it sees into the base file (temp file + os.replace) and then removes those shards; only nightly.py runs it, under the
run lock, and guards' 90-day prune of rule_overrides.jsonl happens there (keep). A shard written after the fold started stays
for the next night. Shards are not tracked by git (.gitignore); they reach git once folded.
The thread-guard plugin's hooks append through this module too (plugins/thread-guard/hooks/override_log.py)."""
import concurrent.futures as cf, json, os, socket, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
AT_ONCE = 32  # files of the shared folder read or removed side by side, one at a time takes about 0.1 s each; source: fscache.py lists 32 at a time; speed only
LOGS = ('sec_text_fetches.jsonl', 'unopenable_log.jsonl', 'edgar_log.jsonl', 'absence_log.jsonl', 'rule_overrides.jsonl')


def shard_dir(path): return path + '.d'


def append(path, row):
    """One row (a dict, or one line of text) in a new shard file of its own."""
    text = (row if isinstance(row, str) else json.dumps(row)).rstrip('\n')
    if '\n' in text: raise ValueError('shared_log.append takes one row')
    d = shard_dir(path); os.makedirs(d, exist_ok=True)
    t = time.time()
    name = (time.strftime('%Y%m%dT%H%M%S', time.gmtime(t)) + f'.{int(t * 1e6) % 1000000:06d}-{socket.gethostname()[:20]}-'
            f'{os.getpid()}-{uuid.uuid4().hex[:10]}')
    tmp = os.path.join(d, name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f: f.write(text + '\n'); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, os.path.join(d, name + '.jsonl'))


append_jsonl = append


def _shards(path):
    try: return sorted(f for f in os.listdir(shard_dir(path)) if f.endswith('.jsonl'))
    except FileNotFoundError: return []


def lines(path):
    """Base file lines, then each shard's lines (time order), each ending in a newline. Missing base and shards: []."""
    out = []
    for p in [path] + [os.path.join(shard_dir(path), f) for f in _shards(path)]:
        try:
            with open(p, encoding='utf-8', errors='replace') as f: out += [l if l.endswith('\n') else l + '\n' for l in f if l.strip()]
        except FileNotFoundError: pass
    return out


def rows(path):
    """Parsed rows from lines(path); a line that does not parse is skipped here (it stays in the file)."""
    out = []
    for l in lines(path):
        try: out.append(json.loads(l))
        except ValueError: pass
    return out


def compact(path, keep=None):
    """Folds the visible shards into the base file, then removes them. keep(row) -> False drops a row (guards' prune); a line
    that does not parse is kept. Returns the number of shards folded."""
    names = _shards(path)
    if not names and keep is None: return 0
    try: base = open(path, encoding='utf-8').readlines()
    except FileNotFoundError: base = []
    def read(n):
        with open(os.path.join(shard_dir(path), n), encoding='utf-8') as f: return f.readlines()
    with cf.ThreadPoolExecutor(AT_ONCE) as ex: add = [l for ls in ex.map(read, names) for l in ls]  # in the order of names
    out = [l if l.endswith('\n') else l + '\n' for l in base + add if l.strip()]
    if keep is not None:
        def ok(l):
            try: return keep(json.loads(l))
            except ValueError: return True
        out = [l for l in out if ok(l)]
    tmp = f'{path}.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: f.writelines(out); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)
    with cf.ThreadPoolExecutor(AT_ONCE) as ex: list(ex.map(lambda n: os.remove(os.path.join(shard_dir(path), n)), names))
    return len(names)


def compact_all(data_dir=None):
    """nightly.py: folds every shared log in valuation/data (rule_overrides keeps guards.KEEP_DAYS). Returns {log: shards}."""
    import guards
    data_dir = data_dir or os.path.join(HERE, 'data')
    one = lambda n: compact(os.path.join(data_dir, n), guards.keep_row if n == 'rule_overrides.jsonl' else None)
    with cf.ThreadPoolExecutor(len(LOGS)) as ex: return dict(zip(LOGS, ex.map(one, LOGS)))  # each log has its own files
