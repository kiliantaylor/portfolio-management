#!/usr/bin/env python3
"""PreToolUse hook on Bash: a plugin change goes live only after the replay of Kilian's complaints passed on that exact commit.

GitHub runs the replay (repeat_cases.py) on every plugin pull request, but a red one does not stop a merge there, and every merge
here is made by a Claude. Kilian 2026-12-22: "I NEED YOU TO ACTUALLY ENFORCE THEM WITH FUTURE CLAUDES ONCE AND FOR ALL".

A gh or curl call that merges a pull request of this repository (never text that only names one: data_delete_check's reader)
  - goes through when the pull request changes no plugin file, by GitHub's own list;
  - for a plugin change, goes through when the check "can-reply" (test_lockout.py) passed on that commit, run as main runs it, and when it names the full commit id (GitHub then refuses a head that moved since), the check
    "replay" succeeded on that commit, and main holds no plugin change the commit lacks (two changes can pass apart and fail together).
  - and when the session's last full run of the tests (run_tests.py --all) was of exactly the files of that commit, with none failed; one that is slow counts as failed (Kilian 2026-12-24).
A number that only exists once another command ran is refused with the way to do it: open first, then merge by number.
When GitHub cannot be asked, the call goes through with a note.
Tests: python3 plugins/thread-guard/hooks/test_merge_check.py
"""
import base64, json, os, re, subprocess, sys
import data_delete_check as DD
import run_tests as RT
import settings_repo
import shell_writes as SW

REPO = settings_repo.repo()
OURS = ('plugins/thread-guard/', '.github/workflows/thread-guard.yml')
CHECK = 'replay'
REPLY = 'can-reply'   # test_lockout.py: a thread can always answer Kilian (12-23: "block any fixes stopping threads ever replying to me")
FLOW = '.github/workflows/thread-guard.yml'
PATH = re.compile(r'(?:^|/)(?:repos/)?([^/]*/[^/]*|[^/]*)/pulls/([^/?]*)/(merge|ccr/auto_merge)/?(?:\?.*)?$')
SHA = re.compile(r'[0-9a-f]{40}')
PUT = re.compile(r'(?:-\w*X=?|--(?:method|request)=)?PUT', re.I)   # its own word, or joined to its option, also in curl's bundled -sXPUT
PR_VALUE = ('-R', '--repo', '-b', '--body', '-F', '--body-file', '-t', '--subject', '-A', '--author-email', '--match-head-commit')   # gh pr merge's options that take the next word
FIELD = ('-f', '-F', '--field', '--raw-field', '-d', '--data', '--data-raw')


class Merges(DD.Deletes):
    """The delete check's reader, asked which pull requests the command merges."""
    def __init__(self, whole):
        super().__init__(whole)
        self.hits = []

    def removes(self, p, cwd, rec): return False

    def named(self, text, env=None, cwd=None): return False

    def data_word(self, v): return False

    def by_words(self, text, cwd): return False   # code in another language that cannot be parsed: no merge is read from it

    def git(self, rest, env, cwd): return False

    def command(self, name, rest, args, env, bodies, cwd_box):
        if name in ('gh', 'curl'):
            for words in self.values(rest, env): self.call(name, words)
            return False
        return super().command(name, rest, args, env, bodies, cwd_box)

    def values(self, rest, env):
        """The words of the call, once for each value a loop variable takes (the n-th value of every word together)."""
        each = [self.expand(w, env) or [''] for w in rest]
        return [[v[min(k, len(v) - 1)] for v in each] for k in range(max(map(len, each), default=0))]

    def call(self, name, words):
        opt = lambda names: [v for k, w in enumerate(words) for n in names for v in (
            [words[k + 1]] if w == n and k + 1 < len(words) else [w[len(n):].lstrip('=')] if w != n and w.startswith(n + '=' if n[:2] == '--' else n) and w[:2] != '--' or w.startswith(n + '=') else [])]
        bare = [w for k, w in enumerate(words) if not w.startswith('-') and (not k or words[k - 1] not in PR_VALUE)]
        if name == 'gh' and bare[:2] == ['pr', 'merge']:
            if '--disable-auto' in words: return
            bare = bare[2:]
            url = re.fullmatch(r'https?://[^/]+/([^/]+/[^/]+)/pull/(\d+)/?', bare[0]) if bare else None
            self.hits.append((url[1] if url else (opt(('-R', '--repo')) or [REPO])[0], url[2] if url else (bare or [''])[0], (opt(('--match-head-commit',)) or [''])[0], '--auto' in words))
            return
        if name == 'gh' and 'api' not in words[:1]: return
        m = next((m for m in map(PATH.search, words) if m), None)
        if not m or not any(map(PUT.fullmatch, words)): return
        sha = next((s[1] for v in opt(FIELD) for s in [re.search(r'(?:^|["\'&])sha["\']?\s*[=:]\s*["\']?([^"\'&,}\s]*)', v)] if s), '')
        self.hits.append((m[1], m[2], sha, m[3] != 'merge'))


def merges(cmd, cwd):
    """[(repository, number, commit id, merges later?)] of every merge the command makes, each value as far as it can be read."""
    def read(s):
        s.shell(cmd, {}, cwd)
        s.found = list(dict.fromkeys(s.hits))
        return bool(s.found)
    return SW.each_folder(lambda: Merges(cmd), read) or []


def ask(path):
    """GitHub's answer. Raises OSError when it cannot be asked."""
    try: r = subprocess.run(['gh', 'api', path], capture_output=True, text=True, timeout=6)
    except subprocess.TimeoutExpired as e: raise OSError(str(e))
    if r.returncode: raise OSError((r.stderr or r.stdout).strip()[:200])
    return json.loads(r.stdout)


def ours(files): return any(str(f.get(k) or '').startswith(OURS) for f in files for k in ('filename', 'previous_filename'))


def pull_files(num):
    out, page = [], 1
    while True:
        got = ask(f'repos/{REPO}/pulls/{num}/files?per_page=100&page={page}')
        out += got
        if len(got) < 100: return out
        page += 1


def job(ref):
    """The can-reply job of the workflow as it stands on that commit or branch."""
    text = base64.b64decode(ask(f'repos/{REPO}/contents/{FLOW}?ref={ref}')['content']).decode()
    m = re.search(rf'^  {REPLY}:[^\n]*\n(?:(?:    .*)?\n)+', text + '\n', re.M)
    return m[0].rstrip() if m else ''


def can_reply(num, sha):
    """Why this version is not shown to always let a reply to Kilian through, or None."""
    head = 'A THREAD MUST ALWAYS BE ABLE TO ANSWER KILIAN (12-23: "block any fixes stopping threads ever replying to me"): '
    try:
        runs = [r for r in ask(f'repos/{REPO}/commits/{sha}/check-runs?check_name={REPLY}&filter=latest')['check_runs'] if r.get('name') == REPLY]
        here, main = job(sha), job('main')
    except (OSError, ValueError, KeyError) as e: return head + f'the result of the check "{REPLY}" on {sha[:7]} could not be read ({e}). Try again.'
    if any(r.get('status') != 'completed' for r in runs): return head + f'the check "{REPLY}" of pull request {num} is still running. Merge once it is green.'
    if not here or not runs or any(r.get('conclusion') != 'success' for r in runs):
        return head + (f'pull request {num} has no passed check "{REPLY}" on {sha[:7]}. Run python3 plugins/thread-guard/hooks/test_lockout.py in the checkout, fix what it '
                       'lists, never the test, then commit and push.')
    if main and here != main: return head + f'pull request {num} changes how the check "{REPLY}" runs. Put that part of {FLOW} back as it is on main; only Kilian can loosen it.'
    return None


def tests(num, sha):
    """Why no full test run of exactly this version is known to have passed, or None. Eleven test files read the project folder, which GitHub does not have, so they run where the merge is made."""
    head = 'EVERY TEST FIRST, NONE FAILED AND NONE SLOW (Kilian 2026-12-24, on test files that took minutes: "you must fix the slow test files", "never do that"): '
    how = ' Run python3 plugins/thread-guard/hooks/run_tests.py --all in the checkout of that commit, then merge.'
    try: there = {f['path']: f['sha'] for f in ask(f'repos/{REPO}/git/trees/{sha}:plugins/thread-guard?recursive=1')['tree'] if f['type'] == 'blob'}
    except (OSError, ValueError, KeyError) as e: return head + f'the files of {sha[:7]} could not be read ({e}). Try again.'
    try:
        with open(RT.RESULT) as f: r = json.load(f)
    except (OSError, ValueError): r = {}
    if not r.get('code') or r.get('blobs') != there: return head + f'there is no full run of the tests of pull request {num} as it stands at {sha[:7]}.' + how
    if r.get('failed'): return head + f'{", ".join(r["failed"])} failed or took too long at {sha[:7]}. Fix the cause, commit, push.' + how
    return None


HEAD = 'REPLAY FIRST (Kilian 2026-12-22: "ACTUALLY ENFORCE THEM WITH FUTURE CLAUDES"): '


def judge(repo, num, sha, later, before):
    """Why this merge is refused, or None. before: the plugin changes merged earlier in the same command."""
    if repo.replace(' ', '').lower() in ('{owner}/{repo}', ':owner/:repo'): repo = REPO   # gh fills these from the checkout: judged as this one
    if not re.fullmatch(r'[\w.-]+/[\w.-]+', repo):
        return HEAD + 'the repository of this merge cannot be read from the command. Write it out: repos/OWNER/NAME/pulls/NUMBER/merge.'
    if repo.lower() not in [f'{settings_repo.OWNER}/{n}' for n in settings_repo.NAMES]: return None
    if not num.isdigit():
        return (HEAD + 'the number of the pull request is not known before the command runs. Open the pull request first, wait for its checks, '
                'then merge it in a second command with the number written out.')
    if not ours(pull_files(num)): return None
    if before: return HEAD + f'pull requests {before[0]} and {num} both change the plugin, and the first moves main, so the second has to be judged after it. Merge them in separate commands.'
    before.append(num)
    if later: return HEAD + f'an automatic merge takes whatever is on the branch later. Merge pull request {num} once its checks are green, with -f sha=<full commit id>.'
    if not SHA.fullmatch(sha):
        return HEAD + f'pull request {num} changes the plugin, so name the exact commit: add -f sha=<its full 40-character commit id, written out>.'
    no = can_reply(num, sha) or tests(num, sha)
    if no: return no
    try:
        runs = [r for r in ask(f'repos/{REPO}/commits/{sha}/check-runs?check_name={CHECK}&filter=latest')['check_runs'] if r.get('name') == CHECK]
    except (OSError, ValueError, KeyError) as e: return HEAD + f'the result of the replay on {sha[:7]} could not be read ({e}). Try again.'
    if not runs: return HEAD + f'GitHub has no replay for commit {sha[:7]} of pull request {num} yet. Wait until its check "{CHECK}" has finished.'
    if any(r.get('status') != 'completed' for r in runs): return HEAD + f'the replay of pull request {num} is still running. Merge once it is green.'
    if any(r.get('conclusion') != 'success' for r in runs):
        return (HEAD + f'the replay of pull request {num} failed: this version was not shown to still catch what Kilian complained about. Run '
                'python3 plugins/thread-guard/hooks/repeat_cases.py replay in the checkout, fix what it lists, then stamp, commit and push.')
    try:
        since = ask(f'repos/{REPO}/compare/{sha}...main').get('files') or []
        behind = ours(since) or len(since) >= 300   # GitHub lists no more than 300
    except (OSError, ValueError) as e: return HEAD + f'whether main changed the plugin since could not be read ({e}). Try again.'
    if behind: return HEAD + f'main changed the plugin after the replay of pull request {num}. Merge main into the branch, stamp again (repeat_cases.py stamp), push, then merge.'
    return None


def check(tool, inp, cwd=''):
    """(refusal, note)."""
    cmd = str(inp.get('command') or '')
    if tool != 'Bash' or 'merge' not in cmd or not re.search(r'\b(?:gh|curl)\b', cmd): return None, None
    try: hits = merges(cmd, cwd)
    except SW.Unreadable:
        if not (re.search(r'/pulls/\S*/(?:merge|ccr/auto_merge)\b', cmd) and 'PUT' in cmd): return None, None
        return HEAD + 'this command is too tangled to see what it merges. Run the merge as a command of its own.', None
    before = []
    for hit in hits:
        try: why = judge(*hit, before)
        except (OSError, ValueError) as e: return None, f'merge_check: GitHub could not be asked about pull request {hit[1]} ({e}); the replay was not checked.'
        if why: return why, None
    return None, None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    no, note = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('cwd') or os.getcwd())
    out = {'permissionDecision': 'deny', 'permissionDecisionReason': no} if no else {'additionalContext': note} if note else None
    if out: print(json.dumps({'hookSpecificOutput': dict(out, hookEventName='PreToolUse')}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'merge_check error: {type(e).__name__}: {e}\n')
