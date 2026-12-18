#!/usr/bin/env python3
"""Every fix covers the whole class, not the incident that surfaced it (Kilian 2026-12-18: "be general for the umpteenth time",
"why is this not sticking", then "can you fix that"; RULES 64). "Fix the whole class" had been memory text only: sessions read
it and still scoped each fix to the one case in front of them (the coordinator briefed a fix for a made-up explanation as
"tool refusals" only). This makes the width of a fix something an independent reviewer judges before the fix starts and
before it merges. PreToolUse, no override.

1. A FIX HAND-OFF (found_work_check.is_handoff: starting a thread, asking the coordinator for one, passing work to another
   thread or session, a scheduled task or reminder) whose brief orders a fix (fix, repair, patch, prevent, stop ... from,
   make sure ... never, "so it doesn't happen again" ...) carries two lines:
       Incident: <the case that surfaced it>
       Class: <the general failure it is one case of, and what the fix will cover>
   and passes only when an independent reviewer judged that exact pair in this session: an Agent call whose prompt carries
   "Class key: <key>" (`python3 class_check.py key "<incident>" "<class>"`) and whose report ends "Class verdict: general"
   ("Class verdict: too narrow: <the wider class>" refuses it: widen the Class line, which gives a new key, and review again).
   Kilian's own ask counts too: the incident that started this check was his ask, briefed narrow. A message to an existing
   thread or the coordinator that orders a fix ("please fix ...", "Fix the card wording so it never happens") is a fix
   hand-off even without hand-off wording (PR 182 review, 12-18).
2. A PULL REQUEST MERGE (gh api .../pulls/N/merge, or .../pulls/N/ccr/auto_merge) passes only when an independent reviewer of
   that PR at its current head commit reported "Class verdict: covers the class" (the description's Class line names the
   general failure and the diff fixes it everywhere it can occur, not only the incident) or "Class verdict: not a fix" (new
   work that fixes no failure). Its brief carries "Class key: <key>" (`python3 class_check.py pr OWNER/REPO N`, which keys
   the PR's head commit, so a new push needs a new review). "Class verdict: too narrow: <what is missed>" refuses: widen the
   change. A fix PR's description also carries the Incident and Class lines.
   Auto-merge (ccr/auto_merge, enablePullRequestAutoMerge) is refused, since it merges a later head with no review; so are a
   GraphQL mergePullRequest and a git push to main/master, which skip the review. Merge directly after the review instead.
3. A PROJECT-FOLDER COMMIT (vgit.sh commit / safe_commit.py) whose message is about a fix passes only when an independent
   reviewer judged its files as they are now: "Class key: <key>" (`python3 class_check.py commit PATH ...`, keyed to the
   named files' content), with the same three verdicts as a merge.
4. A MEMORY NOTE that states a forward-looking fix or rule ("never again", "so it doesn't happen again", "fix the whole class") names
   the check or RULES entry that enforces it on the same line: a fix kept only as memory text is how this started.
Independent: the reviewer's prompt states the incident, the proposed class (and for a PR, the PR to read) and asks the
question; it must not argue the answer ("this already covers the class", "is general enough"). Lines that ask for the verdict
are not read for that. A reviewer report can be in the Agent result (foreground) or in the subagent's own record.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_class_check.py
"""
import hashlib, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import found_work_check as F

I = re.I
TARGET = r"(?:the |this |that |a |an |our |its )?(?:[\w-]+ ){0,2}(?:checks?|rules?|gates?|hooks?|tests?|guards?|wording|brief)\b"
FIX = re.compile(r"\bfix(?:ing)?\b(?!\s+(?:is|was|has|landed|merged|went|shipped|PR|pull request|thread|commit)\b)|\brepair\b|\bpatch\b(?!ed)|"
                 r"\bprevent\s+(?:this|it|that|them|the same|a repeat|recurr\w*)\b|(?:^|[.!?:\n]\s*|\b(?:please|can you|could you|would you|you "
                 r"should|need to|go ahead and|and|then)\s+)prevent\b|\bto prevent\b(?=[^.\n]{0,40}\b(?:again|recurr|repeat))|"
                 r"\bstop\s+(?:\w+\s+){0,3}?from\b|\bmake sure\b[^.\n]{0,80}\b(?:never|not|no longer)\b|"
                 r"\b(?:never|doesn't|does not|can't|cannot|won't) (?:happen|recur)s? again\b|\bnever again\b|"
                 r"\bfrom happening\b|\bclose (?:the|this|that) (?:gap|hole)\b|\b(?:harden|tighten)\s+" + TARGET, I)
INCIDENT = re.compile(r'^[\s*_>-]*incident\s*[:\-]\s*(.+)$', I | re.M)
CLASS = re.compile(r'^[\s*_>-]*class\s*[:\-]\s*(.+)$', I | re.M)
KEY_LINE = re.compile(r'Class key:\s*([0-9a-f]{12})\b', I)
VERDICT = re.compile(r'Class verdict:\s*(general|covers the class|not a fix|too narrow)\b(?:\s*[:\-]\s*([^\n"]{0,200}))?', I)
ARGUES = re.compile(r"\b(?:is|are|looks|seems)\s+(?:already\s+|clearly\s+|plainly\s+)?(?:general|broad|wide)(?:\s+enough)?\b|"
                    r"\b(?:already|clearly|fully)\s+covers?\b|\bcovers?\s+the\s+(?:whole|entire|full)\s+class\b|"
                    r"\b(?:not|isn't|is not)\s+(?:just|only|merely)\s+(?:the|this|that|one)\s+(?:incident|case)\b|"
                    r"\b(?:just|only)\s+(?:say|confirm|sign off|approve)\b|\bisn't a fix\b|\bis not a fix\b", I)
MERGE_ANY = re.compile(r'/pulls/[^\s/]+/merge\b')
MERGE = re.compile(r'\brepos/([\w.-]+/[\w.-]+)/pulls/(\d+)/merge\b')               # gh api, curl, any client
AUTO = re.compile(r'/pulls/\d+/ccr/auto_merge\b|\benablePullRequestAutoMerge\b', I)   # merges a later head with no review
GQL_MERGE = re.compile(r'\bmergePullRequest\b')
PUSH_MAIN = re.compile(r'\bgit\b[^\n;&|]*\bpush\b[^\n;&|]*?(?:\s|:|refs/heads/)(?:main|master)\b(?![\w./-])')
COMMIT = re.compile(r'(?:vgit\.sh\s+commit|safe_commit\.py)\b')
ROOT = os.environ.get('CLASS_CHECK_ROOT', '/mnt/project-files')
# a fix ordered to an existing thread or the coordinator without hand-off wording ("fix the card wording so it never happens")
ORDER = re.compile(r'(?:^|[.!?:\n]\s*|\b(?:please|pls|can you|could you|would you|you should|you need to|need you to|go ahead and|'
                   r'and then|then|now|also|next)\s+)(?:fix|repair|patch|prevent|stop|make sure|close the gap|harden)\b', I | re.M)
CITED = re.compile(r'<cited\b.*?</cited>', re.S)


def _norm(t): return re.sub(r'\s+', ' ', (t or '').replace('\u2019', "'")).strip().lower().rstrip('.!?; ')


def key(incident, klass):
    """The pair's key: sha256 of the incident and class lines, lower-cased, spaces collapsed (12 hex)."""
    return hashlib.sha256((_norm(incident) + '\n' + _norm(klass)).encode()).hexdigest()[:12]


def pr_key(repo, n, sha):
    """A pull request's key at one head commit."""
    return hashlib.sha256(f'{repo.lower()}#{int(n)}@{sha}'.encode()).hexdigest()[:12]


def _lines(path):
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                try: yield json.loads(line)
                except ValueError: continue
    except OSError: return


def _verdict(text):
    v = None
    for m in VERDICT.finditer(text or ''): v = (m.group(1).lower(), (m.group(2) or '').strip())
    return v


def reviewers(path):
    """[(prompt, (verdict, detail))] for every Agent call in this session whose report carries a class verdict: in the Agent's
    own result (a foreground reviewer) or in the subagent's record (a background one)."""
    if not path: return []
    main = path.split('/subagents/')[0]
    main = main if main.endswith('.jsonl') else main + '.jsonl'
    sub = main[:-len('.jsonl')] + '/subagents'
    prompts, ids, inline = {}, {}, {}
    for d in _lines(main):
        for b in (d.get('message') or {}).get('content') or []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use' and b.get('name') in ('Agent', 'Task'):
                inp = b.get('input') or {}
                prompts[b.get('id')] = f"{inp.get('description') or ''}\n{inp.get('prompt') or ''}"
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in prompts:
                c = b.get('content')
                c = c if isinstance(c, str) else json.dumps(c)
                v = _verdict(c)
                if v: inline[b.get('tool_use_id')] = v
                m = re.search(r'agentId\W+(\w+)', c)
                if m: ids[m.group(1)] = b.get('tool_use_id')
    found = dict(inline)
    for aid, uid in ids.items():
        v = None
        for d in _lines(os.path.join(sub, f'agent-{aid}.jsonl')):
            if d.get('type') != 'assistant': continue
            for b in (d.get('message') or {}).get('content') or []:
                if not isinstance(b, dict): continue
                txt = b.get('text') if b.get('type') == 'text' else json.dumps(b.get('input') or {}) if b.get('type') == 'tool_use' else ''
                v = _verdict(txt) or v
        if v: found[uid] = v
    return [(prompts[u], v) for u, v in found.items()]


def independent(prompt):
    """The prompt asks; it does not argue the answer (lines that ask for the verdict are skipped)."""
    body = '\n'.join(l for l in prompt.split('\n') if 'verdict' not in l.lower())
    return not ARGUES.search(body)


def _mine(revs, k):
    return [v for p, v in revs if k in KEY_LINE.findall(p) and independent(p)]


HOW_BRIEF = ('Add an "Incident:" line (the case that surfaced it) and a "Class:" line (the general failure it is one case of, '
             'and what the fix will cover: every check, post type, tool or name where the same failure can occur, not the '
             'incident with a wider label). Then start an independent reviewer (Agent) whose prompt gives the incident and the '
             'proposed class, asks whether the class is the general failure or the incident relabeled, carries the line "Class '
             'key: <key>" (python3 class_check.py key "<incident>" "<class>"), does not argue the answer, and asks it to end with '
             '"Class verdict: general" or "Class verdict: too narrow: <the wider class>". If too narrow, widen the Class line and '
             'review again.')
HEAD = ('FIX THE WHOLE CLASS (Kilian 2026-12-18 "be general for the umpteenth time", "why is this not sticking", "can you fix '
        'that"; RULES 64: a fix covers the general failure, not the incident that surfaced it): ')


MESSAGES = ('mcp__hearthbot__message_thread', 'mcp__hearthbot__message_coordinator', 'mcp__claude-code-remote__send_message')


def brief_problem(tool, inp, path=None):
    text = F.brief(inp)
    if not F.is_handoff(tool, text) and not (tool in MESSAGES and ORDER.search(CITED.sub(' ', text))): return None
    if not FIX.search(text): return None
    own = CITED.sub(' ', text)
    inc, cls = INCIDENT.findall(own), CLASS.findall(own)
    if not inc or not cls:
        miss = ' and '.join(n for n, v in (('"Incident:"', inc), ('"Class:"', cls)) if not v)
        return HEAD + f'this hands on a fix with no {miss} line, so nothing shows the fix is scoped to the general failure. ' + HOW_BRIEF + ' No override.'
    k = key(inc[0], cls[0])
    mine = _mine(reviewers(path), k)
    if any(v[0] == 'too narrow' for v in mine):
        wider = next((v[1] for v in mine if v[0] == 'too narrow' and v[1]), '')
        return HEAD + f'the reviewer of this class (class key {k}) judged it too narrow' + (f': "{wider[:160]}"' if wider else '') + \
            '. Widen the "Class:" line to the general failure, then review the new pair. No override.'
    if not any(v[0] == 'general' for v in mine):
        return HEAD + f'no independent reviewer briefed with this pair\'s class key ({k}) has judged the class general in this ' \
                      'session. ' + HOW_BRIEF + ' No override.'
    return None


def _gh(p):
    r = subprocess.run(['gh', 'api', p], capture_output=True, text=True, timeout=20)
    if r.returncode: raise RuntimeError(r.stderr.strip()[:200])
    return json.loads(r.stdout)


def commit_key(paths, root=None):
    """A project-folder commit's key: the named files' current content (a later edit needs a new review)."""
    root, h = root or ROOT, hashlib.sha256()
    for p in sorted(paths):
        h.update(p.encode() + b'\0')
        try: h.update(open(p if os.path.isabs(p) else os.path.join(root, p), 'rb').read())
        except OSError: h.update(b'<missing>')
    return h.hexdigest()[:12]


def _commit_paths(cmd, with_message=False):
    """Every path the commit names, with or without "--" (safe_commit takes positional paths either way), --rm ones too."""
    import shlex
    seg = COMMIT.split(cmd, 1)[1] if COMMIT.search(cmd) else ''
    try:
        lx = shlex.shlex(seg, posix=True, punctuation_chars=';&|'); lx.whitespace_split = True; toks = list(lx)
    except ValueError: toks = seg.split()
    out, msg, skip = [], [], False
    for t in toks:
        if skip: skip = False; msg.append(t); continue
        if t and set(t) <= set(';&|'): break
        if t in ('-m', '--message'): skip = True; continue
        if t.startswith('-m') and not t.startswith('--'): msg.append(t[2:]); continue
        if t.startswith('-'): continue
        out.append(t)
    # a message from a file or heredoc ($(cat f), -F) is not a token here: read the whole command for fix words then
    m = '\n'.join(msg) if msg and not any('$(' in x for x in msg) else cmd
    return (out, m) if with_message else out


def commit_problem(cmd, path=None, root=None):
    """A project-folder commit whose message is about a fix passes only when a reviewer judged the named files as they are now."""
    if not COMMIT.search(cmd): return None
    paths, msg = _commit_paths(cmd, with_message=True)
    if not FIX.search(msg): return None   # the message, not file names ("fixes/..." folders)
    if not paths: return None   # safe_commit refuses a commit with no paths itself
    k = commit_key(paths, root)
    mine = _mine(reviewers(path), k)
    narrow = [v for v in mine if v[0] == 'too narrow']
    if narrow:
        return HEAD + f'the reviewer of this commit\'s files (class key {k}) judged the change too narrow' + \
            (f': "{narrow[-1][1][:160]}"' if narrow[-1][1] else '') + '. Widen the change, then review the files again. No override.'
    if any(v[0] in ('covers the class', 'not a fix') for v in mine): return None
    return HEAD + f'this commit is about a fix, and no independent reviewer has judged its files as they are now. Start an Agent ' \
                  f'whose prompt names the files ({", ".join(paths[:6])}), the incident and the general failure (class) the fix is ' \
                  f'for, asks whether the class is the general failure and whether the change fixes it everywhere it can occur, ' \
                  f'carries the line "Class key: {k}" (python3 class_check.py commit PATH ...), does not argue the answer, and asks ' \
                  'it to end with "Class verdict: covers the class", "Class verdict: too narrow: <what is missed>" or "Class ' \
                  'verdict: not a fix". No override.'


def merge_problem(cmd, path=None, gh=_gh):
    if AUTO.search(cmd or ''):
        return HEAD + 'auto-merge merges whatever head the PR has when checks pass, including pushes after the class review. ' \
                      'Merge directly (gh api -X PUT repos/OWNER/REPO/pulls/N/merge) once the review of the final head is in. No override.'
    if GQL_MERGE.search(cmd or '') or PUSH_MAIN.search(cmd or ''):
        return HEAD + 'this merges or pushes to the default branch by a route the class review cannot key (GraphQL merge or a ' \
                      'direct push to main). Open a pull request and merge it with gh api -X PUT repos/OWNER/REPO/pulls/N/merge ' \
                      'after its class review. No override.'
    m = MERGE.search(cmd or '')
    if not m:
        if MERGE_ANY.search(cmd or ''):
            return HEAD + 'this merges a pull request whose repository or number is not written out (a shell variable), so the ' \
                          'class review cannot be keyed to it. Write repos/OWNER/REPO/pulls/N/merge literally. No override.'
        return None
    repo, n = m.group(1), int(m.group(2))
    try: pr = gh(f'repos/{repo}/pulls/{n}')
    except Exception as e:
        return HEAD + f'could not read PR {n} to find its head commit ({e}). Retry the merge once the PR can be read. No override.'
    sha = (pr.get('head') or {}).get('sha') or ''
    k = pr_key(repo, n, sha)
    mine = _mine(reviewers(path), k)
    narrow = [v for v in mine if v[0] == 'too narrow']
    if narrow:
        return HEAD + f'the reviewer of PR {n} at its head commit (class key {k}) judged the change too narrow' + \
            (f': "{narrow[-1][1][:160]}"' if narrow[-1][1] else '') + '. Widen the change to the general failure, push, and ' \
            'review the new head. No override.'
    if any(v[0] == 'not a fix' for v in mine): return None
    if any(v[0] == 'covers the class' for v in mine):
        body = CITED.sub(' ', (pr.get('title') or '') + '\n' + (pr.get('body') or ''))
        if not CLASS.search(body) or not INCIDENT.search(body):
            return HEAD + f'PR {n} is a fix, but its description has no "Incident:" and "Class:" lines saying what surfaced it ' \
                          'and the general failure it covers. Add them to the description. No override.'
        return None
    return HEAD + f'no independent reviewer has judged PR {n} at its head commit {sha[:7]} in this session. Start an Agent ' \
                  f'whose prompt names the PR ({repo} #{n}) and, for a fix, the incident and the class from its description, ' \
                  f'asks it to read the diff and judge whether the class is the general failure (not the incident relabeled) ' \
                  f'and whether the change fixes it everywhere it can occur, carries the line "Class key: {k}", does not argue ' \
                  'the answer, and asks it to end with "Class verdict: covers the class", "Class verdict: too narrow: <what is ' \
                  'missed>" or "Class verdict: not a fix". No override.'


MEMORY = re.compile(r'^mcp__memory__memory_(?:write|append|str_replace)$')
# a forward-looking fix or rule stated in a note ("so this never happens again", "from now on", "fix the whole class")
MEM_FIX = re.compile(r"\b(?:never again|so (?:it|this|that) (?:never|doesn't|does not|won't|can't) "
                     r"(?:happen|recur)s?|to (?:prevent|stop) (?:this|it|that)\b|(?:fix|cover) the whole class)\b", I)
ENFORCED = re.compile(r'\[?check:|\b[\w-]+\.(?:py|sh)\b|\bRULES \d+\b', I)


def memory_problem(inp):
    """A fix saved only as memory text is the failure that started this rule: a note that states a forward-looking fix or rule
    names the check (or RULES entry) that enforces it."""
    text = str(inp.get('content') or inp.get('new_str') or '')
    bad = [l for l in text.split('\n') if MEM_FIX.search(l) and not ENFORCED.search(l)]
    if not bad: return None
    return HEAD + f'this note states a fix or rule with no check behind it ("{bad[0].strip()[:140]}"). A fix kept only as ' \
                  'memory text does not stick: build or name the check that enforces it (a .py check, "[check: X.py]" or its ' \
                  'RULES number) on the same line. No override.'


def check(tool, inp, path=None, gh=_gh):
    if MEMORY.match(tool): return memory_problem(inp)
    if tool == 'Bash':
        cmd = str(inp.get('command') or '')
        return merge_problem(cmd, path, gh) or commit_problem(cmd, path)
    return brief_problem(tool, inp, path)


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('transcript_path'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == 'key': print(key(a[1], a[2]))
    elif len(a) == 3 and a[0] == 'pr':
        pr = _gh(f'repos/{a[1]}/pulls/{int(a[2])}')
        print(pr_key(a[1], a[2], (pr.get('head') or {}).get('sha') or ''))
    elif len(a) >= 2 and a[0] == 'commit': print(commit_key(a[1:]))
    elif a: print(__doc__)
    else:
        try: main()
        except Exception as e: sys.stderr.write(f'class_check error: {e}\n')
