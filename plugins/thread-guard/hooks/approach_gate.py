#!/usr/bin/env python3
"""PreToolUse hook: no study, forecast or model method, or check is built until an independent reviewer has critiqued its
approach (RULES 66; Kilian 2026-12-21: "I want the reviewer to critique your approach in building studies or forecasting in
general", "you have already forgotten "BE GENERAL"", after a check read dates with no year by a hand-tuned day window, 180
days and then 90, instead of by the sentence's tense: "this is the exact approach i hate and which is detrimental to
forecasting", "why did i need to figure this out for you").

The reviewer is general on purpose: it is not a list of patterns. It asks what actually decides the outcome and whether the
design reads that, where every number comes from, whether the fix covers the class or only the incident, and (for studies and
forecasts) whether the evidence can carry the claim. See INSTR.

Guarded files (a Write, Edit, MultiEdit, NotebookEdit, or a Bash command that writes them):
  - every .py in the project folder (/mnt/project-files or /mnt/attach/project-files: model, forecast, scoring, sizing, study
    and check code), except test files and per-round files under runs/;
  - the thread-guard plugin's hook code (its checks), except test files;
  - any analyze_*.py, and any .py under an audit/, adhoc/, risk/, wrds/ or *backtest*/ folder, wherever it is (a study);
  - valuation/data/method_factors.json (the method factors).
Tests (test_*.py, testenv.py) are not guarded: they encode cases; the design they test is.

1. DESIGN REVIEW, before writing. An edit to a guarded file goes through once this session's record holds a reviewer report
   ending "Approach verdict: sound" for a design that names the file (its file name), built by `approach_gate.py brief
   DESIGN.md` and run by an Agent call with subagent_type "thread-guard:approach-reviewer" (a fresh agent; never a fork). A
   report ending "Approach verdict: rework" covers nothing, and after one only a re-review that carries the earlier report
   (--prior OLD_DESIGN.md OLD_REPORT.md) counts, so a reworded design cannot be resubmitted until one passes.
2. BUILD REVIEW, before the work counts: a commit (git commit, safe_commit.py, vgit.sh commit) that holds a guarded file, or a
   run of a study script, goes through only when a sound review came after the file's last edit in the record. Otherwise
   `approach_gate.py build FILE ...` builds a brief with the passed design, the file's actual changes, every failed run and
   study result and every message from Kilian since the design review; the reviewer judges whether the code does what the
   design says, number by number, and whether anything was bent to a failing case or a result (the incident: the window moved
   from 180 to 90 days right after a test failed). A study re-run after a disappointing result and an edit needs a new build
   review, which sees that result.
Both briefs carry what Kilian approved, from server answers only: his words in every chat, his card answers, and a file that
   gives each message of his with the posts it can be answering. Work that differs from it without his being asked is sent back
   (2026-12-22: an approved EV/FCF leg was built as a yield; design and cases in the project's thread-guard/repeat folder).
Sessions with no wake in the record (a scheduled nightly) are not checked. Subagents are judged on the parent's record.
Briefs are saved inside the session record folder, which no session may write (audit_gate.log_tamper).
Tests: python3 test_approach_gate.py
"""
import glob, hashlib, html, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass

import built_by, shell_writes

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log')
BRIEF_DIR = os.path.join(LOG_DIR, 'approach_briefs')
RULES_MD = os.environ.get('APPROACH_RULES', '/mnt/project-files/valuation/RULES.md')
FINDINGS = os.environ.get('APPROACH_FINDINGS', '/mnt/project-files/valuation/data/study_findings.json')
RULE_NOS = (6, 7, 9, 14, 29, 44, 46, 50, 54, 64)   # the RULES entries about how forecasts, studies and checks are built
AGENT = 'approach-reviewer'
WRITERS = ('Write', 'Edit', 'MultiEdit', 'NotebookEdit')
KEY_LINE = re.compile(r'Approach key:\s*([0-9a-f]{12})\b')
BRIEF_LINE = re.compile(r'Approach brief:\s*(\S+)')
VERDICT_LINE = re.compile(r'^[\s*_>`-]*Approach verdict:\s*(sound|rework)\b[\s*_`.]*$', re.I | re.M)
PROJECT = re.compile(r'^/mnt/(?:attach/)?project-files/')
STUDY_DIR = re.compile(r'(?:^|/)(?:audit|adhoc|risk|wrds|[\w-]*backtest[\w-]*)/')
STUDY_RUN = re.compile(r'python[0-9.]*\s+(?:-\S+\s+)*\S*(?:/(?:audit|adhoc|risk|wrds|[\w-]*backtest[\w-]*)/\S*|analyze_\w*)\.py')
KILIAN = re.compile(r'<cited[^>]*author="user"[^>]*>(.*?)</cited>|<message[^>]*from="human"[^>]*>(.*?)</message>', re.S)

INSTR = (
    'You are an independent reviewer of an approach, before it is built. Kilian, who owns this forecasting project, wants every '
    'study, forecast or model method, and check judged on how it reaches its answer, in general: "I want the reviewer to '
    'critique your approach in building studies or forecasting in general", "BE GENERAL". The failure he hates ("the exact '
    'approach i hate and which is detrimental to forecasting") is building around a symptom instead of what decides the outcome. '
    'One case of it, only an example and not a pattern to hunt for: dates with no year were read with a day window, 180 days '
    'and then 90 after a test failed, when what decides which year a sentence means is its tense.\n'
    'Before you read the design, write one line: from the Ask and Kilian\'s words alone, what decides the outcome. Then work '
    'through these for THIS design, in your own terms:\n'
    '0. What he approved for THIS work. Find it in what he wrote and chose (below), never in the design\'s own account of it: '
    'Grep the two files named there for the subject of the work, in the words he would use. His message means what it says '
    'together with the post or card it answers ("yes, as suggested" says nothing alone), so read both and decide which post he '
    'answered. Then compare feature by feature with the design (for a build, with the code): which quantity, which formula, '
    'which names, which dates, what is left out or added. A difference he was not asked about is a problem, whatever its merits: '
    'quote what he approved and say what is built instead. No problem: a detail his approval leaves open; a difference he '
    'himself later asked for or accepted; a fix that restores what he approved; work that rests on no approval and says so in '
    'a line (a bug found, a standing instruction, the coordinator\'s ask).\n'
    '   Read the code to be changed too. A credit to Kilian for the very behaviour this change alters points to an approval to '
    'read; a credit for anything else in the file is none of this review\'s business. A code comment, a commit, a note and the '
    'design are written by sessions: they only point to what to read and never show that the work matches, since a misreading '
    'gets repeated in them.\n'
    '   When the design rests on his approval, or such a credit governs the changed behaviour, and what he wrote and chose does '
    'not show that approval with the post it answers (an order complete in itself needs no post), that is a problem with one fix: '
    'the session finds that thread and reads it with its chat-reading tools, which puts it into the file below, and quotes it. '
    'Never say that he did not approve it: the saved copy has holes. When the design says where the session looked and that the '
    'post was not found, the missing post alone is no problem: judge by his own words and the posts that are shown. If those '
    'leave the difference open and the session-written accounts conflict, name the conflict and say the choice is his, on a '
    'card, before the behaviour changes.\n'
    '1. Outcome: what must it get right, on which cases, including cases nobody has tried yet?\n'
    '2. What decides it: what actually determines the right answer in the world (the mechanism, the cause, the information a '
    'careful expert would use)? Work this out yourself before you read the design\'s answer, then compare. A proxy (a cutoff, a '
    'window, a round share, a fixed weight, a pattern for one phrasing, a list of known cases, a ratio held from one period) '
    'used where the deciding information is available or could be got is a problem.\n'
    '3. Where each number comes from: every threshold, window, weight, share, multiple, horizon or tolerance. It must come from '
    'the mechanism, a source, a fit across many periods or cases tested on held-out ones, a sweep whose every value is sized, or '
    'Kilian. A number set or moved until a failing case passes, picked because it looks reasonable, or sized on the case that '
    'started the work is a problem.\n'
    '4. Generality: does it fix the class or only the incident (one name, one phrasing, one date, one test)? Name a plausible '
    'case it would get wrong. Exceptions added to an earlier rule are a sign the earlier rule was the wrong model: ask that.\n'
    '5. Evidence. A study: can the data answer the question; look-ahead and survivorship; held-out or out-of-sample test; the '
    'baseline it beats; like statistics compared; enough cases for the claim; how many variants were tried before the best was '
    'kept; prior findings (the study findings file named below) used, and nothing already tested and lost re-tried without new '
    'data. A forecast or model method: built from the real economic drivers (customers, end markets, orders, capacity, prices, '
    'contracts), never extrapolated, carried forward, back-solved to a figure or proxied by peers. A check: does it read what '
    'decides a breach, or a surface pattern that will both miss breaches and refuse legitimate work?\n'
    '6. Simplest correct: is there a more direct approach that is right for the right reason? Name it.\n'
    'Do not raise wording, style, naming, code quality, or risks that do not change the answer, and do not ask for more process. '
    'A method Kilian himself chose (as 0 shows it) is not a problem; at most '
    'note a risk in one line. A mechanical change (a crash, an import, a path, a rename, plumbing) with no method choice in it '
    'is sound. A design too vague to tell what decides the outcome or where a number comes from is a problem: say what is '
    'missing. You may Read or Grep the code, data or record the design names to test a claim it makes; do not trust its claims.\n'
    'Rework is for a problem that gives a wrong answer on cases that plausibly occur in this project\'s use: the wrong model '
    'of what decides the outcome, a number with no source or tuned to a case, a fix of the incident and not the class, or '
    'evidence that cannot carry the claim. A refinement of an approach that is already right (a rarer edge case, a nicer '
    'statistic, more cases) is not rework: list it under "Notes (not blocking):" and still pass the design. Do not hold a '
    'design to perfection; sound work must not be stopped.\n'
    'Report each problem as "- <quote from the design>: <why it fails, with a case it gets wrong>; better: <the approach that '
    'follows what decides the outcome>". End with exactly one line: "Approach verdict: sound" if there are no problems, else '
    '"Approach verdict: rework".')
BUILD = (
    'BUILD REVIEW. The design under === PASSED DESIGN === was reviewed sound earlier in this session; the files under === THE '
    'CHANGES === are what was actually written, and === SINCE THE DESIGN REVIEW === lists every failed run, study result and '
    'message from Kilian after it. Judge: does the code do what the design says, number by number (a number the design sourced '
    'that the code hard-codes or changes is a problem)? Did anything in the code move after a failure, a result or a message in '
    'a way that bends the method to that case (a moved number, an added exception, a widened or narrowed pattern, a '
    'special-cased input) instead of following what decides the outcome? A real bug fixed in carrying out the design, or a '
    'change Kilian\'s message sets, is sound. If the failures show the approach itself is wrong, that is rework: a new design.')
REREVIEW = (
    'RE-REVIEW. The earlier design and your earlier report are below. Check that each earlier problem is solved by a change of '
    'approach, not by rewording the design around it. Raise a new problem only in what changed.')
DESIGN_HELP = ('the design states: Ask (Kilian\'s words and the words of the post or card he answered, read from the chat; or, in one '
               'line, that the work rests on no approval of his: a bug found, a standing instruction, the coordinator\'s ask), Outcome (what it must get right), What decides it (the mechanism, '
               'and how you know), Method (how the build reads that), Numbers (every threshold, window, share or weight and '
               'where it comes from), Cases (the cases it was tried on beyond the one that started the work) and Files (each '
               'file it will write, by file name)')


def norm(t): return re.sub(r'\s+', ' ', t or '').strip()


def key(text): return hashlib.sha256(norm(text).encode()).hexdigest()[:12]


# ---- which files are guarded ----
# a file-like word in a command; never one that starts right after a word character or a backslash (2026-12-21: "\ntest_x.py"
# inside a Python string was read as a file "ntest_x.py")
CAND = re.compile(r'(?<![\w\\./~-])[\w./~-]*\w\.(?:py|json|sh)\b')


def _abs(p, cwd=''):
    p = os.path.expanduser(str(p or ''))
    if p and not p.startswith('/') and cwd: p = os.path.join(cwd, p)
    p = os.path.normpath(p) if p else ''
    return re.sub(r'^/mnt/attach/project-files(?=/|$)', '/mnt/project-files', p)  # one folder, two names: a review under the other never counted (2026-12-22)


def real(p, cwd=''):
    """The file a path reaches, through any link on the way."""
    p = _abs(p, cwd)
    return p if not p.startswith('/') or PROJECT.match(p) else _abs(os.path.realpath(p))


def guarded(p, cwd=''): return protected(real(p, cwd))


def protected(p):
    """Is the file at exactly this path study, method or check code?"""
    name = os.path.basename(p)
    if not name or name.startswith('test_') or name in ('testenv.py', 'conftest.py'): return False
    if p.endswith('/valuation/data/method_factors.json'): return True
    if PROJECT.match(p) and '/runs/' not in p and re.search(r'/data/[\w.-]*(?:settings|threshold|factor|param|config|window)[\w.-]*\.json$', p):
        return True
    if name.endswith('.sh') and PROJECT.match(p) and '/runs/' not in p: return True
    if not name.endswith('.py'): return False
    if re.search(r'/thread-guard[^/]*/hooks/', p): return True
    if name.startswith('analyze_') or STUDY_DIR.search(p): return True
    if PROJECT.match(p): return '/runs/' not in p
    return False


def held(p):
    """Does git hold this file in its folder's repository, in its index or its last commit? Not known: yes."""
    import subprocess
    g = lambda *a: subprocess.run(['git', '-c', 'safe.directory=*', '-C', os.path.dirname(p), *a], capture_output=True, text=True, timeout=10)
    try:
        r = g('ls-files', '--error-unmatch', '--', p)
        if not (r.returncode == 1 and 'did not match any file' in r.stderr): return True
        r = g('ls-tree', 'HEAD', '--', os.path.basename(p))  # a save that could not refresh the index still committed it
        return r.returncode != 0 or bool(r.stdout.strip())
    except Exception: return True


def targets(tool, inp, cwd=''):
    """Guarded files this call writes. Taking away a file git never held builds nothing (2026-12-22: a scratch script could not be removed)."""
    out = written(tool, inp, cwd)
    cmd = str(inp.get('command') or '')
    if not out or tool != 'Bash' or not re.search(r'\b(?:rm|mv)\s', cmd): return out
    loose = [p for p in out if os.path.exists(p) and not held(p)]
    if not loose: return out
    kept = written(tool, dict(inp, command=re.sub(r'(^|[;&|(\n]\s*)(rm|mv)(?=\s)', lambda m: m[1] + {'rm': ':', 'mv': 'cp'}[m[2]], cmd)), cwd)
    return [p for p in out if p not in loose or p in kept]


def written(tool, inp, cwd=''):
    if tool in WRITERS:
        p = inp.get('file_path') or inp.get('notebook_path') or ''
        return [real(p, cwd)] if guarded(p, cwd) else []
    if tool != 'Bash': return []
    cmd = str(inp.get('command') or '')
    out = []
    bases, cur = [cwd], cwd  # a relative name after a cd: each cd target joined to the folder before it, quotes stripped
    for d in re.findall(r'(?:^|[;&|(\n]|\s)cd\s+([^\s;&|)]+)', cmd):
        d = os.path.expanduser(d.strip('\'"'))
        cur = os.path.normpath(d if d.startswith('/') else os.path.join(cur or '/', d)); bases.append(cur)
    links = [w for w in re.findall(r'[\w./~-]+', cmd) if any(real(w, b) != _abs(w, b) for b in bases)]  # a link may have any name
    named = [m[0] for m in CAND.finditer(cmd) if '/' in m[0] or cmd[m.start() - 1:m.start()] not in ('$', '}')]  # $t.py is the tail of a name, no file t.py (2026-12-22)
    words = dict.fromkeys(named + links + re.findall(r'[})]/([\w-]+\.(?:py|json|sh))\b', cmd))  # f'{folder}/name.py', $(pwd)/name.py: the folder may be any of those here
    for name in dict.fromkeys(os.path.basename(real(w, b)) for w in words for b in bases):
        may = list(dict.fromkeys(real(w, b) for w in words for b in bases if os.path.basename(real(w, b)) == name and guarded(w, b)))
        # where the reader says the write lands decides, asked again until no further place is written; a name in a folder it does not
        # know may be any of those typed here
        at = []
        while True:
            same = lambda p: os.path.basename(_abs(p)) == name and protected(_abs(p)) and _abs(p) not in at if str(p).startswith('/') else os.path.basename(str(p)) == name and bool(may)
            try: got = shell_writes.writes_to(cmd, same, needles=(name,), probes=tuple(p for p in may if p not in at), cwd=cwd, by_name=True)
            except Exception: break
            new = [p for p in dict.fromkeys(_abs(p) for p in got if p.startswith('/')) if p not in at] if got and got is not True else []
            at += new
            if new: continue
            if got: at += [a for a in [a for a in may if os.path.exists(a)] or may if a not in at]
            break
        out += [a for a in at if a not in out]
    while True:  # names the text never holds: a loop or a variable makes them (for t in combine; do sed -i ... valuation/$t.py), so ask where the writes land
        try: got = shell_writes.writes_to(cmd, lambda p: str(p).startswith('/') and protected(_abs(p)) and _abs(p) not in out, cwd=cwd)
        except Exception: break
        new = [p for p in dict.fromkeys(_abs(p) for p in got if p.startswith('/')) if p not in out] if got and got is not True else []
        if not new: break
        out += new
    return out


# ---- the session record ----
def main_log(path):
    if not path: return ''
    m = path.split('/subagents/')[0]
    return m if m.endswith('.jsonl') else m + '.jsonl'


def _lines(path):
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                try: yield json.loads(line)
                except ValueError: continue
    except OSError: return


def _flat(c):
    if isinstance(c, list): return ' '.join(str(x.get('text') or '') if isinstance(x, dict) else str(x) for x in c)
    return str(c or '')


def _unjson(content):
    try: d = json.loads(content)
    except (ValueError, TypeError): return content
    out = []
    def walk(x):
        if isinstance(x, str): out.append(x)
        elif isinstance(x, dict):
            for k, v in x.items():
                if k != 'prompt': walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    walk(d)
    return '\n'.join(out) if out else content


def brief_of(inp):
    """The reviewer's whole brief, only from the guarded brief folder ('' when the prompt names none there)."""
    m = BRIEF_LINE.search(str(inp.get('prompt') or ''))
    if not m: return ''
    p = os.path.realpath(m.group(1))
    if not p.startswith(os.path.realpath(BRIEF_DIR) + os.sep): return ''
    try: return open(p, encoding='utf-8').read()
    except OSError: return ''


def qualified(inp):
    """Why this Agent call cannot count ('' = it can)."""
    st = str(inp.get('subagent_type') or '')
    if st == 'fork': return 'a fork shares the session\'s context, so it is not independent'
    if not (st.endswith(AGENT) or (st in ('general-purpose', '') and str(inp.get('model') or '') == 'sonnet')):
        return 'it was not the approach reviewer (subagent_type "thread-guard:approach-reviewer")'
    b = brief_of(inp)
    own = built_by.genuine(b, BRIEF_DIR, '')
    if not b: return 'its prompt does not name a brief built by approach_gate.py'
    if not own and norm(INSTR) not in norm(b): return 'its brief is not the standard brief'
    m = KEY_LINE.search(str(inp.get('prompt') or ''))
    if not m or f'Approach key: {m.group(1)}' not in b: return 'its key does not match its brief'
    return ''


# What each call wrote is worked out once and kept beside the record, where no session may write (2026-12-23, META: a long record took more than the
# hook's time to read again at every commit, and each command not reached in time counted as an edit of any file it named).
class Wrote:
    """The guarded files each call of this record wrote, by its id. Answers of another version of the reader do not count."""
    def __init__(self, log):
        self.path, self.got, self.first, self.over = os.path.splitext(log)[0] + '.writes', {}, True, False
        h = hashlib.sha256()
        for f in (__file__, shell_writes.__file__):
            with open(f, 'rb') as fh: h.update(fh.read())
        self.code = h.hexdigest()[:16]
        for d in _lines(self.path):
            if isinstance(d, dict) and d.get('code') == self.code: self.got[d.get('id')] = d

    def save(self, uid, files, **more):
        self.got[uid] = d = dict(id=uid, code=self.code, files=files, **more)
        try:
            with open(self.path, 'a', encoding='utf-8') as f: f.write(json.dumps(d) + '\n')
        except OSError: pass  # it is worked out again next time

    def files(self, uid, tool, inp):
        """The files, or None: the hook's time ran out before this call could be worked out."""
        d = self.got.get(uid) or {}
        if 'files' in d and d['files'] is not None: return d['files']
        if self.over: return None
        left = shell_writes.hook_time()
        first, self.first = self.first and (left is None or left > 0), False  # it had a real try: this call's own reading had not used the time up
        before = shell_writes.OUT_OF_TIME[0]
        out = targets(tool, inp)
        if shell_writes.OUT_OF_TIME[0] != before:
            self.over = True
            if not first: return None
            if not d.get('slow'): self.save(uid, None, slow=True); return None
            # twice the first one asked and still not done: the reader cannot do this one, so the names in it decide, as for any it cannot read
        self.save(uid, out)
        return out


_SEEN = {}


def events(log):
    """_events, walked once per state of the record: every file a commit holds asks for it."""
    try: st = (log, os.path.getsize(log), os.stat(log).st_mtime_ns)
    except OSError: return []
    if st not in _SEEN:
        _SEEN.clear(); _SEEN[st] = list(_events(log))
    return _SEEN[st]


def _events(log):
    """Walk the record: yields ('review', line, key, verdict, brief), ('edit', line, file), ('fail', line, command, output),
    ('result', line, command, output), ('kilian', line, text) and ('unread', line): a command the hook's time did not reach."""
    wrote = Wrote(log)
    sub = log[:-len('.jsonl')] + '/subagents'
    calls, cmds, writes = {}, {}, {}
    for n, d in enumerate(_lines(log), 1):
        c = (d.get('message') or {}).get('content')
        if d.get('type') == 'user' and isinstance(c, str):
            said = [a or b for a, b in KILIAN.findall(c)]
            if said: yield ('kilian', n, '\n'.join(x.strip() for x in said))
            continue
        for b in c if isinstance(c, list) else []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use':
                inp = b.get('input') or {}
                if b.get('name') in ('Agent', 'Task') and KEY_LINE.search(str(inp.get('prompt') or '')): calls[b.get('id')] = inp
                elif b.get('name') == 'Bash': cmds[b.get('id')] = str(inp.get('command') or '')
                if b.get('name') in WRITERS + ('Bash',): writes[b.get('id')] = (b.get('name'), inp)
            elif b.get('type') == 'tool_result':
                uid = b.get('tool_use_id')
                content = _flat(b.get('content'))
                refused = re.match(r'\s*(?:PreToolUse:|refused by )', content)
                if uid in writes and not refused and not (b.get('is_error') and writes[uid][0] != 'Bash'):
                    got = wrote.files(uid, *writes[uid])
                    if got is None: yield ('unread', n)
                    for f in got or (): yield ('edit', n, f)
                if uid in cmds and b.get('is_error') and not refused:
                    yield ('fail', n, cmds[uid], content)
                elif uid in cmds and not refused and STUDY_RUN.search(cmds[uid]):
                    yield ('result', n, cmds[uid], content)
                if uid not in calls: continue
                inp = calls[uid]
                aid = re.search(r'agentId\W+(\w+)', content)
                content = _unjson(content)
                aid = aid or re.search(r'agentId\W+(\w+)', content)
                rep = content if VERDICT_LINE.search(content) else ''
                if aid:  # the reviewer's own log holds its final text whole
                    parts = []
                    for s in _lines(os.path.join(sub, f'agent-{aid.group(1)}.jsonl')):
                        if s.get('type') != 'assistant': continue
                        for x in (s.get('message') or {}).get('content') or []:
                            if isinstance(x, dict) and x.get('type') == 'text': parts.append(x.get('text') or '')
                            elif isinstance(x, dict) and x.get('type') == 'tool_use':
                                parts += [v for v in (x.get('input') or {}).values() if isinstance(v, str)]
                    own = '\n'.join(p for p in parts if VERDICT_LINE.search(p))
                    if own: rep = own
                if not VERDICT_LINE.search(rep) or qualified(inp): continue
                k = KEY_LINE.search(str(inp.get('prompt') or '')).group(1)
                yield ('review', n, k, VERDICT_LINE.findall(rep)[-1].lower(), brief_of(inp))


def _design_names(brief, f):
    """A design brief names file f (by its file name, as a word)."""
    m = re.search(r'=== DESIGN ===\n(.*?)\n=== END DESIGN ===', brief, re.S)
    text = m.group(1) if m else ''
    return bool(re.search(r'(?<![\w.])' + re.escape(os.path.basename(f)) + r'(?![\w])', text, re.I))


def _build_for(brief, f):
    return any(os.path.normpath(x.strip()) == os.path.normpath(f) for x in re.findall(r'^Build file: (.+)$', brief, re.M))


def state(log, f):
    """(reason or '', design brief, last sound review line, last edit line, events since the design) for file f.
    reason: 'none' (no sound design names f), 'rework' (the last design review of f said rework, no re-review since)."""
    evs = list(events(log))
    design, dline, rline, reworked, edit = '', 0, 0, False, 0
    for e in evs:
        if e[0] == 'edit' and os.path.normpath(e[2]) == os.path.normpath(f): edit = e[1]
        if e[0] != 'review': continue
        is_design = 'Kind: design' in e[4] and _design_names(e[4], f)
        if not (is_design or _build_for(e[4], f)): continue
        if e[3] == 'rework':
            reworked = reworked or is_design
            continue
        if is_design and reworked and '=== EARLIER REPORT ===' not in e[4]: continue
        if is_design: design, dline, reworked = e[4], e[1], False
        rline = e[1]
    if reworked: return 'rework', design, rline, edit, []
    if not design: return 'none', '', 0, edit, []
    stem = os.path.splitext(os.path.basename(f))[0]
    since = [e for e in evs if e[1] > dline and (e[0] in ('kilian', 'fail') or (e[0] == 'result' and re.search(
        r'(?<![\w])' + re.escape(stem) + r'(?![\w])', e[2])))]
    return '', design, rline, edit, since


def unread_since(log, line):
    """Is there a command after this record line that the hook's time did not reach?"""
    return any(e[0] == 'unread' and e[1] > line for e in events(log))


def thread_session(log):
    for d in _lines(log):
        c = (d.get('message') or {}).get('content')
        if d.get('type') == 'user' and isinstance(c, str) and '<wake' in c: return True
    return False


SESSION_ID = re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}')


def newest_log():
    """This session's record: the one named by its own id, else the newest one named by a session id. Other lists kept in the folder (Kilian's
    messages, his cards) are no record (2026-12-22: written in the same second, one was taken for it and a passed review read as none)."""
    own = os.path.join(LOG_DIR, re.sub(r'[^\w.-]', '_', os.environ.get('CLAUDE_CODE_SESSION_ID') or ' ') + '.jsonl')
    if os.path.exists(own): return own
    L = [p for p in glob.glob(os.path.join(LOG_DIR, '*.jsonl')) if SESSION_ID.fullmatch(os.path.basename(p)[:-len('.jsonl')])]
    return max(L, key=os.path.getmtime) if L else ''


# ---- briefs ----
def rules_text():
    try: lines = open(RULES_MD, encoding='utf-8').read().splitlines()
    except OSError: return '(RULES.md missing)'
    keep = [l for l in lines if re.match(r'(\d+)\. ', l) and int(re.match(r'(\d+)\.', l).group(1)) in RULE_NOS]
    return '\n'.join(keep)


def findings_topics():
    try: d = json.load(open(FINDINGS, encoding='utf-8'))
    except (OSError, ValueError): return ''
    t = d.get('topics') if isinstance(d, dict) else None
    names = list(t)[:80] if isinstance(t, dict) else [str(x.get('topic') or x.get('name') or '') for x in t or [] if isinstance(x, dict)][:80]
    return ', '.join(x for x in names if x)


# ---- what he wrote and chose ----
# Only what the server returned counts: the results of the chat-reading tools. A wake is in the record as the session copied it, so
# it only names his messages: main() asks for each to be read once, by its id, and the server's text is used. Nothing a session
# typed can stand in for his words (12-22 code review).
# "yes apply it to tech and software as suggested" was built as a yield (12-22) because nobody had the suggestion in front of them.
CHAT_READS = ('mcp__hearthbot__read_messages_by_id', 'mcp__hearthbot__read_thread', 'mcp__hearthbot__read_project_chat')
OWN_POSTS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message', 'mcp__hearthbot__request_decision', 'mcp__hearthbot__post_widget')
HIS_TAG = re.compile(r'<(cited|message)\b([^>]*)>(.*?)</\1>', re.S)
HERE_ = 'this thread'


def _card(d):
    ops = [f"- {o.get('label') or ''}: {o.get('consequence') or ''}" for o in d.get('options') or [] if isinstance(o, dict)]
    rec = d.get('recommended')
    if isinstance(rec, int) and 0 <= rec < len(ops): ops.append(f"Recommended: {d['options'][rec].get('label') or ''}. {d.get('reason') or ''}")
    return 'CARD: ' + str(d.get('question') or '') + '\n' + (f"{d['context']}\n" if d.get('context') else '') + '\n'.join(ops)


def _post(body):
    """The text of a post by Claude as he saw it; '' for a row that is no post (a checklist, a routing note)."""
    try: b = json.loads(body)
    except ValueError: return body
    if not isinstance(b, dict): return body
    if isinstance(b.get('decision'), dict): return _card(b['decision'])
    return '' if b.get('kind') in ('activity', 'status', 'thread_started', 'message_routed', 'error') else body


def his_ids(log):
    """(ids of his in the wakes, {id: his message as the server returned it}, ids the session asked the server for), in order."""
    import kilian_log
    wakes, got, asked = [], {}, set()
    for path in [log] + sorted(glob.glob(glob.escape(log[:-len('.jsonl')]) + '/subagents/*.jsonl')):
        use = {}
        for d in _lines(path):
            c = (d.get('message') or {}).get('content')
            if isinstance(c, str) and d.get('type') == 'user' and path == log: wakes += [r['id'] for r in _wake_rows(c) if r['id']]
            for b in c if isinstance(c, list) else []:
                if not isinstance(b, dict): continue
                if b.get('type') == 'tool_use' and b.get('name') in CHAT_READS: use[b.get('id')] = b.get('input') or {}
                if b.get('type') == 'tool_result' and b.get('tool_use_id') in use and not b.get('is_error'):
                    if not any('messages' in o for o in _answer(_flat(b.get('content')))): continue   # e.g. an answer too long to be shown here
                    asked |= {str(x) for x in use[b['tool_use_id']].get('message_ids') or []}
                    for m in kilian_log.parse(b.get('content')):   # a read can shorten a long body: the longest is the whole one
                        if m['author'] == 'user' and len(m['body']) > len((got.get(m['id']) or {}).get('body') or ''): got[m['id']] = m
    return list(dict.fromkeys(wakes)), got, asked


def unread(log):
    """His messages in the wakes that this session never read from the server. One it asked for and did not get back (he deleted
    it) is not asked for again, and is left out of the brief."""
    wakes, got, asked = his_ids(log)
    return [i for i in wakes if i not in got and i not in asked]


def _wake_rows(c):
    out = []
    for tag, at, body in HIS_TAG.findall(c):
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', at))
        if (a.get('author') != 'user') if tag == 'cited' else (a.get('from') != 'human'): continue
        out.append(dict(id=a.get('id') or '', at=a.get('sent-at') or a.get('at') or '', who='him', text=html.unescape(body).strip(), away=tag == 'cited'))
    return out


def chat_rows(log):
    """[run]: each run is {thread, rows (oldest first, with no message missing between two of them), start (the thread's first message
    is in it)}; a row is {id, at, who: him/claude/tap, text}. From the server's answers in this session's record and its
    subagents', and from the wakes with this session's own posts."""
    import kilian_log
    _, got, asked = his_ids(log)
    pages, here = [], []
    for path in [log] + sorted(glob.glob(glob.escape(log[:-len('.jsonl')]) + '/subagents/*.jsonl')):
        use = {}
        for d in _lines(path):
            c = (d.get('message') or {}).get('content')
            if d.get('type') == 'user' and isinstance(c, str) and path == log:
                for r in _wake_rows(c):
                    if r['id'] in got: here.append(dict(r, text=got[r['id']]['body'], at=str(got[r['id']].get('created_at') or r['at'])))
                    elif r['id'] not in asked: here.append(dict(r, copied=True))
                continue
            for b in c if isinstance(c, list) else []:
                if not isinstance(b, dict): continue
                if b.get('type') == 'tool_use': use[b.get('id')] = b
                if b.get('type') != 'tool_result' or b.get('is_error') or b.get('tool_use_id') not in use: continue
                u = use[b['tool_use_id']]
                name, inp = u.get('name'), u.get('input') if isinstance(u.get('input'), dict) else {}
                txt = _flat(b.get('content'))
                if name in OWN_POSTS and path == log and not re.match(r'\s*(?:PreToolUse:|refused by )', txt):
                    t = _card(inp) if name.endswith('request_decision') else str(inp.get('text') or '') or json.dumps(inp, ensure_ascii=False)
                    here.append(dict(id=(re.findall(r'cmsg_\w+', txt) or [''])[0], at=str(d.get('timestamp') or ''), who='claude', text=t))
                if name not in CHAT_READS: continue
                rows = []
                for m in kilian_log.parse(b.get('content')):
                    row = dict(id=m['id'], at=str(m.get('created_at') or ''), who='him' if m['author'] == 'user' else 'claude',
                               text=m['body'] if m['author'] == 'user' else _post(m['body']), thread=m.get('thread_id') or '')
                    try: j = json.loads(m['body']) if m['author'] == 'agent' else None
                    except ValueError: j = None
                    if isinstance(j, dict) and j.get('kind') == 'activity' and j.get('tool') == 'decide' and j.get('chosen_by'):
                        row.update(who='tap', card=str(j.get('decision_id') or ''), pick=j.get('option_index'))
                    if isinstance(j, dict) and isinstance(j.get('decision'), dict): row['labels'] = [str(o.get('label') or '') for o in j['decision'].get('options') or [] if isinstance(o, dict)]
                    rows.append(row)
                if name == CHAT_READS[0]:   # single messages: nothing shows what stood before them
                    pages += [dict(thread=r['thread'], rows=[r], start=False, cur='', nxt='', ) for r in rows]; continue
                top = next((o for o in _answer(txt) if 'messages' in o), {})
                cur, nxt = str(inp.get('cursor') or ''), str(top.get('cursor') or top.get('next_cursor') or '')
                down = name.endswith('read_thread') and inp.get('order') != 'oldest_first'
                start = top.get('has_more') is False if down else name.endswith('read_thread') and not cur
                th = str(top.get('thread_id') or inp.get('thread_id') or '') if name.endswith('read_thread') else 'the project chat'
                if rows: pages.append(dict(thread=th, rows=rows, start=start, cur=cur, nxt=nxt))
    # pages of one thread that follow on from each other, or share a message, are one run
    runs = []
    for g in pages:
        ids = {r['id'] for r in g['rows']}
        join = [x for x in runs if x['thread'] == g['thread'] and (ids & set(x['rows']) or g['cur'] and g['cur'] in x['nxt'] or g['nxt'] and g['nxt'] in x['cur'])]
        new = dict(thread=g['thread'], rows={r['id']: r for r in g['rows']}, start=g['start'], cur={g['cur']} - {''}, nxt={g['nxt']} - {''})
        for x in join:
            runs.remove(x)
            new['rows'] = {**x['rows'], **new['rows'], **{i: q for i, q in x['rows'].items() if i in new['rows'] and len(q['text']) > len(new['rows'][i]['text'])}}
            new['start'] |= x['start']; new['cur'] |= x['cur']; new['nxt'] |= x['nxt']
        runs.append(new)
    out = [dict(thread=x['thread'], start=x['start'], rows=sorted(x['rows'].values(), key=lambda r: r['at'])) for x in runs]
    out.append(dict(thread=HERE_, start=False, rows=[r for r in here if not r.get('away')]))
    return out + [dict(thread='another chat', start=False, rows=[r]) for r in here if r.get('away')]


def _answer(t):
    import server_traffic
    return [o for o in server_traffic._objs(t) if isinstance(o, dict)]


def _plain(t):
    """Letters and digits only, link addresses dropped: a line he quotes comes back without its formatting."""
    return re.sub(r'[\W_]+', '', re.sub(r'\]\([^)]*\)', '', html.unescape(t or ''))).lower()


def quotes(body):
    """The lines he quoted, one per block of > lines."""
    return [q for q in (_plain(re.sub(r'^\s*>', '', m, flags=re.M)) for m in re.findall(r'(?:^[ \t]*>.*\n?)+', body, re.M)) if q]


def answered(log):
    """(the text of the file: every message and tap of his the server delivered here, each with what it can be answering;
    the lines of his taps)."""
    rows = pairs(log)[0]
    return '\n\n'.join(r['text'] for r in rows), [r['text'] for r in rows if r['tap']]


# What he answered, with the question it answered, for every later session (12-22: a card asked what he had settled twice; his own
# words alone, "yes" or "ehh idc", are found by no search for the subject). One file per message, tap or card, named by its id and
# written only from the server's answers and this session's own posts. A place to look, never proof of a pick (decision_proof.py).
ANSWERS = os.environ.get('HIS_ANSWERS') or (os.path.join(LOG_DIR, 'his_answers') if 'THREAD_GUARD_LOG_DIR' in os.environ
                                            else '/mnt/project-files/thread-guard/his_answers')


def _saved(name):
    try:
        with open(os.path.join(ANSWERS, name), encoding='utf-8') as f: return f.read()
    except OSError: return ''


def _keep(name, text):
    """Swapped in whole, and only when it says more than what is saved: a later read can have less of what stood before."""
    if len(text) <= len(_saved(name)): return
    os.makedirs(ANSWERS, exist_ok=True)
    p = os.path.join(ANSWERS, f'.{name}.{os.getpid()}')
    with open(p, 'w', encoding='utf-8') as f: f.write(text)
    os.replace(p, os.path.join(ANSWERS, name))


def save_answered(log):
    rows, cards = pairs(log)
    for c in cards:
        if c['id']: _keep(f"card-{c['id']}.txt", f"[{c['at'][:16]}] {c['text'].strip()}\n" + (f"OPTIONS IN ORDER: {json.dumps(c['labels'], ensure_ascii=False)}\n" if c.get('labels') else ''))
    for r in rows:
        if r['id'] and not r['copied']: _keep(r['id'] + '.txt', r['text'] + '\n')


def unpaired(log, since):
    """[(thread, why)] this session read that hold an answer of his, given since the run's start mark, whose question is not known
    yet: read the next older page. An older message met on the way never asks for more: the oldest one on a page is always open."""
    return sorted({(r['thread'], r['open']) for r in pairs(log)[0] if r['open'] and r['at'][:19] >= since[:19] and r['thread'].startswith(('cmsg_', 'the project'))})


def pairs(log):
    """([{id, at, text, tap, copied, thread, open}] of his messages and taps, oldest first; the cards read or posted here). open: why
    what he answered is not known yet, '' when it is: the post with the line he quoted, or everything since his previous message."""
    runs = chat_rows(log)
    posts = [(x['thread'], r) for x in runs for r in x['rows'] if r['who'] == 'claude' and r['text']]
    cards = {r['id']: r for _, r in sorted(posts, key=lambda v: 'labels' in v[1])}   # the server's copy of a card over this session's own
    show = lambda r: f"  [{r['at'][:16]}] CLAUDE: {r['text'].strip()}"
    best, taps = {}, {}
    row = lambda r, x, text, why, tap=False: dict(id=r['id'], at=r['at'], text=text, tap=tap, copied=bool(r.get('copied')), thread=x['thread'], open=why)
    for x in runs:
        for i, r in enumerate(x['rows']):
            if r['who'] == 'tap':
                c = cards.get(r['card'])
                ls, k = (c or {}).get('labels') or [], r['pick']
                got = f'"{ls[k]}"' if isinstance(k, int) and 0 <= k < len(ls) else f'option {k + 1}' if isinstance(k, int) else 'an option'
                kept = '' if c or not re.fullmatch(r'cmsg_\w+', r['card']) else _saved(f"card-{r['card']}.txt").strip()
                if kept and isinstance(k, int):
                    names = re.findall(r'^OPTIONS IN ORDER: (\[.*\])$', kept, re.M)
                    names = json.loads(names[-1]) if names else []
                    if 0 <= k < len(names): got = f'"{names[k]}"'
                line = f"[{r['at'][:16]}] HE CHOSE {got} on " + (c['text'].strip() if c else kept or 'a card this session has not read')
                taps[r['id']] = row(r, x, line, '' if c or kept else 'the card he picked on', True); continue
            if r['who'] != 'him': continue
            j = i
            while j and (x['rows'][j - 1]['who'] == 'him' or not x['rows'][j - 1]['text'] and x['rows'][j - 1]['who'] != 'tap'): j -= 1   # several in a row
            k = j
            while k and x['rows'][k - 1]['who'] != 'him': k -= 1
            since = [p for p in x['rows'][k:j] if p['who'] == 'claude' and p['text']]
            whole = (k > 0 or x['start']) and x['thread'] != HERE_   # there only this session's own posts are known
            t = [f"[{r['at'][:16]}] HE WROTE ({x['thread']}): {re.sub(r'<!--.*?-->', '', r['text']).strip()}" + ('\n  (NOT PROOF: the session\'s own copy; the server\'s text has not been read)' if r.get('copied') else '')]
            found = False
            for q in quotes(r['text']):
                hit = sorted(((th == x['thread'], p['at'], p['id'], p) for th, p in posts if q in _plain(p['text']) and p['at'] <= r['at']), key=lambda v: v[:3])[-1:]   # this thread first, then the latest
                found = found or bool(hit)
                t += ['  The post that holds the line he quoted:', show(hit[0][3])] if hit else ['  The post that holds a line he quoted has not been read.']
            if since: t += ['  Posts there since his previous message, oldest first:'] + [show(p) for p in since]
            if not whole: t.append('  (what came before that has not been read)')
            # a chat read and a wake can both hold the message, with other posts before it: neither may push the other out
            k2 = (r['id'] or t[0], x['thread'] in (HERE_, 'another chat'))
            old, had = best.get(k2), {p['text'] for p in since}
            if not old or len(had) > len(old[2]): best[k2] = (r['at'], row(r, x, '\n'.join(t), '' if whole or found else 'what he was answering'), had)
    rows = [v[1] for (i, wake), v in best.items() if not (wake and (i, False) in best and v[2] <= best[(i, False)][2])]
    return (sorted(rows + list(taps.values()), key=lambda v: (v['at'], v['text'])),
            [c for c in cards.values() if 'labels' in c or c['text'].startswith('CARD: ')])


def kilian_said(log):
    """What he wrote and chose, for a brief: this session's words of his whole, his newest in every chat, his taps, and the two
    files that hold all of it."""
    _, got, asked = his_ids(log)
    said = []
    for d in _lines(log):
        c = (d.get('message') or {}).get('content')
        for r in _wake_rows(c) if d.get('type') == 'user' and isinstance(c, str) else []:
            if r['id'] in got: said.append(got[r['id']]['body'])
            elif r['id'] not in asked: said.append('(the session\'s own copy, not proof) ' + r['text'])
    out = 'IN THIS THREAD (the messages delivered to the session, newest last):\n' + ('\n'.join('- ' + norm(re.sub(r'<!--.*?-->', '', x)) for x in dict.fromkeys(said)) or '(none in the record)')
    os.makedirs(BRIEF_DIR, exist_ok=True)
    try: text, taps = answered(log)
    except Exception as e: text, taps = '', [f'(his card answers could not be read: {e})']
    if taps: out += '\n\nHIS CARD ANSWERS, as the server returned them:\n' + '\n'.join(taps)
    if text:
        p = os.path.join(BRIEF_DIR, f'his-{hashlib.sha256(text.encode()).hexdigest()[:12]}.txt')
        with open(p, 'w', encoding='utf-8') as f: f.write(text + '\n')
        out += ('\n\nEVERY MESSAGE AND CARD ANSWER OF HIS THE SERVER DELIVERED TO THIS SESSION, each with the posts it can be answering '
                f'(the proof of what he answered; the gate wrote it from server answers only): {p}')
    try:
        import audit_gate
        sp = os.path.join(BRIEF_DIR, f'saved-{key(log)}.txt')
        new, n, gap = audit_gate.newest(path=sp)
        if n: out += (f'\n\nHIS NEWEST MESSAGES IN EVERY CHAT (times in UTC):\n{new}\nThe {n} messages of his that are saved, one a line, whole, '
                      f'without the posts they answer: {sp}\nThe saved copy is not complete: {gap}.')
    except Exception as e: out += f'\n\n(his saved messages could not be read: {e})'
    return out.replace('===', '==')


def _tail(rules=True):
    out = ''
    if rules: out += f'=== RULES ON HOW FORECASTS, STUDIES AND CHECKS ARE BUILT (valuation/RULES.md) ===\n{rules_text()}\n\n'
    ft = findings_topics()
    if ft: out += f'=== PRIOR STUDY TOPICS (details in {FINDINGS}) ===\n{ft}\n'
    return out


def brief(design, log, prior=None):
    k = key(design)
    p = f'Approach key: {k}\nKind: design\n\n{INSTR}\n\nSESSION RECORD (one JSON object per line): {log}\n\n'
    p += f'=== WHAT KILIAN WROTE AND CHOSE ===\n{kilian_said(log)}\n\n'
    if prior:
        p += f'{REREVIEW}\n\n=== EARLIER DESIGN ===\n{prior[0]}\n\n=== EARLIER REPORT ===\n{prior[1]}\n\n'
    p += f'=== DESIGN ===\n{design}\n=== END DESIGN ===\n\n' + _tail()
    return p


def _changes(f, cap=15000):
    """What was written to f: its diff against the last commit, or the whole file when git has none."""
    import subprocess
    d = os.path.dirname(f) or '.'
    try:
        out = subprocess.run(['git', '-c', 'safe.directory=*', '-C', d, 'diff', 'HEAD', '--', f], capture_output=True, text=True,
                             timeout=10).stdout
    except Exception:
        out = ''
    if not out.strip():
        try: out = '(new or untracked file, whole text)\n' + open(f, encoding='utf-8').read()
        except OSError: out = '(file not found)'
    return out if len(out) <= cap else out[:cap] + f'\n... ({len(out) - cap} more characters cut)'


def build_brief(files, log):
    files = [os.path.normpath(_abs(f, os.getcwd())) for f in files]
    designs, ev, seen = [], [], set()
    for f in files:
        why, design, _, _, since = state(log, f)
        if why: raise SystemExit(f'NOT BUILT: {os.path.basename(f)} has no passed design review ({why}); run approach_gate.py brief first.')
        d = re.search(r'=== DESIGN ===\n(.*?)\n=== END DESIGN ===', design, re.S)
        if d and d.group(1) not in designs: designs.append(d.group(1))
        for e in since:
            if e[1] in seen: continue
            seen.add(e[1])
            ev.append(f'Kilian wrote (record line {e[1]}):\n{norm(e[2])[:1500]}' if e[0] == 'kilian' else
                      f'A run {"failed" if e[0] == "fail" else "returned its result"} (record line {e[1]}): {norm(e[2])[:300]}\n{e[3][-2500:]}')
    body = '\n'.join(f'Build file: {f}' for f in files)
    k = key(body + '\n'.join(_changes(f) for f in files))
    p = f'Approach key: {k}\nKind: build\n{body}\n\n{INSTR}\n\n{BUILD}\n\nSESSION RECORD (one JSON object per line): {log}\n\n'
    p += f'=== WHAT KILIAN WROTE AND CHOSE ===\n{kilian_said(log)}\n\n'
    p += '=== PASSED DESIGN ===\n' + '\n\n'.join(designs) + '\n\n'
    p += '=== SINCE THE DESIGN REVIEW ===\n' + ('\n\n'.join(ev[-8:]) or '(nothing)') + '\n\n'
    p += suite_text(files)
    p += '=== THE CHANGES ===\n' + '\n\n'.join(f'--- {f}\n{_changes(f)}' for f in files) + '\n\n' + _tail(rules=False)
    return p


def suite_text(files):
    """For the plugin's own hooks: the suite's result on exactly this code, so the reviewer need not run it again (2026-12-22:
    three reviews in one evening re-ran it for 232, 137 and 22 s after the builder had). Run here when no result is saved."""
    dirs = {os.path.dirname(f) for f in files if re.search(r'/thread-guard[^/]*/hooks/[^/]+$', f)}
    if not dirs: return ''
    import run_tests
    out, known = [], True
    for d in sorted(dirs):
        r = run_tests.recorded(d)
        if not r or r['failed']: r = run_tests.run(here=d)[0]  # a failure can come from the parallel run: run again
        if not r.get('code'):
            out.append(f'{d}: a file changed while the tests ran, so there is no result for this code.'); known = False; continue
        out.append(f'{d}: all {r["files"]} test files were run on exactly this code (hash {r["code"][:12]}); '
                   + (f'FAILED: {", ".join(r["failed"])}' if r['failed'] else 'none failed') + '.')
    return ('=== TEST SUITE ===\n' + '\n'.join(out) + ('\nA script ran it, not the builder\'s word: do not run the suite again. '
            'Run or write a single test only to settle a claim it does not cover.\n\n' if known else
            '\nNobody has a result for this code: the suite still has to be run (python3 run_tests.py in that folder).\n\n'))


def save_says(files):
    """What the project save would refuse in these files, on the error stream, before a review is paid for (2026-12-22: two of one night's
    saves were refused after their review, and each fix needed another). Nothing is held: a companion file or a choice named in the message may settle it."""
    import subprocess
    root = '/mnt/project-files'
    P = [os.path.relpath(real(f), root) for f in files if real(f).startswith(root + '/')]
    if not P: return
    code = ("import json, sys; sys.path.insert(0, 'valuation'); import safe_commit as c; P = sys.argv[1:]\n"
            "print('\\x01' + json.dumps(c.own_choices_problems('x\\n\\nOwn choices: none', P) + c.commit(P, 'x', dry=True)['problems']))")
    try:  # both halves of the save's refusals: its command stops at the first one that has any
        r = subprocess.run([sys.executable, '-c', code] + P, cwd=root, capture_output=True, text=True, timeout=100)  # source: under the 120 s a command gets by default
        no = json.loads(r.stdout.rsplit('\x01', 1)[1])
    except Exception as e: no = [f'the trial save did not run ({type(e).__name__})']
    if no: sys.stderr.write('THE SAVE WOULD REFUSE THIS (fix it before the review, or settle it in the message or with the files it misses):\n- ' + '\n- '.join(map(str, no)) + '\n')


def save_brief(p):
    os.makedirs(BRIEF_DIR, exist_ok=True)
    k = KEY_LINE.search(p).group(1)
    path = os.path.join(BRIEF_DIR, f'{k}-{hashlib.sha256(p.encode()).hexdigest()[:8]}.txt')
    with open(path, 'w', encoding='utf-8') as fh: fh.write(p)
    built_by.record(__file__, p, BRIEF_DIR)
    return (f'Approach key: {k}\nApproach brief: {path}\nRead the brief file in full (one Read call) and carry it out exactly; '
            'it is your whole task.')


# ---- the hook ----
HEAD = ('APPROACH REVIEW FIRST (RULES 66; Kilian 2026-12-21: "I want the reviewer to critique your approach in building studies '
        'or forecasting in general", "BE GENERAL"): ')
HOW = ('Pass the short output unchanged as the prompt of an Agent call with subagent_type "thread-guard:approach-reviewer" '
       '(run_in_background is fine). Build once its report ends "Approach verdict: sound". On "Approach verdict: rework", change '
       'the approach itself, not the wording of the design, and re-review.')


COMMIT = re.compile(r'\bgit\b(?:\s+(?:-C\s+(\S+)|-c\s+\S+|--[\w-]+(?:=\S+)?))*\s+commit\b([^|;&\n]*)')
SAFE = re.compile(r'(?:safe_commit\.py|vgit\.sh\s+commit)\b([^|;&\n]*)')


def _staged(d, all_):
    """Files a commit in repo d would record (all_: commit -a, so staged plus unstaged). During a merge, a file whose committed
    content equals the incoming side's (MERGE_HEAD) came from the merge, not from this session, and is left out (12-21: a
    merge of main was refused for upstream check files the session never touched). Any git error keeps the file (fail closed)."""
    import subprocess
    g = lambda *a: subprocess.run(['git', '-c', 'safe.directory=*', '-C', d] + list(a), capture_output=True, text=True, timeout=10)
    try:
        r = g('diff', '--name-only', 'HEAD') if all_ else g('diff', '--name-only', '--cached')
        top = g('rev-parse', '--show-toplevel').stdout.strip()
        heads = [x for x in g('rev-parse', '-q', '--verify', 'MERGE_HEAD').stdout.split() if x]
        if heads and top:  # octopus merges keep every head in .git/MERGE_HEAD
            mh = g('rev-parse', '--git-path', 'MERGE_HEAD').stdout.strip()
            mh = mh if os.path.isabs(mh) else os.path.join(d, mh)
            try: heads = [x for x in open(mh).read().split() if x] or heads
            except OSError: pass
    except Exception:
        return []
    files = [x for x in r.stdout.split('\n') if x]
    if not (heads and top): return [os.path.join(top, x) for x in files]

    def blob(spec):
        try:
            o = g('rev-parse', '-q', '--verify', spec)
            return o.stdout.strip() if o.returncode == 0 else None
        except Exception:
            return 'error'

    out = []
    for x in files:
        try:
            if all_:
                p = os.path.join(top, x)
                mine = subprocess.run(['git', '-c', 'safe.directory=*', '-C', top, 'hash-object', '--', p], capture_output=True,
                                      text=True, timeout=10).stdout.strip() if os.path.exists(p) else None
            else:
                mine = blob(':' + x)
            theirs = [blob(f'{h}:{x}') for h in heads]
        except Exception:
            out.append(os.path.join(top, x)); continue
        if mine == 'error' or 'error' in theirs or not any(t == mine for t in theirs):
            out.append(os.path.join(top, x))  # the session's own change (or a deletion of a file the other side keeps)
    return out


def acts(cmd, cwd=''):
    """Guarded files a command commits, or study scripts it runs."""
    out = []
    for seg in re.split(r'\|\||&&|;|\||\n', cmd):
        m = COMMIT.search(seg)
        if m:
            d = _abs(m.group(1), cwd) if m.group(1) else (cwd or os.getcwd())
            out += _staged(d, bool(re.search(r'\s(?:-a|--all|-\w*a\w*)\b', m.group(2) or '')))
        m = SAFE.search(seg)
        if m:
            args = (m.group(1) or '').split(' -- ', 1)[-1]
            root = '/mnt/project-files'
            out += [_abs(x, root) if not x.startswith('/') else x for x in re.findall(CAND, args)]
        m = STUDY_RUN.search(seg)
        if m: out.append(_abs(m.group(0).split()[-1], cwd))
    return [f for f in dict.fromkeys(out) if guarded(f, cwd)]


def check(tool, inp, path, cwd='', uid=None):
    inp = inp if isinstance(inp, dict) else {}
    if tool in ('Agent', 'Task'):
        # a review call that can never count is told so before it runs (2026-12-22: one ran 57 s, and only the refused build said so)
        q = str(inp.get('prompt') or '')
        meant = str(inp.get('subagent_type') or '').endswith(AGENT) or BRIEF_LINE.search(q) and KEY_LINE.search(q)
        why = qualified(inp) if meant else ''
        return (HEAD + f'this review would not count: {why}. Build the brief with python3 {HERE}/approach_gate.py brief DESIGN.md '
                '(or build FILES). ' + HOW) if why else None
    before = shell_writes.OUT_OF_TIME[0]
    W = targets(tool, inp, cwd)
    if uid and tool in WRITERS + ('Bash',) and shell_writes.OUT_OF_TIME[0] == before and main_log(path): Wrote(main_log(path)).save(uid, W)
    A = acts(str(inp.get('command') or ''), cwd) if tool == 'Bash' else []
    if not W and not A: return None
    log = main_log(path)
    if not log or not thread_session(log): return None
    for f in W + [a for a in A if a not in W]:
        why, design, rline, edit, since = state(log, f)
        name = os.path.basename(f)
        if why == 'rework':
            return (HEAD + f'the last review of a design naming {name} said rework, and no re-review has passed since. Change '
                    f'the approach, then run python3 {HERE}/approach_gate.py brief NEW_DESIGN.md --prior OLD_DESIGN.md '
                    'OLD_REPORT.md (a fresh brief without the earlier report does not count after a rework), and ' + HOW[0].lower() + HOW[1:])
        if why == 'none':
            return (HEAD + f'{name} is study, method or check code, and no independent review in this session has passed a '
                    f'design that names it. Write the design to DESIGN.md ({DESIGN_HELP}), run python3 {HERE}/approach_gate.py '
                    'brief DESIGN.md, and ' + HOW[0].lower() + HOW[1:] + ' After a rework, add --prior OLD_DESIGN.md '
                    'OLD_REPORT.md.')
        if f in A and f not in W and edit <= rline and unread_since(log, rline):
            return (HEAD + f'there was no time to read every command run since the last review of {name}, so whether one of them changed it is not '
                    'known yet. What was read is kept: run the same command again, unchanged, and it goes on from there. No new review is needed for this.')
        if f in A and f not in W and edit > rline:
            act = 'commit' if f not in [_abs(m.group(0).split()[-1], cwd) for m in STUDY_RUN.finditer(str(inp.get('command')))] else 'run'
            files = ' '.join(x for x in A if state(log, x)[3] > state(log, x)[2]) or f
            return (HEAD + f'{name} changed after its last review, so before this {act} the reviewer checks the code against the '
                    'design and against what failed, returned or what Kilian wrote since. Run python3 '
                    f'{HERE}/approach_gate.py build {files}, then ' + HOW[0].lower() + HOW[1:] + ' Then run the same command again.')
    return None


def main(argv):
    if argv[:1] in (['brief'], ['build']) and len(argv) >= 2:
        l_ = argv[argv.index('--log') + 1] if '--log' in argv else newest_log()
        ids = unread(l_)
        if ids:
            print('NOT BUILT YET: the review compares the work with what Kilian wrote, as the server has it, and these messages of his '
                  'are here only as this session copied them. Read them with mcp__hearthbot__read_messages_by_id (full_bodies true, at '
                  'most 8 a call), then run this again. One the server no longer returns is left out by itself.\n' + json.dumps(ids)); return 1
    if argv[:1] == ['brief'] and len(argv) >= 2:
        a, prior, log = argv[1:], None, None
        if '--prior' in a:
            i = a.index('--prior'); prior = (open(a[i + 1], encoding='utf-8').read(), open(a[i + 2], encoding='utf-8').read()); a = a[:i] + a[i + 3:]
        if '--log' in a:
            i = a.index('--log'); log = a[i + 1]; a = a[:i] + a[i + 2:]
        full = '--full' in a; a = [x for x in a if x != '--full']
        design = open(a[0], encoding='utf-8').read()
        if not norm(design): print('NOT BUILT: the design is empty.'); return 1
        b = brief(design, log or newest_log(), prior)
        print(b if full else save_brief(b)); return 0
    if argv[:1] == ['build'] and len(argv) >= 2:
        a = argv[1:]
        log = newest_log()
        if '--log' in a:
            i = a.index('--log'); log = a[i + 1]; a = a[:i] + a[i + 2:]
        full = '--full' in a; a = [x for x in a if x != '--full']
        b = build_brief(a, log); print(b if full else save_brief(b), flush=True)
        save_says([_abs(f, os.getcwd()) for f in a]); return 0  # after the brief: a slow trial save never costs it
    if argv[:1] == ['unpaired']:
        if not re.match(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d', ''.join(argv[1:2])):
            print('usage: approach_gate.py unpaired SINCE, the UTC time this run reads from, as 2026-12-23T01:00:00'); return 2
        rows = unpaired(newest_log(), argv[1])
        print('\n'.join(f'{th}: read the next older page, {why} is not in what was read' for th, why in rows) or 'every answer read has its question'); return 0
    try: ev = json.load(sys.stdin)
    except ValueError: return 0
    if ev.get('hook_event_name') not in (None, 'PreToolUse'): return 0
    r = check(str(ev.get('tool_name') or ''), ev.get('tool_input') or {}, ev.get('transcript_path') or '', ev.get('cwd') or '', ev.get('tool_use_id'))
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))
    return 0


if __name__ == '__main__':
    try: sys.exit(main(sys.argv[1:]))
    except SystemExit: raise
    except Exception as e:  # fail open, as every check here does
        sys.stderr.write(f'approach_gate error: {e}\n')
