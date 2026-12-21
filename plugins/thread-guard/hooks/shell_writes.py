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

The command is read the way the shell reads it: quotes, comments, escapes, nested $( ), backticks and heredocs are resolved in
one pass before it is split, so text inside quotes never splits a command; loop and if keywords are skipped; a heredoc written
to a file and run in the same command is read as that program. data_delete_check.py builds on the same reader (what is deleted).
Tests: python3 test_shell_writes.py
"""
import ast, contextlib, fnmatch, json, os, pickle, re, select, shlex, signal, sys, time

INTERP_PY = re.compile(r'^(?:.*/)?python[0-9.]*$')
INTERP_SH = re.compile(r'^(?:.*/)?(?:ba|z|da|k)?sh$')
WRAPPERS = {'sudo', 'env', 'command', 'nohup', 'time', 'nice', 'exec', 'builtin', 'timeout', 'stdbuf'}
WRAP_VALUE = {'sudo': 'ughpCTUrtDR', 'env': 'uC', 'nice': 'n', 'timeout': 'sk', 'stdbuf': 'ioe', 'exec': 'a', 'time': 'fo'}  # their options that take the next word
WRAP_FOLDER = {('sudo', '-D'), ('env', '-C')}  # the ones whose word is the folder to run in
ALL_ARGS = {'tee', 'rm', 'mv', 'truncate', 'shred', 'touch', 'unlink', 'rmdir', 'ln', 'chmod', 'chown', 'chgrp'}
LAST_ARG = {'cp', 'rsync', 'install', 'scp'}
REDIR = {'>', '>>', '>|', '&>', '&>>', '<>'}
ASSIGN = re.compile(r'[A-Za-z_]\w*=.*', re.S)
SEPS = {';', '&&', '||', '|', '&', '|&', '(', ')', '\n'}
PY_WRITE = re.compile(r'open\([^)]*[\'"][^\'"]*[wax+][^\'"]*[\'"]|write_text|write_bytes|\.write\(|os\.(?:remove|unlink|rename|'
                      r'replace|truncate)|shutil\.|json\.dump')
HEREDOC = re.compile(r'<<(-?)[ \t]*(?:([\'"])([^\'"\n]+)\2|\\?([^\s\'"\\;&|()<>]+))')
ENDS = ('', ';', '\n', '&')  # what ends an && / || list
LEAVES = ('exit', 'return', 'break', 'continue')
NEW_LIST = {'kind': '', 'fail': [], 'went': None, 'pre': None, 'last': '', 'cwd': None}
KEYWORDS = {'do', 'then', 'else', 'elif', 'if', 'while', 'until', '!', '{', 'time'}
MASK = {c: chr(0xE000 + k) for k, c in enumerate(';&|()<>#')}  # an operator character that is quoted or escaped: plain text
UNMASK = {ord(v): k for k, v in MASK.items()}
OPS = re.compile(r'<<<|&>>|&>|>>|>\||<>|&&|\|\||\|&|[;&|()<>]')
DOLLAR = '\ue010'  # a $ inside single quotes or escaped: never expanded at this level
SUB = re.compile('\ue011(\\d+)\ue012')  # stands for the n-th command substitution
VAR = re.compile(r'\$\{?([A-Za-z_]\w*)\}?')


def _glob_hit(path, probes):
    """A path with glob characters counts when it could expand to a target."""
    if not any(ch in path for ch in '*?['): return False
    return any(fnmatch.fnmatch(p, path) or fnmatch.fnmatch(p, path.rstrip('/') + '/*') for p in probes)


class Lit(str):
    """A word with a quoted or escaped operator character in it: never an operator."""


def unlit(w): return w.replace(DOLLAR, '$')


def read_shell(s, i=0, until=''):
    """([(line, heredoc bodies, substitution texts)], end): the logical lines of shell text, read as the shell reads them.
    until=')' stops at the parenthesis that closes a $( ); until='`' at a backtick."""
    lines, buf, subs, pending, depth, q = [], [], [], [], 0, ''
    n = len(s)

    def sub(a, b):
        buf.append(f'\ue011{len(subs)}\ue012'); subs.append(s[a:b])
    while i < n:
        c = s[i]
        if q == "'":
            if c == "'": q = ''; buf.append(c)
            else: buf.append(DOLLAR if c == '$' else MASK.get(c, c))
            i += 1; continue
        if c == '\\' and i + 1 < n:
            d = s[i + 1]; i += 2
            if d == '\n': continue
            if d == '$': buf.append(DOLLAR)
            elif d in MASK and not q: buf.append(MASK[d])
            elif d == '`': buf.append(d)
            elif q and d in MASK: buf.append('\\\\' + MASK[d])
            else: buf.append(c + d)
            continue
        if until and not q and c == until and depth == 0:
            break
        if s.startswith('$((', i):
            e = s.find('))', i)
            if e > 0: buf.append('0'); i = e + 2; continue
        if s.startswith('$(', i) or (not q and c in '<>' and s.startswith('(', i + 1)):
            _, e = read_shell(s, i + 2, ')'); sub(i + 2, e); i = e + 1; continue
        if c == '`' and until != '`':
            _, e = read_shell(s, i + 1, '`'); sub(i + 1, e); i = e + 1; continue
        if q == '"':
            if c == '"': q = ''
            buf.append(MASK.get(c, c)); i += 1; continue
        if c in '"\'': q = c; buf.append(c); i += 1; continue
        if c == '#' and (not buf or buf[-1][-1:] in ' \t;&|('):
            while i < n and s[i] != '\n': i += 1
            continue
        if s.startswith('<<<', i): buf.append(' <<< '); i += 3; continue
        m = HEREDOC.match(s, i)
        if m: pending.append((m.group(1) == '-', m.group(3) or m.group(4))); buf.append(' '); i = m.end(); continue
        if c == '(': depth += 1
        elif c == ')': depth = max(0, depth - 1)
        if c == '\n':
            i += 1
            bodies = []
            for strip, delim in pending:
                body = []
                while i < n:
                    e = s.find('\n', i); e = n if e < 0 else e
                    ln = s[i:e]
                    if (ln.lstrip('\t') if strip else ln) == delim or ln.strip() == delim: i = e + 1; break
                    body.append(ln); i = e + 1
                bodies.append('\n'.join(body))
            pending = []
            lines.append((''.join(buf), bodies, subs)); buf, subs = [], []
            i = min(i, n); continue
        buf.append(c); i += 1
    if buf: lines.append((''.join(buf), [], subs))
    return lines, i


class _Scan:
    def __init__(self, hit, needles, probes, whole):
        self.hit, self.needles, self.probes, self.whole = hit, needles, probes, whole
        self.pick, self.choice, self.seen, self.found = 0, {}, {}, ''  # which value each folder takes in this reading, and how many it had (each_folder)
        self.branches, self.chains = [], []  # the if and case blocks, and the && / || lists, being read
        self.last, self.dirs = None, []  # the folder before the last cd, and pushd's stack
        self.written, self.running = {}, set()  # heredoc bodies written to files in this command; files being read as programs

    def named(self, text):
        return any(n and n in text for n in self.needles)

    def target(self, word, env, cwd):
        """Is this written word a protected path?"""
        return any(self.target1(w, cwd) for w in self.expand(word, env))

    def expand(self, word, env):
        """Every value the word may have: a loop variable has several."""
        out = [word]
        for name in dict.fromkeys(m.group(1) for m in VAR.finditer(word)):
            vals = env.get(name)
            if vals is None: continue
            vals = vals if isinstance(vals, (list, tuple)) else [vals]
            out = [re.sub(r'\$\{' + name + r'\}|\$' + name + r'(?!\w)', lambda m: v, w) for w in out for v in vals]
        return [unlit(w) for w in out]

    def one(self, vals):
        """The folder this reading works in: a loop or an if may leave several, and each gets a reading of its own. The same list
        is the same variable, so it takes the same value everywhere in one reading."""
        vals = tuple(dict.fromkeys(vals))
        if len(vals) > 1: self.seen[vals] = len(vals)
        return vals[self.choice.get(vals, min(self.pick, len(vals) - 1))] if vals else ''

    # ---------- if, case, || : what may hold afterwards ----------
    def join(self, states, env, cwd_box):
        """Goes on from every state a branch may have left: each variable has all its values, the folder is one of them per reading."""
        cwd_box[0] = self.one([c for c, _ in states])
        for k in {k for _, e in states for k in e}:
            vals = [e[k] for _, e in states if k in e]
            if any(v != vals[0] for v in vals): env[k] = list(dict.fromkeys(x for v in vals for x in (v if isinstance(v, (list, tuple)) else [v])))
            else: env[k] = vals[0]

    def branch(self, seg, sep, env, cwd_box):
        """Follows if/elif/else/fi and case/;;/esac: each arm starts from the state before it."""
        top = self.branches[-1] if self.branches else None
        def arm_ends():
            if top['last'] not in LEAVES: top['ends'].append((cwd_box[0], dict(env)))
            top['last'], top['group'] = '', 0
        def restart():
            cwd_box[0] = top['base'][0]; env.clear(); env.update(top['base'][1])
        if top: top['group'] = max(0, top['group'] + (sep == '(') - (sep == ')'))
        if not seg and sep == ';' and top and top['kind'] == 'case': arm_ends(); restart(); return
        for t in seg:
            if type(t) is not str: break
            if t in ('if', 'case'):
                self.branches.append({'kind': t, 'base': (cwd_box[0], dict(env)), 'ends': [], 'whole': False, 'last': '', 'group': 0}); top = self.branches[-1]
                if t == 'case': return
            elif top and top['kind'] == 'if' and t in ('elif', 'else'):
                arm_ends(); restart(); top['whole'] = t == 'else'
            elif top and t == {'if': 'fi', 'case': 'esac'}[top['kind']]:
                arm_ends()
                if not top['whole']: top['ends'].append(top['base'])
                self.branches.pop()
                if top['ends']: self.join(top['ends'], env, cwd_box)
                return
            elif t not in KEYWORDS:
                if top:  # an exit ends the arm only when it surely runs: not after && or ||, nor in a group
                    top['last'] = '' if sep in ('&&', '||', '|', '|&') or top['group'] else t
                    top['group'] = max(0, top['group'] - (t == '}'))
                break
            elif t == '{' and top: top['group'] += 1

    # A step of an && list is skipped when one before it fails, so whatever follows the list may start from any state the list stopped in.
    # A cd or an assignment itself counts as done: only the steps after it can be skipped.
    def list_step(self, sep, seg, env, cwd_box):
        now = lambda: (cwd_box[0], dict(env))
        top = self.chains[-1]
        if sep in ENDS:
            fails, top['fail'] = top['fail'], []
            if fails and seg[:1] not in (['then'], ['do']): self.join(fails + [now()], env, cwd_box)  # a condition's body runs only when it held
        elif sep == '&&': top['fail'].append(now())
        elif sep == '||':
            top['went'] = now()
            self.join(top['fail'] + [top['pre'] or now()], env, cwd_box)
            top['fail'] = []
        elif sep == '(': self.chains.append(dict(NEW_LIST, fail=[], kind='(', cwd=cwd_box[0]))
        elif sep == ')' and top['kind'] == '(':
            self.chains.pop()
            cwd_box[0] = top['cwd']  # a subshell's cd ends with it, and so does its exit
            self.step_done(False, env, cwd_box)
        words = [t for t in seg if type(t) is str]
        while words and words[0] in KEYWORDS:
            if words.pop(0) == '{': self.chains.append(dict(NEW_LIST, fail=[], kind='{')); sep = ''
        if seg[:1] == ['}'] and self.chains[-1]['kind'] == '{':
            left = self.chains.pop()['last'] in LEAVES
            self.step_done(left, env, cwd_box)
            return None
        self.chains[-1]['pre'] = now()
        if seg: self.chains[-1]['last'] = words[0] if words and sep in ENDS + ('(',) else ''
        return words[0] if words else '' if seg else None

    def step_done(self, left, env, cwd_box):
        """After the step behind ||: it ran, or the step before it had worked."""
        top = self.chains[-1]
        went, top['went'] = top['went'], None
        if went is None: return
        if left: cwd_box[0] = went[0]; env.clear(); env.update(went[1])
        elif went != (cwd_box[0], env): self.join([went, (cwd_box[0], dict(env))], env, cwd_box)

    def target1(self, w, cwd):
        if SUB.search(w) or '$(' in w or '`' in w: return self.named(self.whole)  # cannot resolve a command substitution here
        if w.startswith('~'): w = os.path.expanduser(w)
        if cwd and not w.startswith('/'): w = os.path.join(cwd, w)
        w = os.path.normpath(w) if w else w
        return bool(w) and (self.hit(w) or _glob_hit(w, self.probes))

    # ---------- shell ----------
    def shell(self, cmd, env=None, cwd=None):
        env = dict(env or {})
        cmd = re.sub(r'\d?>\s*/dev/null|\d?>&\d|&>\s*/dev/null', ' ', cmd)
        box, outer = [cwd], (self.branches, self.chains)
        self.branches, self.chains = [], [dict(NEW_LIST, fail=[])]
        try: return any(self.line(ln, env, bodies, box, subs) for ln, bodies, subs in read_shell(cmd)[0])
        finally: self.branches, self.chains = outer

    def tokens(self, s):
        try:
            lx = shlex.shlex(s, posix=True, punctuation_chars=';&|()<>')
            lx.whitespace_split, lx.commenters = True, ''
            out = []
            for t in lx:  # shlex joins neighbouring operators ("();"): cut them apart
                out += OPS.findall(t) if t and not t.strip(';&|()<>') else [t]
            return out
        except ValueError:
            return re.sub(r'([;&|()])', r' \1 ', s).split()

    def line(self, ln, env, bodies, cwd_box, subs=()):
        self.subs = subs
        segs, seg, sep = [], [], ''
        for t in self.tokens(ln):
            if t in SEPS: segs.append((seg, sep)); seg, sep = [], t
            else:
                u = t.translate(UNMASK)
                seg.append(t if u == t else Lit(u))
        segs.append((seg, sep))
        pipe = []
        used = [{int(m) for t in seg for m in SUB.findall(t)} for seg, _ in segs]
        used[0] |= set(range(len(subs))) - set().union(*used)
        for (seg, sep), mine in zip(segs, used):
            step = self.list_step(sep, seg, env, cwd_box)
            if sep not in ('|', '|&'): pipe = []
            for x in sorted(mine):  # a command substitution runs code of its own, where its command runs
                if x < len(subs) and self.shell(subs[x], env, cwd_box[0]): return True
            self.subs, self.upstream = subs, list(pipe)
            self.branch(seg, sep, env, cwd_box)
            if self.segment(seg, env, bodies, cwd_box): return True
            if step is not None and step not in ('if', 'case', 'for'): self.step_done(step in LEAVES, env, cwd_box)
            pipe.append(seg)
        return False

    def program(self, path, env, cwd):
        """The text of a heredoc this command wrote to that file, when the file is run now."""
        for w in self.expand(path, env):
            p = os.path.normpath(os.path.join(cwd or '', w))
            if p in self.written and p not in self.running: return p, self.written[p]
        return None, None

    def run_file(self, path, env, cwd, py):
        p, text = self.program(path, env, cwd)
        if text is None: return False
        self.running.add(p)
        try: return self.python(text, env, cwd) if py else self.shell(text, env, cwd)
        finally: self.running.discard(p)

    def piped(self, env):
        """Program text an echo or printf pipes into an interpreter."""
        s = self.upstream[-1] if getattr(self, 'upstream', None) else []
        return [' '.join(x for a in s[1:] if not a.startswith('-') for x in self.expand(a, env))] if s and s[0] in ('echo', 'printf') else []

    def fed(self, stdin, env, cwd, py):
        """A program file given on stdin: `bash < f`, `cat f | bash`."""
        s = self.upstream[-1] if getattr(self, 'upstream', None) else []
        files = ([stdin] if stdin else []) + (s[1:] if s and s[0] == 'cat' else [])
        return any(self.run_file(f, env, cwd, py) for f in files)

    def note_written(self, word, bodies, env, cwd):
        for w in self.expand(word, env) if bodies else (): self.written[os.path.normpath(os.path.join(cwd or '', w))] = '\n'.join(bodies)

    def segment(self, seg, env, bodies, cwd_box):
        k = next((k for k, t in enumerate(seg) if not (t in KEYWORDS and type(t) is str)), len(seg))
        e = next((j for j in range(k, len(seg)) if not ASSIGN.fullmatch(seg[j])), len(seg))
        before = {seg[j].split('=', 1)[0]: env.get(seg[j].split('=', 1)[0]) for j in range(k, e)} if e < len(seg) else {}
        try: return self.one_command(seg, env, bodies, cwd_box)
        finally:
            for n, v in before.items():
                if v is None: env.pop(n, None)
                else: env[n] = v

    def one_command(self, seg, env, bodies, cwd_box):
        cwd = cwd_box[0]
        args, j, stdin = [], 0, None
        while j < len(seg):  # redirects
            t = seg[j]
            if t == '<<<' and type(t) is str and j + 1 < len(seg): bodies = bodies + [unlit(seg[j + 1])]; j += 2; continue
            if type(t) is str and (t in REDIR or re.fullmatch(r'\d?>>?\|?', t) or t in ('&>', '&>>')) and j + 1 < len(seg):
                if self.redirect(seg[j + 1], t, seg[:j], bodies, env, cwd): return True
                self.note_written(seg[j + 1], bodies, env, cwd)
                j += 2; continue
            if t == '<' and type(t) is str and j + 1 < len(seg): stdin = seg[j + 1]; j += 2; continue
            if re.fullmatch(r'\d+', t) and j + 1 < len(seg) and seg[j + 1] in REDIR: j += 1; continue
            args.append(t); j += 1
        while args and args[0] in KEYWORDS and type(args[0]) is str: args.pop(0)
        if args and args[0] == 'for' and len(args) > 2:  # each listed word is a value of the loop variable
            env[args[1]] = self.words(args[3:], env, cwd) if args[2] == 'in' else []
            return False
        while args and re.fullmatch(r'[A-Za-z_]\w*=.*', args[0], re.S):  # assignments
            k, v = args.pop(0).split('=', 1)
            env[k] = self.words([v], env, cwd)
        while args and args[0] in WRAPPERS:
            wrap = args.pop(0)
            while len(args) > 1 and re.fullmatch('-[' + WRAP_VALUE.get(wrap, '-') + ']', args[0]):
                if (wrap, args[0]) in WRAP_FOLDER:
                    cwd = os.path.normpath(os.path.join(cwd or '/', self.one(self.expand(args[1], env))))
                    cwd_box = [cwd]  # for this command alone
                del args[:2]
            while args and (args[0].startswith('-') or ASSIGN.fullmatch(args[0]) or re.fullmatch(r'[\d.]+[smhd]?', args[0])):
                a = args.pop(0)
                if ASSIGN.fullmatch(a): env = {**env, a.split('=', 1)[0]: self.words([a.split('=', 1)[1]], env, cwd)}
        if not args:
            return False
        name, rest = os.path.basename(args[0]), args[1:]
        if INTERP_SH.match(name) and rest and os.path.basename(rest[0]) == 'vgit.sh': name, rest = 'vgit.sh', rest[1:]
        if name in ('export', 'declare', 'typeset', 'readonly', 'local'):
            for a in rest:
                if '=' in a: k, v = a.split('=', 1); env[k] = self.words([v], env, cwd)
            return False
        if name == 'popd' or name == 'cd' and rest == ['-']:
            back = self.dirs.pop() if name == 'popd' and self.dirs else self.last if name == 'cd' else cwd
            self.last, cwd_box[0] = cwd, back
            return False
        if name in ('cd', 'pushd'):
            if name == 'pushd': self.dirs.append(cwd)
            self.last = cwd
            dirs = [a for a in rest if not re.fullmatch(r'-[A-Za-z@]+|--', a)]
            d = dirs[0] if dirs else '~'
            d = os.path.expanduser(self.one(self.expand(d, env)) or d)
            cwd_box[0] = os.path.normpath(os.path.join(cwd or '/', d)) if not d.startswith('/') else os.path.normpath(d)
            return False
        if name == 'tee':
            for a in rest: self.note_written(a, bodies, env, cwd)
        r = self.command(name, rest, args, env, bodies, cwd_box)
        if r is not None: return r
        if INTERP_PY.match(name):
            if '-c' in rest:
                k = rest.index('-c')
                return k + 1 < len(rest) and self.python(unlit(rest[k + 1]), env, cwd)
            script = [a for a in rest if not a.startswith('-')]
            if not script or rest[0] == '-':
                return any(self.python(b, env, cwd) for b in bodies + self.piped(env)) or self.fed(stdin, env, cwd, True)
            return self.run_file(script[0], env, cwd, True)  # a script file: a heredoc is its stdin data
        if INTERP_SH.match(name):
            c = next((k for k, a in enumerate(rest) if re.fullmatch(r'-[a-z]*c', a)), None)
            if c is not None:
                return c + 1 < len(rest) and self.shell(unlit(rest[c + 1]), self.positional(rest[c + 2:], env, cwd), cwd)
            script = [a for a in rest if not a.startswith('-')]
            if not script:
                return any(self.shell(b, env, cwd) for b in bodies + self.piped(env)) or self.fed(stdin, env, cwd, False)
            return self.run_file(script[0], env, cwd, False)
        if name in ('source', '.') and rest and self.program(rest[0], env, cwd)[0]: return self.run_file(rest[0], env, cwd, False)
        if '/' in args[0] and self.program(args[0], env, cwd)[0]:
            return self.run_file(args[0], env, cwd, bool(re.match(r'#!.*python', self.program(args[0], env, cwd)[1])))
        if name in ('eval', 'source', '.'):
            return self.named(' '.join(rest)) or any(self.named(b) for b in bodies)
        return False

    def words(self, ws, env, cwd):
        return [x for w in ws for x in self.expand(w, env)]

    def positional(self, args, env, cwd):
        return env

    def redirect(self, word, op, before, bodies, env, cwd):
        return self.target(word, env, cwd)

    def command(self, name, rest, args, env, bodies, cwd_box):
        """Does this one command write to a target? None: not a command judged by its arguments here."""
        cwd = cwd_box[0]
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
        return None

    # ---------- python ----------
    # A value counts as the target only when it may evaluate to the target's path (2026-12-21 false blocks: a design note
    # or a replace() argument that named a check file counted as a write to it). File contents never carry the path.
    CONTENT_ATTR = {'read', 'read_text', 'read_bytes', 'readline', 'readlines', 'getvalue', 'load', 'loads', 'splitlines'}
    CONTENT_NAME = {'print', 'len', 'input'}
    RECV_ONLY = {'replace', 'strip', 'lstrip', 'rstrip', 'lower', 'upper', 'title', 'encode', 'decode', 'split', 'rsplit',
                 'partition', 'count', 'find', 'startswith', 'endswith'}
    KNOWN_CALL = {'join', 'Path', 'PurePath', 'str', 'abspath', 'normpath', 'expanduser', 'realpath', 'format', 'replace',
                  'resolve', 'absolute', 'joinpath', 'with_name', 'with_suffix'}
    # calls that list a folder or match a pattern: their entries are judged by whether that folder or pattern may hold the target
    ENUM = {'listdir', 'scandir', 'walk', 'glob', 'iglob', 'iterdir', 'rglob'}

    def pathlike(self, v, cwd):
        """A string that is (or may expand to) the target's path, never prose that mentions it."""
        if not isinstance(v, str) or not v or any(ch.isspace() for ch in v): return False
        p = os.path.expanduser(v)
        if cwd and not p.startswith('/'): p = os.path.join(cwd, p)
        p = os.path.normpath(p)
        if self.hit(p) or _glob_hit(p, self.probes): return True
        if not v.startswith('/') and self.hit(os.path.normpath(v)): return True
        return any(n and (v == n or v.endswith('/' + n) or v.startswith(n.rstrip('/') + '/') or '/' + n.strip('/') + '/' in v)
                   for n in self.needles)

    def python(self, code, env, cwd):
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return self.named(code) and bool(PY_WRITE.search(code))
        tainted, unknown = set(), set()
        defs = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        modules = {'os', 'path', 'pathlib'} | {(a.asname or a.name).split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}

        def fname_of(n):
            f = n.func
            return (f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ''), f

        def bad(node):
            """May this expression carry the target path?"""
            if node is None: return False
            if isinstance(node, ast.Constant): return self.pathlike(node.value, cwd)
            if isinstance(node, ast.Name): return node.id in tainted
            if isinstance(node, ast.Call):
                fn, f = fname_of(node)
                if fn in self.ENUM:
                    return any(holds(x) for x in ([f.value] if isinstance(f, ast.Attribute) and not (isinstance(f.value, ast.Name) and f.value.id in modules) else [])
                               + list(node.args) + [k.value for k in node.keywords if k.arg in ('pathname', 'path', 'top', 'pattern')]) or (not node.args and fn in ('listdir', 'scandir', 'walk') and holds(None))
                if isinstance(f, ast.Name) and fn in defs:  # a function defined here: what it returns
                    rets = [r.value for r in ast.walk(defs[fn]) if isinstance(r, ast.Return) and r.value is not None]
                    if any(bad(r) for r in rets): return True
                if isinstance(f, ast.Attribute) and fn in self.CONTENT_ATTR: return False
                if isinstance(f, ast.Name) and fn in self.CONTENT_NAME: return False
                if isinstance(f, ast.Attribute) and fn in self.RECV_ONLY and not (fn == 'replace' and len(node.args) == 1):
                    return bad(f.value)
                parts = ([f.value] if isinstance(f, ast.Attribute) else []) + list(node.args) + [k.value for k in node.keywords]
                return any(bad(x) for x in parts)
            if isinstance(node, ast.Attribute): return bad(node.value)
            return any(bad(x) for x in ast.iter_child_nodes(node))

        def holds(node):
            """May this folder (or folder + pattern) hold the target? Unknown folders are judged by known() instead."""
            if node is None: v = '.'
            elif isinstance(node, ast.Constant) and isinstance(node.value, str): v = node.value
            elif isinstance(node, ast.Call) and fname_of(node)[0] in ('Path', 'PurePath') and node.args and isinstance(node.args[0], ast.Constant):
                v = str(node.args[0].value)
            else: return bad(node)
            d = os.path.expanduser(v)
            if not d.startswith('/'): d = os.path.join(cwd or '', d) if cwd else d
            d = os.path.normpath(d)
            return any(x == d or x.startswith(d.rstrip('/') + '/') for x in self.probes) or _glob_hit(d, self.probes) or \
                any(fnmatch.fnmatch(os.path.basename(x), os.path.basename(d)) and os.path.dirname(x) == os.path.dirname(d) for x in self.probes) or \
                self.pathlike(v, cwd)

        def known(node):
            """Is this value resolvable here (constants and names built only from them)?"""
            if node is None: return False
            if isinstance(node, ast.Constant): return True
            if isinstance(node, ast.Name): return node.id in assigned and node.id not in unknown  # params, imports: unknown
            if isinstance(node, (ast.BinOp, ast.JoinedStr, ast.FormattedValue, ast.List, ast.Tuple, ast.Set, ast.Dict, ast.Subscript)):
                return all(known(x) for x in ast.iter_child_nodes(node) if not isinstance(x, (ast.operator, ast.expr_context)))
            if isinstance(node, ast.Call):
                fn, f = fname_of(node)
                if fn in self.ENUM:  # entries of a known folder or pattern: judged by holds() through bad()
                    return all(known(x) for x in node.args) and not (isinstance(f, ast.Attribute) and not (isinstance(f.value, ast.Name) and f.value.id in modules) and not known(f.value))
                if isinstance(f, ast.Name) and fn in defs:
                    rets = [r.value for r in ast.walk(defs[fn]) if isinstance(r, ast.Return) and r.value is not None]
                    return bool(rets) and all(known(r) for r in rets)
                if fn not in self.KNOWN_CALL: return False
                parts = ([f.value] if isinstance(f, ast.Attribute) and not (isinstance(f.value, ast.Name) and f.value.id in modules) and
                         not (isinstance(f.value, ast.Attribute) and ast.get_source_segment(code, f.value) == 'os.path') else []) \
                    + list(node.args) + [k.value for k in node.keywords]
                return all(known(x) for x in parts)
            return False

        # every name assigned anywhere: (targets, value); a mutation (+=, .append, .extend, x[k] = v) assigns its argument
        assigns = []
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign): assigns.append((n.targets, n.value, False))
            elif isinstance(n, (ast.AnnAssign, ast.AugAssign)) and n.value is not None: assigns.append(([n.target], n.value, False))
            elif isinstance(n, (ast.For, ast.comprehension)): assigns.append(([n.target], n.iter, True))
            elif isinstance(n, ast.withitem) and n.optional_vars is not None: assigns.append(([n.optional_vars], n.context_expr, False))
            elif isinstance(n, ast.NamedExpr): assigns.append(([n.target], n.value, False))
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ('append', 'extend', 'insert', 'add', 'update') \
                    and isinstance(n.func.value, ast.Name):
                for a in n.args: assigns.append(([n.func.value], a, False))
        # a function defined here: each call's arguments are assigned to its parameters (defaults too)
        for d in defs.values():
            ps = [a.arg for a in d.args.posonlyargs + d.args.args]
            for a, v in zip(reversed(ps), reversed(d.args.defaults)): assigns.append(([ast.Name(id=a, ctx=ast.Store())], v, False))
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in defs:
                d = defs[n.func.id]; ps = [a.arg for a in d.args.posonlyargs + d.args.args]
                for a, v in zip(ps, n.args): assigns.append(([ast.Name(id=a, ctx=ast.Store())], v, False))
                for k in n.keywords:
                    if k.arg in ps: assigns.append(([ast.Name(id=k.arg, ctx=ast.Store())], k.value, False))

        def names(t):
            if isinstance(t, ast.Subscript): t = t.value
            while isinstance(t, ast.Attribute): t = t.value
            return {x.id for x in ast.walk(t) if isinstance(x, ast.Name)}
        assigned = {x for ts, _, _ in assigns for t in ts for x in names(t)}
        for _ in range(4):  # a few rounds for chains
            for ts, v, loop in assigns:
                b = bad(v)
                k = known(v)
                for t in ts:
                    if b: tainted.update(names(t))
                    if not k: unknown.update(names(t))

        def mode_writes(call, pos):
            m = call.args[pos] if len(call.args) > pos else next((k.value for k in call.keywords if k.arg == 'mode'), None)
            if m is None: return False
            if isinstance(m, ast.Constant) and isinstance(m.value, str): return bool(re.search(r'[wax+]', m.value))
            return True  # mode we cannot read: count it

        inside = bool(cwd and (self.hit(cwd) or any(os.path.dirname(x) == os.path.normpath(cwd) for x in self.probes)))
        # after cd into the protected folder (or the guarded file's folder) a write whose target cannot be resolved counts

        def target(node):
            return bad(node) or (inside and not known(node))

        for n in ast.walk(tree):
            if not isinstance(n, ast.Call): continue
            fname, f = fname_of(n)
            owner = ast.get_source_segment(code, f.value) if isinstance(f, ast.Attribute) else ''
            if fname == 'open' and isinstance(f, ast.Name):
                if n.args and target(n.args[0]) and mode_writes(n, 1): return True
            elif fname == 'open' and isinstance(f, ast.Attribute):  # Path(...).open('w') / os.open / io.open
                if owner in ('io', 'codecs'):
                    if n.args and target(n.args[0]) and mode_writes(n, 1): return True
                elif owner == 'os':
                    if n.args and target(n.args[0]): return True
                elif target(f.value) and mode_writes(n, 0): return True
            elif fname in ('rename', 'replace') and isinstance(f, ast.Attribute) and owner not in ('os', 'shutil'):
                a1 = n.args + [k.value for k in n.keywords if k.arg == 'target']
                if len(a1) == 1 and (target(f.value) or target(a1[0])): return True  # Path form; str.replace has two
            elif fname in ('write_text', 'write_bytes', 'unlink', 'rmdir', 'touch', 'chmod', 'symlink_to', 'hardlink_to') \
                    and isinstance(f, ast.Attribute) and owner not in ('os', 'shutil'):
                if target(f.value): return True
            elif owner == 'os' and fname in ('remove', 'unlink', 'rmdir', 'removedirs', 'truncate', 'rename', 'replace', 'renames',
                                             'symlink', 'link', 'chmod', 'utime', 'mkfifo'):
                if any(target(a) for a in n.args): return True
            elif owner == 'shutil' and fname in ('move', 'rmtree'):
                if any(target(a) for a in n.args): return True
            elif owner == 'shutil' and fname.startswith('copy'):
                if len(n.args) > 1 and target(n.args[1]): return True
            elif owner == 'subprocess' or (isinstance(f, ast.Attribute) and owner == 'os' and fname in ('system', 'popen')):
                for a in n.args:
                    s = a.value if isinstance(a, ast.Constant) and isinstance(a.value, str) else \
                        ' '.join(shlex.quote(e.value) for e in a.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)) \
                        if isinstance(a, (ast.List, ast.Tuple)) else None
                    if s and self.shell(s, env, cwd): return True
                    if s is None and bad(a): return True
        return False


class Unreadable(Exception):
    """The reader could not work the command out: its caller goes back to its word test."""


def hook_time():
    """The seconds left for reading: what hooks.json gives this check, less its age so far and as much again to finish in. None: not
    running as a hook."""
    me = os.path.basename(getattr(sys.modules['__main__'], '__file__', None) or '')
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hooks.json')) as f:
        given = [h['timeout'] for l in json.load(f)['hooks'].values() for m in l for h in m['hooks'] if h['command'].split()[-1] == me and 'timeout' in h]
    if not given: return None
    with open('/proc/self/stat') as f: began = int(f.read().rsplit(')', 1)[1].split()[19]) / os.sysconf('SC_CLK_TCK')
    return min(given) - 2 * (time.clock_gettime(time.CLOCK_BOOTTIME) - began)


def apart(read):
    """read() in a process of its own. A command too large to work out ends that process (out of memory, or out of the hook's time), never
    the check: the answer is then Unreadable."""
    left = hook_time()
    r, w = os.pipe()
    pid = os.fork()
    if not pid:
        try:
            with contextlib.suppress(OSError), open('/proc/self/oom_score_adj', 'w') as f: f.write('1000')  # out of memory: this process goes first, no other
            try: out = pickle.dumps((True, read()))
            except BaseException as e: out = pickle.dumps((False, f'{type(e).__name__}: {e}'))
            os.close(r)
            with os.fdopen(w, 'wb') as f: f.write(out)
        finally: os._exit(0)
    os.close(w)
    try:
        with os.fdopen(r, 'rb') as f:
            data = b''
            while select.select([f], [], [], None if left is None else max(0, left))[0]:
                got = os.read(f.fileno(), 65536)
                if not got: break
                data += got
            else: data = b''
    finally:
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
    ok, out = pickle.loads(data) if data else (False, 'too large to work out')
    if not ok: raise Unreadable(out)
    return out


def each_folder(make, read):
    """Reads the command once for every combination of values its folders may have. What the scanner that hit has to tell, or None."""
    def all_readings():
        k, most = 0, 1
        while k < most:  # first every value of every folder once, so a value is never missed for want of time; then every combination
            s = make()
            s.pick = k
            if read(s): return s.found or True
            k, most = k + 1, max([most, *s.seen.values()])
        todo = [{}] if len(s.seen) > 1 else []
        while todo:
            s = make()
            s.choice = todo.pop()
            if read(s): return s.found or True
            base = dict(s.choice)
            for key, size in s.seen.items():
                if key in base: continue
                todo += [{**base, key: j} for j in range(1, size)]
                base[key] = 0
    return apart(all_readings)


def code_writes_to(code, hit, needles=(), probes=()):
    """For the text of a file being written (a helper script run later): True when, read as Python (or, if it is not Python,
    as shell), it writes to a protected path. A fragment that is neither falls back to: names the target and has a write call."""
    import textwrap
    make = lambda: _Scan(hit, tuple(needles), tuple(probes), str(code or ''))
    s = make()
    body = textwrap.dedent(s.whole)
    try:
        ast.parse(body)
        return bool(each_folder(make, lambda x: x.python(body, {}, None)))
    except SyntaxError:
        pass
    try:
        return bool(each_folder(make, lambda x: x.shell(body))) or (s.named(body) and bool(PY_WRITE.search(body)))
    except Unreadable:
        return s.named(body)


def writes_to(cmd, hit, needles=(), probes=()):
    """True when cmd writes to a path p with hit(p). needles: strings that name the target (for code that cannot be resolved);
    probes: sample protected paths used to test glob targets."""
    make = lambda: _Scan(hit, tuple(needles), tuple(probes), str(cmd or ''))
    whole = make().whole
    try:
        return bool(each_folder(make, lambda x: x.shell(whole)))
    except Unreadable:
        return make().named(whole)
