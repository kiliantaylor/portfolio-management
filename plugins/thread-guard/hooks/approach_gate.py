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
Sessions with no wake in the record (a scheduled nightly) are not checked. Subagents are judged on the parent's record.
Briefs are saved inside the session record folder, which no session may write (audit_gate.log_tamper).
Tests: python3 test_approach_gate.py
"""
import glob, hashlib, json, os, re, sys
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
    'A method Kilian himself chose (his words below, or a card he answered that the design cites) is not a problem; at most '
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
DESIGN_HELP = ('the design states: Ask (Kilian\'s words), Outcome (what it must get right), What decides it (the mechanism, '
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


def guarded(p, cwd=''):
    p = _abs(p, cwd)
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


def targets(tool, inp, cwd=''):
    """Guarded files this call writes."""
    if tool in WRITERS:
        p = inp.get('file_path') or inp.get('notebook_path') or ''
        return [_abs(p, cwd)] if guarded(p, cwd) else []
    if tool != 'Bash': return []
    cmd = str(inp.get('command') or '')
    out = []
    bases, cur = [cwd], cwd  # a relative name after a cd: each cd target joined to the folder before it, quotes stripped
    for d in re.findall(r'(?:^|[;&|(\n]|\s)cd\s+([^\s;&|)]+)', cmd):
        d = os.path.expanduser(d.strip('\'"'))
        cur = os.path.normpath(d if d.startswith('/') else os.path.join(cur or '/', d)); bases.append(cur)
    for cand in dict.fromkeys(re.findall(CAND, cmd)):
        ok_b = [b for b in bases if guarded(cand, b)]
        base = next((b for b in ok_b if os.path.exists(_abs(cand, b))), ok_b[0] if ok_b else None)  # the folder that holds it
        if base is None: continue
        a = _abs(cand, base)
        same = lambda p, a=a: _abs(p, cwd) == a or os.path.basename(str(p)) == os.path.basename(a) and not str(p).startswith('/')
        try:
            if shell_writes.writes_to(cmd, same, needles=(os.path.basename(a),), probes=(a,)): out.append(a)
        except Exception:
            continue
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


def events(log):
    """Walk the record: yields ('review', line, key, verdict, brief), ('edit', line, file), ('fail', line, command, output),
    ('result', line, command, output) and ('kilian', line, text)."""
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
                    for f in targets(*writes[uid]): yield ('edit', n, f)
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


def thread_session(log):
    for d in _lines(log):
        c = (d.get('message') or {}).get('content')
        if d.get('type') == 'user' and isinstance(c, str) and '<wake' in c: return True
    return False


def newest_log():
    L = [p for p in glob.glob(os.path.join(LOG_DIR, '*.jsonl')) if not os.path.basename(p).startswith('test-')]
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


def kilian_said(log, last=8):
    said = [e[2] for e in events(log) if e[0] == 'kilian']
    return '\n'.join('- ' + norm(x)[:600] for x in said[-last:]) or '(none in the record)'


def _tail(rules=True):
    out = ''
    if rules: out += f'=== RULES ON HOW FORECASTS, STUDIES AND CHECKS ARE BUILT (valuation/RULES.md) ===\n{rules_text()}\n\n'
    ft = findings_topics()
    if ft: out += f'=== PRIOR STUDY TOPICS (details in {FINDINGS}) ===\n{ft}\n'
    return out


def brief(design, log, prior=None):
    k = key(design)
    p = f'Approach key: {k}\nKind: design\n\n{INSTR}\n\nSESSION RECORD (one JSON object per line): {log}\n\n'
    p += f'=== WHAT KILIAN WROTE (newest last) ===\n{kilian_said(log)}\n\n'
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
    p += f'=== WHAT KILIAN WROTE (newest last) ===\n{kilian_said(log)}\n\n'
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


def check(tool, inp, path, cwd=''):
    inp = inp if isinstance(inp, dict) else {}
    if tool in ('Agent', 'Task'):
        # a review call that can never count is told so before it runs (2026-12-22: one ran 57 s, and only the refused build said so)
        q = str(inp.get('prompt') or '')
        meant = str(inp.get('subagent_type') or '').endswith(AGENT) or BRIEF_LINE.search(q) and KEY_LINE.search(q)
        why = qualified(inp) if meant else ''
        return (HEAD + f'this review would not count: {why}. Build the brief with python3 {HERE}/approach_gate.py brief DESIGN.md '
                '(or build FILES). ' + HOW) if why else None
    W = targets(tool, inp, cwd)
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
        if f in A and f not in W and edit > rline:
            act = 'commit' if f not in [_abs(m.group(0).split()[-1], cwd) for m in STUDY_RUN.finditer(str(inp.get('command')))] else 'run'
            files = ' '.join(x for x in A if state(log, x)[3] > state(log, x)[2]) or f
            return (HEAD + f'{name} changed after its last review, so before this {act} the reviewer checks the code against the '
                    'design and against what failed, returned or what Kilian wrote since. Run python3 '
                    f'{HERE}/approach_gate.py build {files}, then ' + HOW[0].lower() + HOW[1:] + ' Then run the same command again.')
    return None


def main(argv):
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
        b = build_brief(a, log)
        print(b if full else save_brief(b)); return 0
    try: ev = json.load(sys.stdin)
    except ValueError: return 0
    if ev.get('hook_event_name') not in (None, 'PreToolUse'): return 0
    r = check(str(ev.get('tool_name') or ''), ev.get('tool_input') or {}, ev.get('transcript_path') or '', ev.get('cwd') or '')
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))
    return 0


if __name__ == '__main__':
    try: sys.exit(main(sys.argv[1:]))
    except SystemExit: raise
    except Exception as e:  # fail open, as every check here does
        sys.stderr.write(f'approach_gate error: {e}\n')
