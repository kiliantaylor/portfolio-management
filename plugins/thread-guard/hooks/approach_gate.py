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
3. A REVIEW IS PAID FOR ONCE (Kilian 2026-12-23, on work changed after its reviews had started: "that has to be hard blocked"):
   - work under review cannot be written while the review runs, and after it only what the review raised, his own words, a crash, or an error
     an independent reader confirms opens it (`approach_gate.py change`), until it is saved; an addition waits;
   - `build` takes only code that a trial (`approach_gate.py try`) has run to its end; the first code review reads all of it and reports
     everything, a later one gets the earlier reports and what changed since;
   - an option put into a round, or rewritten, after a reading needs a cause; no reading starts on figures whose code is not reviewed;
   - `approach_gate.py fix` gives a small fix of existing code one review of design, code and trial together; `apply` puts it in place.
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
TEXTS = os.path.join(BRIEF_DIR, 'texts')   # each file's text as a review read it, by its hash
TRIALS = os.path.join(LOG_DIR, 'approach_trials.jsonl')
LATE = os.environ.get('APPROACH_LATE', '/mnt/project-files/thread-guard/late_changes.jsonl')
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
FIRST_READING = (
    'FIRST FULL READING. This is meant to be the one full reading of this code, and every problem you leave out costs the session another whole '
    'review. So be complete, not brief:\n'
    '1. List every step of the design, and for each say in a few words where the code does it, or that it does not. '
    'Write each as a line "Step N: ..."; bullets and plain numbers are for problems only, because the session answers those by number.\n'
    '2. Go through every function of the code and every hand-written input it reads, in order, and ask what it does on each kind of case the '
    'project has (a missing or partial tag, a sign change, a None, a company whose accounts are laid out another way, a label the reader will '
    'take as a finding).\n'
    '3. Then report every problem that meets the bar for rework, all of them in this one report, most harmful first. Do not stop at three or '
    'four, and do not hold any back for a later round. The bar itself is unchanged: no refinements, no wording.')
NEW_WORK = (
    'The last review of these files was sound and that text has been saved, so what changed in them since is new work: it needs no recorded '
    'reason, and being an addition is no problem in itself. Read it in full as new code, against the design and what came after it. What the '
    'earlier reports asked for and the saved code does is settled, unless a fact in the code, data or filings that you quote shows it wrong.')
CODE_AGAIN = (
    'CODE RE-REVIEW. Earlier reviewers read this same code against this same design. Their reports are under === EARLIER REPORTS ON THIS CODE '
    '===, oldest first; what was changed after the last of them is under === CHANGED SINCE THE LAST REVIEW ===, and why under === WHY IT WAS '
    'CHANGED ===.\n'
    '1. Go through each problem of the last report that said rework: solved or not, with the line that shows it, each written as '
    'a line "Earlier N: ..."; bullets are for the problems that stand now. One not solved is rework.\n'
    '2. Read what changed, and everything it touches, for new problems. A change that none of the reasons covers (an addition, a finer split, '
    'another method) is rework: say to take it out; it is new work for after this is saved. For his words, check the change is what he asked.\n'
    '3. What an earlier report asked for and the code now does is settled. Do not ask for the opposite. If you find that an earlier report was '
    'wrong, name it and quote the fact in the code, data or filings that shows it; without such a fact the earlier ruling stands. Where two '
    'earlier reports asked for opposite things, say which one holds and why, so that it is settled for good.\n'
    '4. A problem in code the earlier reviewers read and passed over is still rework when it gives a wrong figure or a false statement on a case '
    'that occurs. Then look through the rest of the code for others like it and report them all at once, in this report.')
SMALL_FIX = (
    'ONE REVIEW FOR A SMALL FIX. The design, the finished code (a scratch copy, not live yet) and its trial are all below, and this one review '
    'stands for both the design review and the code review. On a sound verdict exactly this text goes live; on rework nothing does.\n'
    '1. First decide whether this is a small fix: one fault corrected in code that already exists, with no new check, study or forecast method '
    'and no new input. If it is more than that, say "not a small fix", say why, and end with rework: it then takes the full way, design first.\n'
    '2. Judge the design as the questions above ask, from the outcome down.\n'
    '3. Read the code as printed, every line of the change and what it touches, against the design, and the trial\'s own output against what the '
    'design says it showed. Read the lines the fix leaves alone too: does the part being fixed do what it is there for, and what Kilian '
    'approved where he did?\n'
    '4. Report every problem that meets the bar for rework in this one report. The bar is unchanged.')
ERROR_ASK = (
    'ONE QUESTION. The work named below was reviewed, and the session now wants to change it for a reason no review raised. Kilian '
    '(2026-12-23), on work changed after its reviews had started: "uhh don\'t ever do that wtf", "that has to be hard blocked". Decide only '
    'this: would the reviewed work be WRONG, or refused by the project\'s own checks, if it were saved exactly as it is, without this change?\n'
    'YES needs a fact that you found or checked yourself and quote (a line of the code, a filing, the output of a check) and that makes a '
    'figure, a statement or an outcome of the work wrong as it stands.\n'
    'NO: an addition, a finer split, one more option, another method, a better source for a figure that is right, more detail, a risk that may '
    'never occur. Those are new work, for after this is saved. A thing the reviewed design named as its limit is NO.\n'
    'You may Read and Grep the work, the record and the data. Where several reasons are listed, every one must be a YES. Answer in a few lines, '
    'then exactly one line: "Approach verdict: sound" for YES (the change is needed), "Approach verdict: rework" for NO (it waits).')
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
    if tool == 'Bash' and trial_call(str(inp.get('command') or '')): return []  # what a trial writes goes to a throwaway layer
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
    if not own and norm(INSTR) not in norm(b) and norm(ERROR_ASK) not in norm(b): return 'its brief is not the standard brief'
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
                rep_parts = []
                if aid:  # the reviewer's own log holds its final text whole
                    parts = []
                    for s in _lines(os.path.join(sub, f'agent-{aid.group(1)}.jsonl')):
                        if s.get('type') != 'assistant': continue
                        for x in (s.get('message') or {}).get('content') or []:
                            if isinstance(x, dict) and x.get('type') == 'text': parts.append(x.get('text') or '')
                            elif isinstance(x, dict) and x.get('type') == 'tool_use':
                                parts += [v for v in (x.get('input') or {}).values() if isinstance(v, str)]
                    rep_parts = parts
                    own = '\n'.join(p for p in parts if VERDICT_LINE.search(p))
                    if own: rep = own
                if not VERDICT_LINE.search(rep) or qualified(inp): continue
                k = KEY_LINE.search(str(inp.get('prompt') or '')).group(1)
                yield ('review', n, k, VERDICT_LINE.findall(rep)[-1].lower(), brief_of(inp), next((x for x in reversed(rep_parts) if VERDICT_LINE.search(x)), rep))


def _design_names(brief, f):
    """A design brief names file f (by its file name, as a word)."""
    m = re.search(r'=== DESIGN ===\n(.*?)\n=== END DESIGN ===', brief, re.S)
    text = m.group(1) if m else ''
    return bool(re.search(r'(?<![\w.])' + re.escape(os.path.basename(f)) + r'(?![\w])', text, re.I))


def kind(brief):
    m = re.search(r'^Kind: (\w+)', brief, re.M)
    return m[1] if m else ''


def fix_files(brief):
    """{file: (hash of the reviewed text, hash of the live text it was compared with)} of a small-fix brief."""
    return {os.path.normpath(p): (a, b) for a, b, p in re.findall(r'^Fix file: (\w+) (\w+) (.+)$', brief.split('\n\n')[0], re.M)}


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
        if kind(e[4]) == 'fix':  # one review of design and code together; a rework of it touched nothing
            if e[3] == 'sound' and os.path.normpath(f) in fix_files(e[4]): design, dline, rline, reworked = e[4], e[1], e[1], False
            continue
        is_design = kind(e[4]) == 'design' and _design_names(e[4], f)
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


def brief(design, log, prior=None, path=''):
    k = key(design)
    p = f'Approach key: {k}\nKind: design\n' + (f'Design file: {path}\n' if path else '') + f'\n{INSTR}\n\nSESSION RECORD (one JSON object per line): {log}\n\n'
    p += f'=== WHAT KILIAN WROTE AND CHOSE ===\n{kilian_said(log)}\n\n'
    if prior:
        p += f'{REREVIEW}\n\n=== EARLIER DESIGN ===\n{prior[0]}\n\n=== EARLIER REPORT ===\n{prior[1]}\n\n'
    p += f'=== DESIGN ===\n{design}\n=== END DESIGN ===\n\n' + _tail()
    return p


def _changes(f):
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
    return out


def shown(out):
    """A result for the build brief: whole, or its end with the file that holds all of it."""
    if len(out) <= 2500: return out
    os.makedirs(TEXTS, exist_ok=True); p = os.path.join(TEXTS, 'result-' + _sha(out)[:16])
    with open(p, 'w', encoding='utf-8') as f: f.write(out)
    return f'(its last 2,500 characters; all {len(out):,} are in {p}: read them when this result can have moved the code)\n{out[-2500:]}'


def build_brief(files, log):
    files = [os.path.normpath(_abs(f, os.getcwd())) for f in files]
    designs, ev, seen, dline = [], [], set(), 0
    for f in files:
        why, design, _, _, since = state(log, f)
        if why: raise SystemExit(f'NOT BUILT: {os.path.basename(f)} has no passed design review ({why}); run approach_gate.py brief first.')
        dline = max([dline] + [e[1] for e in events(log) if e[0] == 'review' and e[4] == design])
        d = re.search(r'=== DESIGN ===\n(.*?)\n=== END DESIGN ===', design, re.S)
        if d and d.group(1) not in designs: designs.append(d.group(1))
        for e in since:
            if e[1] in seen: continue
            seen.add(e[1])
            ev.append(f'Kilian wrote (record line {e[1]}):\n{norm(e[2])[:1500]}' if e[0] == 'kilian' else
                      f'A run {"failed" if e[0] == "fail" else "returned its result"} (record line {e[1]}): {norm(e[2])[:300]}\n' + shown(e[3]))
    lack, still = unready(files, designs, log)
    if lack: raise SystemExit('NOT BUILT: finish the work before its review starts (Kilian 2026-12-23, on work changed after its reviews had started: "that has to be hard blocked").\n- ' + '\n- '.join(lack))
    body = '\n'.join(f'Build file: {f}' for f in files) + '\n' + '\n'.join(f'Build text: {keep_text(f)} {f}' for f in files)
    changes = '\n\n'.join(f'--- {f}\n{_changes(f)}' for f in files)
    k = key(body + changes)
    past = [e for e in events(log) if e[0] == 'review' and kind(e[4]) == 'build' and e[1] > dline and any(_build_for(e[4], f) for f in files)]
    before = [f for f in files if any(_build_for(e[4], f) for e in past)]
    new = [f for f in before for e in [last_review(log, f)] if e and e[3] == 'sound' and was_saved(log, e, f)]  # reviewed, saved, then worked on again
    again = len(new) < len(before)
    p = f'Approach key: {k}\nKind: build\n{body}\n\n{INSTR}\n\n{BUILD}\n\n{CODE_AGAIN if again else FIRST_READING}\n\nSESSION RECORD (one JSON object per line): {log}\n\n'
    p += f'=== WHAT KILIAN WROTE AND CHOSE ===\n{kilian_said(log)}\n\n'
    p += '=== PASSED DESIGN ===\n' + '\n\n'.join(designs) + '\n\n'
    if still: p += '=== LISTED IN THE DESIGN, NOT CHANGED ===\n' + ', '.join(still) + '\n\n'
    p += '=== SINCE THE DESIGN REVIEW ===\n' + ('\n\n'.join(ev) or '(nothing)') + '\n\n'
    p += suite_text(files)
    if new: p += f'=== NEW WORK SINCE THE LAST SAVE ===\n{", ".join(new)}\n{NEW_WORK}\n\n'
    if past:
        p += '=== EARLIER REPORTS ON THIS CODE ===\n' + '\n\n'.join(f'--- report {n}\n{e[5]}' for n, e in enumerate(past, 1)) + '\n\n'
    if again:
        p += '=== CHANGED SINCE THE LAST REVIEW ===\n' + since_last(files, past) + '\n\n'
        p += '=== WHY IT WAS CHANGED ===\n' + (reasons_text(log, files, past[-1][1]) or '(no reason was recorded)') + '\n\n'
    p += '=== THE CHANGES ===\n' + changes + '\n\n' + _tail(rules=False)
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


END = '=== END OF BRIEF ==='


def save_brief(p):
    os.makedirs(BRIEF_DIR, exist_ok=True)
    k = KEY_LINE.search(p).group(1)
    path = os.path.join(BRIEF_DIR, f'{k}-{hashlib.sha256(p.encode()).hexdigest()[:8]}.txt')
    p = p.rstrip('\n') + f'\n{END}\n'
    with open(path, 'w', encoding='utf-8') as fh: fh.write(p)
    built_by.record(__file__, p, BRIEF_DIR)
    return (f'Approach key: {k}\nApproach brief: {path}\nRead the brief file in full (one Read call; if that did not reach the line {END}, read '
            'on with offset until it does) and carry it out exactly; it is your whole task.')


# ---- a review is paid for once (Kilian 2026-12-23) ----
# "I changed the fix after reviews had started ... so reviews had to be repeated" / "that has to be hard blocked". Design, the two measured
# days and the cases: thread-guard/review_cost_1223/DESIGN.md in the project folder.
ORDER = 'Kilian 2026-12-23, on work changed after its reviews had started: "uhh don\'t ever do that wtf", "that has to be hard blocked"'
NO_METHOD = ('plugin.json', 'repeat_stamp.json')  # a version number and a stamp code writes: a merge of main moves them after a review
ROUND = re.compile(r'([\w./~-]*\bruns/(\d{4}-\d\d-\d\d)/([\w.-]+))/gate/(brief_(?:options|settle|pick_check\w*)\.md)')
TRY = re.compile(r'\s*(?:\w+=\S*\s+)*(?:\S*/)?python[\d.]*\s+(?:-\S+\s+)*\S*approach_gate\.py\s+try(?:\s|$)')
TRIAL = re.compile(r'\s*(?:cd\s+\S+\s*&&\s*)?(?:\w+=\S*\s+)*python3?\s+\S*thread-guard[^\s/]*/hooks/approach_gate\.py\s+try\s+(.+)', re.S)


def tries(cmd):
    """Does this command start a trial run anywhere? A message, a search or a stored text that only names one starts none."""
    if 'approach_gate' not in cmd or not re.search(r'\btry\b', cmd): return False
    return any(TRY.match(x.plain) for x in shell_writes.executed(cmd)[0])


def trial_call(cmd):
    """Is this whole command one trial run (approach_gate.py try ...), with nothing beside it that would run outside the throwaway layer?"""
    import shlex
    m = TRIAL.fullmatch(cmd.strip())
    if not m or '$(' in cmd or '`' in cmd or '\n' in cmd: return False
    try:
        x = shlex.shlex(m[1], posix=False, punctuation_chars=True); x.whitespace_split = True
        return not any(set(w) <= set('();<>|&') for w in x)
    except ValueError: return False


def _sha(b): return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def disk(f):
    try:
        with open(f, 'rb') as fh: return fh.read()
    except OSError: return None


def saved_text(f):
    """The text of f in its repository's last commit; None when it holds none."""
    import subprocess
    try: o = subprocess.run(['git', '-c', 'safe.directory=*', '-C', os.path.dirname(f), 'show', f'HEAD:./{os.path.basename(f)}'], capture_output=True, timeout=10)
    except Exception: return None
    return o.stdout if o.returncode == 0 else None


def unsaved(f):
    now = disk(f)
    return now is not None and now != saved_text(f)


_AT = {}


def at_time(log, line):
    """When a line of the record was written, in seconds (0 when it does not say)."""
    from datetime import datetime
    k = (log, os.path.getmtime(log) if os.path.exists(log) else 0)
    if k not in _AT: _AT.clear(); _AT[k] = [str(d.get('timestamp') or '') for d in _lines(log)]
    try: return datetime.fromisoformat(_AT[k][line - 1].replace('Z', '+00:00')).timestamp()
    except (ValueError, IndexError): return 0


def committed(f, since, h=''):
    """The time of the last commit after `since` that touched f; with h, one that put in or replaced the text with that hash, kept when it was reviewed. 0: none."""
    import subprocess
    find = []
    if h:
        b = disk(os.path.join(TEXTS, h))
        if b is None: return 0
        find = ['--find-object=' + hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()]
    try: o = subprocess.run(['git', '-c', 'safe.directory=*', '-C', os.path.dirname(f), 'log', '-1', f'--since=@{int(since)}', '--format=%ct', *find, '--', './' + os.path.basename(f)], capture_output=True, text=True, timeout=10)
    except Exception: return 0
    return int(o.stdout.strip() or 0) if o.returncode == 0 else 0


def was_saved(log, e, f):
    """Has the text of f that review e read been saved? Once it was, it stays so, whatever is written after it."""
    h = read_text(e[4], f)
    return bool(h) and (_sha(saved_text(f) or b'') == h or bool(committed(f, at_time(log, e[1]), h)))


def read_text(brief, f):
    """The hash of f's text that a code or small-fix review read."""
    if kind(brief) == 'fix': return fix_files(brief).get(f, (None,))[0]
    m = re.search(r'^Build text: (\w+) ' + re.escape(f) + '$', brief.split('\n\n')[0], re.M)
    return m and m[1]


def keep_text(f):
    """The hash of f's text, which is kept in the guarded folder for the next reviewer's comparison."""
    b = disk(f) or b''
    os.makedirs(TEXTS, exist_ok=True)
    with open(os.path.join(TEXTS, _sha(b)), 'wb') as fh: fh.write(b)
    return _sha(b)


def since_last(files, past):
    import difflib
    out, dec = [], lambda b: (b or b'').decode('utf-8', 'replace').split('\n')
    for f in files:
        was = next((m for e in reversed(past) for m in re.findall(r'^Build text: (\w+) ' + re.escape(f) + '$', e[4].split('\n\n')[0], re.M)), None)
        if was is None: out.append(f'--- {f}\n(not in an earlier review: read it whole below)'); continue
        d = '\n'.join(difflib.unified_diff(dec(disk(os.path.join(TEXTS, was))), dec(disk(f)), 'last review', 'now', lineterm='', n=3))
        out.append(f'--- {f}\n' + (d or '(unchanged)'))
    return '\n\n'.join(out)


# the trial run
WATCH = '''import os, sys
def _w(kind, name, _o=open, _h=__import__('hashlib').sha256, _p=os.environ.get('APPROACH_TRIAL'), _r=os.path.realpath):
    try:
        with _o(name, 'rb') as f: h = _h(f.read()).hexdigest()
        with _o(_p, 'a') as f: f.write(kind + ' ' + h + ' ' + _r(name) + chr(10))
    except Exception: pass
_seen = set()
def _hook(ev, args):
    if ev != 'exec': return
    n = getattr(args[0], 'co_filename', '')
    if not n or n[:1] == '<' or n in _seen or not n.endswith('.py') or n.startswith((sys.base_prefix + '/lib/python', '/usr/lib/python')): return
    _seen.add(n); _w('ran', n)
sys.addaudithook(_hook)
def _crash(t, v, tb, _was=sys.excepthook):
    w = tb
    while w is not None: _w('crash', w.tb_frame.f_code.co_filename); w = w.tb_next
    m = sys.modules.get('__main__')
    if getattr(m, '__file__', None): _w('crash', m.__file__)
    _was(t, v, tb)
sys.excepthook = _crash
'''
WATCH_SH = 'case "$0" in *.sh) printf "ran %s %s\\n" "$(sha256sum < "$0" | cut -d" " -f1)" "$(readlink -f "$0")" >> "$APPROACH_TRIAL";; esac\n'
WATCH_PLAIN = '''#!/bin/sh
for a in "$@"; do case "$a" in -c) break;; -*) continue;; esac
[ -f "$a" ] && printf 'ran %s %s\\n' "$(sha256sum < "$a" | cut -d' ' -f1)" "$(readlink -f "$a")" >> "$APPROACH_TRIAL"; break; done
exec /bin/sh "$@"
'''
LAYER = '''set -e
L="$TRIAL_DIR/l"; mkdir -p "$L"; mount -t tmpfs t "$L"; i=0
if [ -n "$TRIAL_PROJECT" ]; then
P="$TRIAL_PROJECT"; O="$L/project"; mkdir "$O"; mount --bind "$P" "$O"; mount -o remount,bind,ro "$O"
if [ -s "$TRIAL_DIR/may" ]; then
mount -t tmpfs t "$P"
open_up() { [ -e "$L/up$1" ] && return; mkdir -p "$L/up$1"; find "$O$1" -mindepth 1 -maxdepth 1 -exec ln -s -t "$P$1" {} +; }
while read -r f; do r=""; rest="${f#$P/}"
while [ -n "$rest" ]; do open_up "$r"; c="${rest%%/*}"; [ "$c" = "$rest" ] && rest="" || rest="${rest#*/}"; r="$r/$c"
[ -L "$P$r" ] && rm "$P$r"; if [ -n "$rest" ]; then mkdir -p "$P$r"; else cp -a "$O$r" "$P$r"; fi; done; done < "$TRIAL_DIR/may"
else mount --bind "$O" "$P"; fi
fi
for d in $TRIAL_LOCAL; do i=$((i+1)); mkdir -p "$L/$i/u" "$L/$i/w"; mount -t overlay o -o "lowerdir=$d,upperdir=$L/$i/u,workdir=$L/$i/w" "$d"; done
cd "$TRIAL_CWD"; touch "$TRIAL_DIR/up"; export BASH_ENV="$TRIAL_DIR/watch.sh" PATH="$TRIAL_DIR/bin:$PATH"; exec "$@"
'''


def trial(cmd):
    """Run cmd where nothing it writes is kept, and record which files it executed. Home and /tmp get a layer that is thrown away. The project folder is
    read-only, but for a throwaway copy of the study folders the command names and of each --writes folder, which stand among links to the read-only
    rest. A layer or a mount inside the network folder does not hold: it gives a file a new number once it was left alone for some seconds ("Stale file
    handle", tried 2026-12-23)."""
    import shutil, subprocess, tempfile, time
    may, cmd = [], list(cmd)
    while cmd[:1] == ['--writes'] and len(cmd) > 1: may.append(_abs(cmd[1], os.getcwd())); cmd = cmd[2:]
    if not cmd: print('usage: approach_gate.py try [--writes FOLDER]... COMMAND'); return 2
    may += [os.path.dirname(_abs(w, os.getcwd())) for w in cmd if w.endswith(('.py', '.sh')) and STUDY_DIR.search(_abs(w, os.getcwd())) and os.path.isfile(_abs(w, os.getcwd()))]
    root = os.path.realpath('/mnt/project-files') if os.path.isdir('/mnt/project-files') else ''
    may = [os.path.realpath(d) for d in dict.fromkeys(may) if root and _under(os.path.realpath(d), root) and os.path.realpath(d) != root and os.path.isdir(d)]
    may = [d for d in may if not any(d != o and _under(d, o) for o in may)]
    d = tempfile.mkdtemp(prefix='approach-try-', dir='/run' if os.access('/run', os.W_OK) else None)
    try:
        for n, s in (('sitecustomize.py', WATCH), ('watch.sh', WATCH_SH), ('layer.sh', LAYER), ('may', ''.join(x + '\n' for x in may))):
            with open(os.path.join(d, n), 'w') as f: f.write(s)
        os.mkdir(os.path.join(d, 'bin'))
        for n in ('sh', 'dash'):
            with open(os.path.join(d, 'bin', n), 'w') as f: f.write(WATCH_PLAIN)
            os.chmod(os.path.join(d, 'bin', n), 0o755)
        seen = os.path.join(d, 'seen'); open(seen, 'w').close()
        env = dict(os.environ, APPROACH_TRIAL=seen, TRIAL_DIR=d, TRIAL_CWD=os.getcwd(), TRIAL_PROJECT=root,
                   TRIAL_LOCAL=' '.join(dict.fromkeys(os.path.realpath(x) for x in ('/tmp', '/home', '/root', '/var/tmp') if os.path.isdir(x))),
                   PYTHONPATH=os.pathsep.join([d] + [x for x in [os.environ.get('PYTHONPATH')] if x]))
        env.pop('BASH_ENV', None)  # one trial inside another
        note = 'UNREVIEWED TRIAL RUN (approach_gate.py try): it shows that the code runs and what it prints. No figure of it is a source, and nothing it wrote was kept.'
        print(note, flush=True)
        r = subprocess.run(['unshare', '-m', 'bash', '--norc', os.path.join(d, 'layer.sh')] + cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = r.stdout.decode('utf-8', 'replace')
        if not os.path.exists(os.path.join(d, 'up')): print(f'NOT RUN: the throwaway layer could not be set up here.\n{out[-1500:]}'); return 1
        ran, crash = {}, {}
        for l in open(seen, encoding='utf-8'):
            k, h, p = l.rstrip('\n').split(' ', 2)
            if '/' in p: (ran if k == 'ran' else crash)[_abs(p.replace(os.path.join(d, 'l', 'project') + '/', '/mnt/project-files/', 1))] = h
        oid = _sha(out + str(time.time()))[:16]; os.makedirs(TEXTS, exist_ok=True)
        with open(os.path.join(TEXTS, 'trial-' + oid), 'w', encoding='utf-8') as f: f.write(note + '\n' + out)
        with open(TRIALS, 'a', encoding='utf-8') as f: f.write(json.dumps(dict(t=time.time(), cmd=' '.join(cmd), rc=r.returncode, ran=ran, crash=crash, out=oid)) + '\n')
        print(out, end='' if out.endswith('\n') else '\n')
        print(f'{note} Exit status {r.returncode}. Files it executed: ' + (', '.join(sorted(os.path.basename(p) for p in ran)) or 'none seen') + '.')
        if r.returncode and 'Read-only file system' in out: print(f'It writes to a project folder that is closed to a trial. Name it: python3 {HERE}/approach_gate.py try --writes FOLDER COMMAND (a copy of it is used and thrown away).')
        return r.returncode
    finally: shutil.rmtree(d, ignore_errors=True)


def trials(h): return [x for x in _lines(TRIALS) if h in (x.get('ran') or {}).values()]


def listed(design, paths=False):
    """The file names a design gives under Files; with paths, each as it is written there."""
    m = re.search(r'^[#*\s]*Files\b[^\n:]*:?(.*?)(?=^#|\Z)', design, re.S | re.M | re.I)
    return list(dict.fromkeys(x if paths else os.path.basename(x) for x in re.findall(r'[\w./~-]*\w\.(?:py|json|sh|md)\b', m[1]))) if m else []


def unready(files, designs, log):
    """(what is missing before a code review may start, listed files that did not change)."""
    lack, still = [], []
    for f in files:
        if f.endswith(('.py', '.sh')) and unsaved(f) and not any(x['rc'] == 0 for x in trials(_sha(disk(f)))):
            lack.append(f'{os.path.basename(f)}: no trial has executed this exact text and ended with exit status 0. Run it, or a test that loads it, with python3 {HERE}/approach_gate.py '
                        'try COMMAND (a check that rightly exits 1 on live data needs its passing test).')
    here = {os.path.dirname(f) for f in files} | {os.path.dirname(e[2]) for e in events(log) if e[0] == 'edit'}
    for d in [d for d in here if re.search(r'/thread-guard[^/]*/hooks$', d)]: here |= {os.path.join(os.path.dirname(d), x) for x in ('agents', '.claude-plugin', '')}
    for n in dict.fromkeys(n for d in designs for n in listed(d)):
        if n in map(os.path.basename, files): continue
        at = [p for p in (os.path.normpath(os.path.join(d, n)) for d in sorted(here)) if unsaved(p)]
        if at and n not in NO_METHOD: lack.append(f'{n}: the design lists it and it has changed, so it belongs in this review: add {at[0]}')
        elif not at: still.append(n)
    return lack, still


# who is reviewing what
def _side(log, end): return os.path.splitext(log)[0] + end


def marks(log): return list(_lines(_side(log, '.reviews')))
def changes(log): return list(_lines(_side(log, '.changes')))


def _put(path, row):
    with open(path, 'a', encoding='utf-8') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')


_CALLS = {}


def calls(log):
    """What the record says of its calls: {id: (result, failed)}, agents stopped, lines with a wake, start of each call by line, number of lines."""
    try: st = (log, os.path.getsize(log))
    except OSError: return {}, set(), [], [], 0
    if st in _CALLS: return _CALLS[st]
    res, stopped, wakes, begun, n = {}, set(), [], [], 0
    for n, d in enumerate(_lines(log), 1):
        c = (d.get('message') or {}).get('content')
        if d.get('type') == 'user' and isinstance(c, str) and '<wake' in c: wakes.append(n)
        for b in c if isinstance(c, list) else []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use':
                begun.append((n, str(d.get('timestamp') or '')))
                if b.get('name') == 'TaskStop': stopped |= {str(v) for v in (b.get('input') or {}).values()}
            elif b.get('type') == 'tool_result': res[b.get('tool_use_id')] = (_flat(b.get('content')), bool(b.get('is_error')))
    _CALLS.clear(); _CALLS[st] = (res, stopped, wakes, begun, n)
    return _CALLS[st]


def _agent_log(log, aid): return os.path.join(log[:-len('.jsonl')], 'subagents', f'agent-{aid}.jsonl')


def agent_over(path):
    """Has the agent handed back, or ended on a text with its verdict? Other words can still be followed by more work; one that stopped without either is ended with TaskStop."""
    last = ''
    for d in _lines(path):
        c = (d.get('message') or {}).get('content')
        c = c if isinstance(c, list) else [dict(type='text', text=c)] if isinstance(c, str) else []
        if any(isinstance(b, dict) and b.get('type') == 'tool_use' and b.get('name') == 'SubagentHandback' for b in c): return True
        last = ''.join(str(b.get('text') or '') + '\n' for b in c if isinstance(b, dict)) if d.get('type') == 'assistant' and not any(isinstance(b, dict) and b.get('type') == 'tool_use' for b in c) else ''
    return bool(VERDICT_LINE.search(last))


def running(log, m):
    """Is the review of this start mark still going? The notice a background agent returns at its start ends nothing."""
    res, stopped, wakes, begun, _ = calls(log)
    if any(x['t'] > m['t'] and x['key'] == m['key'] for x in marks(log)): return False  # it was started again: that one counts
    later = any(n > m['n'] for n in wakes)
    if m['id'] in res:
        text, bad = res[m['id']]
        if VERDICT_LINE.search(text) or re.search(r'"status":\s*"completed"', text): return False
        if bad or re.match(r'\s*(?:PreToolUse:|refused by )', text) or not re.search(r'async_launched|"isAsync":\s*true|\blaunched\b|running in (?:the )?background', text): return False
        aid = re.search(r'agentId\W+(\w+)', text)
        if not aid: return bool(re.search(r'async_launched|"isAsync":\s*true', text)) and not later  # a report that only speaks of a launch is a report
        return aid[1] not in stopped and not agent_over(_agent_log(log, aid[1]))
    if later: return False  # a call in the foreground ends inside its turn
    for p in glob.glob(glob.escape(log[:-len('.jsonl')]) + '/subagents/*.jsonl'):
        if os.path.getmtime(p) >= m['t'] and any(m['brief'] in json.dumps(d) for _, d in zip(range(4), _lines(p))): return not agent_over(p)
    # no trace of the agent: a call the checks refused never started, and the session went on
    from datetime import datetime, timezone
    at = datetime.fromtimestamp(m['t'], timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')
    return not any(n > m['n'] and s[:23] > at[:23] for n, s in begun)


def _under(p, folder): return p == folder or p.startswith(folder.rstrip('/') + '/')


def last_review(log, p):
    """The last design, code or small-fix review of exactly this file."""
    for e in reversed(events(log)):
        if e[0] != 'review': continue
        k = kind(e[4])
        if k == 'build' and _build_for(e[4], p) or k == 'fix' and p in fix_files(e[4]) or k in ('design', 'fix') and f'\nDesign file: {p}\n' in e[4][:4000]: return e
    return None


def valid(log, c):
    """A recorded reason opens the work at once, or once the independent reader said yes."""
    return not c.get('needs') or any(e[0] == 'review' and kind(e[4]) == 'error' and e[2] == c['needs'] and e[3] == 'sound' for e in events(log))


def opened(log, works, line):
    return any(c['n'] >= line and set(c['work']) & set(works) and valid(log, c) for c in changes(log))


def design_text(brief):
    m = re.search(r'=== DESIGN ===\n(.*?)\n=== END DESIGN ===', brief, re.S)
    return m[1] if m else ''


def same_file(p, name):
    """Is p the file a design means by name: the same ending, folder by folder, as far as both say it?"""
    a, b = (x.replace('/mnt/attach/', '/mnt/').split('/mnt/project-files/')[-1].lstrip('~./').split('/')[::-1] for x in (p, name))
    return all(x == y for x, y in zip(a, b))


def written_for(log, e):
    """{file: the time of its first edit} of what was written for the design that review e passed."""
    names, out = listed(design_text(e[4]), True), {}
    for x in events(log):
        if x[0] == 'edit' and x[1] > e[1] and any(same_file(x[2], n) for n in names): out.setdefault(x[2], at_time(log, x[1]))
    return out


def design_done(log, e):
    """Everything written for this passed design was saved after its review. An edit begun after that save is new work and does not undo it."""
    W = written_for(log, e); since = at_time(log, e[1]); saved = {f: committed(f, since) for f in W}; last = max(saved.values(), default=0)
    return bool(W) and all(saved[f] or not unsaved(f) or last and W[f] > last for f in W)


def closed(log, p):
    """The review that closed this file, while nothing has opened it and it is not saved."""
    if os.path.basename(p) in NO_METHOD: return None
    e = last_review(log, p)
    if not e: return None
    k = kind(e[4])
    if k == 'fix':
        F = fix_files(e[4])
        if e[3] == 'rework' or all(was_saved(log, e, f) for f in F): return None
    elif k == 'build':
        if not unsaved(p) or e[3] == 'sound' and was_saved(log, e, p): return None
    elif e[3] == 'sound' and design_done(log, e): return None
    return None if opened(log, [p], e[1]) else e


def closed_design(log, text, where, prior=None):
    """Why this design cannot be sent for review now ('' = it can): it is, or adds to, reviewed work that is not saved."""
    if any(running(log, m) and where in m['work'] for m in marks(log)): return f'NOT BUILT: a review of {where} is running. Wait for it, or stop it.'
    mine, folder = listed(text, True), os.path.dirname(where)
    study = lambda p: os.path.dirname(p) == folder and STUDY_DIR.search(p)
    designs = {}
    for e in events(log):
        if e[0] == 'review' and kind(e[4]) == 'design':
            m = re.search(r'^Design file: (.+)$', e[4].split('\n\n')[0], re.M)
            if m: designs[m[1]] = e  # a brief from before 0.3.71 does not say where its design is, so nothing could open it
    for p, e in designs.items():
        names = [n for n in listed(design_text(e[4]), True) if n.endswith(('.py', '.sh')) and not os.path.basename(n).startswith('test_')]
        if e[3] != 'sound' or not (p == where or any(same_file(m, n) for m in mine for n in names) or study(p)) or design_done(log, e): continue
        code = [x[2] for x in events(log) if x[0] == 'edit' and any(same_file(x[2], n) for n in names)]
        if not opened(log, [p, *code], e[1]):
            return f'NOT BUILT: the design {p} passed its review and what it names is not saved yet, and this one is that work again or adds to it. ' + how_to_open(p)
    for f in {os.path.normpath(x.strip()) for e in events(log) if e[0] == 'review' and kind(e[4]) == 'build' for x in re.findall(r'^Build file: (.+)$', e[4], re.M)}:
        if (any(same_file(f, m) for m in mine) or study(f)) and closed(log, f): return f'NOT BUILT: {os.path.basename(f)} was reviewed and is not saved yet, and this design adds to it. ' + how_to_open(f)
    return ''


def how_to_open(p):
    return (f'{ORDER}. Save it first; an addition, another method or a finer split is new work for after that. To fix what is wrong with it: python3 {HERE}/approach_gate.py change {p} '
            'with every reason in one command: --raised N (a problem of its last report, when that said rework; the command without a reason lists them), --kilian "words of his '
            'message after the review began", --crash (its last trial crashed) or --error "what is wrong with it" (an independent reader then decides whether it would be wrong saved as it '
            'is). Then make all the fixes, run them, and have it reviewed once.')


def writes(tool, inp, cwd, p, folder=False):
    """Does this call write the file p, or anything in the folder p but its gate/ folder?"""
    hit = (lambda x: _under(_abs(x), p) and not _under(_abs(x), p + '/gate')) if folder else (lambda x: _abs(x) == p)
    if tool in WRITERS: return hit(real(inp.get('file_path') or inp.get('notebook_path') or '', cwd))
    cmd, need = str(inp.get('command') or ''), '/'.join(p.split('/')[-2:]) if folder else os.path.basename(p)
    if need not in cmd and os.path.basename(p) not in cmd: return False
    try: return bool(shell_writes.writes_to(cmd, hit, needles=(need,), probes=() if folder else (p,), cwd=cwd, by_name=not folder))
    except Exception: return False


UNDO = re.compile(r'\s*(?:cd\s+\S+\s*&&\s*)?(?:git(?:\s+-[Cc]\s+\S+)*|(?:sh|bash)\s+\S*vgit\.sh)\s+(?:checkout\s+(?:HEAD\s+)?--|restore)(?:\s+[^\s;&|<>$`-][^\s;&|<>$`]*)+\s*')


def locked(tool, inp, W, log, cwd):
    """Why this write is refused: it changes work under review, or reviewed work nothing has opened."""
    M, cmd = [m for m in marks(log) if running(log, m)], str(inp.get('command') or '')
    for m in M:
        for p in m['work']:
            if p in W or UNDO.fullmatch(cmd) and os.path.basename(p) in cmd or writes(tool, inp, cwd, p, m['kind'] == 'round'):
                return (f'UNDER REVIEW: {p} is being {"read" if m["kind"] == "round" else "reviewed"} right now, so it cannot be changed. {ORDER}. Wait for the report (an agent that ended without one: TaskStop); then '
                        'fix what it raised, all in one edit. If the review itself has to end, stop that agent first.')
    if UNDO.fullmatch(cmd): return None  # back to the saved text
    known = {os.path.normpath(x.strip()) for e in events(log) if e[0] == 'review' and kind(e[4]) in ('build', 'fix', 'design')
             for x in re.findall(r'^(?:Build file: |Design file: |Fix file: \w+ \w+ )(.+)$', e[4].split('\n\n')[0], re.M)}
    for p in sorted(known):
        if (p in W if protected(p) else p in W or writes(tool, inp, cwd, p)) and closed(log, p): return f'REVIEWED AND NOT SAVED: {p}. ' + how_to_open(p)
    for f in W:  # a new file beside the reviewed ones is the same addition by another door
        if f in known or os.path.exists(f) or not STUDY_DIR.search(f): continue
        for p in sorted(known):
            if os.path.dirname(p) == os.path.dirname(f) and protected(p) and closed(log, p): return f'REVIEWED AND NOT SAVED: {p}, and {os.path.basename(f)} would add to it. ' + how_to_open(p)
    return None


# option readings and source checks
def round_items(folder):
    """The items of a round's set. An option saved without an id gets the one its brief gives it (judgment_check._aids: the next free number)."""
    try: d = json.loads(disk(os.path.join(folder, 'supervisor.json')))
    except (TypeError, ValueError): return []
    L = [it for it in (d.get('judgment_alternatives') if isinstance(d, dict) else None) or [] if isinstance(it, dict)]
    for it in L:
        al = [a for a in it.get('alternatives') or [] if isinstance(a, dict)]
        used = [str(a.get('aid')) for a in al + [a for a in it.get('rejected_alternatives') or [] if isinstance(a, dict)] if a.get('aid')]
        n = max([int(x[1:]) for x in used if re.fullmatch(r'a\d+', x)] + [0])
        for a in al:
            if not a.get('aid'): n += 1; a['aid'] = f'a{n}'
    return L


def options_of(folder):
    """{item / id: the option as its writer typed it (option_read._as_typed)} of a round's set."""
    out = {}
    for it in round_items(folder):
        for a in [a for k in ('alternatives', 'rejected_alternatives') for a in it.get(k) or [] if isinstance(a, dict)]:
            build = re.sub(r'\s*\[re-?based.*$', '', str(a.get('build') or ''), flags=re.I | re.S)
            typed = [[p.get('path'), (p.get('growth') or {}).get('pre', p.get('struck_value', p.get('value'))), p.get('scale'), p.get('add')]
                     for p in a.get('patch') or [] if isinstance(p, dict) and not re.search(r'\.(?:quarter_)?derivation$', str(p.get('path')))]
            out[f"{it.get('item')} / {a.get('aid')}"] = _sha(json.dumps([norm(build), typed], sort_keys=True))
    return out


def asked_for(A):
    """What a reader's answer asks to be built or fixed, per item: {item: {new: how many new options it asks for, redo: every option of it may be
    rewritten, bad: the options that fail or are weak, each of which may be rewritten or replaced by one other, tied: those that need an input moved too, which
    may be rewritten}}. `gap` and `next` are filled in every answer, so only what they say counts."""
    out = {}
    at = lambda n: out.setdefault(n, dict(new=0, redo=False, bad=[], tied=[]))
    for o in A.get('options') or []:
        if not isinstance(o, dict): continue
        n = str(o.get('option')); k = 'bad' if o.get('verdict') == 'fails' or o.get('view') == 'weak' else 'tied' if o.get('tied_wrong') else ''
        if k: at(n.rpartition(' / ')[0])[k].append(n)
    for k in ('missing', 'next', 'gap', 'model_wrong'):
        for n, v in (A.get(k) if isinstance(A.get(k), dict) else {}).items():
            if k == 'missing' and v: at(n)['new'] = len(v) if isinstance(v, list) else 1
            if k == 'next' and isinstance(v, dict) and str(v.get('build') or '').strip() and not str(v.get('none') or '').strip(): at(n)['new'] = max(1, at(n)['new'])  # the reader names the build it misses under both
            if k == 'gap' and isinstance(v, dict) and v.get('open') is False or k == 'model_wrong' and v: at(n)['redo'] = True
    return out


def standing(x):
    """What the readings of a round still ask for, once the one started at mark x has answered: {options: the set as it was read, asks, n}. A reading
    covers only the options that needed one, so what an earlier one asked for on another item stands; a claim test that rules an option out counts too."""
    if not x: return None
    B, gate = x.get('base'), os.path.join(x['work'][0], 'gate')
    def answer(f):
        try: A = json.loads(disk(os.path.join(gate, f)))
        except (TypeError, ValueError): return {}
        return A if isinstance(A, dict) and str(A.get('brief')) == x.get('bid') else {}
    if 'options' in x:
        A, S = answer('option_read.json'), x['options']
        if not A.get('options'): return B  # no answer: the one before stands
        for o in A['options']:  # an option named by its short id alone
            same = [k for k in S if isinstance(o, dict) and o.get('option') not in S and k.endswith(f" / {o.get('option')}")]
            if len(same) == 1: o['option'] = same[0]
        asks, was = asked_for(A), {str(o.get('option')) for o in A['options'] if isinstance(o, dict)}
        for item, a in (B['asks'] if B else {}).items():
            if item not in {o.rpartition(' / ')[0] for o in was}: asks.setdefault(item, a); continue
            still = lambda k: [o for o in a[k] if o not in was and o in S and S[o] == B['options'].get(o)]  # named before, still there, not read this time
            left = still('bad')
            added = sum(o.rpartition(' / ')[0] == item and o not in B['options'] for o in S)
            gone = max(0, added - a['new'])  # so many of them were replaced already: another replacement is no longer free
            y = asks.setdefault(item, dict(new=0, redo=False, bad=[], tied=[])); y['bad'] += left[gone:]; y['tied'] += left[:gone] + still('tied')
        return dict(options=S, asks=asks, n=x['n'])
    A = answer('option_settle.json')
    if not B or not A: return B
    try: K = json.loads(disk(os.path.join(gate, 'brief_options.json')))[x['bid']]['claims']
    except (TypeError, ValueError, KeyError): return B
    asks = json.loads(json.dumps(B['asks']))
    for c in A.get('claims') or []:
        k = K.get(str(c.get('id'))) if isinstance(c, dict) and c.get('rules_out') is True else None
        if not k: continue
        o = f"{k.get('item')} / {k.get('aid')}"; y = asks.setdefault(str(k.get('item')), dict(new=0, redo=False, bad=[], tied=[]))
        if o not in y['bad']: y['bad'].append(o)
    return dict(B, asks=asks)


def unsourced(folder):
    """The options that move a row whose source check did not hold: they may be rewritten."""
    try: R = json.loads(disk(os.path.join(folder, 'gate', 'pick_check.json')))
    except (TypeError, ValueError): return set()
    ids = {k.split(' ', 1)[1] for k, v in (R.get('rows') or {}).items() if k.startswith(('driver ', 'constant ')) and isinstance(v, dict) and v.get('verdict') in ('contradicts', 'unsupported')}
    return {f"{it.get('item')} / {a.get('aid')}" for it in round_items(folder) for a in it.get('alternatives') or [] if isinstance(a, dict)
            for q in a.get('patch') or [] if isinstance(q, dict) and ids & set(re.findall(r'(?:\[id=|constants\.)([\w-]+)', str(q.get('path'))))}


def about(f, name):
    """Does this code file belong to that name's figures: by its path, or by the name it holds as a value?"""
    if re.search(r'(?<![a-z0-9])' + re.escape(name.lower()) + r'(?![a-z0-9])', f.lower()): return True
    return bool(re.search(r'(?<!split\()(?<!partition\()(?<!replace\()(?<!join\()[\'"]' + re.escape(name) + r'[\'"]', (disk(f) or b'').decode('utf-8', 'replace')))


def start(inp, log, cwd, uid, meant):
    """A review or reading is about to start: refuse one that would be repeated, else note what it holds still."""
    import time
    if not log or not thread_session(log): return None
    q, row = str(inp.get('prompt') or ''), dict(id=uid or '', t=time.time(), n=calls(log)[4])
    if meant:
        b = brief_of(inp); head = b.split('\n\n')[0]; k = kind(b)
        work = [os.path.normpath(x.strip()) for x in re.findall(r'^(?:Build file: |Design file: |Fix file: \w+ \w+ |Work: )(.+)$', head, re.M)]
        if k == 'build':
            old = [os.path.basename(p) for h, p in re.findall(r'^Build text: (\w+) (.+)$', head, re.M) if _sha(disk(p) or b'') != h]
            if old: return HEAD + f'{", ".join(old)} changed after this brief was built, so the reviewer would read another text. Run approach_gate.py build again and start that one.'
        _put(_side(log, '.reviews'), dict(row, kind=k, key=KEY_LINE.search(q)[1], brief=BRIEF_LINE.search(q)[1], work=[p for p in work if os.path.basename(p) not in NO_METHOD])); return None
    m = ROUND.search(q)
    if not m: return None
    folder, day, name, which = _abs(m[1], cwd or '/mnt/project-files/valuation'), m[2], m[3], m[4]
    M = [x for x in marks(log) if running(log, x)]
    for f in dict.fromkeys(e[2] for e in events(log) if e[0] == 'edit'):
        if not about(f, name) or not unsaved(f): continue
        why, _, rline, edit, _ = state(log, f); e = last_review(log, f)
        say = ('is being reviewed right now' if any(f in x['work'] for x in M) else 'was sent back by its last code review' if e and kind(e[4]) == 'build' and e[3] == 'rework' else
               'has no sound review of its code as it stands' if why or edit > rline else '')
        if say: return (f'NOT YET: {os.path.basename(f)}, code behind {name}\'s figures, {say}, and a reading started now is thrown away when it changes them. {ORDER}. Finish and review the code first, then '
                        'start every reading of the round.')
    text = (disk(os.path.join(folder, 'gate', which)) or b'').decode('utf-8', 'replace')
    bid = re.search(r'"brief":\s*"(\w+)"', text)
    row.update(kind='round', key=f'{day}/{name}/{which}/{bid[1] if bid else ""}', brief=f'{day}/{name}/gate/{which}', work=[folder], round=f'{day}/{name}', bid=bid[1] if bid else '')
    if which in ('brief_options.md', 'brief_settle.md'):
        row['base'] = B = standing(next((x for x in reversed(marks(log)) if x.get('round') == row['round'] and 'base' in x), None))
    if which == 'brief_options.md':
        row['options'] = options_of(folder)
        if B and not opened(log, [folder] + [e[2] for e in events(log) if e[0] == 'edit' and about(e[2], name)], B['n']):
            used = {}
            for o in re.findall(r'^## Option (.+)$', text, re.M):
                if o in row['options'] and B['options'].get(o) == row['options'][o]: continue  # one the set does not show counts as new
                item = o.rpartition(' / ')[0]; a = B['asks'].get(item) or dict(new=0, redo=False, bad=[], tied=[])
                if o in B['options']: free = a['redo'] or o in a['bad'] + a['tied'] or o in unsourced(folder)
                else: used[item] = used.get(item, 0) + 1; free = used[item] <= a['new'] + sum(row['options'].get(x, B['options'].get(x)) == B['options'].get(x) for x in a['bad'])  # one rewritten needs no replacement
                if not free:
                    return (f'NOT ASKED FOR: the option "{o}" was {"rewritten" if o in B["options"] else "put in"} after this round was read, and the reader\'s answer asked for no such thing. {ORDER}. Take it out '
                            f'and save the round; the option is new work after that. If the round would be wrong or refused without it, or Kilian asked for it: python3 {HERE}/approach_gate.py change {folder} '
                            '--error "what is wrong without it", or --kilian "his words".')
    _put(_side(log, '.reviews'), row)
    return None


# opening reviewed work
def problems(report):
    """The problems of a report, as it lists them: each bullet at the left margin before the notes."""
    body = re.split(r'^\W*(?:Notes?\b.*not blocking|Approach verdict)', report or '', maxsplit=1, flags=re.I | re.M)[0]
    L = [x.strip() for x in re.split(r'^(?=[-*] |\d+[.)] )', body, flags=re.M) if re.match(r'[-*] |\d+[.)] ', x)]
    return L or [x for x in [body.strip()] if x]


def reasons_text(log, files, line):
    return '\n'.join('- ' + w for c in changes(log) if c['n'] >= line and set(c['work']) & set(files) and valid(log, c) for w in c['why'])


def change(argv, log):
    import time
    works, why, i, crash, errors, raised, his = [], [], 0, False, [], [], []
    while i < len(argv):
        a = argv[i]
        if a == '--crash': crash = True; i += 1; continue
        if a in ('--raised', '--error', '--kilian'):
            if i + 1 >= len(argv): print(f'{a} needs its words'); return 2
            (raised if a == '--raised' else errors if a == '--error' else his).append(argv[i + 1]); i += 2; continue
        works.append(_abs(a, os.getcwd())); i += 1
    if not works: print('usage: approach_gate.py change WORK... [--raised N] [--kilian "words"] [--crash] [--error "what is wrong"]'); return 2
    rounds = {x['work'][0]: x for x in marks(log) if x['kind'] == 'round'}
    M = [m for m in marks(log) if running(log, m)]
    revs, lines = [], []
    for w in works:
        if any(w in m['work'] for m in M): print(f'NOT OPENED: {w} is under review right now. Wait for the report.'); return 1
        e = last_review(log, w)
        if not e and w not in rounds: print(f'NOTHING TO OPEN: no review in this session has read {w}.'); return 1
        if e and e not in revs: revs.append(e)
        lines.append(e[1] if e else rounds[w]['n'])
    found = [x for e in revs if e[3] == 'rework' for x in problems(e[5])]
    if not (raised or crash or errors or his):
        print('The problems its last report raised:\n' + '\n'.join(f'{n}. {x}' for n, x in enumerate(found, 1)) if found else 'Its last report raised no problem, so --raised opens nothing.'); return 1
    for n in raised:
        if not n.isdigit() or not 0 < int(n) <= len(found): print(f'NOT OPENED: the last report has no problem {n} ({len(found)} raised; a sound report and its notes open nothing).'); return 1
        why.append(f'raised by the last report: {found[int(n) - 1]}')
    if his:
        # only messages he sent after the review began; the start mark has the time
        began = min([m['t'] for m in marks(log) if set(m['work']) & set(works)][-1:] or [0])
        from datetime import datetime, timezone
        at = datetime.fromtimestamp(began, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
        got = [m for m in his_ids(log)[1].values() if str(m.get('created_at') or '')[:19] >= at]
        for w in his:
            m = next((m for m in got if norm(w) and norm(w).lower() in norm(m['body']).lower()), None)
            if not m: print('NOT OPENED: no message of his after the review began, as the server returned it to this session, holds those words. Read it first with mcp__hearthbot__read_messages_by_id.'); return 1
            why.append(f'Kilian wrote after the review began ({m.get("created_at")}): {m["body"]}')
    if crash:
        bad = []
        names = {n for e in revs if kind(e[4]) == 'design' for n in listed(design_text(e[4]))}  # a design is opened by a crash of the code written for it
        for w in dict.fromkeys(works + [e[2] for e in events(log) if e[0] == 'edit' and os.path.basename(e[2]) in names]):
            T = trials(_sha(disk(w) or b''))
            if T and _sha(disk(w) or b'') in (T[-1].get('crash') or {}).values(): bad.append(f'the last trial of {os.path.basename(w)} crashed: {T[-1]["cmd"]}\n' + (disk(os.path.join(TEXTS, 'trial-' + T[-1]['out'])) or b'').decode()[-1500:])
        if not bad: print(f'NOT OPENED: the last trial of this exact text (approach_gate.py try) did not end in an error inside it.'); return 1
        why += bad
    row = dict(t=time.time(), n=max([calls(log)[4]] + lines), work=works)
    if why: _put(_side(log, '.changes'), dict(row, why=why)); print('OPEN until its next review starts: ' + ', '.join(works) + '. Make every fix now, in one go, run it, then one review.')
    if errors:
        d = next((design_text(s[1]) for s in (state(log, w) for w in works) if s[1]), '') or next((design_text(e[4]) for e in revs), '')
        k = key('\n'.join(works + errors + [str(row['t'])]))
        p = f'Approach key: {k}\nKind: error\n' + '\n'.join(f'Work: {w}' for w in works) + f'\n\n{ERROR_ASK}\n\nSESSION RECORD (one JSON object per line): {log}\n\n'
        p += '=== WHAT THE SESSION SAYS IS WRONG ===\n' + '\n'.join(f'{n}. {x}' for n, x in enumerate(errors, 1)) + '\n\n'
        p += f'=== WHAT KILIAN WROTE AND CHOSE ===\n{kilian_said(log)}\n\n'
        if d: p += f'=== THE REVIEWED DESIGN ===\n{d}\n\n'
        p += ''.join(f'=== ITS LAST REVIEW ({e[3]}) ===\n{e[5]}\n\n' for e in revs)
        for w in works:
            if w in rounds: p += f'=== THE ROUND ===\n{w} (supervisor.json is the set; gate/option_read.json the last reader\'s answer)\n\n'
            elif last_review(log, w) and kind(last_review(log, w)[4]) != 'design': p += f'=== THE WORK AS IT STANDS: {w} ===\n{(disk(w) or b"").decode("utf-8", "replace")}\n\n'
        _put(_side(log, '.changes'), dict(row, why=[f'an error found outside the review, confirmed by an independent reader: {x}' for x in errors], needs=k))
        try: _put(LATE, dict(utc=time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), session=os.path.basename(log)[:8], work=works, error=errors, key=k))
        except OSError: pass
        print(('For the errors named: ' if why else '') + 'NOT OPEN YET: an independent reader decides. ' + HOW.split('. Build once')[0] + ':\n' + save_brief(p) +
              '\n"Approach verdict: sound" means yes, and opens it; "rework" means no: leave it and save the work.')
    return 0


# one review for a small fix
def fix(argv, log):
    a, extra = list(argv), ''
    if '--trial' in a:
        i = a.index('--trial'); extra = (disk(a[i + 1]) or b'').decode('utf-8', 'replace') if i + 1 < len(a) else ''; a = a[:i] + a[i + 2:]
    if len(a) < 2 or not all('=' in x for x in a[1:]): print('usage: approach_gate.py fix DESIGN.md LIVE_FILE=FINISHED_COPY... [--trial OUTPUT]'); return 2
    where = _abs(a[0], os.getcwd()); design = (disk(where) or b'').decode('utf-8', 'replace')
    if not norm(design): print('NOT BUILT: the design is empty.'); return 1
    no = closed_design(log, design, where)
    if no: print(no); return 1
    import difflib
    rows, diffs, outs, dec = [], [], {}, lambda b: b.decode('utf-8', 'replace').split('\n')
    for x in a[1:]:
        f, c = (_abs(y, os.getcwd()) for y in x.split('=', 1))
        old, new = disk(f), disk(c)
        if old is None or saved_text(f) is None: print(f'NOT BUILT: {f} is not in the last commit. A new file is no small fix: design first (approach_gate.py brief).'); return 1
        if new is None: print(f'NOT BUILT: no finished copy at {c}.'); return 1
        if saved_text(f) != old: print(f'NOT BUILT: {f} already holds changes that are not saved, and this review would not show them. Save or take those out first, or take the full way (approach_gate.py brief, then build).'); return 1
        if new == old: print(f'NOT BUILT: {c} is the same as the live file.'); return 1
        if closed(log, f): print(f'NOT BUILT: {f} was reviewed and is not saved yet. ' + how_to_open(f)); return 1
        if f.endswith(('.py', '.sh')) and new != old:
            T = [t for t in trials(_sha(new)) if t['rc'] == 0]
            if not T: print(f'NOT BUILT: no trial has executed {c} as it stands and ended with exit status 0. Run it, or a test that loads it, with python3 {HERE}/approach_gate.py try COMMAND.'); return 1
            outs.update({t['out']: t['cmd'] for t in T})
        keep_text(c); rows.append(f'Fix file: {_sha(new)} {_sha(old)} {f}')
        diffs.append(f'--- {f}\n' + ('\n'.join(difflib.unified_diff(dec(old), dec(new), 'live', 'finished copy', lineterm='', n=5)) or '(unchanged)'))
    head = '\n'.join(rows); k = key(design + head)
    F = set(fix_files(head))
    past = [e for e in events(log) if e[0] == 'review' and kind(e[4]) == 'fix' and F & set(fix_files(e[4]))]
    past = past[max([n + 1 for n, e in enumerate(past) if e[3] == 'sound'] or [0]):]
    p = f'Approach key: {k}\nKind: fix\nDesign file: {where}\n{head}\n\n{INSTR}\n\n{SMALL_FIX}\n\nSESSION RECORD (one JSON object per line): {log}\n\n=== WHAT KILIAN WROTE AND CHOSE ===\n{kilian_said(log)}\n\n'
    if past: p += '=== EARLIER REPORTS ON THIS FIX ===\nCheck each problem is solved; what they settled stands unless a quoted fact shows it wrong.\n' + '\n\n'.join(e[5] for e in past) + '\n\n'
    p += f'=== DESIGN ===\n{design}\n=== END DESIGN ===\n\n=== THE FINISHED CODE (every change against the live file) ===\n' + '\n\n'.join(diffs)
    p += '\n\n=== WHAT ITS TRIALS PRINTED (recorded by the gate) ===\n' + '\n\n'.join(f'$ {c}\n' + (disk(os.path.join(TEXTS, 'trial-' + o)) or b'').decode('utf-8', 'replace') for o, c in outs.items())
    if extra: p += '\n\n=== TRIAL OUTPUT THE SESSION GAVE ===\n' + extra
    print(save_brief(p + '\n\n' + _tail()) + f'\nOn "Approach verdict: sound": python3 {HERE}/approach_gate.py apply {k}')
    return 0


def apply_fix(argv, log):
    e = next((e for e in reversed(events(log)) if e[0] == 'review' and kind(e[4]) == 'fix' and argv[:1] == [e[2]]), None)
    if not e or e[3] != 'sound': print('NOT APPLIED: no sound review of that fix is in this session\'s record.'); return 1
    F = fix_files(e[4])
    for f, (new, old) in F.items():
        if _sha(disk(f) or b'') not in (new, old): print(f'NOT APPLIED: {f} changed since the fix was compared with it. Make the copy again from the live file and have it reviewed.'); return 1
        if _sha(disk(os.path.join(TEXTS, new)) or b'') != new: print(f'NOT APPLIED: the reviewed text of {f} is no longer kept.'); return 1
    for f, (new, _) in F.items():
        with open(f, 'wb') as fh: fh.write(disk(os.path.join(TEXTS, new)))
    print('In place, exactly as reviewed: ' + ', '.join(F) + '. Save it now.')
    return 0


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
    if trial_call(cmd): return out
    for n, v in re.findall(r'(?:^|[;&\n]\s*)(\w+)=([^\s;&|"\'$`]+)(?=\s*(?:[;&\n]|$))', cmd): cmd = re.sub(r'\$(?:\{' + n + r'\}|' + n + r'\b)', lambda m: v, cmd)
    # inside $( ) the script being run is no file of the commit (2026-12-23: `-- $(sh vgit.sh status ...)` counted vgit.sh)
    saves = re.sub(r'(\$\(\s*)(?:sh|bash|python[\d.]*)\s+(?:-\S+\s+)*[^\s)]+', r'\1', cmd)
    for seg in re.split(r'\|\||&&|;|\||\n', saves):
        m = COMMIT.search(seg)
        if m:
            d = _abs(m.group(1), cwd) if m.group(1) else (cwd or os.getcwd())
            out += _staged(d, bool(re.search(r'\s(?:-a|--all|-\w*a\w*)\b', m.group(2) or '')))
        m = SAFE.search(seg)
        if m and not re.match(r'\s*\(?\s*(?:grep|rg|sed|cat|head|tail|wc|ls|echo|printf|diff|git|cp)\b', seg):  # a command that reads the save's script commits nothing
            args = (m.group(1) or '').split(' -- ', 1)[-1]
            root = '/mnt/project-files'
            out += [_abs(x, root) if not x.startswith('/') else x for x in re.findall(CAND, args)]
    out += [_abs(m.group(0).split()[-1], cwd) for m in STUDY_RUN.finditer(cmd)]
    return [f for f in dict.fromkeys(out) if guarded(f, cwd)]


def check(tool, inp, path, cwd='', uid=None):
    inp = inp if isinstance(inp, dict) else {}
    if tool in ('Agent', 'Task'):
        # a review call that can never count is told so before it runs (2026-12-22: one ran 57 s, and only the refused build said so)
        q = str(inp.get('prompt') or '')
        meant = str(inp.get('subagent_type') or '').endswith(AGENT) or BRIEF_LINE.search(q) and KEY_LINE.search(q)
        why = qualified(inp) if meant else ''
        if why: return (HEAD + f'this review would not count: {why}. Build the brief with python3 {HERE}/approach_gate.py brief DESIGN.md '
                '(or build FILES). ' + HOW)
        return start(inp, main_log(path), cwd, uid, meant)
    cmd_ = str(inp.get('command') or '') if tool == 'Bash' else ''
    if tries(cmd_) and not trial_call(cmd_):
        return ('TRIAL RUN: approach_gate.py try has to be the whole command (a cd before it is fine): no pipe, redirect, second command or $( ), '
                'since only what it starts itself runs in the throwaway layer. Its output is printed whole.')
    before = shell_writes.OUT_OF_TIME[0]
    W = targets(tool, inp, cwd)
    if uid and tool in WRITERS + ('Bash',) and shell_writes.OUT_OF_TIME[0] == before and main_log(path): Wrote(main_log(path)).save(uid, W)
    A = acts(str(inp.get('command') or ''), cwd) if tool == 'Bash' else []
    log = main_log(path)
    no = locked(tool, inp, W, log, cwd) if tool in WRITERS + ('Bash',) and log and not trial_call(cmd_) else None
    if no: return no
    if not W and not A: return None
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
                    f'{HERE}/approach_gate.py build {files}, then ' + HOW[0].lower() + HOW[1:] + ' Then run the same command again.' + (
                    f' To see before the review that it runs and what it prints: python3 {HERE}/approach_gate.py try COMMAND (nothing it writes is kept).' if act == 'run' else ''))
    return None


def main(argv):
    if argv[:1] in (['brief'], ['build'], ['fix']) and len(argv) >= 2:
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
        log = log or newest_log(); where = _abs(a[0], os.getcwd())
        no = closed_design(log, design, where, prior)
        if no: print(no); return 1
        b = brief(design, log, prior, where)
        print(b if full else save_brief(b)); return 0
    if argv[:1] == ['build'] and len(argv) >= 2:
        a = argv[1:]
        log = newest_log()
        if '--log' in a:
            i = a.index('--log'); log = a[i + 1]; a = a[:i] + a[i + 2:]
        full = '--full' in a; a = [x for x in a if x != '--full']
        b = build_brief(a, log); print(b if full else save_brief(b), flush=True)
        save_says([_abs(f, os.getcwd()) for f in a]); return 0  # after the brief: a slow trial save never costs it
    if argv[:1] == ['try'] and len(argv) >= 2: return trial(argv[1:])
    if argv[:1] in (['change'], ['fix'], ['apply']):
        log = argv[argv.index('--log') + 1] if '--log' in argv else newest_log()
        a = argv[1:]
        if '--log' in a: i = a.index('--log'); a = a[:i] + a[i + 2:]
        return dict(change=change, fix=fix, apply=apply_fix)[argv[0]](a, log)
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
