#!/usr/bin/env python3
"""A study's results are reviewed before they are saved or told, not only its code (Kilian 2026-12-24, on a sizing test whose tested
penalty hardly changed anything because of a bug, passed by four code reviews and by the audit of the message that showed its table: "how the
hell did this clear review then what are you doing").

What code decides here is only whether a run took place that no sound results review covers. Whether the tested setting acted, whether the
figures make sense and whether a finding follows from them is the reviewer's question (RESULTS below).

THE RECORD: one folder all threads share (DIR), a file per event, written once under a name nobody else uses (shared_json.py: such a file is
never lost on this mount). A run is recorded after each command that ran a study script, failed or not, by a thread or one of its helpers, however
the script was named (a cd before it, a relative path, a loop, python -m, a wrapper script): shell_writes.executed says what ran and where.
Trial runs (approach_gate.py try) are none. A review is recorded when a thread's gate first sees its report.
  <folder hash>-<id>.run.json     the scripts with their hashes, the command, what the script's folder held before it; <id>.out: what it printed
  <folder hash>-<key>.review.json a results review: verdict, the runs it covers, the findings it read and the files it was shown; or a code review's own line on whether the work states findings
A script waits for a results review while its last run is in no sound one (waiting()). Not asked for where the last code review that spoke of it
wrote "Findings: none" (a data pull, plumbing, a tool whose output has checks of its own; a results review can write it too), nor for the tools the
scheduled jobs run (named in routines/*.md: their posts are no studies).
What a review passes is the FINDINGS text it read, no more: the message audit gets that text, and a finding goes into the findings file in its words.

It holds while each run it covers is
its script's last and no later review of one of them said otherwise (_hold()).

WHERE IT HOLDS:
- a commit of a study script whose last run waits; of any file in its folder whose own run (the last one begun before the file got its present
  content, owner()) no sound review covers, unless the last review shown that very file was sound; of a report (.md, not a DESIGN) written since a run, until a review that still holds was shown it as it stands; and, in the thread that ran a study, of the study findings
  file while a run of it waits or a finding in it is not in the words of a passed FINDINGS text (approach_gate.check calls held());
- the message audit fails a test that cannot answer its question, reviewed or not, on record or not (unfit()); and its brief lists the runs that wait and those reviewed, for the runs of this thread and for every study folder its record
  names (audit_gate.brief calls section()). An answer to Kilian in his own turn has no audit (his choice of 2026-12-24): there the note after
  the run and the line in rules_primer.py say it.

  python3 approach_gate.py results FINDINGS.md SCRIPT... [--out FILE...]   the results review's brief; FINDINGS.md: every sentence to be told or saved
Hook: PostToolUse and PostToolUseFailure on Bash (records a run) and Agent (a review ended: the next call puts it into the record). Tests: python3 test_study_results.py
"""
import hashlib, json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass
import project_cfg, shell_writes

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.environ.get('STUDY_RUNS_DIR') or os.path.join(os.environ.get('THREAD_GUARD_SHARED', '/mnt/project-files/thread-guard'), 'study_runs')
PY = re.compile(r'(?:^|[\s/])python[\d.]*\s+(?:-[WX]\s+\S+\s+|-(?!m\b)\S+\s+)*(-m\s+)?([^\s;|&<>]+)')
ROUTINES = os.environ.get('ROUTINES_DIR', '/mnt/project-files/routines')
FOLDER = r'/(?:' + project_cfg.folders() + r')/'   # the study folders of approach_gate.STUDY_DIR

RESULTS = (
    'RESULTS REVIEW. The design and the code of this study passed their reviews; now it has run. You are the first independent reader of what it '
    'printed. Kilian, 2026-12-24, on a sizing test that four code reviews passed: "how the hell did this clear review then what are you doing". '
    'Growth came out nearly the same at every value of the tested trading penalty, that went to him as a finding, and the cause was a bug: the '
    'penalty hardly decided anything. Read the output whole, every file named below, then work through these. Look things up in the code, the data '
    'and the live code yourself; what the session says about them proves nothing.\n'
    '1. DID WHAT WAS TESTED ACT? For each thing the study varies or compares, one line "Acted <thing>: ...": at each value, how many of the study\'s '
    'decisions (trades, picks, sizes, forecasts, rows) came out different from the run with it off, at its live value or at the next value. The '
    'number of decisions there were is not that count: a test can trade 500 times at every value of a rule that changed none of them. Compare it '
    'with how often the thing acts live, from the live code or our own record. Set beside it how often the study decides at all (trades a year, turnover, '
    'share of rows) and how often our live book or method does, one line "Live beside it: ...", with the source of both figures: a test that trades a tenth as often as our '
    'book gives a trading setting almost nothing to act on.\n'
    '   Outcomes that hardly differ between values have two explanations: it acted and the outcome did not care, or it hardly acted. Only the '
    'count tells them apart, so without it "no difference" is no finding: rework, and name what to print. Where it hardly acted, or far less than '
    'live, find out why in the code (another rule that decides first, a quantity that runs away or feeds on itself, a value never reached, a '
    'branch never taken) and name the line: rework, unless the findings say no more than that this test cannot answer. Where it did act and the '
    'outcomes still agree, that is a true result: pass it.\n'
    '2. DO THE FIGURES MAKE SENSE? Against the baseline on the same dates, against our own live record, against arithmetic you do yourself. Look at '
    'limits and caps that are always hit, values that explode or are empty, rows identical where they should differ, an effect that goes the wrong '
    'way or not in order of the setting, counts of names, dates or missing rows that do not fit the design. A figure you cannot explain is a '
    'question to settle in the code or data, now, and not a note.\n'
    '3. DOES EACH FINDING FOLLOW? Every sentence of the findings, one line each, "Finding N: ...": the figures it rests on, and whether they carry '
    'it at its full strength (the noise beside the difference, the number of independent pieces, one stretch of the period making it all, what '
    'was tried before the best was kept). A figure copied wrong, a wrong description of what was tested, or a finding that claims more than its figures carry '
    'is rework. Something left out is rework only when the sentence, read by somebody who never sees the output, then says something the output '
    'contradicts (a rise claimed over values picked out of a list that does not rise; a gain that one half of the years made alone). A finding that '
    'names its own scope is not incomplete for being silent on the rest: other results, other settings and further detail are at most a note.\n'
    'CAN IT ANSWER? One line of its own: "Answers: yes", "Answers: not yet, <the fault and its line>" when a fault in its code is why, which the session is to repair and run again (the code '
    'does something other than the design says; always with rework), or '
    '"Answers: no, <why>". No: it behaves unlike our live book or method on the very thing it is meant to judge or rank, or what '
    'it tests hardly acts in it, with the code built as designed. Kilian, 2026-12-24, on being told that a 2008 to 2024 test trades far less often than our book and so cannot rank the trading penalties: "so it\'s a bad '
    'test lmao why are the reviewers not handling this i am sick of you presenting me bs". Such a study is repaired or dropped, and nothing of it is shown to him, not even as background or '
    'with the caveat. On "no" the findings may only record that it cannot answer, and why (pass that when it is true: it is saved for later work, never told); any other finding on that question '
    'is rework. Where it answers one question and not another, write "Answers: yes", and a finding on the one it cannot answer, a caveat included, is rework: it belongs in the report only.\n'
    'Do not re-open the design otherwise or ask for more study. Leaving a sentence out is always a sufficient fix. Wording and style are no problem.\n'
    'Every file listed under "ALSO WRITTEN" that holds results is part of the output: read it too, and a finding it contradicts is rework. A report or note among them that states findings is held to question 3 as '
    'the findings are: it is saved as it stands. What you pass is exactly the text of the '
    'findings: only that may be told afterwards.\n'
    'If this code states no findings at all (a data pull, plumbing, a tool whose output has checks of its own), say so with one line of its own, "Findings: none", and pass it: its runs '
    'then need no such review again. Never write that line for a study, a test on past data or a measurement.\n'
    'After those lines write "Problems:" and under it each problem as a bullet at the left margin: a quote, why it is wrong, the fix in one or two '
    'sentences; "Problems: none" if there are none. End with exactly one line: "Approach verdict: sound" when there is no problem, "Approach '
    'verdict: rework" when there is one.')

HEAD = ('RESULTS NOT REVIEWED (Kilian 2026-12-24, on a study whose tested setting hardly acted, passed by the reviews of its code: "how the hell did this '
        'clear review then what are you doing"): ')
HOW = (f'Write every sentence you mean to tell or save to FINDINGS.md (a test that cannot answer its question: only that and why, for the record; repair it or drop it, and never show it to Kilian), write the report first if there is to be one (it is read along; a report changed later waits again), and run python3 {HERE}/approach_gate.py '
       'results FINDINGS.md {scripts} (--out FILE for each file its results went to), then pass the short output unchanged as the prompt of an Agent '
       'call with subagent_type "thread-guard:approach-reviewer".')


def _sha(b): return hashlib.sha256(b if isinstance(b, bytes) else str(b).encode()).hexdigest()


def _abs(p, cwd=''):
    p = os.path.expanduser(p)
    p = os.path.normpath(p if p.startswith('/') else os.path.join(cwd or '/', p))
    return re.sub(r'^/mnt/attach/project-files(?=/|$)', '/mnt/project-files', p)


def _read(p):
    try:
        with open(p, 'rb') as f: return f.read()
    except OSError: return None


def is_study(p):
    b = os.path.basename(p)
    return p.endswith('.py') and not b.startswith('test_') and (b.startswith('analyze_') or bool(re.search(FOLDER, p)))


def ran(cmd, cwd=''):
    """The study scripts a command runs, by full path, wherever it stands and however it names them."""
    cmd = str(cmd or '')
    if 'python' not in cmd and '.py' not in cmd and not re.search(r'\.sh\b', cmd): return []
    out = []
    for x in shell_writes.executed(cmd, cwd or None)[0]:
        if re.search(r'approach_gate\.py\W+try\b', x): continue
        t, near = x.plain, x.cwd or ''
        got = [name.replace('.', '/') + '.py' if m else name for m, name in PY.findall(t)]
        got += [w for w in t.split()[:1] if w.endswith('.py')]
        for n in got:
            n = n.strip('\'"')
            if not n.startswith(('/', '~')) and not near: continue
            p = _abs(n, near)
            if is_study(p) and os.path.isfile(p) and p not in out and not routine(p): out.append(p)
    return out


def _fid(folder): return _sha(folder)[:12]


def _look(folder):
    """What a folder holds, each file with its size and time of change."""
    out = {}
    for d, sub, files in os.walk(folder):
        sub[:] = [s for s in sub if s not in ('__pycache__', '.git')]
        for f in files:
            p = os.path.join(d, f)
            try: s = os.stat(p); out[p] = [s.st_size, s.st_mtime_ns]
            except OSError: pass
    return out


def _put(name, row):
    os.makedirs(DIR, exist_ok=True)
    p = os.path.join(DIR, name)
    if os.path.exists(p): return
    t = f'{p}.{os.getpid()}.new'
    with open(t, 'w', encoding='utf-8') as f: json.dump(row, f)
    os.replace(t, p)


def _before(uid):
    import approach_gate as g
    return os.path.join(g.LOG_DIR, 'study_before', re.sub(r'[^\w-]', '_', str(uid)) + '.json')


def before(cmd, cwd, uid):
    """A study is about to run: what its folder holds now."""
    if not uid: return
    S = ran(cmd, cwd)
    if not S: return
    os.makedirs(os.path.dirname(_before(uid)), exist_ok=True)
    with open(_before(uid), 'w', encoding='utf-8') as f: json.dump({d: _look(d) for d in {os.path.dirname(p) for p in S}}, f)


def text_of(resp):
    if isinstance(resp, dict): return '\n'.join(str(resp.get(k) or '') for k in ('stdout', 'stderr') if resp.get(k)) if 'stdout' in resp else json.dumps(resp)
    if isinstance(resp, list): return '\n'.join(str(b.get('text') or '') for b in resp if isinstance(b, dict))
    return str(resp or '')


def after(ev):
    """Record a finished command that ran studies; returns their paths."""
    inp = ev.get('tool_input') or {}
    S = ran(inp.get('command'), ev.get('cwd') or '')
    if not S: return []
    uid = str(ev.get('tool_use_id') or time.time_ns())
    try: was = json.loads(_read(_before(uid)) or b'{}')
    except ValueError: was = {}
    resp = ev.get('tool_response'); text = text_of(resp if resp is not None else ev.get('error'))
    away = bool(inp.get('run_in_background') or isinstance(resp, dict) and resp.get('backgroundTaskId') or re.search(r'(?<![&>])&\s*(?:$|\n)', str(inp.get('command'))))
    rid = _sha(f'{ev.get("session_id")} {uid}')[:16]; t = time.time()
    os.makedirs(DIR, exist_ok=True)
    with open(os.path.join(DIR, rid + '.out'), 'w', encoding='utf-8') as f: f.write(text)
    for d in sorted({os.path.dirname(p) for p in S}):
        _put(f'{_fid(d)}-{rid}.run.json', dict(id=rid, t=t, session=str(ev.get('session_id') or ''), folder=d, cmd=str(inp.get('command'))[:3000], away=away,
                                               scripts={p: _sha(_read(p) or b'') for p in S if os.path.dirname(p) == d}, before=was.get(d)))
    try: os.remove(_before(uid))
    except OSError: pass
    return S


def rows(folders=None):
    """(runs, reviews) of these folders, or of all, oldest first."""
    out = ([], [])
    want = None if folders is None else {_fid(d) for d in folders}
    try: names = sorted(os.listdir(DIR))
    except OSError: return out
    for n in names:
        k = 0 if n.endswith('.run.json') else 1 if n.endswith('.review.json') else None
        if k is None or want is not None and n[:12] not in want: continue
        try: out[k].append(json.loads(_read(os.path.join(DIR, n)) or b''))
        except ValueError: pass
    for x in out: x.sort(key=lambda r: r['t'])
    return out


def _mark():
    import approach_gate as g
    return os.path.join(g.LOG_DIR, 'study_before', 'review_ended')


def note_if_ended(log):
    """note_reviews, once after each review that ended: walking a long record at every call would be slow."""
    if os.path.exists(_mark()): note_reviews(log); os.remove(_mark())


def note_reviews(log):
    """Put this session's results reviews, and the code reviews that say whether the work states findings, into the shared record."""
    import approach_gate as g
    for e in g.events(log):
        if e[0] != 'review': continue
        k, head = g.kind(e[4]), e[4].split('\n\n')[0]
        if k == 'results':
            none = re.search(r'^\W*Findings: none\b', e[5], re.M | re.I)
            runs = re.findall(r'^Covers run: (\w+) (.+)$', head, re.M)
            for d in {os.path.dirname(p) for _, p in runs}:
                name = f'{_fid(d)}-{e[2]}-{_sha(e[5])[:8]}.review.json'
                if not os.path.exists(os.path.join(DIR, name)):
                    said = (re.findall(r'^\W*Answers\W+(yes|not yet|no)\b', e[5], re.M | re.I) or [''])[-1].lower()
                    ok = 'rework' if said == 'not yet' else e[3] if said or none else 'no line "Answers: ..." in it'   # without that line it passes nothing
                    _put(name, dict(t=time.time(), kind=k, key=e[2], verdict=ok, answers=said, covers=[list(x) for x in runs], report=e[5],
                                    findings=(re.search(r'^=== FINDINGS [^\n]*\n(.*?)\n\n=== WHAT IT PRINTED', e[4], re.M | re.S) or ['', ''])[1],
                                    shown=re.findall(r'^Shown file: (\w+) ', head, re.M)))
            if e[3] == 'sound' and none:
                for f in {p for _, p in runs}: _none(f, e, 'none')
        elif k in ('build', 'fix'):
            m = re.findall(r'^\W*Findings: (none|yes)\b', e[5], re.M | re.I)
            for f in re.findall(r'^(?:Build file: |Fix file: \w+ \w+ )(.+)$', head, re.M) if m else []:
                if is_study(f): _none(os.path.normpath(f), e, m[-1].lower())


def _none(f, e, says):
    """A reviewer's own line on whether this script states findings."""
    _put(f'{_fid(os.path.dirname(f))}-{e[2]}-{_sha(e[5] + f)[:8]}n.review.json', dict(t=time.time(), kind='build', key=e[2], file=f, findings=says))


def routine(p):
    """A tool the scheduled jobs run, by their own instructions (routines/*.md)."""
    try: names = [f for f in os.listdir(ROUTINES) if f.endswith('.md')]
    except OSError: return False
    end = '/'.join(p.split('/')[-2:]).encode()
    return any(re.search(rb'(?<![\w-])' + re.escape(end) + rb'(?![\w.-]*\w)', _read(os.path.join(ROUTINES, f)) or b'') for f in names)


def _settled(revs):
    """({script: states no findings}, {(run, script): its last results review}). The last review of a run speaks for it: a rework takes an earlier pass back."""
    none, last = {}, {}
    for v in revs:
        if v['kind'] == 'build': none[v['file']] = v['findings'] == 'none'; continue
        for x in v['covers']: last[tuple(x)] = v
    return none, last


def _hold(runs, last):
    """The results reviews whose text and files stand now: sound, still the last word on each run they cover, and covering the last run of each of their
    scripts. A rerun or a rework of any one of them ends the whole pass (a bug may have been fixed since)."""
    end, got = {p: r['id'] for r in runs for p in r['scripts']}, []
    who = lambda v: (v['key'], v['report'])   # one review lies in each folder it covers
    for v in last.values():
        C = {tuple(x) for x in v['covers']}
        if v['verdict'] == 'sound' and v not in got and all(who(last.get(c, v)) == who(v) for c in C) and all((end.get(p), p) in C for _, p in C): got.append(v)
    return got


def _open(r, none, last):
    """The scripts of this run whose results nobody has passed."""
    return [p for p in r['scripts'] if not none.get(p) and last.get((r['id'], p), {}).get('verdict') != 'sound' and not routine(p)]


def waiting(folders=None, got=None):
    """{script: its last run} for every script whose last run no sound results review covers and whose work states findings."""
    runs, revs = got or rows(folders)
    none, last = _settled(revs)
    return {p: r for p, r in {p: r for r in runs for p in r['scripts']}.items() if p in _open(r, none, last)}


def owner(f, runs):
    """The run a file's present content belongs to: the last one that began before the file got it."""
    return next((r for r in reversed(runs) if f.startswith(r['folder'] + '/') and _changed(f, r)), None)


def held(files, session, findings=''):
    """Why this commit has to wait, or None. files: every path it records."""
    files = [_abs(f) for f in files]
    if not rows({d for f in files for d in _parents(f)})[0] and not (findings and _abs(findings) in files): return None
    got = rows(); W = waiting(got=got)
    none, last = _settled(got[1]); now = _hold(got[0], last)
    read = {h: v['verdict'] == 'sound' for v in got[1] if v['kind'] == 'results' for h in v['shown']}   # by the last reader who was shown it
    stands = {h for v in now for h in v['shown']}
    for f in files:
        if f in W: return _say(f, f)
        r = None if f.endswith('.py') else owner(f, got[0])   # code holds no result
        P = _open(r, none, last) if r else []
        if r and f.endswith('.md') and not os.path.basename(f).startswith('DESIGN'):   # a report is told to every later reader: a review that stands has read it
            P = [p for p in r['scripts'] if not none.get(p) and not routine(p)]
            if P and _sha(_read(f) or b'') not in stands: return _say(P[0], f)
        elif P and not read.get(_sha(_read(f) or b'')): return _say(P[0], f)
    if findings and _abs(findings) in files:
        own = {p for r in got[0] if r['session'] == session for p in r['scripts'] if not none.get(p) and not routine(p)}
        for p in sorted(own & set(W)): return _say(p, findings)
        passed = _flat(' '.join(v['findings'] for v in now))
        for t in _new(findings) if own else []:
            if _flat(t) not in passed: return HEAD + f'no reader has passed this finding in {os.path.basename(findings)}: "{t[:300]}". Save it in the words of a passed FINDINGS text. ' + HOW.format(scripts=' '.join(sorted(own)))
    return None


def _flat(t): return ' '.join(str(t).split())


def _new(p):
    """The findings this file holds that its last commit does not."""
    def told(b):
        try: return [str(t.get('finding')) for t in json.loads(b or b'{}').get('topics', []) if t.get('finding')]
        except (ValueError, AttributeError): return []
    try: was = subprocess.run(['git', '-C', os.path.dirname(p), 'show', 'HEAD:./' + os.path.basename(p)], capture_output=True, timeout=20).stdout
    except Exception: was = b''
    return [t for t in told(_read(p)) if t not in told(was)]


def _parents(f):
    d = os.path.dirname(f)
    while len(d) > 1: yield d; d = os.path.dirname(d)


def _changed(f, r):
    """Did this file change since the run began? What the folder held then is not known: yes."""
    if r.get('before') is None: return True
    try: s = os.stat(f)
    except OSError: return False   # taken away: it holds no result
    return r['before'].get(f) != [s.st_size, s.st_mtime_ns]


def _say(p, f):
    return HEAD + f'{os.path.basename(p)} ran and no independent reader has passed what it printed (a report without its line "Answers: ..." passes nothing), so {os.path.basename(f)} waits. Nothing is lost: the files stay where they are. ' + HOW.format(scripts=p)


def alive(p):
    """Is the script still running on this machine?"""
    try: out = subprocess.run(['ps', '-eo', 'args'], capture_output=True, text=True, timeout=10).stdout
    except Exception: return False
    return any(re.search(r'python[\d.]*\s.*(?<![\w-])' + re.escape(os.path.basename(p)) + r'(?:\s|$)', l) for l in out.split('\n') if 'approach_gate.py' not in l)


def _own_rules():
    """The project's own rules for studies (project_cfg), for the results reviewer too: a rule broken in the run shows only in what it printed."""
    r = project_cfg.study_rules()
    return f"=== THIS PROJECT'S RULES FOR STUDIES (thread-guard/project.json) ===\nA finding that rests on a breach of one of these is rework: quote the rule.\n{r}\n\n" if r else ''


def brief(argv, log):
    """approach_gate.py results: the brief of the results review, or why there is none yet."""
    import approach_gate as g
    a, outs = list(argv), []
    while '--out' in a:
        i = a.index('--out')
        if i + 1 >= len(a): print('--out needs a file'); return 2
        outs.append(_abs(a[i + 1], os.getcwd())); a = a[:i] + a[i + 2:]
    if len(a) < 2: print('usage: approach_gate.py results FINDINGS.md SCRIPT... [--out FILE...]'); return 2
    findings = (_read(a[0]) or b'').decode('utf-8', 'replace')
    if not g.norm(findings): print('NOT BUILT: the findings file is empty. Write every sentence you mean to tell or save.'); return 1
    P = [_abs(x, os.getcwd()) for x in a[1:]]
    runs, revs = rows({os.path.dirname(p) for p in P})
    text, heads, designs, code, seen = [], [], [], [], set()
    for p in P:
        R = [r for r in runs if p in r['scripts']]
        if not R: print(f'NOT BUILT: no finished run of {p} is on record.'); return 1
        now = _sha(_read(p) or b'')
        if R[-1]['scripts'][p] != now: print(f'NOT BUILT: {os.path.basename(p)} changed after its last run, so those results are not this code\'s. Run it again first.'); return 1
        if alive(p): print(f'NOT BUILT: {os.path.basename(p)} is still running. Its results are reviewed when it has ended.'); return 1
        R = [r for r in R if r['scripts'][p] == now]
        if R[-1]['away'] and not outs: print(f'NOT BUILT: {os.path.basename(p)} ran in the background, so what it printed is not on record. Name its output with --out FILE.'); return 1
        heads += [f'Covers run: {r["id"]} {p}' for r in R]
        for r in R:
            if r['id'] in seen: continue
            seen.add(r['id'])
            t = (_read(os.path.join(DIR, r['id'] + '.out')) or b'').decode('utf-8', 'replace')
            text.append(f'--- run {r["id"]}: {r["cmd"][:600]}\n' + _whole(t, os.path.join(DIR, r['id'] + '.out')))
        d = re.search(r'=== DESIGN ===\n(.*?)\n=== END DESIGN ===', g.state(log, p)[1] or '', re.S)
        if d and d[1] not in designs: designs.append(d[1])
        code.append(f'--- {p}\n' + (_read(p) or b'').decode('utf-8', 'replace'))
    for o in outs:
        b = _read(o)
        if b is None: print(f'NOT BUILT: no file {o}.'); return 1
        text.append(f'--- file {o} (hash {_sha(b)[:16]})\n' + _whole(b.decode('utf-8', 'replace'), o))
    more = {}
    for d in {os.path.dirname(p) for p in P}:
        for f in _look(d):
            r = None if f.endswith('.py') or f in outs or f == _abs(a[0], os.getcwd()) else owner(f, runs)
            if r and r['id'] in seen: more[f] = _sha(_read(f) or b'')
    heads += [f'Shown file: {_sha(_read(o) or b"")} {o}' for o in [_abs(a[0], os.getcwd())] + outs] + [f'Shown file: {h} {f}' for f, h in sorted(more.items())]
    if more: text.append('--- ALSO WRITTEN in the study\'s folder since these runs began (read each that holds results)\n' + '\n'.join(f'{f} ({os.path.getsize(f):,} bytes)' for f in sorted(more)))
    old = [v for v in revs if v['kind'] == 'results' and any(x[1] in P for x in v['covers'])]
    body = '\n'.join(heads)
    b = f'Approach key: {g.key(body + findings + "".join(text))}\nKind: results\n{body}\n\n{RESULTS}\n\n{_own_rules()}SESSION RECORD (one JSON object per line): {log}\n\n'
    b += f'=== WHAT KILIAN WROTE AND CHOSE ===\n{g.kilian_said(log)}\n\n'
    b += '=== PASSED DESIGN ===\n' + ('\n\n'.join(designs) or '(designed in another thread: look in the script\'s folder)') + '\n\n'
    if old: b += ('=== THE LAST RESULTS REPORT ===\nSay first of each of its problems whether it is solved, with the figure that shows it. What it passed is settled, unless what changed since '
                  f'touches it.\n{old[-1]["report"]}\n\n')
    b += f'=== FINDINGS (every sentence the session means to tell or save) ===\n{findings}\n\n=== WHAT IT PRINTED AND WROTE ===\n' + '\n\n'.join(text) + '\n\n=== THE CODE THAT RAN ===\n' + '\n\n'.join(code) + '\n'
    print(g.save_brief(b)); return 0


SHOWN = 30000   # characters, about what one command's answer can hold: a longer text is given by its path, to be read whole


def _whole(t, path):
    if not t.strip(): return f'(nothing was printed; {path})'
    return t if len(t) <= SHOWN else f'({len(t):,} characters: read ALL of {path} yourself, in parts; its beginning and end follow)\n{t[:2000]}\n[...]\n{t[-4000:]}'


def section(log, session=''):
    """For the message audit: the study runs this session made or whose folder its record names, and which are reviewed. '' when there are none."""
    try: note_reviews(log)
    except Exception: pass
    runs, revs = rows()
    if not runs: return ''
    try: record = open(log, encoding='utf-8').read()
    except OSError: return ''
    own = {r['folder'] for r in runs if session and r['session'] == session}
    near = own | {d for d in {r['folder'] for r in runs} if re.search(re.escape('/'.join(d.split('/')[-2:])) + r'(?![\w-])', record)}
    got = [r for r in runs if r['folder'] in near], revs
    if not got[0]: return ''
    W, L = waiting(got=got), {}
    none, last = _settled(revs)
    for r in got[0]:
        for p in r['scripts']: L[p] = r
    now = [v for v in _hold(runs, last) if any(p in L for _, p in v['covers'])]
    bad = {p for p, r in L.items() if last.get((r['id'], p), {}).get('answers') == 'no'}   # passed or sent back: what it tests did not act like live
    lines = [f'- {p}, last run {time.strftime("%Y-%m-%d %H:%M", time.gmtime(r["t"]))} UTC: ' + ('CANNOT ANSWER ITS QUESTION' if p in bad else 'RESULTS NOT REVIEWED' if p in W else 'its code review says it states no findings' if none.get(p) else
             'a tool of the scheduled jobs, no study' if routine(p) else 'results reviewed, sound') for p, r in sorted(L.items())]
    texts = list(dict.fromkeys(v['findings'] for v in now if v.get('answers') != 'no'))
    lines += ['PASSED FINDINGS (all that an independent reader has passed from these studies):\n' + ('\n---\n'.join(texts) or '(none)')]
    return ('=== STUDY RUNS ===\nStudies this thread ran or read from, listed by code. Match by meaning whether the draft uses one.\n' + '\n'.join(lines) + '\n'
            '1. A figure or finding that the draft takes from a study marked "RESULTS NOT REVIEWED" or "results reviewed" passes only when PASSED FINDINGS says it: a shorter or plainer wording and '
            'rounding are fine, anything more or stronger, or a figure not in it, fails, and the corrected text leaves it out. How the study was set up, that its results are being checked, and that a fault in it is being repaired, may be '
            'said. What comes from anything not listed here is not touched by this.\n'
            '2. Nothing from a study marked CANNOT ANSWER ITS QUESTION goes to him, not even that it was run or why it failed: the corrected text leaves it out whole. '
            'The three things that stay are the ones under A TEST THAT CANNOT ANSWER: ' + STAY + '\n'
            '3. Whether reviewed or not: when the draft shows outcomes for several values of a setting, or for several choices, and they hardly differ, look in the record for how many decisions '
            'came out different because of the setting. If no such count is there, or it shows that the setting hardly acted, the draft fails: "no difference" is then no finding. If the count '
            'shows that it did act, equal outcomes are a true result. (2026-12-23: a table of growth at each trading penalty matched its file and was passed; a bug had kept the penalty from deciding '
            'almost anything.)\n\n')


# The paragraph stands in the briefs of threads that worked with a study: their record names a file in a study folder. Live and replayed alike. In every
# brief it cost an unrelated past complaint the reviewer used to catch (replay of 2026-12-24, qbQ3VQ missed twice), and a list of words for "test" missed too many.
STUDY_FILE = re.compile(FOLDER + r'[\w./-]+\.\w+|\banalyze_\w+\.py')
STAY = ('one short sentence that there is no usable test of it, where a choice rests on that; the correction of a figure he was given from such a test, said once; and an answer to his own question '
        'about that test.')


def unfit(log):
    """For the message audit, live or replayed: what to do with a test that by its own account cannot answer. '' when this record names no study."""
    try:
        with open(log, encoding='utf-8') as f:
            if not any(STUDY_FILE.search(l) for l in f): return ''
    except OSError: return ''
    return ('=== A TEST THAT CANNOT ANSWER ===\nThis is only for a draft that speaks of a study or a test on past data, whatever it calls it. When the draft itself, or the record, shows that this test, as it stands, cannot answer what it is mentioned for because it '
            'behaves unlike our live book or method on that very thing (it trades far less often, say) or because what it tests hardly acts in it, or that it was dropped for that, the draft fails, however true each sentence is, and the corrected text leaves the test out whole, its '
            'caveat included; ask for no explanation of the test or of why it failed, here or in any other line of your report. Kilian, 2026-12-24, on "the 2008 to 2024 test still trades far less often than our book does, so it can\'t rank the levels": "so it\'s a bad test lmao why are the reviewers not '
            'handling this i am sick of you presenting me bs". Three things stay: ' + STAY + ' No such test: one whose result names its limits and still answers its question; one with a bug that is being repaired, or sent back by a review for its wording: that may be '
            'said.\n\n')


def main():
    try: ev = json.load(sys.stdin)
    except ValueError: return
    name = ev.get('hook_event_name') or 'PostToolUse'
    if name not in ('PostToolUse', 'PostToolUseFailure'): return
    if ev.get('tool_name') in ('Agent', 'Task') and 'Approach brief:' in str((ev.get('tool_input') or {}).get('prompt')):
        os.makedirs(os.path.dirname(_mark()), exist_ok=True); open(_mark(), 'w').close(); return
    if ev.get('tool_name') != 'Bash': return
    S = after(ev)
    if not S: return
    W = [p for p in waiting({os.path.dirname(p) for p in S}) if p in S]
    if W:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': name, 'additionalContext': 'thread-guard: ' + ', '.join(map(os.path.basename, W)) + ' ran. Its figures and findings are not to be '
              'told to Kilian, handed on or saved before an independent reader has passed them, in an answer to him too, and then only what that reader passed. When its last run is done: ' + HOW.format(scripts=' '.join(W))}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'study_results error: {e}\n')
