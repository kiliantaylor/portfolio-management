#!/usr/bin/env python3
"""Which paths does a Bash command write to? Shared by the guards that protect one path (2026-12-21 false block: audit_gate's
session-record guard refused a heredoc that wrote a new repo file only because the file's text named the record folder; the
guard matched the folder anywhere in the command instead of only where something is written).

writes_to(cmd, hit) is True when some write in cmd lands on a path for which hit(path) is True. A write is:
  - a redirect (> >> &> >|) to a path;
  - an argument of tee, rm, mv, truncate, shred, touch, unlink, rmdir, ln, chmod, chown, sed -i / perl -i (file arguments);
  - the destination of cp, rsync, install; of= of dd; the start paths of find ... -delete / -exec;
  - in Python code run by the command (python -c, python - <<EOF, python <<EOF): open(..., 'w'/'a'/'x'/'+'), write_text,
    write_bytes, os.remove/unlink/rename/replace/truncate, shutil.move/copy*/rmtree on a path whose text names the target,
    directly or through a variable assigned from it;
  - shell code run by bash -c / sh -c / bash <<EOF, checked the same way.
Text that is only data (a heredoc that feeds cat > file or a script, an echo argument, a grep pattern, a commit message) is
never a write. Variables set in the command are expanded; after cd into a protected folder every relative write counts; a
target built by command substitution counts when the command names the target anywhere (it cannot be resolved here). Python
code that does not parse falls back to the old rule (names the target and has a write call).
Tests: python3 test_shell_writes.py
"""
import ast, fnmatch, os, re, shlex

INTERP_PY = re.compile(r'^(?:.*/)?python[0-9.]*$')
INTERP_SH = re.compile(r'^(?:.*/)?(?:ba|z|da|k)?sh$')
WRAPPERS = {'sudo', 'env', 'command', 'nohup', 'time', 'nice', 'exec', 'builtin', 'timeout', 'stdbuf'}
ALL_ARGS = {'tee', 'rm', 'mv', 'truncate', 'shred', 'touch', 'unlink', 'rmdir', 'ln', 'chmod', 'chown', 'chgrp'}
LAST_ARG = {'cp', 'rsync', 'install', 'scp'}
REDIR = {'>', '>>', '>|', '&>', '&>>', '<>'}
SEPS = {';', '&&', '||', '|', '&', '|&', '(', ')', '\n'}
PY_WRITE = re.compile(r'open\([^)]*[\'"][^\'"]*[wax+][^\'"]*[\'"]|write_text|write_bytes|\.write\(|os\.(?:remove|unlink|rename|'
                      r'replace|truncate)|shutil\.|json\.dump')
HEREDOC = re.compile(r'<<(-?)\s*([\'"]?)([A-Za-z_][\w.-]*)\2')
VAR = re.compile(r'\$\{?([A-Za-z_]\w*)\}?')


def _glob_hit(path, probes):
    """A path with glob characters counts when it could expand to a target."""
    if not any(ch in path for ch in '*?['): return False
    return any(fnmatch.fnmatch(p, path) or fnmatch.fnmatch(p, path.rstrip('/') + '/*') for p in probes)


class _Scan:
    def __init__(self, hit, needles, probes, whole):
        self.hit, self.needles, self.probes, self.whole = hit, needles, probes, whole

    def named(self, text):
        return any(n and n in text for n in self.needles)

    def target(self, word, env, cwd):
        """Is this written word a protected path?"""
        w = VAR.sub(lambda m: env.get(m.group(1), m.group(0)), word)
        if '__SUB__' in w or '$(' in w or '`' in w: return self.named(self.whole)  # cannot resolve a command substitution here
        if w.startswith('~'): w = os.path.expanduser(w)
        if cwd and not w.startswith('/'): w = os.path.join(cwd, w)
        w = os.path.normpath(w) if w else w
        return bool(w) and (self.hit(w) or _glob_hit(w, self.probes))

    # ---------- shell ----------
    def shell(self, cmd, env=None, cwd=None):
        env = dict(env or {})
        cmd = re.sub(r'\d?>\s*/dev/null|\d?>&\d|&>\s*/dev/null', ' ', cmd)
        lines, bodies, i = cmd.split('\n'), [], 0
        out = []
        while i < len(lines):  # cut heredoc bodies out, remembering which line each belongs to
            ln = lines[i]; out.append(ln); i += 1
            for m in HEREDOC.finditer(ln):
                strip, delim, body = m.group(1) == '-', m.group(3), []
                while i < len(lines) and (lines[i].strip() if strip else lines[i]) != delim:
                    body.append(lines[i]); i += 1
                i += 1
                bodies.append((len(out) - 1, '\n'.join(body)))
        box = [cwd]
        for n, ln in enumerate(out):
            if self.line(HEREDOC.sub(' ', ln), env, [b for k, b in bodies if k == n], box):
                return True
        return False

    def tokens(self, s):
        try:
            lx = shlex.shlex(s, posix=True, punctuation_chars=';&|()<>')
            lx.whitespace_split, lx.commenters = True, ''
            return list(lx)
        except ValueError:
            return s.replace(';', ' ; ').split()

    def line(self, ln, env, bodies, cwd_box):
        subs = re.findall(r'\$\(([^()]*)\)|`([^`]*)`', ln)  # command substitutions run code of their own
        if any(self.shell(a or b, env, cwd_box[0]) for a, b in subs): return True
        ln = re.sub(r'\$\([^()]*\)|`[^`]*`', '__SUB__', ln)
        toks = self.tokens(ln)
        seg, segs = [], []
        for t in toks:
            if t in SEPS: segs.append(seg); seg = []
            else: seg.append(t)
        segs.append(seg)
        for seg in segs:
            if self.segment(seg, env, bodies, cwd_box): return True
        return False

    def segment(self, seg, env, bodies, cwd_box):
        cwd = cwd_box[0]
        args, j = [], 0
        while j < len(seg):  # redirects
            t = seg[j]
            if (t in REDIR or re.fullmatch(r'\d?>>?\|?', t) or t in ('&>', '&>>')) and j + 1 < len(seg):
                if self.target(seg[j + 1], env, cwd): return True
                j += 2; continue
            if t == '<' and j + 1 < len(seg): j += 2; continue
            if re.fullmatch(r'\d+', t) and j + 1 < len(seg) and seg[j + 1] in REDIR: j += 1; continue
            args.append(t); j += 1
        while args and re.fullmatch(r'[A-Za-z_]\w*=.*', args[0]):  # assignments
            k, v = args.pop(0).split('=', 1)
            env[k] = VAR.sub(lambda m: env.get(m.group(1), m.group(0)), v)
        while args and args[0] in WRAPPERS:
            args.pop(0)
            while args and (args[0].startswith('-') or re.fullmatch(r'[A-Za-z_]\w*=.*', args[0]) or re.fullmatch(r'[\d.]+[smhd]?', args[0])):
                args.pop(0)
        if not args:
            return False
        name, rest = os.path.basename(args[0]), args[1:]
        if name == 'export':
            for a in rest:
                if '=' in a: k, v = a.split('=', 1); env[k] = v
            return False
        if name in ('cd', 'pushd'):
            d = rest[0] if rest else '~'
            d = os.path.expanduser(VAR.sub(lambda m: env.get(m.group(1), m.group(0)), d))
            cwd_box[0] = os.path.normpath(os.path.join(cwd or '/', d)) if not d.startswith('/') else os.path.normpath(d)
            return False
        files = [a for a in rest if not a.startswith('-')]
        if name in ALL_ARGS:
            return any(self.target(a, env, cwd) for a in files)
        if name in LAST_ARG:
            return bool(files) and self.target(files[-1], env, cwd)
        if name == 'dd':
            return any(a.startswith('of=') and self.target(a[3:], env, cwd) for a in rest)
        if name in ('sed', 'perl') and any(re.fullmatch(r'-[a-zA-Z]*i\S*|--in-place\S*', a) for a in rest):
            has_e = any(a in ('-e', '--expression', '-f') for a in rest)
            fs = files if has_e else files[1:]  # first bare word is the script
            return any(self.target(a, env, cwd) for a in fs)
        if name == 'find' and any(a in ('-delete', '-exec', '-execdir', '-fprint', '-fls') for a in rest):
            starts = []
            for a in rest:
                if a.startswith('-') or a in ('!', '('): break
                starts.append(a)
            return any(self.target(a, env, cwd) for a in starts or ['.'])
        if name == 'xargs':
            return self.segment(rest[next((k for k, a in enumerate(rest) if not a.startswith('-')), len(rest)):], env, bodies, cwd_box) \
                if rest else False
        if INTERP_PY.match(name):
            if '-c' in rest:
                k = rest.index('-c')
                return k + 1 < len(rest) and self.python(rest[k + 1], env, cwd)
            script = [a for a in rest if not a.startswith('-')]
            if not script or script[0] == '-':
                return any(self.python(b, env, cwd) for b in bodies)
            return False  # a script file: heredoc is its stdin data
        if INTERP_SH.match(name):
            if '-c' in rest:
                k = rest.index('-c')
                return k + 1 < len(rest) and self.shell(rest[k + 1], env, cwd)
            script = [a for a in rest if not a.startswith('-')]
            if not script:
                return any(self.shell(b, env, cwd) for b in bodies)
            return False
        if name in ('eval', 'source', '.'):
            return self.named(' '.join(rest)) or any(self.named(b) for b in bodies)
        return False

    # ---------- python ----------
    def python(self, code, env, cwd):
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return self.named(code) and bool(PY_WRITE.search(code))
        tainted = set()

        def bad(node):
            if node is None: return False
            src = ast.get_source_segment(code, node) or ''
            if self.named(src): return True
            for n in ast.walk(node):
                if isinstance(n, ast.Name) and n.id in tainted: return True
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and (self.hit(os.path.normpath(n.value)) if n.value.startswith('/') else False):
                    return True
            return False

        for _ in range(3):  # taint names assigned from the target, a few rounds for chains
            for n in ast.walk(tree):
                if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and bad(n.value):
                    for t in (n.targets if isinstance(n, ast.Assign) else [n.target]):
                        tainted.update(x.id for x in ast.walk(t) if isinstance(x, ast.Name))
                elif isinstance(n, (ast.For, ast.comprehension)) and bad(n.iter):
                    tainted.update(x.id for x in ast.walk(n.target) if isinstance(x, ast.Name))
                elif isinstance(n, ast.withitem) and n.optional_vars is not None and bad(n.context_expr):
                    tainted.update(x.id for x in ast.walk(n.optional_vars) if isinstance(x, ast.Name))
                elif isinstance(n, ast.NamedExpr) and bad(n.value):
                    tainted.add(n.target.id)

        def mode_writes(call, pos):
            m = call.args[pos] if len(call.args) > pos else next((k.value for k in call.keywords if k.arg == 'mode'), None)
            if m is None: return False
            if isinstance(m, ast.Constant) and isinstance(m.value, str): return bool(re.search(r'[wax+]', m.value))
            return True  # mode we cannot read: count it

        for n in ast.walk(tree):
            if not isinstance(n, ast.Call): continue
            f = n.func
            fname = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ''
            owner = ast.get_source_segment(code, f.value) if isinstance(f, ast.Attribute) else ''
            if fname == 'open' and isinstance(f, ast.Name):
                if n.args and bad(n.args[0]) and mode_writes(n, 1): return True
            elif fname == 'open' and isinstance(f, ast.Attribute):  # Path(...).open('w') / os.open / io.open
                if owner in ('io', 'codecs'):
                    if n.args and bad(n.args[0]) and mode_writes(n, 1): return True
                elif owner == 'os':
                    if n.args and bad(n.args[0]): return True
                elif bad(f.value) and mode_writes(n, 0): return True
            elif fname in ('write_text', 'write_bytes', 'unlink', 'rmdir', 'touch', 'rename', 'replace', 'chmod', 'symlink_to', 'hardlink_to') \
                    and isinstance(f, ast.Attribute) and owner not in ('os', 'shutil'):
                if bad(f.value): return True
            elif owner == 'os' and fname in ('remove', 'unlink', 'rmdir', 'removedirs', 'truncate', 'rename', 'replace', 'renames',
                                             'symlink', 'link', 'chmod', 'utime', 'mkfifo'):
                if any(bad(a) for a in n.args): return True
            elif owner == 'shutil' and fname in ('move', 'rmtree'):
                if any(bad(a) for a in n.args): return True
            elif owner == 'shutil' and fname.startswith('copy'):
                if len(n.args) > 1 and bad(n.args[1]): return True
            elif owner == 'subprocess' or (isinstance(f, ast.Attribute) and owner == 'os' and fname in ('system', 'popen')):
                for a in n.args:
                    s = a.value if isinstance(a, ast.Constant) and isinstance(a.value, str) else \
                        ' '.join(shlex.quote(e.value) for e in a.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)) \
                        if isinstance(a, (ast.List, ast.Tuple)) else None
                    if s and self.shell(s, env, cwd): return True
                    if s is None and bad(a): return True
        if cwd and self.hit(cwd):  # relative writes after cd into the folder
            return bool(PY_WRITE.search(code))
        return False


def code_writes_to(code, hit, needles=(), probes=()):
    """For the text of a file being written (a helper script run later): True when, read as Python (or, if it is not Python,
    as shell), it writes to a protected path. A fragment that is neither falls back to: names the target and has a write call."""
    import textwrap
    s = _Scan(hit, tuple(needles), tuple(probes), str(code or ''))
    body = textwrap.dedent(s.whole)
    try:
        ast.parse(body)
        return s.python(body, {}, None)
    except SyntaxError:
        pass
    try:
        return s.shell(body) or (s.named(body) and bool(PY_WRITE.search(body)))
    except RecursionError:
        return s.named(body)


def writes_to(cmd, hit, needles=(), probes=()):
    """True when cmd writes to a path p with hit(p). needles: strings that name the target (for code that cannot be resolved);
    probes: sample protected paths used to test glob targets."""
    s = _Scan(hit, tuple(needles), tuple(probes), str(cmd or ''))
    try:
        return s.shell(s.whole)
    except RecursionError:
        return s.named(s.whole)
