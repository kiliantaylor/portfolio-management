#!/usr/bin/env python3
"""PreToolUse hook: a script that downloads does it through rawfetch.py, which saves every response whole before the script sees it
(Kilian 2026-12-28, in his betting project, after a Kalshi price download kept only the last price of each market and an ESPN download kept
only the starting lineups: "please ensure the block you are writing stops this from ever happening again").

What a script keeps of a response cannot be judged from its text in general. What can be read is how it fetches: Python that talks to the
network by itself (requests, urllib.request, httpx, aiohttp, http.client, urllib3, pycurl, websockets; curl or wget started from Python; pandas
reading an address) decides alone what is saved. So that is refused, before it is written and before it runs, and the script is sent to
rawfetch.Session, where the full body is on disk first. No override; in a thread on his order too (run.py STILL_REFUSE).

Only in a project whose thread-guard/project.json has "raw_fetch": {"exempt": ["src/propbot", ...]}: ends of paths, as in data_paths, of code
that is no study download (the live bot, an app's server). Tests (test_*.py, a tests/ folder) and this plugin are exempt. Portfolio Management has no such setting.

Refused:
  - Write, Edit, MultiEdit, NotebookEdit: a .py file (or notebook cell) whose text after the change fetches by itself;
  - Bash, and the shell on his computer (device_bash): Python typed into the command (-c, a heredoc, a heredoc that writes a .py file) that
    fetches by itself; and a script the command runs (python FILE.py, python -m MODULE) whose file can be read here and fetches by itself. A
    path on his computer is looked up in this machine's copy of the same repository or of the project folder;
  - a file sent to his computer (device_commit_files) that is such a script;
  - a file named rawfetch.py that is not the plugin's own text.
Not seen: a script that exists only on his computer, a download made by a library that fetches inside itself, curl or wget typed into a shell.
Tests: python3 test_raw_fetch_check.py
"""
import ast, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project_cfg

HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.join(HERE, 'rawfetch.py')
NET = {'requests', 'httpx', 'aiohttp', 'urllib3', 'pycurl', 'websocket', 'websockets'}
NET_SUB = {('urllib', 'request'), ('http', 'client')}
WORDS = re.compile(r'^\s*(?:import|from)\s+(?:requests|httpx|aiohttp|urllib3|pycurl|websockets?)\b|\burllib\.request\b|^\s*from\s+urllib\s+import\s+[^\n]*\brequest\b|'
                   r'\bhttp\.client\b|\burlopen\s*\(', re.M)
OTHER = re.compile(r'''\bread_(?:csv|json|parquet|html|table|xml)\(\s*[rfb]*["']https?://|["'](?:curl|wget)["' ]''')
WRITERS = ('Write', 'Edit', 'MultiEdit', 'NotebookEdit')
PY_RUN = re.compile(r'(?:^|[\s;&|(/])python[\d.]*\s+(?:-[A-Za-z]+\s+(?!-)(?=\S*\.py)|-[uBEsSIOq]+\s+)*(?:(-m)\s+([\w.]+)|([^\s;|&<>()\'"]+\.py))')
INLINE = re.compile(r'python[\d.]*\s+(?:-[A-Za-z]+\s+)*(?:-c\b|-\s|<<)|<<-?\s*[\'"]?\w+[\'"]?[^\n]*\n|>\s*[^\s;|&]+\.py\b')
ROOTS = ('/home/claude', '/home/user', '/mnt/project-files', os.path.expanduser('~'))


def settings():
    s = project_cfg.load().get('raw_fetch')
    return s if isinstance(s, dict) else None


def exempt_paths(s):
    d = s.get('exempt')
    return [x.strip('/').split('/') for x in d if isinstance(x, str) and re.fullmatch(r'[\w.*?/-]+', x) and x.strip('/')] if isinstance(d, list) else []


def exempt(path, s):
    """Code that is no study download: a test, this plugin, or what the project names."""
    p = os.path.normpath(path); c = [x for x in p.split('/') if x]
    if not c: return False
    if c[-1].startswith('test_') or c[-1] == 'conftest.py' or 'tests' in c[:-1] or '/.claude/plugins/' in p or re.search(r'/thread-guard[^/]*/hooks/', p): return True
    import fnmatch
    return any(any(all(fnmatch.fnmatchcase(c[i + j], f[j]) for j in range(len(f))) for i in range(len(c) - len(f) + 1)) for f in exempt_paths(s))


def fetches(text):
    """How this Python text reaches the network by itself: the first such line, or ''."""
    try: tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        m = WORDS.search(text) or OTHER.search(text)
        return m.group(0).strip() if m else ''
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                c = tuple(a.name.split('.'))
                if c[0] in NET or c[:2] in NET_SUB: return f'import {a.name}'
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            c = tuple(n.module.split('.'))
            if c[0] in NET or c[:2] in NET_SUB: return f'from {n.module} import ...'
            if any((c[0], a.name) in NET_SUB for a in n.names) and len(c) == 1: return f'from {n.module} import {", ".join(a.name for a in n.names)}'
        elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and (n.value.id, n.attr) in NET_SUB: return f'{n.value.id}.{n.attr}'
        elif isinstance(n, ast.Call):
            f = n.func; name = f.attr if isinstance(f, ast.Attribute) else getattr(f, 'id', '')
            if name == '__import__' and n.args and isinstance(n.args[0], ast.Constant) and str(n.args[0].value).split('.')[0] in NET | {'urllib', 'http'}: return f'__import__({n.args[0].value!r})'
            strs = [x.value for a in n.args for x in ast.walk(a) if isinstance(x, ast.Constant) and isinstance(x.value, str)]
            if re.fullmatch(r'read_(?:csv|json|parquet|html|table|xml)', name or '') and any(re.match(r'https?://', x) for x in strs[:1]): return f'{name}("http...")'
            if name in ('run', 'Popen', 'call', 'check_output', 'check_call', 'system', 'popen') and any(re.match(r'\s*(?:curl|wget)\b', x) for x in strs): return f'{name}("curl/wget ...")'
    return ''


def is_helper(text):
    try:
        with open(HELPER, encoding='utf-8') as f: return f.read() == text
    except OSError: return False


def judge(path, text, s):
    """Why this Python file may not be written or run as it stands, or ''."""
    if not text or exempt(path, s): return ''
    if os.path.basename(path) == 'rawfetch.py': return '' if is_helper(text) else 'not the plugin\'s own rawfetch.py'
    return fetches(text)


def _read(p):
    try:
        with open(p, encoding='utf-8', errors='replace') as f: return f.read()
    except OSError: return None


def after(tool, inp, path):
    """The file's text once this call has run."""
    if tool == 'Write': return str(inp.get('content') or '')
    if tool == 'NotebookEdit': return str(inp.get('new_source') or '')
    old = _read(path) or ''
    edits = inp.get('edits') if tool == 'MultiEdit' else [inp]
    for e in edits or []:
        if not isinstance(e, dict): continue
        a, b = str(e.get('old_string') or ''), str(e.get('new_string') or '')
        old = old.replace(a, b) if e.get('replace_all') else old.replace(a, b, 1) if a and a in old else old + '\n' + b
    return old


def here(path, dirs):
    """The files on this machine a path in a command may mean: as written, under each folder the command stands in, and, for a path on his
    computer ($HOME/mnt/NAME/..., ~/NAME/...), in this machine's copy of NAME."""
    path = path.strip('\'"')
    out = [os.path.join(d, path) for d in dirs] if not path.startswith(('/', '~', '$')) else [os.path.expanduser(path)]
    m = re.match(r'(?:\$HOME|\$\{HOME\}|~|/Users/[^/]+)/(?:mnt/)?(.+)', path)
    if m: out += [os.path.join(r, m[1]) for r in ROOTS] + [os.path.join(r, *m[1].split('/')[1:]) for r in ROOTS[2:3] if '/' in m[1]]
    return [p for p in dict.fromkeys(os.path.normpath(x) for x in out) if os.path.isfile(p)]


def in_command(cmd, cwd, s):
    """(what, why) for the first Python in this command that fetches by itself."""
    if INLINE.search(cmd):   # Python typed here, or a file written from here
        target = re.search(r'>\s*([^\s;|&]+\.py)\b', cmd)
        if not (target and exempt(target[1], s)):
            texts = [b for _, b in re.findall(r'<<-?\s*[\'"]?(\w+)[\'"]?[^\n]*\n(.*?)\n\s*\1\b', cmd, re.S)]
            texts += [a or b for a, b in re.findall(r"""python[\d.]*\s+(?:-[A-Za-z]+\s+)*-c\s+(?:"((?:\\.|[^"\\])*)"|'([^']*)')""", cmd)]
            for t in texts:
                if target and os.path.basename(target[1]) == 'rawfetch.py' and is_helper(t + '\n'): continue
                why = fetches(t)
                if why: return 'the Python typed into this command', why
    dirs = [cwd or ''] + [os.path.expanduser(d.strip('\'"')) for d in re.findall(r'(?:^|[;&|(]\s*)cd\s+([^\s;&|]+)', cmd)]
    dirs += [os.path.join(dirs[0], d) for d in dirs[1:] if not d.startswith('/')]
    for m in PY_RUN.finditer(cmd):
        cands = here(m[2].replace('.', '/') + '.py', dirs) + here(m[2].replace('.', '/') + '/__main__.py', dirs) if m[1] else here(m[3], dirs)
        if m[1]:   # a module of a repository on his computer: looked up under each cd the same way
            for d in dirs[1:]: cands += here(os.path.join(d, m[2].replace('.', '/') + '.py'), [''])
        for p in cands:
            why = judge(p, _read(p), s)
            if why: return p, why
    return None


def check(tool, inp, cwd=None):
    s = settings()
    if s is None: return None
    hit = None
    if tool in WRITERS:
        p = os.path.join(cwd or '', os.path.expanduser(str(inp.get('file_path') or inp.get('notebook_path') or '')))
        if p.endswith(('.py', '.ipynb')):
            why = judge(p, after(tool, inp, p), s)
            if why: hit = (p, why)
    elif tool == 'Bash' or tool.endswith('__device_bash'):
        hit = in_command(str(inp.get('command') or ''), cwd if tool == 'Bash' else None, s)
    elif tool.endswith('__device_commit_files'):
        for f in inp.get('files') or []:
            to, src = str((f or {}).get('devicePath') or ''), str((f or {}).get('stagedPath') or '')
            if to.endswith('.py') and src:
                why = judge(to, _read(src), s)
                if why: hit = (to, why); break
    if not hit: return None
    what, why = hit
    return ('DOWNLOADS SAVE EVERYTHING FIRST (Kilian 2026-12-28, after two downloads kept only a slice of what they fetched and had to be run again: "please ensure the block you are '
            f'writing stops this from ever happening again"). {what} reaches the network by itself ({why}), so it alone decides what is kept. Fetch through rawfetch instead, which '
            f'writes every response whole to disk before the script sees it: `python3 {HELPER} install FOLDER_OF_THE_SCRIPT`, then `import rawfetch; S = rawfetch.Session(STORE)` and '
            'S.get(url, params=..., headers=..., timeout=...) in place of requests.get / requests.Session().get / urlopen (r.json(), r.text, r.status_code and r.raise_for_status() work as before). '
            'STORE is the study\'s data folder: the responses go to STORE/raw-downloads/, which nobody deletes. Filter and summarise afterwards, from what was saved. '
            'No override. Code that is no study download (the live bot, a server) is named under raw_fetch.exempt in thread-guard/project.json; ask Kilian on a card before adding to it.')


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('cwd'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'raw_fetch_check error: {e}\n')
