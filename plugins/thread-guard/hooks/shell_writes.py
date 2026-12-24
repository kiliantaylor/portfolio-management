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
never a write. A name is judged by the place on disk it lands on: the folder the command is in (cwd: where it starts, then each
cd), and through links, both those on disk and those the command makes. Only where that folder is not known here (cd "$X",
os.chdir, no cwd given) does a bare file name count by its name. Variables set in the command are expanded; after cd into a protected folder every relative write counts; a
target built by command substitution counts when the command names the target anywhere (it cannot be resolved here). Python
code that does not parse falls back to the old rule (names the target and has a write call).

The command is read the way the shell reads it: quotes, comments, escapes, nested $( ), backticks and heredocs are resolved in
one pass before it is split, so text inside quotes never splits a command; loop and if keywords are skipped; a heredoc written
to a file and run in the same command is read as that program. data_delete_check.py builds on the same reader (what is deleted).
Tests: python3 test_shell_writes.py
"""
import functools
import ast, contextlib, fnmatch, glob, io, json, os, pickle, re, select, shlex, signal, sys, time, tokenize

INTERP_PY = re.compile(r'^(?:.*/)?python[0-9.]*$')
INTERP_SH = re.compile(r'^(?:.*/)?(?:ba|z|da|k)?sh$')
WRAPPERS = {'sudo', 'env', 'command', 'nohup', 'time', 'nice', 'exec', 'builtin', 'timeout', 'stdbuf'}
WRAP_VALUE = {'sudo': 'ughpCTUrtDR', 'env': 'uC', 'nice': 'n', 'timeout': 'sk', 'stdbuf': 'ioe', 'exec': 'a', 'time': 'fo'}  # their options that take the next word
WRAP_FOLDER = {('sudo', '-D'), ('env', '-C')}  # the ones whose word is the folder to run in
ALL_ARGS = {'tee', 'rm', 'mv', 'truncate', 'shred', 'touch', 'unlink', 'rmdir', 'chmod', 'chown', 'chgrp'}
LAST_ARG = {'cp', 'rsync', 'install', 'scp'}
VALUED = {'cp': ('-S', '--suffix', '-t', '--target-directory'), 'mv': ('-S', '--suffix', '-t', '--target-directory'),  # options whose value is the next word
          'install': ('-m', '--mode', '-o', '--owner', '-g', '--group', '-S', '--suffix', '-t', '--target-directory'), 'scp': ('-c', '-F', '-i', '-J', '-l', '-o', '-P', '-S'),
          'rsync': ('--exclude', '--include', '--exclude-from', '--include-from', '--files-from', '-f', '--filter', '-e', '--rsh', '--suffix', '--backup-dir', '--temp-dir', '-T')}
ON_NAME = {'rm', 'mv', 'unlink', 'rmdir', 'rsync', 'install'}  # they remove or replace the name itself; when it is a link, the file it points to stays as it is
REDIR = {'>', '>>', '>|', '&>', '&>>', '<>'}
ASSIGN = re.compile(r'[A-Za-z_]\w*=.*', re.S)
SEPS = {';', '&&', '||', '|', '&', '|&', '(', ')', '\n'}
PY_WRITE = re.compile(r'open\([^)]*[\'"][^\'"]*[wax+][^\'"]*[\'"]|write_text|write_bytes|\.write\(|os\.(?:remove|unlink|rename|'
                      r'replace|truncate)|shutil\.|json\.dump')
HEREDOC = re.compile(r'<<(-?)[ \t]*(?:([\'"])([^\'"\n]+)\2|\\?([^\s\'"\\;&|()<>]+))')
ENDS = ('', ';', '\n', '&')  # what ends an && / || list
LEAVES = ('exit', 'return', 'break', 'continue')
NEW_LIST = {'kind': '', 'fail': [], 'went': None, 'pre': None, 'last': '', 'cwd': None, 'env': {}}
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


UNKNOWN = r'\ue011|\$[({\w]|`'  # where a word's unknown piece begins
ARGV = 'sys' + '.argv'  # looked for in the scripts being read; this file itself takes no arguments
ALIAS = re.compile(r'^/mnt/attach/project-files(?=/|$)')  # the project folder's other name (a link)


class _Scan:
    made = 0  # new names given out by mktemp
    by_name, script_args, script_file = False, None, None  # needles are file names, not folders; the words given to the script being read, and its path
    def __init__(self, hit, needles, probes, whole, by_name=False):
        self.by_name = by_name
        self.hit, self.needles, self.probes, self.whole = hit, needles, probes, whole
        self.pick, self.choice, self.seen, self.found = 0, {}, {}, ''  # which value each folder takes in this reading, and how many it had (each_folder)
        self.branches, self.chains = [], []  # the if and case blocks, and the && / || lists, being read
        self.last, self.dirs = None, []  # the folder before the last cd, and pushd's stack
        self.asking, self.given = set(), whole
        self.links, self.moved = {}, False  # links this command makes: name -> what it points to; has it changed folder?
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
        elif sep == '(': self.chains.append(dict(NEW_LIST, fail=[], kind='(', cwd=cwd_box[0], env=dict(env)))
        elif sep == ')' and top['kind'] == '(':
            self.chains.pop()
            cwd_box[0] = top['cwd']  # a subshell's cd and variables end with it, and so does its exit
            env.clear(); env.update(top['env'])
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

    follow = True  # does the write open the path (then a link as its last part leads on), or act on the name itself?

    def itself(self, word, env, cwd):
        """target() for a command that acts on the name."""
        self.follow = False
        try: return self.target(word, env, cwd)
        finally: self.follow = True

    def target1(self, w, cwd):
        if SUB.search(w) or '$(' in w or '`' in w:  # a command substitution can't be worked out here, but what stands before or after it may settle it
            head, last = re.split(UNKNOWN, w)[0], os.path.basename(w)
            if self.aside(head, cwd): return False
            if self.by_name and '/' in w and not self.links and os.path.splitext(last)[1] and not self.lost(last) and not re.search(r'[*?\[\ue012)]', last) and last not in self.needles: return False  # a file of another name
            return self.named(self.whole)
        return bool(w) and self.lands(w, cwd)

    TREE = re.compile(r'\b(?:mv|move|renames?|symlink(?:_to)?|hardlink_to|worktree|clone|checkout-index|archive|rsync|tar|unzip|cpio|copytree|unpack_archive|extractall)\b|\b(?:cp|scp)\b[^;&|\n]*\s-(?:-recursive|-archive|-symbolic-link|-link|[A-Za-z]*[rRasl])|/\.\.(?![\w.])')  # it may put a whole tree of files, or a link, somewhere, or a path climbs back out (/..)
    tree_from_project = False  # is the write being judged a `cp -r` whose sources, like those of every other one here, are in the project folder?

    def from_project(self, rest, env, cwd):
        """Does a `cp -r` put only unchanged project files in place, in a command that makes no other tree or link? (2026-12-23: `cp -r runs/$b/T /tmp/vr/$b/`
        counted as a write to every script the command named.) The other `cp -r` of the command must do the same."""
        def ours(words, env, cwd):
            files = [a for a in words if not a.startswith('-')]
            if len(files) < 2 or '..' in files[-1].split('/') or any(a in ('-t', '-s', '-l') or a.startswith(('--target', '--symbolic', '--link')) or re.fullmatch(r'-[A-Za-z]*[tsl][A-Za-z]*', a) for a in words): return False
            for f in (x for a in files[:-1] for x in self.expand(a, env)):
                head = os.path.expanduser(re.split(UNKNOWN + r'|[*?\[{]', f)[0])
                if not head or '..' in f.split('/'): return False  # it may be a full path, or climb out
                if head != os.path.expanduser(f): head = head[:head.rfind('/') + 1]
                if not head.startswith('/'): head = os.path.join(cwd, head) if cwd else ''
                if not head.startswith('/') or not all(ALIAS.sub('/mnt/project-files', p).startswith('/mnt/project-files/') for p in self.places(head, cwd)): return False
            return True
        if not ours(rest, env, cwd): return False
        tree, copies = re.compile(r'\s-(?:-recursive|-archive|[A-Za-z]*[rRa])'), []
        def aside(m):
            if not tree.search(m[0]): return m[0]
            copies.append(m[0]); return ' '
        if self.links or self.TREE.search(re.sub(r'\bcp\s[^;&|\n)]*', aside, self.whole)): return False  # /.. in a copy of its own is seen in ours()
        try: said = [shlex.split(c)[1:] for c in copies]
        except ValueError: return False
        return all(ours(w, env, cwd) for w in said)

    def aside(self, head, cwd):
        """Is a path of which only this beginning is known sure to be another file than the target? Yes when the folder it names in full is a
        scratch one with no target and no link anywhere under it, and the command puts no tree of files there: whatever the rest is, it stays
        in there (2026-12-22: `> /tmp/w/$(basename $f)` counted as a write to any script the command named)."""
        at = os.path.expanduser(head[:head.rfind('/') + 1])
        if at and not at.startswith('/'): at = os.path.join(cwd, at) if cwd else ''
        if not at or re.search(r'[*?\[{]', at) or not self.tree_from_project and self.TREE.search(self.whole): return False
        for d in self.places(at, cwd):
            if not (d + '/').startswith('/tmp/') or self.hit(d) or self.hit(d + '/\ue022'): return False
            if any(x.startswith(d + '/') for x in [*self.probes, *self.links, *(n for n in self.needles if n.startswith('/'))]): return False
            if any(self.hit(os.path.join(d, n.strip('/'))) for n in self.needles): return False
            for up, dirs, files in os.walk(d):  # a folder not made yet holds nothing
                if any(self.hit(x) or os.path.islink(x) for x in (os.path.join(up, n) for n in dirs + files)): return False
        self.found = ()
        return True

    def new_names(self, ln, subs):
        """The line with each $(mktemp ...) as the new name it gives: in the folder it is told, else in the scratch folder."""
        def name(m):
            try: ws = shlex.split(subs[int(m[1])]) if int(m[1]) < len(subs) else []
            except ValueError: ws = []
            if not ws or ws[0] != 'mktemp' or 'TMPDIR' in self.whole or any(re.search(r'[$`;&|<>(){}*?\ue010-\ue012]', w) for w in ws): return m[0]
            at, rest, k = '/tmp', [], 1
            while k < len(ws):
                w = ws[k]
                if w in ('-p', '--tmpdir') and w == '-p' and k + 1 < len(ws): at = ws[k + 1]; k += 1
                elif w.startswith('--tmpdir='): at = w.split('=', 1)[1]
                elif not w.startswith('-'): rest.append(w)
                elif not re.fullmatch(r'-[dqut]+|--directory|--quiet|--dry-run|--tmpdir', w): return m[0]
                k += 1
            told = any(re.fullmatch(r'-[dqu]*t[dqu]*|-p|--tmpdir(=.*)?', w) for w in ws)
            if rest and not told: return rest[0] if len(rest) == 1 else m[0]  # a pattern names its own place
            self.made += 1
            return os.path.join(at, f'\ue022{self.made}')
        return SUB.sub(name, ln)

    def lands(self, w, cwd):
        """Is one of the places this path may be a protected one? Those that are, are kept in found (the last place asked about)."""
        got = tuple(p for p in self.places(w, cwd) if self.hit(p))
        self.found = got
        return bool(got) or any(_glob_hit(p, self.probes) for p in self.places(w, cwd))

    def places(self, w, cwd):
        """The paths a written name may be: itself, and where the links on its way lead. A name in an unknown folder stays relative."""
        w = os.path.expanduser(w)
        if cwd and not w.startswith('/') and not VAR.search(w): w = os.path.join(cwd, w)
        out = [os.path.normpath(w)]
        for p in out:  # a link made by this command: what is written under its name is written where it points
            for name, to in self.links.items():
                if p == name and self.follow or p.startswith(name + '/'):
                    q = os.path.normpath(to + p[len(name):])
                    if q not in out and len(out) <= len(self.links): out.append(q)
        out += [r for r in {os.path.realpath(p) if self.follow else os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p)) for p in out if p.startswith('/')} if r not in out]
        return out + [x for x in {ALIAS.sub('/mnt/project-files', p) for p in out} if x not in out]

    def link(self, rest, env, cwd):
        """ln writes the new name, not the file it points to. A hard link is that file itself, so making one still counts as reaching it."""
        folder, files, k = None, [], 0
        while k < len(rest):
            a = rest[k]
            if a in ('-t', '--target-directory') and k + 1 < len(rest): folder = rest[k + 1]; k += 1
            elif a.startswith('--target-directory='): folder = a.split('=', 1)[1]
            elif not a.startswith('-'): files.append(a)
            k += 1
        flags = ''.join(a[1:] for a in rest if re.fullmatch(r'-[A-Za-z]+', a))
        if folder is None and len(files) > 1: folder, files, last = None, files[:-1], files[-1]
        else: folder, last = folder or '.', None
        new = []
        for src in files:
            for s in self.expand(src, env):
                for d in self.expand(last if last is not None else folder, env):
                    at = os.path.join(cwd or '', os.path.expanduser(d))
                    into = last is None or len(files) > 1 or os.path.basename(d) in ('', '.', '..') or \
                        'T' not in flags and os.path.isdir(at) and not ('n' in flags and os.path.islink(at))
                    new.append((os.path.join(d, os.path.basename(s.rstrip('/'))) if into else d, s))
        self.follow = False
        hit = any(self.target1(n, cwd) for n, _ in new)
        self.follow = True
        hit = hit or 's' not in flags and '--symbolic' not in rest and any(self.target1(s, cwd) for _, s in new)
        for n, s in new:
            n = self.places(n, cwd)[0]
            self.links[n] = os.path.normpath(os.path.join(os.path.dirname(n), os.path.expanduser(s)))
        return hit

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
        for t in self.tokens(self.new_names(ln, subs)):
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
        self.script_file = p if py and p.startswith('/') else None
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
        self.prefix = {}
        while args and re.fullmatch(r'[A-Za-z_]\w*=.*', args[0], re.S):  # assignments
            k, v = args.pop(0).split('=', 1)
            env[k] = self.words([v], env, cwd)
            if args: self.prefix[k] = env[k]  # NAME=value COMMAND: the one form that surely reaches this command and no other
        if args and args[0] == 'env': self.prefix = {}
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
            self.moved = True
            if d.startswith('/'): cwd_box[0] = os.path.normpath(d)
            elif self.lost(d): cwd_box[0] = None  # which folder is not known here
            else: cwd_box[0] = os.path.normpath(os.path.join(cwd or self.ROOT, d)) if cwd or self.ROOT else None
            return False
        if name == 'tee':
            for a in rest: self.note_written(a, bodies, env, cwd)
        r = self.command(name, rest, args, env, bodies, cwd_box)
        if r is not None: return r
        direct = '/' in args[0] and not INTERP_PY.match(name) and not INTERP_SH.match(name)  # ./fix.py NAME: every word after it is an argument
        self.given = ' '.join(rest[0 if direct else 1:] + [str(v) for v in env.values()] + ([] if stdin is None and not getattr(self, 'upstream', None) else [self.whole]))
        if INTERP_PY.match(name):
            if '-c' in rest:
                k = rest.index('-c')
                return k + 1 < len(rest) and self.python(unlit(rest[k + 1]), env, cwd)
            script = [a for a in rest if not a.startswith('-')]
            if not script or rest[0] == '-':
                return any(self.python(b, env, cwd) for b in bodies + self.piped(env)) or self.fed(stdin, env, cwd, True)
            self.script_args = [self.expand(a, env) for a in rest] if rest and not rest[0].startswith('-') and not any(
                self.lost(a) or re.search(r'[*?\[{]', a) for a in rest) else None  # its arguments, when every word is known
            try: return self.run_file(script[0], env, cwd, True)  # a script file: a heredoc is its stdin data
            finally: self.script_args = None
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
            if name != 'eval' or re.search(r'\bcd\b', ' '.join(rest)): cwd_box[0] = None; self.moved = True  # it may change folder: where to is not known here
            return self.named(' '.join(rest)) or any(self.named(b) for b in bodies)
        return False

    ROOT = ''  # the folder a relative cd starts from when none is known

    def starts(self, a, commands): return commands(a)  # the command texts a call to subprocess or os.system may be

    def lost(self, d): return bool(VAR.search(d) or SUB.search(d) or '$(' in d or '`' in d)

    def words(self, ws, env, cwd):
        return [x for w in ws for x in self.expand(w, env)]

    def positional(self, args, env, cwd):
        return env

    def redirect(self, word, op, before, bodies, env, cwd):
        return any(self.target1(w, cwd) for w in self.expand(word, env) if not self.other_name(w))

    def other_name(self, w):
        """A redirect writes the file it names, never a folder: where the end of the name is typed, only a file with that end can be meant
        (2026-12-23: `> $o/$n.txt` and `>> $O/RESULT` were read as writes to the script that holds them)."""
        if not self.by_name or self.links or '$' not in w or SUB.search(w) or '$(' in w or '`' in w: return False
        last = re.split(r'\$\{[^}]*\}|\$\w+|\$\S*', w)[-1]
        if '/' in last: return os.path.basename(last) not in self.needles if os.path.basename(last) and not re.search(r'[*?\[]', last) else False
        return bool(last) and not re.search(r'[*?\[]', last) and not any(n.endswith(last) for n in self.needles)

    def command(self, name, rest, args, env, bodies, cwd_box):
        """Does this one command write to a target? None: not a command judged by its arguments here."""
        cwd = cwd_box[0]
        files = [a for a in rest if not a.startswith('-')]
        if name == 'ln': return self.link(rest, env, cwd)
        if (name in LAST_ARG or name == 'mv') and self.into(name, rest, files, env, cwd): return True
        if name in ALL_ARGS:
            how = self.itself if name in ON_NAME else self.target
            return any((self.target if name == 'mv' and k and self.a_folder(a, env, cwd) else how)(a, env, cwd) for k, a in enumerate(files))
        if name in LAST_ARG:
            self.tree_from_project = name == 'cp' and self.from_project(rest, env, cwd)
            try: return bool(files) and (self.itself if name in ON_NAME and not self.a_folder(files[-1], env, cwd) else self.target)(files[-1], env, cwd)
            finally: self.tree_from_project = False
        if name == 'dd':
            return any(a.startswith('of=') and self.target(a[3:], env, cwd) for a in rest)
        if name in ('sed', 'perl') and any(re.fullmatch(r'-[a-zA-Z]*i\S*|--in-place\S*', a) for a in rest):
            has_e = any(a in ('-e', '--expression', '-f') for a in rest)
            fs = files if has_e else files[1:]  # first bare word is the script
            how = self.target if '--follow-symlinks' in rest else self.itself  # a new file takes the name's place
            return any(how(a, env, cwd) for a in fs)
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

    def sources(self, ws, env, cwd):
        """The files copied: a pattern stands for the names its folder holds now or was given by this command; with no such name, none is known."""
        for w in self.words(ws, env, cwd):
            p = os.path.join(cwd or '/nowhere', os.path.expanduser(w))
            if re.search(r'[*?\[]', os.path.basename(p)): yield from dict.fromkeys(glob.glob(p) + [f for f in self.written if fnmatch.fnmatch(f, p)])
            else: yield w

    def into(self, name, rest, files, env, cwd):
        """cp, mv and the like into a folder write a file of the same name in it (2026-12-22: `cp /tmp/x.py valuation/` named only the folder). A folder that is not
        known here is left to the caller's own reading of its name."""
        k = next((k for k, a in enumerate(rest) if name in ('cp', 'mv', 'install') and re.fullmatch(r'-[A-Za-z]*t|--target-directory', a)), None)  # rsync's -t keeps times
        to = rest[k + 1] if k is not None and k + 1 < len(rest) else next((a.split('=', 1)[1] for a in rest if a.startswith('--target-directory=')), None)
        given = {k + 1 for k, a in enumerate(rest) if a in VALUED.get(name, ())}  # an option's own value (`rsync --exclude x.py`) is no file copied
        files = [a for i, a in enumerate(rest) if not a.startswith('-') and i not in given and (k is None or i != k + 1)]
        src = [f for f in files if f != to] if to is not None else files[:-1]
        if to is None:
            if len(files) < 2: return False
            to = files[-1]
            if len(files) == 2 and not to.endswith('/') and os.path.basename(to) not in ('.', '..') and not self.a_folder(to, env, cwd): return False
        got = [self.found for d in self.expand(to, env) if not self.lost(d) and (cwd or d.startswith(('/', '~'))) for s in self.sources(src, env, cwd) if os.path.basename(s.rstrip('/')) and self.target1(os.path.join(d, os.path.basename(s.rstrip('/'))), cwd)]
        self.found = tuple(dict.fromkeys(p for g in got for p in g)) if all(got) else ()
        return bool(got)

    def a_folder(self, word, env, cwd):
        return any(os.path.isdir(p) for w in self.expand(word, env) for p in self.places(w, cwd))

    # ---------- python ----------
    # A value counts as the target only when it may evaluate to the target's path (2026-12-21 false blocks: a design note
    # or a replace() argument that named a check file counted as a write to it). File contents never carry the path.
    CONTENT_ATTR = {'read', 'read_text', 'read_bytes', 'readline', 'readlines', 'getvalue', 'load', 'loads', 'splitlines'}
    CONTENT_NAME = {'print', 'len', 'input'}
    STARTS = {('subprocess', x) for x in ('run', 'call', 'check_call', 'check_output', 'Popen')} | {('os', 'system'), ('os', 'popen')}
    RECV_ONLY = {'replace', 'strip', 'lstrip', 'rstrip', 'lower', 'upper', 'title', 'encode', 'decode', 'split', 'rsplit',
                 'partition', 'count', 'find', 'startswith', 'endswith'}
    KNOWN_CALL = {'join', 'Path', 'PurePath', 'str', 'abspath', 'normpath', 'expanduser', 'realpath', 'format', 'replace',
                  'resolve', 'absolute', 'joinpath', 'with_name', 'with_suffix'}
    # calls that list a folder or match a pattern: their entries are judged by whether that folder or pattern may hold the target
    ENUM = {'listdir', 'scandir', 'walk', 'glob', 'iglob', 'iterdir', 'rglob'}

    def pathlike(self, v, cwd):
        """A string that is (or may expand to) the target's path, never prose that mentions it."""
        if not isinstance(v, str) or not v or any(ch.isspace() for ch in v): return False
        if self.lands(v, cwd): return True
        if not v.startswith('/') and self.hit(os.path.normpath(v)): return True
        return any(n and (v == n or v.endswith('/' + n) or v.startswith(n.rstrip('/') + '/') or '/' + n.strip('/') + '/' in v)
                   for n in self.needles)

    def once(self, fn, defs, ask, how):
        """ask() about what a function defined here returns; None when it returns nothing, or calls itself again (its other returns decide)."""
        if (fn, how) in self.asking: return None if how is any else True
        rets = [r.value for r in ast.walk(defs[fn]) if isinstance(r, ast.Return) and r.value is not None]
        self.asking.add((fn, how))
        try: return how(ask(r) for r in rets) if rets else None
        finally: self.asking.discard((fn, how))

    def python(self, code, env, cwd):
        script_args, self.script_args = self.script_args, None  # the words given to this very program; none it runs has them
        script_file, self.script_file = self.script_file, None
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return self.named(code) and bool(PY_WRITE.search(code))
        began = cwd
        if any(isinstance(n, ast.Attribute) and n.attr in ('chdir', 'fchdir') or isinstance(n, ast.Name) and n.id == 'chdir' for n in ast.walk(tree)): cwd = None  # it changes folder on its way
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
            if isinstance(node, ast.Compare): return False  # true or false, no path
            if isinstance(node, ast.Name): return node.id in tainted
            if isinstance(node, ast.Call):
                fn, f = fname_of(node)
                if fn in self.ENUM:
                    return any(holds(x) for x in ([f.value] if isinstance(f, ast.Attribute) and not (isinstance(f.value, ast.Name) and f.value.id in modules) else [])
                               + list(node.args) + [k.value for k in node.keywords if k.arg in ('pathname', 'path', 'top', 'pattern')]) or (not node.args and fn in ('listdir', 'scandir', 'walk') and holds(None))
                if isinstance(f, ast.Name) and fn in defs:  # a function defined here: what it returns
                    if self.once(fn, defs, bad, any): return True
                if isinstance(f, ast.Attribute) and fn in self.CONTENT_ATTR: return False
                if isinstance(f, ast.Name) and fn in self.CONTENT_NAME: return False
                if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and (f.value.id, fn) in self.STARTS:
                    return any(given(x) for x in list(node.args) + [k.value for k in node.keywords])
                if isinstance(f, ast.Attribute) and fn in self.RECV_ONLY and not (fn == 'replace' and len(node.args) == 1):
                    return bad(f.value)
                parts = ([f.value] if isinstance(f, ast.Attribute) else []) + list(node.args) + [k.value for k in node.keywords]
                return any(bad(x) for x in parts)
            if isinstance(node, ast.Attribute): return bad(node.value)
            return any(bad(x) for x in ast.iter_child_nodes(node))

        class Commands(Flow):
            """What a started program is given, followed through names, lists, loops and functions. A piece that is not known here is $x; one that may
            also carry the target's path is Lost, and the caller goes by the names in it."""
            def _of(me, e):
                v = {'/'} if isinstance(e, ast.Attribute) and ast.unparse(e) == 'os.sep' else vals(e)
                if v: return sorted(v)
                try:
                    if isinstance(e, (ast.List, ast.Tuple)):
                        parts = [[v if isinstance(v, tuple) else ('$x',) for v in me.of(x.value)] if isinstance(x, ast.Starred) else [(v,) for v in me.of(x)] for x in e.elts]
                        return me.product(parts, lambda g: tuple(w for t in g for w in t))
                    if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add):
                        a, b = me.of(e.left), me.of(e.right)
                        if any(isinstance(x, tuple) for x in a + b):
                            a, b = [[x if isinstance(x, tuple) else ('$x',) for x in y] for y in (a, b)]
                            return me.product([a, b], lambda g: g[0] + g[1])
                    if isinstance(e, ast.JoinedStr) and any(isinstance(x, ast.FormattedValue) and (x.format_spec or x.conversion not in (-1, 115)) for x in e.values): raise Lost
                    got = super()._of(e)
                    if not got: raise Lost
                    return got
                except Lost:
                    if bad(e): raise
                    return ['$x']

            def call(me, e, fn):
                """Only calls carried out here as they run; any other is a piece that is not known."""
                last = fn.rsplit('.', 1)[-1]
                if any(isinstance(a, ast.Starred) for a in e.args) or any(k.arg is None for k in e.keywords): raise Lost
                if isinstance(e.func, ast.Attribute) and last in ('format', 'strip', 'lstrip', 'rstrip', 'removeprefix', 'removesuffix') and (last == 'format' or not e.keywords):
                    def does(g):
                        try: return getattr(g[0], last)(*g[1:len(e.args) + 1], **{k.arg: v for k, v in zip(e.keywords, g[len(e.args) + 1:])})
                        except (ValueError, LookupError, TypeError, AttributeError): raise Lost
                    return me.product([me.text(e.func.value)] + [me.text(a) for a in e.args] + [me.text(k.value) for k in e.keywords], does)
                if fn in ('shutil.which', 'which') and len(e.args) == 1 and not e.keywords: return me.text(e.args[0])  # the same program
                if fn in ('sorted', 'set'): raise Lost  # another order of words
                if fn in ('shlex.quote', 'quote') and len(e.args) == 1: return [shlex.quote(t) for t in me.text(e.args[0])]
                if fn == 'shlex.join' and len(e.args) == 1:
                    got = me.of(e.args[0])
                    if not all(isinstance(t, tuple) for t in got): raise Lost
                    return [shlex.join(map(str, t)) for t in got]
                if fn in ('shlex.split', 'split') and len(e.args) == 1 and not e.keywords:
                    try: return [tuple(shlex.split(t)) for t in me.text(e.args[0])]
                    except ValueError: raise Lost
                if not me.OUTSIDE_CALL.fullmatch(fn): return super().call(e, fn)
                if last not in ('join', 'Path', 'basename', 'dirname', 'abspath', 'realpath', 'normpath', 'expanduser') or e.keywords or not e.args: raise Lost
                def runs(g):
                    if last in ('join', 'Path'): return os.path.join(*g)
                    if last in ('basename', 'dirname'): return getattr(os.path, last)(g[0]) or ('$x' if g[0].startswith('$x') else '')  # still not known
                    p = os.path.expanduser(g[0]) if last == 'expanduser' else g[0]
                    return p if last == 'expanduser' or p.startswith('$x') else os.path.normpath(os.path.join(cwd or '', p) if last != 'normpath' else p)  # from the script's folder
                if last in ('abspath', 'realpath') and not cwd and any(not t.startswith(('/', '$x')) for t in me.text(e.args[0])): raise Lost
                return me.product([me.text(a) for a in e.args], runs)

        nodes, reading = list(ast.walk(tree)), set()

        def in_code():
            """The program without its comments and docstrings, which reach no path (a usage line names a script); whole when it reads its own text."""
            for n in nodes:
                if isinstance(n, ast.Name) and n.id == '__doc__' or isinstance(n, ast.Attribute) and n.attr in ('__doc__', 'getsource', 'getdoc'): return code
                if isinstance(n, ast.Call) and fname_of(n)[0] in ('open', 'read_text', 'read_bytes', 'getsource', 'run_path', 'getline', 'getlines') and '__file__' in ast.unparse(n): return code
            docs = [n.body[0].value for n in nodes if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body and ast.get_docstring(n, clean=False) is not None]
            rows = code.split('\n')
            try: notes = [t.start for t in tokenize.generate_tokens(io.StringIO(code).readline) if t.type == tokenize.COMMENT]
            except (tokenize.TokenError, SyntaxError): notes = []
            for k, at in notes: rows[k - 1] = rows[k - 1][:at]
            for d in docs:
                for k in range(d.lineno - 1, d.end_lineno): rows[k] = '' if k < d.end_lineno - 1 else rows[k].encode()[d.end_col_offset:].decode()
            return '\n'.join(rows)

        def given(node):
            """May a program started with this print the target's path? A word worked out in full is the path it is, not the names in its parts
            (2026-12-22: a test ran its own temp file build.py, and all it printed counted as a study file of that name)."""
            if id(node) in reading: return False  # its own output is among its words: the others decide
            reading.add(id(node))
            try: got = Commands(nodes).of(node)
            except Lost: return bad(node)
            finally: reading.discard(id(node))
            def words(c):  # those of a text it hands to a shell too
                ws = c
                if isinstance(c, str):
                    try: ws = shlex.split(c)
                    except ValueError: ws = c.split()
                for k, w in enumerate(ws):
                    if isinstance(w, str): yield from words(w) if k and re.fullmatch(r'-[a-z]*c', str(ws[k - 1])) and re.search(r'\s', w) else [w]
            return any(self.lands(w, cwd) or w.endswith('/') and self.pathlike(w, cwd) or os.path.isdir(w) and self.pathlike(w + '/', cwd) if w.startswith(('/', '~')) else self.pathlike(w, cwd) for c in got for w in words(c))

        def commands(node):
            """Every command text this argument can be; None when one of its words is not known here and may carry the target's path."""
            flow = Commands(nodes)
            try:
                if isinstance(node, (ast.List, ast.Tuple)):  # written in the call itself: such a word is left open, the others are read
                    def part(x):
                        try: return flow.of(ast.List(elts=[x], ctx=ast.Load()))
                        except Lost: return [('$x',)]
                    got = flow.product([part(x) for x in node.elts], lambda g: tuple(w for t in g for w in t))
                else:
                    got = flow.of(node)
                    if any(str((c or ('$x',))[0] if isinstance(c, tuple) else c).startswith('$x') for c in got): raise Lost  # which program runs is not known
            except Lost: return None
            return list(dict.fromkeys(' '.join(shlex.quote(str(w)) for w in c) if isinstance(c, tuple) else c for c in got))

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
                    return bool(self.once(fn, defs, known, all))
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
            for a, v in zip(d.args.kwonlyargs, d.args.kw_defaults):
                if v is not None: assigns.append(([ast.Name(id=a.arg, ctx=ast.Store())], v, False))
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in defs:
                d = defs[n.func.id]; ps = [a.arg for a in d.args.posonlyargs + d.args.args]
                for a, v in zip(ps, n.args): assigns.append(([ast.Name(id=a, ctx=ast.Store())], v, False))
                for k in n.keywords:
                    if k.arg in ps + [a.arg for a in d.args.kwonlyargs]: assigns.append(([ast.Name(id=k.arg, ctx=ast.Store())], k.value, False))

        def names(t):
            if isinstance(t, ast.Subscript): t = t.value
            while isinstance(t, ast.Attribute): t = t.value
            return {x.id for x in ast.walk(t) if isinstance(x, ast.Name)}
        assigned = {x for ts, _, _ in assigns for t in ts for x in names(t)}
        def mode_writes(call, pos):
            m = call.args[pos] if len(call.args) > pos else next((k.value for k in call.keywords if k.arg == 'mode'), None)
            if m is None: return False
            if isinstance(m, ast.Constant) and isinstance(m.value, str): return bool(re.search(r'[wax+]', m.value))
            return True  # mode we cannot read: count it

        inside = bool(began and self.moved and (self.hit(began) or any(os.path.dirname(x) == os.path.normpath(began) for x in self.probes)))
        # after cd into the protected folder (or the guarded file's folder) a write whose target cannot be resolved counts, when this
        # program can know the name: from its own text, its arguments or a variable (not when only another part of the command says it)
        told = self.hit(began or '') or self.named(in_code()) or self.named(self.given)

        called = {id(c.func) for c in ast.walk(tree) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
        used = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id in defs]
        loose = {k for k in defs if k not in {n.id for n in used} or any(n.id == k and id(n) not in called for n in used)}  # called from places not seen here
        shut = {a.arg for k, d in defs.items() if k in loose for a in ast.walk(d.args) if isinstance(a, ast.arg)} \
            | {a.arg for n in ast.walk(tree) if isinstance(n, ast.Lambda) for a in ast.walk(n.args) if isinstance(a, ast.arg)} | {d.args.vararg.arg for d in defs.values() if d.args.vararg} | {d.args.kwarg.arg for d in defs.values() if d.args.kwarg} \
            | {x for n in ast.walk(tree) if isinstance(n, ast.AugAssign) for x in names(n.target)}  # p += name: built up in steps
        memo, FRESH = {}, '/tmp/\ue022'
        argv_set = any(isinstance(n, ast.Attribute) and n.attr == 'argv' and ast.get_source_segment(code, n) != ARGV for n in ast.walk(tree)) or \
            sum(isinstance(n, ast.Attribute) and n.attr == 'argv' for n in ast.walk(tree)) != sum(
                isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Load) and ast.get_source_segment(code, n.value) == ARGV
                or isinstance(n, ast.Call) and ast.unparse(n) == f'len({ARGV})' for n in ast.walk(tree))  # used any other way: may have changed

        def items(node, busy=()):
            """Every string an item of this list can be (a filter only drops some), or None: a literal list, the arguments from the k-th on, a name given one list once."""
            if isinstance(node, (ast.List, ast.Tuple)):
                got = [vals(x, busy) for x in node.elts]
                return None if None in got else set().union(*got)
            if isinstance(node, ast.Subscript) and ast.get_source_segment(code, node.value) == ARGV and script_args and not argv_set:
                s = node.slice
                k = s.lower.value if isinstance(s, ast.Slice) and isinstance(s.lower, ast.Constant) and s.upper is None and s.step is None else None
                return {x for a in script_args[k:] for x in a} if type(k) is int and k > 0 else None
            if isinstance(node, ast.ListComp) and len(node.generators) == 1 and isinstance(node.elt, ast.Name) and isinstance(node.generators[0].target, ast.Name) \
                    and node.elt.id == node.generators[0].target.id: return items(node.generators[0].iter, busy)
            if isinstance(node, ast.Name) and node.id not in busy and node.id not in shut:
                got = [(ts, v, loop) for ts, v, loop in assigns if any(node.id in names(t) for t in ts)]
                if len(got) == 1 and not got[0][2] and all(isinstance(t, ast.Name) for t in got[0][0]): return items(got[0][1], busy + (node.id,))
            return None

        def vals(node, busy=()):
            """Every string this expression can be, when all of it can be worked out here; else None."""
            if isinstance(node, ast.Constant): return {node.value} if isinstance(node.value, str) else None
            if isinstance(node, ast.Name) and node.id == '__file__' and '__file__' not in assigned: return {script_file} if script_file else None
            if isinstance(node, ast.Call) and len(node.args) == 1 and not node.keywords and re.fullmatch(r'os\.path\.(?:dirname|basename|abspath|realpath)', ast.unparse(node.func)) and 'os' not in assigned:
                got, fn = vals(node.args[0], busy), node.func.attr
                if got is None or fn in ('abspath', 'realpath') and not cwd and any(not x.startswith('/') for x in got): return None
                if fn in ('dirname', 'basename'): return {getattr(os.path, fn)(x) for x in got}
                full = {os.path.normpath(os.path.join(cwd or '/', x)) for x in got}
                return full | {os.path.realpath(x) for x in full if fn == 'realpath'}
            if isinstance(node, ast.Name):
                if node.id in busy or node.id in shut: return None
                if node.id not in memo:
                    out = set()
                    for ts, v, loop in assigns:
                        if not any(node.id in names(t) for t in ts): continue
                        if not all(isinstance(t, ast.Name) for t in ts if node.id in names(t)): out = None; break
                        if loop and not isinstance(v, (ast.List, ast.Tuple, ast.Set)): out = None; break
                        got = [vals(x, busy + (node.id,)) for x in (v.elts if loop else [v])]
                        if None in got: out = None; break
                        out = out.union(*got)
                    if busy: return out or None
                    memo[node.id] = out or None
                return memo[node.id]
            if isinstance(node, ast.Subscript) and ast.get_source_segment(code, node.value) == ARGV and script_args and not argv_set:
                k = node.slice.value if isinstance(node.slice, ast.Constant) else None
                return set(script_args[k]) if type(k) is int and 0 < k < len(script_args) and script_args[k] else None
            if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and isinstance(node.slice, ast.Constant) and type(node.slice.value) is int:
                return items(node.value, busy)  # empty: no such item, so nothing is opened by it
            if isinstance(node, ast.IfExp):
                a, b = vals(node.body, busy), vals(node.orelse, busy)
                return None if a is None or b is None else a | b
            if isinstance(node, ast.Attribute) and node.attr == 'name':  # a TemporaryDirectory's folder; a Path's .name is something else
                made = [v for ts, v, _ in assigns for t in ts if node.value.id in names(t)] if isinstance(node.value, ast.Name) else [node.value]
                return vals(node.value, busy) if made and all(isinstance(v, ast.Call) and fname_of(v)[0] == 'TemporaryDirectory' for v in made) else None
            glue, parts = None, []
            if isinstance(node, ast.Call) and fname_of(node)[0] in ('mkdtemp', 'TemporaryDirectory'):  # always a new folder, whatever it is named: only where it is made can matter
                if any(isinstance(a, ast.Starred) for a in node.args) or any(k.arg is None for k in node.keywords): return None
                at = node.args[2] if len(node.args) > 2 else next((k.value for k in node.keywords if k.arg == 'dir'), None)
                if at is None or isinstance(at, ast.Constant) and at.value is None: return {FRESH}
                got = vals(at, busy)
                return got and {os.path.join(d, os.path.basename(FRESH)) for d in got}
            if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Div)):
                glue, parts = (lambda a, b: a + b) if isinstance(node.op, ast.Add) else os.path.join, [node.left, node.right]
            elif isinstance(node, ast.JoinedStr):
                if any(isinstance(x, ast.FormattedValue) and (x.format_spec or x.conversion != -1) for x in node.values): return None
                glue, parts = lambda a, b: a + b, [x.value if isinstance(x, ast.FormattedValue) else x for x in node.values]
            elif isinstance(node, ast.Call) and not node.keywords and not any(isinstance(a, ast.Starred) for a in node.args):
                fn, f = fname_of(node)
                if fn in ('Path', 'PurePath') or fn == 'join' and ast.get_source_segment(code, f) in ('os.path.join', 'join', 'path.join'): glue, parts = os.path.join, node.args
                elif fn == 'joinpath': glue, parts = os.path.join, [f.value] + node.args
                elif isinstance(f, ast.Name) and fn == 'str' or ast.get_source_segment(code, f) in ('os.path.expanduser', 'os.path.normpath'): glue, parts = os.path.join, node.args
            got = [vals(x, busy) for x in parts]
            if not got or None in got: return None
            out = got[0]
            for g in got[1:]: out = {glue(a, b) for a in out for b in g}
            return out

        kept = self.found
        for _ in range(4):  # a few rounds for chains
            for ts, v, loop in assigns:
                b = bad(v)
                k = known(v)
                for t in ts:
                    if b: tainted.update(names(t))
                    if not k: unknown.update(names(t))
        self.found = kept  # a path only assigned or read is not a place written

        def bare(node):
            """Is this value sure to be a name with no folder: a basename, an entry of os.listdir, the .name of a folder's Path entries?"""
            if isinstance(node, ast.Call): return ast.get_source_segment(code, node.func) in ('os.path.basename', 'path.basename', 'basename') and 'basename' not in defs
            of, lists = (node.value, ('iterdir', 'glob', 'rglob')) if isinstance(node, ast.Attribute) and node.attr in ('name', 'stem') else (node, ('listdir',))
            if not isinstance(of, ast.Name) or of.id in shut: return False
            def lister(x):
                if isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id in ('sorted', 'list', 'set') and x.args: x = x.args[0]
                if not isinstance(x, ast.Call) or fname_of(x)[0] not in lists: return False
                f = x.func
                return lists == ('listdir',) or isinstance(f, ast.Attribute) and not (isinstance(f.value, ast.Name) and f.value.id in modules)  # glob.glob gives texts
            got = [(ts, v, loop) for ts, v, loop in assigns if any(of.id in names(t) for t in ts)]
            return bool(got) and all(loop and all(isinstance(t, ast.Name) for t in ts) and lister(v) for ts, v, loop in got)

        def front(node, busy=()):
            """{(text, whole)}: how each value this path can have begins, as far as it is known; whole when that is all of it."""
            open_ = {('', False)}
            v = vals(node)
            if v is not None: return {(x, True) for x in v}
            if isinstance(node, ast.Name):
                if node.id in busy or node.id in shut: return open_
                out = set()
                for ts, x, loop in assigns:
                    if not any(node.id in names(t) for t in ts): continue
                    if loop or not all(isinstance(t, ast.Name) for t in ts): return open_
                    out |= front(x, busy + (node.id,))
                return out or open_
            if isinstance(node, ast.IfExp): return front(node.body, busy) | front(node.orelse, busy)
            fn, f = fname_of(node) if isinstance(node, ast.Call) else ('', None)
            text = ast.get_source_segment(code, f) if f is not None else ''
            if isinstance(node, ast.JoinedStr): parts, folder = [open_ if isinstance(x, ast.FormattedValue) and (x.format_spec or x.conversion not in (-1, 115)) else x.value if isinstance(x, ast.FormattedValue) else x for x in node.values], False
            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add): parts, folder = [node.left, node.right], False
            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div): parts, folder = [node.left, node.right], True
            elif isinstance(node, ast.Call) and not node.keywords and node.args and not any(isinstance(a, ast.Starred) for a in node.args) and fn not in defs and \
                    (text in ('os.path.join', 'path.join', 'join', 'Path', 'pathlib.Path') or text == 'str' and len(node.args) == 1): parts, folder = node.args, True
            else: return open_
            out = {('', True)}
            for k, p in enumerate(parts):
                more = p if isinstance(p, set) else front(p, busy)
                if folder and k and ('', False) in more:
                    if not bare(p): more = None  # it may be a full path, which starts anew
                nxt = set()
                for a, whole in out:
                    if not whole: nxt.add((a, False)) if more else nxt.add(('', False))
                    elif more is None: nxt.add(('', False))
                    else: nxt |= {((os.path.join(a, b) if k else b) if folder else a + b, w) for b, w in more}
                out = nxt
            return out

        def counter(x):
            """{i} in an f-string, where i is only ever the counter of a loop over range()."""
            if not (isinstance(x, ast.FormattedValue) and isinstance(x.value, ast.Name) and x.conversion == -1 and x.format_spec is None) or x.value.id in shut: return False
            of = [(ts, v, loop) for ts, v, loop in assigns if any(x.value.id in names(t) for t in ts)]
            return bool(of) and all(loop and all(isinstance(t, ast.Name) for t in ts) and isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id == 'range' for ts, v, loop in of)

        def last_names(node, busy=()):
            """Every last name (file name) this path can end in, when that much is certain; else None."""
            v = vals(node)
            if v is not None: return {os.path.basename(x) for x in v}
            if isinstance(node, ast.Name):
                if node.id in busy or node.id in shut: return None
                out = set()
                for ts, x, loop in assigns:
                    if not any(node.id in names(t) for t in ts): continue
                    if loop or not all(isinstance(t, ast.Name) for t in ts if node.id in names(t)): return None
                    got = last_names(x, busy + (node.id,))
                    if got is None: return None
                    out |= got
                return out or None
            if isinstance(node, ast.IfExp):
                a, b = last_names(node.body, busy), last_names(node.orelse, busy)
                return None if a is None or b is None else a | b
            end = None
            if isinstance(node, ast.JoinedStr) and node.values: end = node.values[-1]
            if isinstance(node, ast.JoinedStr) and all(isinstance(x, ast.Constant) or counter(x) for x in node.values):  # f'v{i}.py' over range(): digits, never another name
                parts = [x.value if isinstance(x, ast.Constant) else None for x in node.values]; k = max([n for n, x in enumerate(parts) if x and '/' in x] or [-1])
                parts = [parts[k].rsplit('/', 1)[1]] + parts[k + 1:] if k >= 0 else parts
                like = re.compile(''.join(r'-?\d+' if x is None else re.escape(x) for x in parts))
                return {n for n in self.needles if like.fullmatch(n)} or {''.join('0' if x is None else x for x in parts)}
            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add): end = node.right
            if end is not None:  # text after the last slash
                v = vals(end)
                return {os.path.basename(x) for x in v} if v and all('/' in x for x in v) else None
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div): return last_names(node.right, busy)
            if isinstance(node, ast.Call) and node.args and not node.keywords and not any(isinstance(a, ast.Starred) for a in node.args) \
                    and ast.get_source_segment(code, node.func) in ('os.path.join', 'Path', 'pathlib.Path'): return last_names(node.args[-1], busy)
            return None

        def itself(node):
            self.follow = False
            try: return target(node)
            finally: self.follow = True

        def target(node, src=None):  # src: what a copy or move puts there, whose name it takes when node is a folder
            v = vals(node)  # worked out in full: only where it lands counts
            if v is not None and (cwd or all(x.startswith(('/', '~')) for x in v)):
                inner = [os.path.join(x, s) for x in v if not os.path.splitext(x)[1] for s in last_names(src) or ()] if src is not None else []  # a name with an ending is a file
                hits = [self.found for x in [*v, *inner] if self.lands(x, cwd)]  # a name with several values: each place it lands on, whatever order they come in
                self.found = tuple(dict.fromkeys(p for h in hits for p in h)) if all(hits) else ()
                return bool(hits)
            if self.by_name:  # the folder is not known, the file's name is: another file (2026-12-22: supervisor.json counted as name_update.py)
                ends = last_names(node)
                if ends and src is not None and any(not os.path.splitext(e)[1] for e in ends): ends = ends | (last_names(src) or {''})  # it may be a folder
                if ends and not any(not os.path.splitext(e)[1] or e in self.needles for e in ends): return False  # a name without an ending may be the folder that holds it
                if ends and any(e in self.needles for e in ends): self.found = (); return True  # the guarded name in a folder not known
            if all(self.aside(h, cwd) if not whole else not self.lands(h, cwd) for h, whole in front(node)): self.found = (); return False  # a name in a scratch folder
            maybe = bad(node) or (inside and told and not known(node))
            self.found = ()  # not worked out: which file it is stays open
            return maybe

        for n in ast.walk(tree):  # links it makes: a later write under the new name lands where the link points
            if not isinstance(n, ast.Call): continue
            fname, f = fname_of(n)
            args = n.args + [k.value for k in n.keywords if k.arg in ('src', 'dst', 'target')]
            if fname in ('symlink', 'link') and len(args) > 1: to, new = args[:2]
            elif fname in ('symlink_to', 'hardlink_to') and isinstance(f, ast.Attribute) and args: to, new = args[0], f.value
            else: continue
            if itself(new) or fname in ('link', 'hardlink_to') and target(to): return True  # the new name is written; a hard link is the file itself
            for a in vals(new) or ():
                for b in vals(to) or ():
                    a_ = self.places(a, cwd)[0]
                    if fname.startswith('symlink'): b = os.path.join(os.path.dirname(a_), os.path.expanduser(b))
                    self.links[a_] = self.places(b, cwd)[0]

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
                if len(a1) == 1 and (itself(f.value) or itself(a1[0])): return True  # Path form; str.replace has two
            elif fname in ('write_text', 'write_bytes', 'unlink', 'rmdir', 'touch', 'chmod') \
                    and isinstance(f, ast.Attribute) and owner not in ('os', 'shutil'):
                if (itself if fname in ('unlink', 'rmdir') else target)(f.value): return True
            elif owner == 'os' and fname in ('remove', 'unlink', 'rmdir', 'removedirs', 'truncate', 'rename', 'replace', 'renames',
                                             'chmod', 'utime', 'mkfifo'):
                if any((target if fname in ('truncate', 'chmod', 'utime') else itself)(a) for a in n.args): return True
            elif owner == 'shutil' and fname in ('move', 'rmtree'):
                if any(target(a, n.args[0]) if k else itself(a) for k, a in enumerate(n.args)): return True  # move enters a folder it is given
            elif owner == 'shutil' and fname.startswith('copy'):
                if len(n.args) > 1 and target(n.args[1], n.args[0]): return True
            elif owner == 'subprocess' or (isinstance(f, ast.Attribute) and owner == 'os' and fname in ('system', 'popen')):
                for a in n.args:
                    run = self.starts(a, commands)
                    at = next((k.value for k in n.keywords if k.arg == 'cwd'), None)
                    w = {cwd} if at is None else vals(at) or {None}  # the folder it starts in
                    if any(self.shell(s, env, d if d is None or d.startswith('/') else None) for d in w for s in run or () if s): return True
                    if run is None and bad(a): return True
        return False


class Unreadable(Exception):
    """The reader could not work the command out: its caller goes back to its word test."""


OUT_OF_TIME = [0]  # how often the hook's time ran out in this process: such an answer goes by names only and says nothing of what was written


def hook_time():
    """The seconds left for reading: what checks.json gives this check, less its age so far and as much again to finish in. None: not
    running as a hook."""
    me = os.path.basename(getattr(sys.modules['__main__'], '__file__', None) or '')
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'checks.json')) as f:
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
            else: data = b''; OUT_OF_TIME[0] += 1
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


# Programs that take a quoted text as something to store, print, send or search, never to run. Any other program may run it.
KEEPS_TEXT = re.compile(r'(?:echo|printf|git|vgit\.sh|gh|cat|tee|[ef]?grep|rg|sed|jq|curl|wget|ls|wc|head|tail|sort|uniq|cut|tr|diff|cp|mv|rm|mkdir|touch|test|\[\[?|read|logger|column|date|python[0-9.]*|\S+\.py)')


def keeps_text(words):
    w = [os.path.basename(x) for x in words[:2]]
    return bool(w and (KEEPS_TEXT.fullmatch(w[0]) or INTERP_SH.match(w[0]) and w[1:] == ['vgit.sh']))


class Ran(str):
    """One command as it runs: its words joined, with args (the words), cwd (its folder, None when not known) and near (the paths it
    is given: its folder, its words against that folder, its redirects, its PYTHONPATH, and what is piped into an interpreter that reads its program there)."""

    seen = True

    @property
    def plain(self):
        """Without the words that hold a text of their own (a commit message, an echoed line), where the program only stores or prints them."""
        keeps = keeps_text(self.args)
        return ' '.join(a for a in self.args if not (keeps and re.search(r'\s', a)))


class _Runs(_Scan):
    """Collects every command a Bash call executes and every Python program it runs."""

    def __init__(self, whole):
        super().__init__(lambda p: False, (), (), whole)
        self.did, self.code, self.unread, self.followed, self.raw, self.runs = [], [], False, set(), [], set()
        self.later = False  # reading a script this call only writes

    def ran(self, args, env, cwd):
        vals = [self.expand(a, env) or [a] for a in args]
        for k in range(max(map(len, vals), default=0)):  # a loop variable has several values: each is a run of its own
            words = [v[min(k, len(v) - 1)] for v in vals]
            r = Ran(' '.join(words)); r.args, r.cwd = words, cwd
            near = [x for w in self.raw for x in self.expand(w, env)] + words + [x for v in env.get('PYTHONPATH') or [] for x in str(v).split(':')]
            fed = INTERP_PY.match(os.path.basename(words[0])) and not [w for w in words[1:] if w != '-']
            if fed: near += [x for s in getattr(self, 'upstream', None) or [] for w in s for x in self.expand(w, env)]
            r.near = [cwd or ''] + [os.path.normpath(os.path.join(cwd or '', x)) for x in near if x and not re.search(r'\s', x)]
            if (r, cwd) not in [(x, x.cwd) for x in self.did]: self.did.append(r)
            if not keeps_text(words):  # setsid, tmux, trap, awk and any other program may run what it is given
                for x in words[1:]:
                    if re.search(r'\s', x): self.did += whole(x)
                k = next((i for i, x in enumerate(words[1:], 1) if INTERP_PY.match(os.path.basename(x)) or INTERP_SH.match(os.path.basename(x))), None)
                if k and not INTERP_SH.match(os.path.basename(words[0])): self.ran(args[k:], env, cwd)

    def command(self, name, rest, args, env, bodies, cwd_box):
        cwd = cwd_box[0]
        self.ran(args, env, cwd)
        run = [] if rest and (rest[0] in ('-', '-m') or any(re.fullmatch(r'-[a-z]*c', a) for a in rest[:2])) and (INTERP_PY.match(name) or INTERP_SH.match(name)) \
            else [a for a in rest if not a.startswith('-')][:1] if INTERP_PY.match(name) or INTERP_SH.match(name) or name in ('source', '.') \
            else args[:1] if '/' in args[0] or self.lost(args[0]) else []
        for w in run:  # a program this reader cannot follow: anything written here may be it
            p, t = self.program(w, env, cwd)
            if p and t.strip(): self.followed.add(p); continue  # a file written here whose text is not known is not followed
            for x in self.expand(w, env):
                p = os.path.join(cwd or '', x)
                self.runs.add(os.path.normpath(p))
                own = os.path.basename(x); wild = re.compile(r'[*?\[{]')
                if self.lost(own) or wild.search(own) or own in {os.path.basename(q) for q in self.written} \
                        or not (self.lost(x) or wild.search(x)) and not (p.startswith('/') and os.path.exists(p)): self.unread = True  # a plain name in a folder not known here, not written here, is a file that was there
        if name in ('node', 'perl', 'ruby', 'php', 'deno', 'bun', 'osascript'): self.code.append(' '.join(x for a in rest for x in self.expand(a, env)))
        if name in ('eval', 'xargs', 'parallel', 'ssh', 'watch', 'su', 'runuser', 'flock', 'script', 'chroot') or name == 'find' and re.search(r'-(?:exec|ok)', ' '.join(rest)):  # it runs what its words name
            self.ran(rest, env, cwd); self.unread = True
        return super().command(name, rest, args, env, bodies, cwd_box)

    def segment(self, seg, env, bodies, cwd_box):
        at = next((k for k, t in enumerate(seg) if type(t) is str and re.fullmatch(r'>>?\|?', t)), None)
        if at and seg[0] in ('echo', 'printf') and at + 1 < len(seg):  # a file written by echo holds what it says
            self.note_written(seg[at + 1], [' '.join(x for a in seg[1:at] if not a.startswith('-') for x in self.expand(a, env))], env, cwd_box[0])
        self.raw = [t.split('=', 1)[-1] for t in seg]
        return super().segment(seg, env, bodies, cwd_box)

    def python(self, code, env, cwd):
        if code not in self.code: self.code.append(code); self.started(code, self.later)
        return super().python(code, env, cwd)

    def starts(self, a, commands):
        """started() below says which commands a program starts; here only the plain words of a call are read on, for what they lead to."""
        if isinstance(a, (ast.List, ast.Tuple)): return [' '.join(shlex.quote(e.value) for e in a.elts if isinstance(e, ast.Constant) and isinstance(e.value, str))]
        return [a.value] if isinstance(a, ast.Constant) and isinstance(a.value, str) else []

    def started(self, code, later=False):
        """The commands a Python program starts: each command given to subprocess, os.system or os.popen, line by line. One it builds or keeps in
        a name may be any text of the program; in a script only written now (later), the texts that reach the command, when that can be followed."""
        try: N = list(ast.walk(ast.parse(code)))
        except (SyntaxError, ValueError): return
        flow = Flow(N) if later else None
        also = {a.asname + '.': a.name + '.' for n in N if isinstance(n, ast.Import) for a in n.names if a.asname and a.name in ('subprocess', 'os')} \
            | {a.asname: a.name for n in N if isinstance(n, ast.ImportFrom) and n.module in ('subprocess', 'os') for a in n.names if a.asname}
        def called(n):
            f = ast.unparse(n.func); head = f.split('.')[0]
            return also.get(head, head) if '.' not in f else also.get(head + '.', head + '.') + f.split('.', 1)[1]
        for n in N:
            if not isinstance(n, ast.Call) or not re.fullmatch(r'(?:subprocess\.)?(?:run|call|check_call|check_output|Popen|getoutput|getstatusoutput)|(?:os\.)?(?:system|popen)', called(n)): continue
            if later and isinstance(n.func, ast.Name) and n.func.id in flow.defs: continue  # a function of the script by that name: what it starts is read where it does
            a = n.args[0] if n.args else next((k.value for k in n.keywords if k.arg in ('args', 'cmd', 'command')), None)
            if later:
                try:
                    said, fed = flow.commands(a), flow.fed(n)
                    for t in said + fed: self.did += whole(t)
                    self.code += [t for t in fed if t not in self.code]
                    continue
                except Lost: a = None  # not followed: every text of the script counts, below
            if isinstance(a, (ast.List, ast.Tuple)): said = [' '.join('python3' if ast.unparse(e) == 'sys.executable' else str(e.value) if isinstance(e, ast.Constant) else '$x' for e in a.elts)]
            elif isinstance(a, ast.Constant): said = [str(a.value)]
            else: said = [m.value for m in N if isinstance(m, ast.Constant) and isinstance(m.value, str)]
            for t in said: self.did += whole(t)


class Lost(Exception):
    """A value that cannot be followed back through the script."""


class Flow:
    """The texts that can reach an argument of a Python script, followed back through its names, loops, functions and text methods. What is not
    one of the ways listed here is Lost: the caller then counts every text of the script."""
    MOST = 400  # values of one expression; past it the reading gives up
    OUTSIDE = re.compile(r'__file__|sys\.argv|os\.environ|os\.sep')  # comes from outside the script, so it holds none of its text
    OUTSIDE_CALL = re.compile(r'(?:os\.)?(?:getcwd|getenv|getpid)|os\.environ\.get|(?:os\.)?path\.\w+|(?:tempfile\.)?(?:mkdtemp|mkstemp|gettempdir|mktemp)|(?:pathlib\.)?Path')
    READS = re.compile(r'(?:subprocess\.)?(?:run|call|check_call|check_output|Popen)|print|len|str|list|tuple|sorted|set|any|all|enumerate|zip|(?:shlex\.)?(?:join|quote)|.*\.join|json\.dumps')
    HARMLESS = {'index', 'count', 'copy', 'split', 'strip', 'format', 'join', 'startswith', 'endswith', 'lower', 'upper', 'rstrip', 'lstrip', 'splitlines'}

    def __init__(self, nodes):
        self.N = nodes; self.defs, self.busy, self.memo = {}, set(), {}
        for n in nodes:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)): self.defs[n.name] = None if n.name in self.defs else n  # two of one name: not followed
        self.called = {id(c.func): c for c in nodes if isinstance(c, ast.Call)}
        self.up = {id(c): p for p in nodes for c in ast.iter_child_nodes(p)}

    def commands(self, a):
        if a is None: raise Lost
        return [' '.join(map(str, v)) if isinstance(v, tuple) else v for v in self.of(a)]

    def fed(self, n):
        """What the program this call starts reads as commands: its input, unless that program takes it as data."""
        kw = {k.arg: k.value for k in n.keywords}
        if None in kw: raise Lost
        def data(c):
            w = c.split() or ['?']; name = os.path.basename(w[0])
            if INTERP_PY.match(name) or INTERP_SH.match(name): return any(not x.startswith('-') or x in ('-c', '-m') for x in w[1:])
            return keeps_text(w)
        a = n.args[0] if n.args else next((kw[k] for k in ('args', 'cmd', 'command') if k in kw), None)
        if all(data(c) for c in self.commands(a)): return []
        out = [t for t in ([kw['input']] if 'input' in kw else [])]
        if 'stdin' in kw and not re.fullmatch(r'(?:subprocess\.)?(?:PIPE|DEVNULL)|None', ast.unparse(kw['stdin'])): raise Lost
        for c in self.N:  # written to it later
            if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and (c.func.attr == 'communicate' or ast.unparse(c.func).endswith('stdin.write')):
                out += c.args[:1] + [k.value for k in c.keywords if k.arg == 'input']
        return [t for x in out for t in self.commands(x)]

    def of(self, e):
        out = self._of(e)
        if len(out) > self.MOST: raise Lost
        return out

    def product(self, parts, join):
        got = [()]
        for p in parts:
            got = [g + (v,) for g in got for v in p]
            if len(got) > self.MOST: raise Lost
        return list(dict.fromkeys(join(g) for g in got))

    def text(self, e):
        v = self.of(e)
        if any(isinstance(x, tuple) for x in v): raise Lost
        return v

    def items(self, e):
        """The things a loop over e gives, one by one."""
        out = []
        for v in self.of(e):
            if not isinstance(v, tuple): raise Lost
            out += v
        return list(dict.fromkeys(out))

    def _of(self, e):
        src = ast.unparse(e) if isinstance(e, (ast.Attribute, ast.Name, ast.Call, ast.Subscript)) else ''
        if isinstance(e, ast.Constant): return [e.value.decode('utf-8', 'replace') if isinstance(e.value, bytes) else str(e.value)]
        if src == 'sys.executable': return ['python3']
        if self.OUTSIDE.match(src) and not isinstance(e, ast.Call): return ['$x']
        if isinstance(e, (ast.List, ast.Tuple, ast.Set)):
            parts = [[v if isinstance(v, tuple) else None for v in self.of(x.value)] if isinstance(x, ast.Starred) else [(v,) for v in self.of(x)] for x in e.elts]
            if any(None in p for p in parts): raise Lost
            return self.product(parts, lambda g: tuple(x for t in g for x in t))
        if isinstance(e, ast.JoinedStr): return self.product([self.text(x.value if isinstance(x, ast.FormattedValue) else x) for x in e.values], ''.join) if e.values else ['']
        if isinstance(e, ast.IfExp): return list(dict.fromkeys(self.of(e.body) + self.of(e.orelse)))
        if isinstance(e, ast.BoolOp): return list(dict.fromkeys(v for x in e.values for v in self.of(x)))
        if isinstance(e, ast.BinOp) and isinstance(e.op, (ast.Add, ast.Div)):
            a, b = self.of(e.left), self.of(e.right); kind = {isinstance(x, tuple) for x in a + b}
            if len(kind) != 1: raise Lost
            sep = '/' if isinstance(e.op, ast.Div) else ''
            return self.product([a, b], lambda g: g[0] + g[1] if kind == {True} else g[0] + sep + g[1])
        if isinstance(e, ast.Subscript):
            vs = self.items(e.value)
            if isinstance(e.slice, ast.Slice): raise Lost
            if isinstance(e.slice, ast.Constant) and isinstance(e.slice.value, int):
                k = e.slice.value; got = [v[k] for v in self.of(e.value) if -len(v) <= k < len(v)]
                return list(dict.fromkeys(got)) or vs
            return vs
        if isinstance(e, (ast.ListComp, ast.GeneratorExp, ast.SetComp)): return [tuple(self.of(e.elt))] + [(v,) for v in self.of(e.elt)]  # all it gives, and each alone
        if isinstance(e, ast.Call): return self.call(e, ast.unparse(e.func))
        if isinstance(e, ast.Name): return self.name(e.id)
        raise Lost

    def call(self, e, fn):
        if any(isinstance(a, ast.Starred) for a in e.args): raise Lost
        if self.OUTSIDE_CALL.fullmatch(fn):
            return self.product([['$x']] + [self.text(a) for a in e.args], lambda g: '/'.join(g[1:]) or g[0])
        if fn in ('str', 'list', 'tuple', 'sorted', 'set', 'shlex.quote', 'quote') and len(e.args) == 1 and (fn == 'str' or not e.keywords): return self.of(e.args[0])
        if fn in ('shlex.split', 'split') and len(e.args) == 1: return [tuple(t.split()) for t in self.text(e.args[0])]
        if fn == 'shlex.join' and len(e.args) == 1: return [' '.join(v) for v in self.of(e.args[0])]
        if isinstance(e.func, ast.Name) and e.func.id in self.defs:
            d = self.defs[e.func.id]
            if d is None or d.decorator_list or d.name in self.busy: raise Lost
            self.busy.add(d.name)
            try:
                inner = [x for b in d.body for x in ast.walk(b)]
                back = [x for x in inner if isinstance(x, ast.Return) and x.value is not None]
                if not back or any(isinstance(x, (ast.Yield, ast.YieldFrom, ast.FunctionDef, ast.Lambda)) for x in inner): raise Lost
                return list(dict.fromkeys(v for r in back for v in self.of(r.value)))
            finally: self.busy.discard(d.name)
        if isinstance(e.func, ast.Attribute) and not e.keywords:
            base, m = e.func.value, e.func.attr
            if m == 'join' and len(e.args) == 1: return [t.join(map(str, v)) for t in self.text(base) for v in self.of(e.args[0]) if isinstance(v, tuple)]
            if m in ('strip', 'rstrip', 'lstrip', 'copy'): return self.of(base)
            if m in ('split', 'splitlines') and not e.args: return [tuple(t.split() if m == 'split' else t.splitlines()) for t in self.text(base)]
            if m == 'format' and e.args:
                def fill(g):
                    rest = list(g[1:]); return re.sub(r'\{[^{}]*\}', lambda _: rest.pop(0) if rest else '$x', g[0]) + ''.join(' ' + x for x in rest)
                return self.product([self.text(base)] + [self.text(a) for a in e.args], fill)
        raise Lost

    def name(self, k):
        if k in self.memo: return self.memo[k]
        if k in self.busy: raise Lost
        self.busy.add(k)
        try: out = self.bound(k)
        finally: self.busy.discard(k)
        self.memo[k] = out
        return out

    def bound(self, k):
        base, adds, seen = [], [], 0
        def unpack(t, vals):
            """The values of k when each of vals is given to target t."""
            if isinstance(t, ast.Name): return list(vals) if t.id == k else []
            if not isinstance(t, (ast.Tuple, ast.List)): return []
            if any(isinstance(x, ast.Starred) for x in t.elts): raise Lost
            out = []
            for v in vals:
                if not isinstance(v, tuple) or len(v) != len(t.elts): raise Lost
                for x, y in zip(t.elts, v): out += unpack(x, [y])
            return out
        has = lambda t: any(isinstance(x, ast.Name) and x.id == k and isinstance(x.ctx, ast.Store) for x in ast.walk(t))
        for n in self.N:
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if has(t): base += unpack(t, self.of(n.value)); seen += 1
            elif isinstance(n, (ast.AnnAssign, ast.NamedExpr)) and has(n.target):
                if n.value is not None: base += unpack(n.target, self.of(n.value)); seen += 1
            elif isinstance(n, ast.AugAssign) and has(n.target):
                if not isinstance(n.op, ast.Add): raise Lost
                adds.append((n.lineno, n.col_offset, self.of(n.value)))
            elif isinstance(n, (ast.For, ast.AsyncFor, ast.comprehension)) and has(n.target): base += unpack(n.target, self.items(n.iter)); seen += 1
            elif isinstance(n, (ast.With, ast.AsyncWith)) and any(i.optional_vars is not None and has(i.optional_vars) for i in n.items): raise Lost
            elif isinstance(n, (ast.Global, ast.Nonlocal)) and k in n.names: pass  # the same name, read as one here
            elif isinstance(n, (ast.Import, ast.ImportFrom)) and any((a.asname or a.name).split('.')[0] == k for a in n.names): raise Lost
            elif isinstance(n, ast.ExceptHandler) and n.name == k or isinstance(n, ast.Delete) and any(isinstance(x, ast.Name) and x.id == k for x in ast.walk(n)): raise Lost
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                a = n.args; pos = a.posonlyargs + a.args; every = pos + a.kwonlyargs
                if k in {x.arg for x in (a.vararg, a.kwarg) if x}: raise Lost
                if k not in {x.arg for x in every}: continue
                if isinstance(n, ast.Lambda) or self.defs.get(n.name) is not n or n.decorator_list: raise Lost
                i = next((j for j, x in enumerate(pos) if x.arg == k), None); seen += 1
                default = dict(zip([x.arg for x in pos][len(pos) - len(a.defaults):], a.defaults)) | {x.arg: d for x, d in zip(a.kwonlyargs, a.kw_defaults) if d is not None}
                if k in default: base += self.of(default[k])
                for u in self.N:  # what each call of it gives; used any other way it may be called from where this cannot see
                    if not (isinstance(u, ast.Name) and u.id == n.name or isinstance(u, ast.Attribute) and u.attr == n.name): continue
                    c = self.called.get(id(u))
                    if c is None or not isinstance(u, ast.Name) or any(isinstance(x, ast.Starred) for x in c.args) or any(x.arg is None for x in c.keywords): raise Lost
                    v = next((x.value for x in c.keywords if x.arg == k), c.args[i] if i is not None and i < len(c.args) else None)
                    if v is not None: base += self.of(v)
        if not seen: raise Lost
        if any(isinstance(v, tuple) for v in base):  # a list can be changed in place
            for u in self.N:
                if not (isinstance(u, ast.Name) and u.id == k and isinstance(u.ctx, ast.Load)): continue
                p = self.up.get(id(u))
                if isinstance(p, ast.Attribute):
                    c = self.called.get(id(p))
                    if c is not None and p.attr in ('append', 'extend') and not c.keywords and c.args:
                        v = self.of(c.args[-1]); v = v if p.attr == 'extend' else [(x,) for x in v]
                        if len(v) > 1 and all(isinstance(x, tuple) for x in v): v = v + [tuple(y for x in v for y in x)]  # in a loop it may add each in turn
                        adds.append((u.lineno, u.col_offset, v))
                    elif c is None or p.attr not in self.HARMLESS: raise Lost
                elif isinstance(p, ast.Call) and u in p.args and self.READS.fullmatch(ast.unparse(p.func)): pass
                elif isinstance(p, ast.Subscript) and p.value is u and isinstance(p.ctx, ast.Load): pass
                elif isinstance(p, (ast.Starred, ast.Compare, ast.BinOp, ast.FormattedValue, ast.UnaryOp, ast.If, ast.While, ast.Return, ast.Expr)): pass
                elif isinstance(p, (ast.For, ast.AsyncFor, ast.comprehension)) and p.iter is u: pass
                else: raise Lost  # changed by index, under a second name, or by a function it is handed to
        if adds:
            grown, adds = [], [a[2] for a in sorted(adds, key=lambda a: a[:2])]  # in the order the script adds them
            for b in base:
                for some in [adds] + [[a] for a in adds]:  # all that is added, and each addition alone
                    if any(isinstance(x, tuple) != isinstance(b, tuple) for a in some for x in a): raise Lost
                    grown += self.product([[b]] + some, lambda g: tuple(x for t in g for x in t) if isinstance(b, tuple) else ''.join(g))
            base += grown
        return list(dict.fromkeys(base))


def lines_of(cmd): return [p for p in re.split(r'\|\||&&|;|\||\n', cmd) if p.strip()]


def whole(t, seen=True):
    """A text as commands, line by line, for what cannot be followed. seen: False when it is the whole call, counted only because something in it
    could not be followed."""
    out = []
    for p in lines_of(t.replace('\\n', '\n')):  # printf writes a line break as \\n
        r = Ran(p); r.cwd, r.near, r.seen = None, [], seen
        try: r.args = shlex.split(p)
        except ValueError: r.args = p.split()
        out.append(r)
    return out


SCRIPT_NAME = re.compile(r'\.(?:py|sh|bash|js|mjs|ts)$')


def is_script(path, text):
    """Is this file made to be run? By its name, or by the line that says what runs it."""
    return bool(SCRIPT_NAME.search(path)) or text.lstrip().startswith('#!')


@functools.lru_cache(maxsize=16)
def executed(cmd, cwd=None):
    """(commands, Python and other inline programs, {path: text} it writes from a heredoc or an echo, unknown): what a Bash call executes, now or
    through a script it writes for later. Text it only stores or prints is in neither of the first two (2026-12-22: a design note written to a
    scratch file was refused as TT work, because a line of it read like a nightly command). unknown: something runs that could not be followed;
    every line and text of the call then counts as run. What cannot be read at all is given whole, line by line, as text."""
    cmd = str(cmd or '')

    def read():
        did, code, written, unknown, k, most, runs = [], [], {}, False, 0, 1, set()
        while k < most:  # a folder with several possible values is read once for each
            r = _Runs(cmd); r.pick = k; r.shell(r.whole, None, cwd or None)
            unknown = unknown or r.unread; runs |= r.runs
            r.later = True
            for p, t in list(r.written.items()):
                if t in r.code or p in r.followed: continue
                if is_script(p, t): (r.python if p.endswith('.py') or re.match(r'\s*#!.*python', t) else r.shell)(t, {}, None)
            if r.unread: r.did += whole(cmd, False); r.code.append(cmd)
            for x in r.did:
                if (x, x.cwd) not in [(y, y.cwd) for y in did]: did.append(x)
            code += [c for c in r.code if c not in code]; written.update(r.written)
            k, most = k + 1, max([most, *r.seen.values()])
        return did, code, written, unknown, runs
    try: did, code, written, unknown, runs = apart(read)
    except Unreadable: return whole(cmd, False), [cmd], {}, True
    own = {os.path.basename(p) for p in runs if cmd.count(os.path.basename(p)) > 1}
    if not unknown and own and writes_to(cmd, lambda p: os.path.basename(str(p)) in own, needles=tuple(own), cwd=cwd):  # it runs a file it also writes, by whatever means
        did, code, unknown = did + whole(cmd, False), code + [cmd], True
    return did, code, written, unknown


def acts(cmd, rx, cwd=None):
    """Does a command or program this call runs match rx (a fetch tool), or may it: something runs that could not be followed, or the call writes a
    script, by any means, for a later run? If not, the words are only stored or printed. The caller then judges the whole text: what a tool is
    given may come from any part of it."""
    did, code, _, unknown = executed(cmd, cwd)
    return unknown or any(rx.search(t) for t in [d.plain for d in did] + code) or bool(re.search(r'\bchmod\b|^#!', str(cmd or ''), re.M)) \
        or bool(writes_to(cmd, lambda p: bool(SCRIPT_NAME.search(str(p))), needles=('.py', '.sh', '.bash', '.js', '.mjs', '.ts'), cwd=cwd))


def writes_or_will(cmd, hit, needles=(), cwd=None):
    """writes_to, and the same asked of every script this call writes for a later run."""
    got = writes_to(cmd, hit, needles=needles, cwd=cwd)
    return got or any(code_writes_to(t, hit, needles) for p, t in executed(cmd, cwd)[2].items() if is_script(p, t))


def writes_to(cmd, hit, needles=(), probes=(), cwd=None, by_name=False):
    """True (or the protected paths it reaches, when they are known in full) when cmd writes to a path p with hit(p). needles: strings that name the target (for code that cannot be resolved);
    probes: sample protected paths used to test glob targets; cwd: the folder the command starts in, when known; by_name: needles are the names
    of the files guarded, so a write whose file name is known to be another is not one of them."""
    make = lambda: _Scan(hit, tuple(needles), tuple(probes), str(cmd or ''), by_name)
    whole = make().whole
    try:
        return each_folder(make, lambda x: x.shell(whole, None, cwd or None)) or False
    except Unreadable:
        return make().named(whole)
