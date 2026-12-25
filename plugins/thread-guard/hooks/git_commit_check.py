#!/usr/bin/env python3
"""PreToolUse hook on Bash: no plain git commit or staging in the shared project folder (/mnt/project-files).

Many threads and the nightly share one .git/index there; a commit written from it takes whatever that index holds, so a
stale or half-staged index drops or reverts other threads' files (2026-12-03: a COHR commit dropped 7 files another thread
had just added; 2026-11-30: a commit re-committed old text). Commits there go through valuation/safe_commit.py (private index
from HEAD, the caller's own paths only, refuses foreign deletes, retries when HEAD moves), also reached as
`sh valuation/vgit.sh commit -m MSG -- PATH ...`.

Refused, no override: `git commit`, `git add`/`stage`, `git commit-tree`/`update-ref`/`read-tree`/`write-tree`, merge, rebase,
cherry-pick, revert, am, stash, and `git reset` without paths, when the command targets the project folder (git -C on it, a
cd into it, or run with the shell already inside it). The settings repo and other clones are not checked.
Also refused: `git status` of the whole folder. It asks the network for every file one at a time, 7,400 s in 433 runs of one week; `vgit.sh
status` gives the same list in seconds (2026-12-24).
Judged by what the command runs (data_delete_check's reader), never by words in quoted or written text (2026-12-21).
Tests: python3 plugins/thread-guard/hooks/test_git_commit_check.py
"""
import json, os, re, sys
import data_delete_check as DD
import shell_writes as SW

PROJECT = re.compile(r'/mnt/(?:attach/)?project-files\b')
FOLDER = re.compile(r'/mnt/(?:attach/)?project-files(?:/|$)')
VERBS = ('commit-tree', 'commit', 'add', 'stage', 'update-ref', 'read-tree', 'write-tree', 'merge', 'rebase', 'cherry-pick', 'revert', 'am', 'stash', 'reset')
VGIT_OWN = set(VERBS) - {'reset'} | {'status'}  # valuation/vgit.sh commits from a private index, lists the unsaved files itself and refuses the others; the rest it hands to git
VERB = re.compile(r'\bgit\b((?:\s+(?:-C\s+\S+|-c\s+\S+|--[\w-]+(?:=\S+)?))*)\s+(' + '|'.join(VERBS) + r')\b([^|;&\n]*)')


def spared(verb, args):
    """The two forms that leave the shared index and HEAD as they are."""
    if verb == 'reset': return '--' in args and '--hard' not in args  # path-limited reset only moves index entries
    return verb == 'stash' and args[:1] in (['list'], ['show'])


def whole(args):
    """Does this `git status` look at the whole folder? A path of it is a few files, which git answers at once."""
    left = re.sub(r'\d*(?:&>|>>?|<)&?\s*\S+', ' ', ' '.join(args)).split()
    return not [a for a in left if not a.startswith('-')]


INDEX_ONLY = {'add', 'stage', 'read-tree', 'write-tree'}  # they change the index and add objects, never HEAD or the files on disk


def own_index(verb, args, index, places):
    """Does it work on an index of the caller's own (GIT_INDEX_FILE=/place/outside/the/project right before this git)? read-tree -u also rewrites files."""
    return verb in INDEX_ONLY and index.startswith('/') and not DD.UNK.search(index) and '$' not in index \
        and not any(FOLDER.match(p) for p in places(index, None)) and not (verb == 'read-tree' and any(re.match(r'-\w*u|--reset', a) for a in args))


def by_words(cmd, cwd):
    """The word test this check used before 2026-12-21; only for code the reader cannot parse."""
    here = bool(PROJECT.search(cwd or ''))
    for seg in re.split(r'\|\||&&|;|\||\n', cmd):
        if re.search(r'\bcd\s+', seg): here = bool(PROJECT.search(seg)); continue
        m = VERB.search(seg)
        if not m: continue
        c = re.search(r'-C\s+(\S+)', m.group(1) or '')
        if (PROJECT.search(c.group(1)) if c else here) and not spared(m.group(2), (m.group(3) or '').split()): return m.group(2)
    return None


class GitRuns(DD.Deletes):
    """The delete check's reader, asked which git commands run in the project folder instead of what is deleted."""
    slow = False   # look for a slow `git status` too: asked only once no commit was found, since only the commit is refused
    SETTINGS = ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR')

    def removes(self, p, cwd, rec): return False

    def named(self, text, env=None, cwd=None): return bool(PROJECT.search(text or ''))

    def data_word(self, v): return bool(PROJECT.search(v))

    def by_words(self, text, cwd):
        self.found = by_words(text, cwd) or ''
        return bool(self.found)

    @staticmethod
    def inside(p, cwd):
        p = os.path.normpath(os.path.join(cwd or '', os.path.expanduser(p)))
        return DD.YES in p or bool(FOLDER.match(p))

    def segment(self, seg, env, bodies, cwd_box):
        """Only a listed git command is a hit: a command that merely names the folder (`. FOLDER/env.sh`) must not end the reading."""
        return bool(super().segment(seg, env, bodies, cwd_box) and self.found)

    def find_paths(self, rest, env, cwd):
        starts = []
        for a in rest:
            if a.startswith(('-', '(', '!')): break
            starts.append(a)
        return [DD.YES] if any(self.inside(p, cwd) for a in starts or ['.'] for p in self.expand(a, env)) else super().find_paths(rest, env, cwd)

    def command(self, name, rest, args, env, bodies, cwd_box):
        if name == 'vgit.sh' and rest[:1] and rest[0] in VGIT_OWN: return False
        if name == 'ln': self.link(rest, env, cwd_box[0]); return False  # remembered: an index named by the link is the one it points to
        return super().command(name, rest, args, env, bodies, cwd_box)

    def git(self, rest, env, cwd):
        k, repo, tree = 0, None, None
        while k < len(rest) and rest[k].startswith('-'):
            opt, eq, val = rest[k].partition('=')
            if opt in ('-C', '-c', '--git-dir', '--work-tree', '--namespace') and not eq: val = rest[k + 1] if k + 1 < len(rest) else ''; k += 1
            if opt in ('-C', '--git-dir', '--work-tree'):
                val = os.path.join(cwd or '', os.path.expanduser(self.one(self.expand(val, env))))
                if opt == '-C': cwd = val
                elif opt == '--git-dir': repo = val
                else: tree = val
            k += 1
        said = {n: self.one(v if isinstance(v, (list, tuple)) else [v]) for n, v in env.items() if n in self.SETTINGS}
        said = {n: os.path.join(cwd or '', os.path.expanduser(v)) for n, v in said.items() if v}
        typed = self.prefix.get('GIT_INDEX_FILE') or ''  # as written: git reads a relative one from the work tree, not from here
        typed = self.one(typed if isinstance(typed, (list, tuple)) else [typed]) or ''
        places = [repo or said.get('GIT_DIR') or cwd, tree or said.get('GIT_WORK_TREE'), said.get('GIT_INDEX_FILE'), said.get('GIT_COMMON_DIR')]
        for verb in self.expand(rest[k], env) if k < len(rest) else ():
            if verb in VERBS and not spared(verb, rest[k + 1:]) and not own_index(verb, rest[k + 1:], typed, self.places) and any(self.inside(p, None) for p in places if p):
                self.found = verb
                return True
            if self.slow and verb == 'status' and whole(rest[k + 1:]) and any(self.inside(p, None) for p in places[:2] if p):
                self.found = verb
                return True
        return False


class SlowToo(GitRuns): slow = True


def runs(cmd, cwd):
    """The index-changing git command that running cmd starts in the project folder, or None."""
    return SW.each_folder(lambda: GitRuns(cmd), lambda s: s.shell(cmd, {}, cwd)) or SW.each_folder(lambda: SlowToo(cmd), lambda s: s.shell(cmd, {}, cwd))


def check(tool, inp, cwd=''):
    if tool != 'Bash': return None
    cmd = str(inp.get('command') or '')
    try: verb = runs(cmd, cwd)
    except Exception as e:  # a bug here must never open the check
        sys.stderr.write(f'git_commit_check reader: {type(e).__name__}: {e}\n')
        verb = by_words(cmd, cwd)
    if not verb: return None
    if verb == 'status':
        return ('SLOW GIT STATUS: plain `git status` asks the shared folder for every file one at a time, about a minute (Kilian 2026-12-24 on slow steps that were '
                'only listed: "THATS RIDICULOUS!!! NO!!!!"). Run `sh /mnt/project-files/valuation/vgit.sh status` for the same list, same format, in seconds, or name a path.')
    return (f'SHARED GIT INDEX: `git {verb}` in the project folder is refused. Other threads share its .git/index, so a plain '
            'commit or staging takes their stale or half-done entries with it (12-03: a commit dropped 7 files another '
            'thread had just added). Commit only your own paths: `python3 /mnt/project-files/valuation/safe_commit.py -m "MSG" '
            'PATH ...` or `sh /mnt/project-files/valuation/vgit.sh commit -m "MSG" -- PATH ...`. '
            'To work on an index file of your own (add, read-tree, write-tree only), name it right before each git, not by export: '
            '`GIT_INDEX_FILE=/tmp/my.index git ...`. No override.')


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('cwd') or os.getcwd())
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'git_commit_check error: {e}\n')
