#!/usr/bin/env python3
"""PreToolUse hook on Bash: forecast and scoring data is never deleted by hand (Kilian 2026-11-30 04:57Z: "don't delete data
ever unless it's in scope, we are trying to measure the accuracy of llm forecasting with this project, that data is critical").

Refused, no override: a command that, when it runs, removes data: anything under valuation/runs/ or valuation/scoring/, the
files forecast_log.csv, preprint_log.json, preprint_calendar.json, rule_overrides.jsonl, trades.json, book.json, or a round's
driver_model_*.xlsx. What counts is the path a delete operation lands on, never the words in the command (2026-12-21 false
blocks: two scripts that edited check code, whose text held a variable named rm and a runs/ path; a grep for delete words).

SAVED RESULTS too (Kilian 2026-12-25: "THE THING THAT STOPS YOU THROWING STUFF AWAY", and, about a factor model deleted from a scratch folder and built again
while this check was live: "THATS ALREADY SUPPOSED TO BE LIVE"): anything in usage/kept or usage/once, and in any other place, scratch folders included, a
result valuation/keep.py saved, however quick it was to build (Kilian the same day, about a 60-second cutoff: "no"). Whether a scratch folder holds one is
looked up on the disk.

The command is read by shell_writes' shell reader. Delete operations:
  - shell: rm, unlink, shred, truncate, git rm, git clean, find -delete / -exec, xargs of these, rsync --delete /
    --remove-source-files, mv out of the data folders, a redirect or cp of /dev/null that empties a file;
  - Python run by the command (-c, a heredoc, a scratch script): os.remove/unlink/truncate, shutil.rmtree, Path.unlink, and
    shutil.move / os.rename / os.replace / Path.rename out of the data folders, and shell commands it runs;
  - code for another interpreter (perl, ruby, node, awk ...): the old word test on that whole command.
A recursive delete also counts on a folder that holds data (valuation/, the project folder). rmdir removes only empty folders.
Paths follow the folder the session is in, any cd, variables, loops, globs and links; a scratch copy under /tmp is not the
data. A target known only when the command runs is judged by where its value comes from: it counts when that source names data.
A project script is its reviewed code (routines/prune.py and routines/runs_archive.py apply their own KEEP rules: only files
git already holds byte for byte leave the disk).
Tests: python3 plugins/thread-guard/hooks/test_data_delete_check.py
"""
import ast, fnmatch, glob, itertools, json, os, re, shlex, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project_cfg, settings_repo
import shell_writes as SW

DEL = re.compile(r'\b(?:rm|unlink|shred|truncate)\b|\bgit\s+(?:-C\s+\S+\s+)?rm\b|\bfind\b[^|;&]*-delete\b|os\.(?:remove|unlink|rmdir)\(|'
                 r'shutil\.rmtree\(|\.unlink\(|\bmv\b[^|;&]*\s/dev/null\b')
DATA = re.compile(r'\bvaluation/(?:runs|scoring)\b|(?:^|[\s\'"=])(?:runs|scoring)/|\bforecast_log\.csv\b|\bpreprint_(?:log|calendar)\.json\b|\brule_overrides\.jsonl\b|'
                  r'\btrades\.json\b|\bbook\.json\b|\bdriver_model_[\w.-]*\.xlsx\b')
ROOTS = ('/mnt/project-files', '/mnt/attach/project-files')
DIRS = ('valuation/runs', 'valuation/scoring', 'usage/kept', 'usage/once')
FILES = ('valuation/forecast_log.csv', 'valuation/data/preprint_log.json', 'valuation/data/preprint_calendar.json',
         'valuation/data/rule_overrides.jsonl', 'valuation/data/trades.json', 'valuation/data/book.json')
NAMES = re.compile(r'(?:' + '|'.join(re.escape(os.path.basename(f)) for f in FILES) + r'|driver_model_[\w.-]*\.xlsx)\Z')
NEAR = re.compile(r'runs|scoring|kept|once|valuation|project-files|' + NAMES.pattern)  # text that may lead to data
SCRATCH = ('/tmp', '/var/tmp', '/dev/shm')
OWN_CODE = re.compile(rf'/{settings_repo.ANY}/|/\.claude/plugins/')
OTHER_CODE = re.compile(r'^(?:perl|ruby|node|php|awk|gawk|mawk|Rscript)[0-9.]*$')
SEARCH = {'grep', 'egrep', 'fgrep', 'rg', 'ag', 'sed', 'awk'}
COMPILED = re.compile(r'(?:^|/)__pycache__(?:/|$)|\.py[co]$')  # Python's compiled copies: the only thing in the data folders that is not data
# commands that run the command given to them
LAUNCH = {'setsid', 'ionice', 'flock', 'parallel', 'chronic', 'unbuffer', 'doas', 'taskset', 'chrt', 'strace', 'script', 'watch', 'su', 'runuser'}
DELETERS = {'rm', 'unlink', 'shred', 'truncate', 'mv', 'cp', 'rsync', 'find', 'git', 'xargs'}
# A value known only when the command runs: YES when what it comes from names data, else NO.
YES, NO, SAFE = '\ue020', '\ue021', '/tmp/\ue022'
UNK = re.compile(f'[{YES}{NO}]')


SAVED = re.compile(r'_[0-9a-f]{20}_\d+\.(?:json|pkl)$')  # keep.py's name for a result and for its record

KEPT_AS = ('/0_f_' + 'a' * 20 + '_1.pkl', '/0_f_' + 'a' * 20 + '_1.json', '/left/0_f_1.pkl', '/2026-12-25_a.json', '/slow/a.json')  # what files in usage/kept and usage/once are called


def saved_result(p):
    """A result of keep.py on disk, or its label; left/ holds what it saved by name."""
    return bool(SAVED.search(p) or re.search(r'/left/[^/]+_\d+\.(?:pkl|json)$', p)) and os.path.isfile(p)


def saved_in(p, rec=True):
    """The saved results that go when this path (globs allowed) is deleted."""
    for q in glob.glob(p, recursive=True):
        if os.path.isdir(q) and not os.path.islink(q):
            if rec: yield from (os.path.join(d, f) for d, _, fs in os.walk(q) for f in fs if saved_result(os.path.join(d, f)))
        elif saved_result(q): yield q


def comps(p): return [c for c in p.split('/') if c]


# A project's own data (project_cfg.py; Kilian 2026-12-28, in his betting project, after a price download kept only the last price of each market:
# "i also need you to be blocked from deleting any data we download for studies"). Each entry of data_paths is the end of a folder's or a file's path,
# "jayhawk-ff/archive" or "book-odds/*.json": wherever that run of names stands in a path, on this machine or on his computer, it and all below it is data.
# In thread-guard/project.json: "data_paths": ["jayhawk-ff/archive", "book-odds/*.json"] and "data_roots": ["jayhawk-ff"], the names of folders that hold such
# data, so that removing one whole counts. A project without them, Portfolio Management included, has only the data named above.
def _names(key, ok):
    d = project_cfg.load().get(key)
    return [x.strip('/') for x in d if isinstance(x, str) and re.fullmatch(ok, x) and x.strip('/')] if isinstance(d, list) else []


def data_paths(): return [x for x in _names('data_paths', r'[\w.*?/-]+') if not re.fullmatch(r'[*?/.]+', x)]   # never an entry that is all wildcards


def data_roots(): return _names('data_roots', r'[\w.-]+')


OWN = [comps(f) for f in data_paths()]
OWN_ROOTS = set(data_roots())


def own_data(q, rec):
    """Is this path (globs allowed) the project's own data, or inside it; with rec also a folder that holds it?"""
    c = [x for x in comps(q) if x != '.']
    same = lambda a, b: fnmatch.fnmatchcase(a, b) or fnmatch.fnmatchcase(b, a) or a == '**'
    for f in OWN:
        if any(all(same(c[i + j], f[j]) for j in range(len(f))) for i in range(len(c) - len(f) + 1)): return True
        if rec and c and any(all(same(c[i + j], f[j]) for j in range(len(c) - i)) for i in range(max(0, len(c) - len(f) + 1), len(c))): return True   # ends inside an entry: jayhawk-ff/backend holds backend/data
    return bool(rec and c and OWN and (c[-1] in OWN_ROOTS or c[-1] in ('*', '**') and len(c) > 1 and c[-2] in OWN_ROOTS))


def globbed(p): return any(ch in p for ch in '*?[')


def under(p, d): return p == d or p.startswith(d + '/')


def braces(p):
    m = re.search(r'\{([^{}]*,[^{}]*)\}', p)
    return [y for x in m.group(1).split(',') for y in braces(p[:m.start()] + x + p[m.end():])] if m else [p]


def parent(p):
    """The folder of a path; the folder of an unknown path is as unknown, with the same source."""
    d = os.path.dirname(p)
    return d if UNK.search(d) or not UNK.search(p) or d else UNK.search(p).group(0)


def reaches(p, rec, disk=True):
    """Does deleting this absolute path (globs allowed) remove data? rec: a folder goes with all it holds. disk: look in a scratch folder for saved results;
    not for a path known only in part, which would make every delete below /tmp count."""
    through, p = p.endswith('/'), os.path.normpath(p)
    if not globbed(p):  # deleting a link removes only the link, unless a slash after it follows it
        real = os.path.realpath(p) if through else os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p))
        if any(under(real, d) for d in SCRATCH): return disk and any(saved_in(real, rec))
    elif any(under(p, d) for d in SCRATCH): return disk and any(saved_in(p, rec))
    else: real = p
    if COMPILED.search(p): return False
    for q in {p, real}:
        if OWN and own_data(q, rec): return True
        c = comps(q)
        if re.search(r'(?:^|/)valuation/(?:runs|scoring)(?:/|$)', q) or NAMES.match(c[-1] if c else ''): return True
        for root, loc in itertools.product(ROOTS, DIRS + FILES):
            t = comps(root + '/' + loc)
            if '**' in c: k = c.index('**'); same = all(fnmatch.fnmatchcase(b, a) for a, b in zip(c[:k], t)) and (rec or loc in DIRS or fnmatch.fnmatchcase(t[-1], c[-1]))
            else: same = all(fnmatch.fnmatchcase(b, a) for a, b in zip(c, t))
            if same and ('**' in c or len(c) >= len(t) and (loc in DIRS or len(c) == len(t)) and (rec or len(c) > len(t) or loc in FILES) or rec and len(c) < len(t)): return True
        if globbed(c[-1] if c else '') and 'driver_model_' in c[-1]: return True
    return False


def judge(p, cwd, rec):
    """Does deleting the path this word stands for remove data?"""
    p = os.path.expanduser(p)
    if not p: return False
    if '\ue022' in p:  # inside a fresh temp folder, unless .. or a link leads out of it
        if p.startswith(SAFE) and '..' in comps(p): p = os.path.normpath(p)
        if '\ue022' in p: return False
    u = UNK.search(p)
    if OWN and (u or not p.startswith('/') and not cwd) and own_data(UNK.sub('/', p), rec): return True   # a named part of the path says so, whatever stands in front of it ($HOME on his computer)
    if not u:
        if p.startswith('/'): return reaches(p, rec)
        if cwd and not UNK.search(cwd): return reaches(os.path.join(cwd, p), rec)
        if '\ue022' in (cwd or ''): return False
        return bool(re.match(r'(?:\./)?(?:valuation/)?(?:runs|scoring)(?:/|$)', p)) or bool(NAMES.search(os.path.basename(p))) \
            or any(reaches(os.path.join(r, b, p), rec) for r in ROOTS for b in ('', 'valuation', 'valuation/data') if p not in ('.', '*'))
    head = p[:u.start()]
    if '/' in head:  # a fixed folder in front
        d = head[:head.rindex('/')] or '/'
        if not d.startswith('/') and cwd: d = os.path.join(cwd, d)
        if d.startswith('/'):
            if reaches(d, False, False) or reaches(d + '/x', False, False): return True
            if not reaches(d, True, False): return False
    fixed = UNK.sub('/', p[u.start():])  # every fixed part after the first unknown, wherever it stands
    if re.search(r'/(?:runs|scoring)(?:/|$)', fixed) or '/' in p[u.start():] and NAMES.match(os.path.basename(p)): return True
    if YES in p: return True
    return bool(cwd and not head.startswith('/') and not UNK.search(cwd) and reaches(cwd + '/x', False))


class Deletes(SW._Scan):
    """shell_writes' reader, asking what each command deletes instead of what it writes."""

    ROOT = '/'

    def lost(self, d): return False  # this reader marks what it does not know itself (YES, NO)

    SETTINGS = ()  # environment settings that say where a command works (git_commit_check)

    def __init__(self, whole):
        super().__init__(None, (), (), whole)
        self.argv, self.naming = '', False
        self.remote = False   # the command runs on his computer: this machine's disk says nothing about its files

    # ---------- what counts as data (git_commit_check asks the same reader about another folder) ----------
    def removes(self, p, cwd, rec):
        """Does deleting this path remove data?"""
        if not judge(p, cwd, rec): return False
        self.found = os.path.join(cwd or '', p); return True

    def data_word(self, v): return bool(DATA.search(v) or re.match(r'/?(?:runs|scoring)/', v))

    def by_words(self, text, cwd):
        """Code this reader cannot parse is judged by its words."""
        return bool(DEL.search(text) and DATA.search(text))

    # ---------- where an unknown value comes from ----------
    def named(self, text, env=None, cwd=None):
        """Does shell text name data as a path (a search pattern is not a path)?"""
        if self.naming: return False  # a $1 inside the text being read
        self.naming = True
        try: return self.names_data(text, env, cwd)
        finally: self.naming = False

    def names_data(self, text, env, cwd):
        for ln, bodies, subs in SW.read_shell(text)[0]:
            seg = []
            for t in self.tokens(ln) + [';']:
                if t not in SW.SEPS: seg.append(t); continue
                if seg and os.path.basename(seg[0]) in SEARCH and not any(a in ('-e', '-f') for a in seg):
                    k = next((k for k, a in enumerate(seg) if k and not a.startswith('-')), None)
                    if k: del seg[k]
                for w in seg:
                    for v in self.expand(w, env or {}):
                        v = v.translate(SW.UNMASK)
                        if not re.search(r'\s', v) and not UNK.search(v) and (DATA.search(v) or re.search(r'/(?:runs|scoring)(?:/|$)', v)
                                                                             or '/' in v and judge(v, cwd, False)): return True
                seg = []
            if any(self.names_data(x, env, cwd) for x in subs): return True
        return False

    def unknown(self, text, env=None, cwd=None): return YES if self.named(text, env, cwd) else NO

    # ---------- shell values ----------
    def expand(self, word, env):
        out = ['']
        for part in re.split(r'(\ue011\d+\ue012|\$\{[^}]*\}|\$[A-Za-z_]\w*|\$[0-9@*])', word):
            m = SW.SUB.fullmatch(part)
            v = re.fullmatch(r'\$\{?([A-Za-z_]\w*|[0-9@*])(?::?-([^}]*))?([%#/^,:][^}]*)?\}?', part) if part.startswith('$') else None
            if m: vals = self.sub_values(self.subs[int(m.group(1))] if int(m.group(1)) < len(self.subs) else '', env)
            elif v:
                vals = env.get(v.group(1))
                if vals is None: vals = [os.environ[v.group(1)]] if v.group(1) in os.environ else [v.group(2)] if v.group(2) else \
                    [self.unknown(self.whole) if re.fullmatch(r'[0-9@*]', v.group(1)) else NO]
                elif isinstance(vals, str): vals = [vals]
            elif part.startswith('${'): vals = [NO]
            else: vals = [part]
            out = [a + b for a in out for b in vals]
        return [SW.unlit(b) for w in out for b in braces(w)]

    at = None  # the folder the command being read runs in

    def segs_of(self, text):
        for ln, bodies, subs in SW.read_shell(text)[0]:
            seg, pipe = [], []
            for t in self.tokens(ln) + [';']:
                if t in SW.SEPS:
                    if seg: pipe.append(seg)
                    seg = []
                    if t not in ('|', '|&'):
                        if pipe: yield pipe, subs
                        pipe = []
                else:
                    u = t.translate(SW.UNMASK); seg.append(t if u == t else SW.Lit(u))

    def sub_values(self, text, env):
        """What $(text) may print, as paths."""
        out, cwd, keep = [], self.at, self.subs
        for pipe, subs in self.segs_of(text):
            self.subs = subs
            if pipe[0][0] == 'cd': cwd = os.path.normpath(os.path.join(cwd or '', self.one(self.expand(pipe[0][1], env)))) if len(pipe[0]) > 1 else cwd; continue
            out += self.printed(pipe, env, cwd, text)
        self.subs = keep
        return out or [NO]

    def printed(self, pipe, env, cwd, text):
        """Paths a pipeline prints."""
        first = [a for a in pipe[0]]
        while first and (first[0] in SW.KEYWORDS or first[0] in SW.WRAPPERS): first.pop(0)
        name, rest = (os.path.basename(first[0]), first[1:]) if first else ('', [])
        words = [x for a in rest if not a.startswith('-') for x in self.expand(a, env)]
        if name == 'mktemp': return [SAFE]
        if name == 'pwd': return [cwd or NO]
        if name in ('echo', 'printf', 'realpath', 'readlink'): items = [y for w in words for y in w.split()]
        elif name == 'basename': items = [os.path.basename(w) for w in words[:1]]
        elif name == 'dirname': items = [parent(w) or '.' for w in words]
        elif name == 'date': items = [NO]
        elif name == 'find': items = self.find_paths(rest, env, cwd)
        elif name == 'ls':
            items = []
            for w in words or ['.']:
                items += [w] if globbed(w) or any(re.fullmatch(r'-\w*d\w*', a) for a in rest) or '.' in os.path.basename(w).strip('.') else \
                    ['*'] if w == '.' else [w.rstrip('/') + '/*']
        elif name == 'git' and 'ls-files' in rest: items = [w for w in words if w not in ('ls-files', cwd)] or ['**']
        else: return [self.unknown(' | '.join(' '.join(shlex.quote(x) for x in s) for s in pipe), env, cwd)]
        for s in pipe[1:]:  # a grep on file names narrows a listing
            if os.path.basename(s[0]) in ('grep', 'egrep', 'fgrep'):
                items = [i for i in items if not globbed(i) or '**' in i or self.listing_match(i, cwd, s)]
        return items or [SAFE]

    @staticmethod
    def listing_match(item, cwd, grep):
        """May a protected entry of this listing pass the grep? Asked of grep itself, on the protected names, so its own
        syntax and flags decide. An entry inside the data folders always may; so may any grep that reads other files."""
        d = os.path.join(cwd or '', os.path.dirname(item))
        if reaches(d + '/x', False): return True
        t = [comps(r + '/' + l) for r in ROOTS for l in DIRS + FILES]
        names = {x[len(comps(d))] for x in t if len(x) > len(comps(d)) and x[:len(comps(d))] == comps(d)}
        if not names: return False
        words = [SW.unlit(a) for a in grep[1:]]
        flags = [a for a in words if a.startswith('-')]
        if len(words) - len(flags) != 1 or any(not re.fullmatch(r'-[EFGPivwx]+', a) for a in flags) or re.search(r'[\ue000-\uf8ff]|\$[\w{]', ''.join(words)): return True
        try: return subprocess.run([os.path.basename(grep[0])] + words, input='\n'.join(sorted(names)) + '\n', capture_output=True, text=True).returncode != 1
        except (OSError, subprocess.SubprocessError): return True

    @staticmethod
    def stays(to, cwd):
        """Is this move destination among the data? One known only when the command runs is not, unless a fixed part says so."""
        t = UNK.sub(NO, to)
        if UNK.match(t) and not re.search(r'/(?:runs|scoring)(?:/|$)', t): return False
        return judge(t, cwd, False) or judge(t.rstrip('/') + '/x', cwd, False)

    def positional(self, args, env, cwd):
        env = dict(env); vals = [self.expand(a, env) for a in args]
        for k, v in enumerate(vals): env[str(k)] = v
        env['@'] = env['*'] = [x for v in vals[1:] for x in v] or [NO]
        return env

    # ---------- find ----------
    def find_paths(self, rest, env, cwd):
        """Paths a find may print or act on: a start inside the data as it is; data below a start only if the filters let any
        data file through; otherwise a path that is not data."""
        if '-empty' in rest and any(a == '-type' and b == 'd' for a, b in zip(rest, rest[1:])) and '-o' not in rest: return [SAFE]  # empty folders hold no data
        starts, k = [], 0
        while k < len(rest) and rest[k] in ('-L', '-H', '-P'): k += 1
        while k < len(rest) and not rest[k].startswith('-') and rest[k] not in ('!', '('): starts += self.expand(rest[k], env); k += 1
        tests, neg, depth, anyof = [], False, None, False
        while k < len(rest):
            a = rest[k]
            if a in ('!', '-not'): neg = True; k += 1; continue
            if a in ('-name', '-iname', '-path', '-ipath', '-wholename') and k + 1 < len(rest):
                pruned = k + 2 < len(rest) and rest[k + 2] == '-prune'
                tests.append((a, self.expand(rest[k + 1], env), neg or pruned)); k += 1
            elif a == '-maxdepth' and k + 1 < len(rest) and rest[k + 1].isdigit(): depth = int(rest[k + 1]); k += 1
            elif a in ('-o', '-or') and rest[k - 1] != '-prune': anyof = True
            neg = False; k += 1

        def passes(path, inside):
            """May find's tests let this protected location through (inside: some entry below it, whose name is not known)?"""
            pos, shown = [], path + '/\ue030/\ue031' if inside else path  # an entry no pattern can name except by a wildcard
            for flag, pats, n in tests:
                by_name = flag in ('-name', '-iname')
                if n:
                    if any(fnmatch.fnmatch(os.path.basename(shown) if by_name else shown, pt) for pt in pats): return False
                    if not by_name and '-prune' in rest and any(fnmatch.fnmatch('/'.join(path.split('/')[:k]), pt) for k in range(1, path.count('/') + 2) for pt in pats): return False
                    if by_name and any(pt in comps(path) for pt in pats) and '-prune' in rest: return False  # a pruned folder above it
                elif by_name: pos.append(any(self.name_may(pt) if inside else fnmatch.fnmatch(os.path.basename(path), pt) for pt in pats))
                else: pos.append(any(self.path_may(pt, path + '/') if inside else fnmatch.fnmatch(path, pt) for pt in pats))
            return not pos or (any(pos) if anyof else all(pos))
        out = []
        for st in starts or ['.']:
            if UNK.search(st) or judge(st, cwd, False) or judge(st + '/x', cwd, False):  # starts inside the data
                if passes(st, False): out.append(st)
                if (depth is None or depth > 0) and passes(st, True): out.append(st.rstrip('/') + '/x')
                continue
            full = os.path.normpath(os.path.join(cwd or '', os.path.expanduser(st)))
            if any(under(os.path.realpath(full), d) for d in SCRATCH):
                out += [q for q in saved_in(full) if (depth is None or len(comps(q)) - len(comps(full)) <= depth) and passes(q, False)]
                continue
            for r, l in itertools.product(ROOTS, DIRS + FILES):
                loc = r + '/' + l
                if not under(loc, full) and full != '/': continue
                deep = len(comps(loc)) - len(comps(full))
                shown = os.path.join(st, '/'.join(comps(loc)[len(comps(full)):]))  # the path as find prints and matches it
                if (depth is None or deep <= depth) and passes(shown, False): out.append(loc)
                if l in DIRS and (depth is None or deep < depth) and (any(passes(shown + n, False) for n in KEPT_AS) if l.startswith('usage/') else passes(shown, True)): out.append(loc + '/x')
        return out or [SAFE]

    @staticmethod
    def name_may(pat):
        """May a data file or folder (any name but a compiled copy's) match the -name pattern?"""
        return not COMPILED.search(pat)

    @staticmethod
    def path_may(pat, prefix):
        """Is there any path starting with prefix that the -path pattern matches? (find's * crosses folders.) Followed exactly:
        the places in the pattern reachable after reading prefix; one left means the rest can be matched."""
        toks = re.findall(r'\[!?\]?[^\]]*\]|\\?.', pat, re.S)

        def close(st):
            st = set(st)
            for k in sorted(st):
                while k < len(toks) and toks[k] == '*': k += 1; st.add(k)
            return st
        st = close({0})
        for ch in prefix:
            st = close({k if toks[k] == '*' else k + 1 for k in st if k < len(toks) and (toks[k] in ('*', '?') or fnmatch.fnmatchcase(ch, toks[k]) or toks[k][-1:] == ch and toks[k][:1] == '\\')})
        return bool(st)

    # ---------- shell commands ----------
    def segment(self, seg, env, bodies, cwd_box):
        self.at = cwd_box[0]
        return super().segment(seg, env, bodies, cwd_box)

    def gone(self, word, env, cwd, rec):
        self.at = cwd
        return any(self.removes(p, cwd, rec) for p in self.expand(word, env))

    def left(self, srcs, dst, env, cwd):
        """mv: data moved to a place that is not among the data."""
        to = self.expand(dst, env)
        return any(self.gone(s, env, cwd, True) for s in srcs) and not all(self.stays(t, cwd) for t in to)

    def redirect(self, word, op, before, bodies, env, cwd):
        quiet = not before or before[0] in (':', 'true') or before[:2] == ['cat', '/dev/null'] or before[0] in ('echo', 'printf') and not ''.join(before[1:]).replace('-n', '')
        if op in ('>', '>|') and OWN and not quiet:   # a project's own data is not written over either; a new file there is no loss
            for p in self.expand(word, env):
                if not own_data(UNK.sub('/', os.path.expanduser(p)), False): continue
                full = os.path.join(cwd or '', os.path.expanduser(p))
                known = full.startswith('/') and not UNK.search(full) and not self.remote
                if op == '>|' or (os.path.isfile(full) if known else not re.search(r'\bset\s+-(?:o\s+noclobber|C)\b', str(self.whole or ''))):
                    self.found = full; return True
            return False
        return op in ('>', '>|') and quiet and not bodies and self.gone(word, env, cwd, False)

    def program(self, path, env, cwd):
        p, text = super().program(path, env, cwd)
        if text is not None: return p, text
        for w in self.expand(path, env):  # a script written earlier, outside the project and the settings repo
            p = os.path.realpath(os.path.join(cwd or '', w))
            if not any(under(p, r) for r in ROOTS) and not OWN_CODE.search(p) and p not in self.running and os.path.isfile(p):
                try: return p, open(p, encoding='utf-8').read()
                except (OSError, UnicodeDecodeError): pass
        return None, None

    def git(self, rest, env, cwd):
        k = 0
        while k < len(rest) and rest[k].startswith('-'):
            if rest[k] == '-C' and k + 1 < len(rest): cwd = os.path.normpath(os.path.join(cwd or '', self.one(self.expand(rest[k + 1], env))))
            k += 2 if rest[k] in ('-C', '-c', '--git-dir', '--work-tree') else 1
        sub, args = (rest[k], rest[k + 1:]) if k < len(rest) else ('', [])
        opts = args[:args.index('--')] if '--' in args else args
        if sub not in ('rm', 'clean') or any(a == '--dry-run' or re.fullmatch(r'-[a-zA-Z]*n[a-zA-Z]*', a) for a in opts): return False
        files, skip = [], False
        for a in args:
            if skip: skip = False
            elif a in ('-e', '--exclude'): skip = True
            elif not a.startswith('-'): files.append(a)
        return any(self.gone(f, env, cwd, True) for f in files or (['.'] if sub == 'clean' else []))

    def command(self, name, rest, args, env, bodies, cwd_box):
        cwd = cwd_box[0]
        cut = rest.index('--') if '--' in rest else len(rest)
        opts = [a for a in rest[:cut] if a.startswith('-')]
        files = [a for a in rest[:cut] if not a.startswith('-')] + rest[cut + 1:]
        if name == 'vgit.sh': return self.git(rest, env, ROOTS[0])
        if name == 'git': return self.git(rest, env, cwd)
        if name == 'read':
            src = self.printed(self.upstream, env, cwd, '') if self.upstream else [self.unknown(self.whole, env, cwd)]
            for v in files: env[v] = src
            return False
        if name in ('rm', 'unlink', 'shred', 'truncate'):
            rec = name == 'rm' and any(a == '--recursive' or re.fullmatch(r'-[a-zA-Z]*[rR][a-zA-Z]*', a) for a in opts)
            return any(self.gone(f, env, cwd, rec) for f in files)
        if name == 'mv':
            t = next((k for k, a in enumerate(rest) if a in ('-t', '--target-directory') and k + 1 < len(rest)), None)
            if t is not None: return self.left([f for f in files if f is not rest[t + 1]], rest[t + 1], env, cwd)
            return len(files) > 1 and self.left(files[:-1], files[-1], env, cwd)
        if name == 'cp': return len(files) == 2 and files[0] == '/dev/null' and self.gone(files[1], env, cwd, False)
        if name == 'rsync':
            return len(files) > 1 and (any(a.startswith('--delete') for a in opts) and self.gone(files[-1], env, cwd, True)
                                       or '--remove-source-files' in opts and self.left(files[:-1], files[-1], env, cwd))
        if name == 'find':
            paths = self.find_paths(rest, env, cwd)
            if '-delete' in rest and any(self.removes(p, cwd, True) for p in paths): return True
            for k, a in enumerate(rest):
                if a in ('-exec', '-execdir', '-ok', '-okdir'):
                    e = next((j for j in range(k + 1, len(rest)) if rest[j] in (';', '+')), len(rest))
                    inner = dict(env, FOUND=paths)
                    if self.segment([type(x)(x.replace('{}', '${FOUND}')) for x in rest[k + 1:e]], inner, [], [cwd]): return True
            return False
        if name == 'xargs':
            k, tok = 0, None
            while k < len(rest) and rest[k].startswith('-'):
                if re.match(r'-I.|--replace=', rest[k]): tok = re.sub(r'-I|--replace=', '', rest[k])
                elif rest[k] == '-I' and k + 1 < len(rest): tok = rest[k + 1]
                k += 2 if rest[k] in ('-I', '-n', '-P', '-L', '-d', '-s', '-a', '-E') else 1
            src = self.printed(self.upstream, env, cwd, '') if self.upstream else [self.unknown(self.whole, env, cwd)]
            cmd = rest[k:]
            cmd = [type(x)(x.replace(tok, '${FOUND}')) for x in cmd] if tok else cmd + ['${FOUND}']
            return self.segment(cmd, dict(env, FOUND=src), bodies, [cwd])
        if name in LAUNCH:
            for k, a in enumerate(rest):
                if re.search(r'\s', a):
                    if self.shell(SW.unlit(a), env, cwd): return True
                elif os.path.basename(a) in DELETERS or SW.INTERP_PY.match(a) or SW.INTERP_SH.match(a):
                    fed = name == 'parallel' and self.upstream
                    return self.segment(rest[k:] + (['${FOUND}'] if fed else []), dict(env, FOUND=self.printed(self.upstream, env, cwd, '')) if fed else env, bodies, [cwd])
            return False
        if name == 'eval': return self.shell(' '.join(x for a in rest for x in self.expand(a, env)[:1]), env, cwd)
        if OTHER_CODE.match(name):
            return self.by_words(' '.join([name] + rest + bodies), cwd)
        if SW.INTERP_PY.match(name): self.argv = ' '.join(shlex.quote(x) for a in rest if '\n' not in a for x in self.expand(a, env)); return None
        if SW.INTERP_SH.match(name) or name in ('source', '.') or '/' in args[0]: return None
        return False

    # ---------- python ----------
    def python(self, code, env, cwd):
        try: tree = ast.parse(code)
        except SyntaxError: return self.by_words(code, cwd)
        return PyDeletes(self, tree, env, cwd).run()


def rings(uses):
    """The names in the order they can be worked out, those built from each other together (Tarjan's strongly connected components)."""
    at, low, stack, out = {}, {}, [], []
    def visit(j):
        at[j] = low[j] = len(at)
        stack.append(j)
        for u in uses[j]:
            if u not in at: visit(u)
            if u in stack: low[j] = min(low[j], low[u])
        if low[j] == at[j]:
            k = stack.index(j)
            out.append(stack[k:]); del stack[k:]
    for j in uses:
        if j not in at: visit(j)
    return out


def parts(n):
    """The nodes right under this one, looked up once: a long script's nodes are asked for theirs many times over."""
    try: return n.parts_
    except AttributeError: pass
    out = []
    for f in n._fields:
        if f in ('ctx', 'op', 'ops'): continue   # Load, Add, Eq: nothing here looks for those
        v = getattr(n, f, None)
        if isinstance(v, ast.AST): out.append(v)
        elif isinstance(v, list): out += [x for x in v if isinstance(x, ast.AST)]
    n.parts_ = out
    return out


def walk(n):
    """ast.walk over parts()."""
    out = [n]
    for x in out: out += parts(x)
    return out


class PyDeletes:
    """What Python code deletes: each delete call's path is worked out from the constants, names and joins it is built from."""
    ACTS = {'remove', 'unlink', 'truncate', 'rmtree', 'rename', 'renames', 'replace', 'move', 'system', 'popen', 'chdir'}
    JOINS = {'join', 'joinpath', 'Path', 'PurePath', 'PosixPath', 'format', 'with_name', 'with_suffix', 'replace', 'glob', 'iglob', 'rglob', 'iterdir', 'scandir', 'walk'}
    ITER = {'sorted', 'list', 'set', 'tuple', 'reversed', 'filter', 'iter', 'next', 'max', 'min'}
    SAME = {'str', 'abspath', 'normpath', 'expanduser', 'realpath', 'resolve', 'absolute', 'expandvars', 'fspath', 'strip', 'rstrip', 'as_posix'}

    def __init__(self, scan, tree, env, cwd):
        self.scan, self.tree, self.env, self.cwd = scan, tree, env, cwd
        self.vals, self.alias, self.known, self.sets = {}, {}, {}, None
        self.all = walk(tree)   # walked once, not again for each attribute the program uses (half the time of reading a long script, 2026-12-24)
        self.defs = {n.name: n for n in self.all if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        prose = [n.value for n in self.all if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value and not re.search(r'\s', n.value)]
        self.unk = YES if scan.named(scan.argv, env, cwd) or any(scan.data_word(v) for v in prose) else NO
        for n in self.all:
            if isinstance(n, ast.Import):
                for a in n.names: self.alias[a.asname or a.name.split('.')[0]] = a.name if a.asname else a.name.split('.')[0]
            elif isinstance(n, ast.ImportFrom):
                for a in n.names: self.alias[a.asname or a.name] = f'{n.module}.{a.name}'
        self.scope(tree, [])
        for n in self.all:
            if isinstance(n, ast.Assign):
                for t in n.targets: self.bind(t, n.value, False)
            elif isinstance(n, (ast.AnnAssign, ast.NamedExpr)) and n.value is not None: self.bind(n.target, n.value, False)
            elif isinstance(n, ast.AugAssign): self.bind(n.target, ast.BinOp(n.target, n.op, n.value) if isinstance(n.op, (ast.Add, ast.Div)) else n.value, False)
            elif isinstance(n, (ast.For, ast.AsyncFor, ast.comprehension)): self.bind(n.target, n.iter, True)
            elif isinstance(n, ast.withitem) and n.optional_vars is not None: self.bind(n.optional_vars, n.context_expr, False)
            elif isinstance(n, ast.Call):
                f = n.func
                if isinstance(f, ast.Attribute) and f.attr in ('append', 'add', 'extend', 'update', 'insert') and isinstance(f.value, ast.Name):
                    for a in n.args: self.bind(f.value, a, False)
                if isinstance(f, ast.Name) and f.id in self.defs:
                    d = self.defs[f.id].args; ps = [a.arg for a in d.posonlyargs + d.args]
                    named = {a.called: a.arg for a in d.args + d.kwonlyargs}
                    for a, v in list(zip(ps, n.args)) + [(named[k.arg], k.value) for k in n.keywords if k.arg in named]:
                        self.vals.setdefault(a, []).append((v, None))
        for d in self.defs.values():
            ps = [a.arg for a in d.args.posonlyargs + d.args.args]
            for a, v in list(zip(reversed(ps), reversed(d.args.defaults))) + [(a.arg, v) for a, v in zip(d.args.kwonlyargs, d.args.kw_defaults) if v is not None]: self.vals.setdefault(a, []).append((v, None))

    def scope(self, node, outer):
        """Gives a function's own variables a name of their own, so two functions' p are two names, as they are when the code runs."""
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            a = node.args
            for x in a.defaults + a.kw_defaults + getattr(node, 'decorator_list', []):  # worked out where the function is defined
                if x is not None: self.scope(x, outer)
            body, own, shared, todo = node.body if isinstance(node.body, list) else [node.body], set(), set(), []
            todo += body
            while todo:
                x = todo.pop()
                if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store): own.add(x.id)
                elif isinstance(x, (ast.Global, ast.Nonlocal)): shared |= set(x.names)
                if not isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)): todo += parts(x)
            params = a.posonlyargs + a.args + a.kwonlyargs + [x for x in (a.vararg, a.kwarg) if x]
            own = {x: f'{x}@{node.lineno}.{node.col_offset}' for x in (own | {p.arg for p in params}) - shared - set(self.defs) - set(self.alias)}
            for p in params: p.called, p.arg = p.arg, own.get(p.arg, p.arg)
            for x in body: self.scope(x, outer + [own])
            return
        if isinstance(node, ast.Name): node.id = next((o[node.id] for o in reversed(outer) if node.id in o), node.id)
        for x in parts(node): self.scope(x, outer)

    def bind(self, t, v, loop):
        if isinstance(t, ast.Name): self.vals.setdefault(t.id, []).append((v, 'each' if loop else None))
        elif isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name): self.vals.setdefault(t.value.id, []).append((v, None))
        elif isinstance(t, (ast.Tuple, ast.List)):
            for k, x in enumerate(t.elts):
                if isinstance(v, (ast.Tuple, ast.List)) and not loop and len(v.elts) == len(t.elts): self.bind(x, v.elts[k], False)
                elif isinstance(x, ast.Name): self.vals.setdefault(x.id, []).append((v, k if loop else 'part'))
                elif isinstance(x, (ast.Tuple, ast.List)):
                    for y in walk(x):
                        if isinstance(y, ast.Name): self.vals.setdefault(y.id, []).append((v, 'part'))

    def full(self, f):
        """The dotted name a function is, through imports and simple renames (rm = os.remove)."""
        if isinstance(f, ast.Name):
            if f.id in self.alias: return self.alias[f.id]
            v = self.vals.get(f.id) or []
            return self.full(v[0][0]) if len(v) == 1 and isinstance(v[0][0], ast.Attribute) else f.id
        if isinstance(f, ast.Attribute):
            b = self.full(f.value) if isinstance(f.value, (ast.Name, ast.Attribute)) else ''
            return f'{b}.{f.attr}' if b in ('os', 'os.path', 'shutil', 'subprocess', 'glob', 'pathlib', 'tempfile') or isinstance(f.value, ast.Name) and f.value.id in self.alias else '.' + f.attr
        return ''

    LONG = os.pathconf('/', 'PC_PATH_MAX')  # a longer string is no path

    def product(self, parts, glue):
        out = {''}
        for k, vs in enumerate(parts): out = {x if len(x) <= self.LONG else self.unk for x in (glue(a, b) if k else b for a in out for b in vs)}
        return out

    def settle(self, calls):
        """What each name and local function behind these calls may be, from what they are built from: repeated until nothing changes. One that
        keeps growing (x = x + 'a') is unknown past what was found."""
        self.given = [g for n in self.all for g in self.settings(n)]
        need, todo = set(), [x for n in calls for x in [n.func] + list(n.args) + [k.value for k in n.keywords]] + [v for _, v in self.given]
        while todo:  # only the names a delete's path is built from
            for x in walk(todo.pop()):
                if isinstance(x, ast.Name) and x.id not in need:
                    need.add(x.id)
                    todo += [v for v, _ in self.vals.get(x.id, [])] + ([r for r in walk(self.defs[x.id]) if isinstance(r, ast.Return)] if x.id in self.defs else [])
        self.table, self.returns = {k: set() for k in self.vals if k in need}, {k: set() for k in self.defs if k in need}
        rets = {k: [r.value for r in walk(d) if isinstance(r, ast.Return) and r.value is not None] for k, d in self.defs.items() if k in need}
        jobs = {('v', k): self.vals[k] for k in self.table} | {('r', k): [(r, None) for r in rs] for k, rs in rets.items()}
        uses = {j: {u for v, _ in got if v is not None for x in walk(v) if isinstance(x, ast.Name) for u in (('v', x.id), ('r', x.id)) if u in jobs} for j, got in jobs.items()}
        put = lambda j, new: (self.table if j[0] == 'v' else self.returns).__setitem__(j[1], new)
        value = lambda j: {x for v, h in jobs[j] for x in self.ev(v, h)}
        for ring in rings(uses):
            if ring[0] not in uses[ring[0]] and len(ring) == 1: put(ring[0], value(ring[0]))
            elif any(self.builds(v, ring) for j in ring for v, _ in jobs[j]):  # p = p + x keeps growing: its own earlier value is unknown
                for j in ring: put(j, {self.unk})
                for j, new in [(j, value(j) | {self.unk}) for j in ring]: put(j, new)
            else:  # passed round unchanged or cut down: a value gets round n names in n turns
                for turn in ring:
                    for j in ring: put(j, value(j))
                late = [j for j in ring if value(j) != (self.table if j[0] == 'v' else self.returns)[j[1]]]
                for j in late: put(j, value(j) | {self.unk})  # cut down a step at a time (p = parent of p): the rest is unknown
        for t in (self.table, self.returns):
            for k in t: t[k] = t[k] or {self.unk}

    def builds(self, n, ring):
        """Does this expression join a ring's own name to something, so that going round makes a longer value each time?"""
        names = {k for _, k in ring}
        return any(isinstance(x, ast.Name) and x.id in names for b in (walk(n) if n is not None else ())
                   if isinstance(b, (ast.BinOp, ast.JoinedStr)) or isinstance(b, ast.Call) and self.full(b.func).split('.')[-1] in self.JOINS for x in walk(b))

    def settings(self, n):
        """The environment settings the scanner asks about (a git repository's), wherever the program gives one a value."""
        pairs = []
        if isinstance(n, ast.Dict): pairs = list(zip(n.keys, n.values))
        elif isinstance(n, ast.Assign): pairs = [(t.slice, n.value) for t in n.targets if isinstance(t, ast.Subscript)]
        elif isinstance(n, ast.Call):
            pairs = [(ast.Constant(k.arg), k.value) for k in n.keywords if k.arg] + ([(n.args[0], n.args[1])] if len(n.args) == 2 else [])
        return [(k.value, v) for k, v in pairs if isinstance(k, ast.Constant) and k.value in self.scan.SETTINGS]

    def ev(self, n, how=None):
        """The strings (paths, with globs for listings) this expression may be."""
        return {self.unk} if n is None else set(self.ev1(n, how))

    def ev1(self, n, how):
        plus = lambda a, b: a + b
        if isinstance(n, ast.Constant):  # an unquoted heredoc or -c "..." lets the shell fill in $NAME first
            v = str(n.value)
            return set(self.scan.expand(v, self.env)) if re.search(r'\$\{?[A-Za-z_]', v) else {v}
        if isinstance(n, ast.Name):
            return self.table.get(n.id, {self.unk})
        if isinstance(n, ast.Starred): return self.ev(n.value)
        if isinstance(n, ast.FormattedValue): return self.ev(n.value)
        if isinstance(n, ast.JoinedStr): return self.product([self.ev(v) for v in n.values], plus)
        if isinstance(n, (ast.List, ast.Tuple, ast.Set)): return {x for e in n.elts for x in self.ev(e, None if how in ('each', None) else how)}
        if isinstance(n, ast.Dict): return {x for e in list(n.values) + [k for k in n.keys if k] for x in self.ev(e)}
        if isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp)): return self.ev(n.elt)
        if isinstance(n, ast.IfExp): return self.ev(n.body) | self.ev(n.orelse)
        if isinstance(n, ast.BoolOp): return {x for v in n.values for x in self.ev(v)}
        if isinstance(n, ast.Await): return self.ev(n.value)
        if isinstance(n, ast.Subscript):
            if self.full(n.value).split('.')[-1] in ('argv', 'environ'): return {self.unk}
            return self.ev(n.value)
        if isinstance(n, ast.BinOp):
            if isinstance(n.op, ast.Add): return self.product([self.ev(n.left), self.ev(n.right)], plus)
            if isinstance(n.op, ast.Div): return self.product([self.ev(n.left), self.ev(n.right)], os.path.join)
            if isinstance(n.op, ast.Mod):
                a = [self.ev(x) for x in (n.right.elts if isinstance(n.right, ast.Tuple) else [n.right])]
                return {y for s in self.ev(n.left) for y in self.fill(s, r'%[-\d.]*[a-z]', a)}
            return {self.unk}
        if isinstance(n, ast.Attribute):
            b = self.ev(n.value)
            if any('\ue022' in x for x in b): return b  # a temp file's .name
            if self.fresh(n.attr): return {SAFE}
            if n.attr in ('name', 'stem'): return {os.path.basename(x) for x in b} if not (isinstance(n.value, ast.Name) and self.is_open(n.value)) else b
            if n.attr == 'parent': return {parent(x) for x in b}
            if n.attr == 'path': return b
            return {self.unk}
        if isinstance(n, ast.Call): return self.call_values(n, how)
        return {self.unk}

    def fresh(self, attr):
        if attr not in self.known: self.known[attr] = self.set_fresh(attr)
        return self.known[attr]

    def set_fresh(self, attr):
        """Is this attribute (self.r) only ever set to a new temp folder in this program, and set nowhere out of its sight?"""
        if self.sets is None:
            self.sets = {}
            for n in self.all:
                for t in n.targets if isinstance(n, ast.Assign) else ():
                    if isinstance(t, ast.Attribute): self.sets.setdefault(t.attr, []).append(n.value)
        sets = self.sets.get(attr)   # most attributes are never set, and the whole program need not be read for them
        if not sets or not all(isinstance(v, ast.Call) and self.full(v.func) == 'tempfile.mkdtemp' and not v.args
                               and all(k.arg in ('prefix', 'suffix') and isinstance(k.value, ast.Constant) and '/' not in str(k.value.value) for k in v.keywords) for v in sets): return False
        stores = sum(isinstance(x, ast.Attribute) and x.attr == attr and not isinstance(x.ctx, ast.Load) for x in self.all)
        named = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ('setattr', 'exec', 'eval') for n in self.all) \
            or any(isinstance(n, ast.ClassDef) and attr in {x.id for b in n.body for x in walk(b) if isinstance(b, (ast.Assign, ast.AnnAssign)) and isinstance(x, ast.Name)} for n in self.all)
        return len(sets) == stores and not named

    def is_open(self, name): return any(isinstance(v, ast.Call) and self.full(v.func).endswith('open') for v, _ in self.vals.get(name.id, []))

    def is_path(self, n, seen=()):
        """Is this value a Path (a table or series has .rename and .replace too)? Followed back to what built it."""
        if isinstance(n, ast.Name): return n.id not in seen and any(self.is_path(v, seen + (n.id,)) for v, _ in self.vals.get(n.id, []))
        if isinstance(n, ast.BinOp): return isinstance(n.op, ast.Div) and (self.is_path(n.left, seen) or self.is_path(n.right, seen))
        if isinstance(n, ast.Attribute): return n.attr == 'parent' and self.is_path(n.value, seen)
        if isinstance(n, (ast.List, ast.Tuple)): return any(self.is_path(e, seen) for e in n.elts)
        if isinstance(n, (ast.ListComp, ast.GeneratorExp)): return self.is_path(n.elt, seen)
        if isinstance(n, ast.Subscript): return self.is_path(n.value, seen)
        if isinstance(n, ast.IfExp): return self.is_path(n.body, seen) or self.is_path(n.orelse, seen)
        if not isinstance(n, ast.Call): return False
        name = self.full(n.func)
        if name.split('.')[-1] in ('Path', 'PosixPath', 'cwd', 'home') or name in ('.iterdir', '.rglob', '.with_name', '.with_suffix', '.joinpath'): return True
        if name in ('.glob', '.resolve', '.absolute', '.expanduser'): return self.is_path(n.func.value, seen)
        if isinstance(n.func, ast.Name) and n.func.id in self.defs:
            return any(self.is_path(r.value, seen) for r in walk(self.defs[n.func.id]) if isinstance(r, ast.Return) and r.value is not None)
        return name in self.ITER and bool(n.args) and self.is_path(n.args[0], seen)

    def fill(self, s, pat, args):
        parts, k = [], 0
        for p in re.split(f'({pat})', s):
            if re.fullmatch(pat, p) and p: parts.append(args[k] if k < len(args) else {self.unk}); k += 1
            else: parts.append({p})
        return self.product(parts, lambda a, b: a + b)

    def call_values(self, n, how):
        f, name = n.func, self.full(n.func)
        last = name.split('.')[-1]
        recv = f.value if isinstance(f, ast.Attribute) and name.startswith('.') else None
        if isinstance(f, ast.Name) and f.id in self.defs:
            return self.returns[f.id]
        if name.startswith('tempfile.'): return {SAFE}
        if last in ('getcwd', 'cwd'): return {self.cwd or self.unk}
        if name.split('.')[-1] == 'join' and recv is not None:  # 'sep'.join(list)
            return self.product([self.ev(e) for e in n.args[0].elts], lambda a, b: a + '/' + b) if n.args and isinstance(n.args[0], (ast.List, ast.Tuple)) else {self.unk}
        if last in ('join', 'Path', 'PurePath', 'PosixPath', 'joinpath'):
            return self.product(([self.ev(recv)] if recv is not None else []) + [self.ev(a) for a in n.args], os.path.join)
        if last == 'open' and n.args: return self.ev(n.args[0])  # only its .name is ever used as a path
        if last == 'dirname' and n.args: return {parent(x) for x in self.ev(n.args[0])}
        if last == 'basename' and n.args: return {os.path.basename(x) for x in self.ev(n.args[0])}
        if last in ('with_name', 'with_suffix') and recv is not None and n.args:
            cut = parent if last == 'with_name' else (lambda x: os.path.splitext(x)[0])
            return self.product([{cut(x) for x in self.ev(recv)}, self.ev(n.args[0])], os.path.join if last == 'with_name' else lambda a, b: a + b)
        if last in ('glob', 'iglob', 'rglob'):
            if recv is None: return self.ev(n.args[0]) if n.args else {self.unk}
            return self.product([self.ev(recv)] + ([{'**'}] if last == 'rglob' else []) + [self.ev(a) for a in n.args[:1]], os.path.join)
        if last == 'listdir': return {'*'}  # bare names: the code joins them to the folder itself
        if last in ('iterdir', 'scandir'): return self.product([self.ev(recv) if recv is not None else self.ev(n.args[0]) if n.args else {'.'}, {'*'}], os.path.join)
        if last == 'walk':
            top = self.ev(n.args[0]) if n.args else self.ev(recv) if recv is not None else {'.'}
            return {'*'} if how in (1, 2) else self.product([top, {'**'}], os.path.join)
        if last == 'enumerate' and n.args: return self.ev(n.args[0], 'each') if how != 0 else {'0'}
        if last == 'zip': return self.ev(n.args[how], 'each') if isinstance(how, int) and how < len(n.args) else {x for a in n.args for x in self.ev(a)}
        if last in self.ITER and n.args: return self.ev(n.args[-1] if last == 'filter' else n.args[0], how)
        if last in ('get', 'getenv'): return (self.ev(n.args[1]) if len(n.args) > 1 else set()) | {self.unk}
        if last in self.SAME: return self.ev(recv if recv is not None else n.args[0]) if recv is not None or n.args else {self.unk}
        if last == 'format' and recv is not None:
            a = [self.ev(x) for x in list(n.args) + [k.value for k in n.keywords]]
            return {y for s in self.ev(recv) for y in self.fill(s, r'\{[^{}]*\}', a)}
        if last == 'replace' and recv is not None and len(n.args) == 2:
            return {r.replace(a, b) if a else r for r in self.ev(recv) for a in self.ev(n.args[0]) for b in self.ev(n.args[1])}
        if last == 'split' and recv is not None and not n.args: return {y for x in self.ev(recv) for y in x.split()}
        return {self.unk}

    def gone(self, node, rec): return any(self.scan.removes(p, self.cwd, rec) for p in self.ev(node))

    def left(self, src, dst):
        """Moved out of the data. A save that swaps a temp file beside its target in place (same unknown path) stays in place."""
        s, d = self.ev(src), self.ev(dst)
        if d and all(self.scan.stays(x, self.cwd) or any(UNK.match(x) and y.startswith(x) for y in s) for x in d): return False
        return any(self.scan.removes(x, self.cwd, True) for x in s)

    def shell_text(self, node):
        """Shell commands this argument may be."""
        if isinstance(node, (ast.List, ast.Tuple)):
            return self.product([{shlex.quote(x) for x in self.ev(e)} for e in node.elts], lambda a, b: a + ' ' + b)
        if isinstance(node, ast.Name):
            return {t for v, _ in self.vals.get(node.id, []) if v is not node for t in self.shell_text(v)}
        return self.ev(node)

    def run(self):
        calls = [n for n in self.all if isinstance(n, ast.Call) and not (self.full(n.func) == '.replace' and len(n.args) != 1 and not n.keywords) and (self.full(n.func) == 'map' or self.full(n.func).split('.')[-1] in self.ACTS or self.full(n.func).startswith('subprocess.'))]
        if not calls: return False
        self.settle(calls)
        calls.sort(key=lambda n: (n.lineno, n.col_offset))
        maybe = {id(x) for b in self.all if isinstance(b, (ast.If, ast.IfExp, ast.Try, ast.BoolOp)) for x in walk(b)} if any(self.full(n.func) == 'os.chdir' for n in calls) else ()  # may not run
        for n in calls:
            f, a = n.func, n.args
            name = self.full(f)
            if name == 'map' and len(a) > 1: name, a = self.full(a[0]), a[1:]
            kw = {k.arg: k.value for k in n.keywords}
            if name in ('os.remove', 'os.unlink', 'os.truncate') and (a or 'path' in kw):
                if self.gone(a[0] if a else kw['path'], False): return True
            elif name == 'shutil.rmtree' and (a or 'path' in kw):
                if self.gone(a[0] if a else kw['path'], True): return True
            elif name in ('os.rename', 'os.replace', 'os.renames', 'shutil.move'):
                src, dst = a[0] if a else kw.get('src'), a[1] if len(a) > 1 else kw.get('dst')
                if src is not None and self.left(src, dst): return True
            elif isinstance(f, ast.Attribute) and name == '.unlink':
                if self.gone(f.value, False): return True
            elif isinstance(f, ast.Attribute) and name in ('.rename', '.replace') and len(a) + ('target' in kw) == 1 and self.is_path(f.value):
                if self.left(f.value, a[0] if a else kw['target']): return True
            elif (name.startswith('subprocess.') or name in ('os.system', 'os.popen')) and (a or 'args' in kw):
                cwd = os.path.join(self.cwd or '', self.scan.one(sorted(self.ev(kw['cwd'])))) if 'cwd' in kw else self.cwd
                env = {**self.env, **{k: sorted({x for g, v in self.given if g == k for x in self.ev(v)}) for k, _ in self.given}}
                if any(self.scan.shell(re.sub(r'\ue022', 'fresh', t), env, cwd) for t in self.shell_text(a[0] if a else kw['args'])): return True
            elif name == 'os.chdir' and a:
                to = os.path.normpath(os.path.join(self.cwd or '', self.scan.one(sorted(self.ev(a[0])))))
                self.cwd = self.scan.one([self.cwd, to]) if id(n) in maybe else to
        return False


def deletes_data(cmd, cwd=None, remote=False):
    """What running cmd removes of the forecast, run, scoring or book data: the path, or True when it cannot be named; False when nothing."""
    def make():
        s = Deletes(cmd); s.remote = remote; return s
    return SW.each_folder(make, lambda s: s.shell(cmd, {}, cwd)) or False


def by_words(cmd):
    """The word test this check used before 2026-12-21; only for a command the reader fails on."""
    parts = [cmd] if re.search(r'python3?\s+(?:-c|-\s*<<)', cmd) else re.split(r'\|\||&&|;|\||\n', cmd)
    return any(DEL.search(p) and DATA.search(p) for p in parts)


def writes_over(inp, cwd):
    """A Write that replaces a file of the project's own data that is already there (the path, or '')."""
    p = os.path.join(cwd or '', os.path.expanduser(str(inp.get('file_path') or '')))
    return p if OWN and own_data(p, False) and os.path.isfile(p) else ''


def check(tool, inp, cwd=None):
    if tool == 'Write':
        p = writes_over(inp, cwd)
        return (f'NO DATA DELETES (thread-guard/project.json; Kilian 2026-12-28: "i also need you to be blocked from deleting any data we download for studies"). {p} is downloaded study '
                'data and this would write over it. Write the new file beside it under a new name.') if p else None
    if tool != 'Bash' and not (OWN and tool.endswith('__device_bash')): return None   # his computer too, where the project names its own data
    cmd = str(inp.get('command') or '')
    remote = tool != 'Bash'
    try: hit = deletes_data(cmd, None if remote else cwd, remote)
    except Exception as e:  # a bug here must never open the check
        sys.stderr.write(f'data_delete_check reader: {type(e).__name__}: {e}\n')
        hit = by_words(cmd)
    if not hit: return None
    what = (f'It would remove {hit}' if isinstance(hit, str) and not re.search('[\ue000-\uf8ff]', hit) else
            'Which path that is depends on a value known only when it runs, so look at each delete, move and overwrite in it') + '. Take that out and send the rest as it was. '
    return ('NO DATA DELETES (Kilian 2026-11-30: "don\'t delete data ever unless it\'s in scope ... that data is critical"; '
            'RULES 34; 2026-12-25: "THE THING THAT STOPS YOU THROWING STUFF AWAY"). This command deletes forecast, run, scoring or book data, or a saved result '
            '(usage/kept, usage/once, or keep.py\'s files in a scratch folder). ' + what + 'A saved result stays: a run whose code or inputs changed builds what changed by itself, and a tool is tested on a small made-up script. Nothing under runs/ or scoring/, no '
            'forecast or pre-print log, no trades.json/book.json and no round Sheet file is deleted by hand; old run '
            'files leave the disk only through routines/runs_archive.py (git keeps them). No override; if a file truly '
            'must go, tell Kilian which and why on a decision card.'
            + (' IN THIS PROJECT (thread-guard/project.json; Kilian 2026-12-28: "i also need you to be blocked from deleting any data we download for studies"): downloaded '
               'study data, here and on his computer, is never removed, emptied, moved away or written over. A new download goes beside the old one under a new name. A > into a data folder on his computer passes only after `set -o noclobber` in the same command, which makes the shell refuse to write over a file.' if OWN else ''))


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('cwd'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'data_delete_check error: {e}\n')
