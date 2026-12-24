#!/usr/bin/env python3
"""Tests for study_scope.py: a study's code waits for a design that pins down what is measured over what (RULES 63, 66)."""
import testenv  # noqa: F401  (first: never touch the live record)
import contextlib, io, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import approach_gate as g, study_results, study_scope as s

fails = []
def ok(cond, name):
    if not cond: fails.append(name)
def has(L, *words): return any(all(w in x for w in words) for x in L)


T = tempfile.mkdtemp(prefix='tg_scope_')
study_results.ROUTINES = os.path.join(T, 'routines'); os.makedirs(study_results.ROUTINES)
D = os.path.join(T, 'adhoc', 'rally'); os.makedirs(D)
HIS = 'i also want to keep put no news sector rallies like the abt one after midterms'
NEAR, GROUP = 'the 10 device makers closest in market value', 'the whole health care equipment and services group'
RULE = f'Rule: sector gap | companies: US stocks over $2bn | dates: month-ends 2010-2024 | peers: {NEAR}\n'
def measure(peers=NEAR, name='sector rally', more=''): return f'Measure: {name} | companies: US stocks over $2bn | dates: month-ends 2010-2024 | peers: {peers}{more}\n'
def case(says='sector rally', fig='3.8%', src='abt.csv', words='no news sector rallies like the abt one after midterms', m='sector rally'):
    return f'Case: "{words}" | measure: {m} | he calls it: sector rally | comes out as: {says} | figures: {fig} on 2026-11-04 | from: {src}\n'
HEAD, FILES = '# Rally\nAsk: his words.\n', '## Files\nanalyze_rally.py, test_rally.py\n'
GOOD = HEAD + RULE + measure() + case() + FILES
with open(os.path.join(D, 'abt.csv'), 'w') as f: f.write('date,middle peer,group median\n2026-11-04,3.8,1.5\n')
WHERE = os.path.join(D, 'DESIGN.md')

# --- the failure of 2026-12-24: a device makers' rally, Abbott's of Nov 4, measured on the whole health care group ---
wide = HEAD + RULE + measure(GROUP) + case() + FILES
ok(has(s.missing(wide), 'sector rally', 'peers', GROUP, NEAR), 'abbott: other peers than the rule, unexplained, is refused')
ok(has(s.missing(HEAD + RULE + measure(GROUP) + 'Difference: sector rally | peers: more companies\n' + case('stock alone', '1.5%') + FILES), 'he calls it "sector rally"', 'stock alone'),
   'abbott: also when explained, once his rally comes out as the stock alone')
ok(has(s.missing(HEAD + RULE + 'The saved study\'s stocks, dates and peers, nothing changed.\n' + case() + FILES), 'no Measure line'), 'abbott: the design as it was written then')
ok(has(s.missing(HEAD + RULE + measure('') + case() + FILES), 'peers are not given'), 'abbott: the peers of the test left open')

# --- what a design needs ---
ok(s.missing(GOOD) == [], 'a full design passes: ' + str(s.missing(GOOD)))
ok(s.missing(GOOD.replace('Rule:', '- **Rule:**').replace('Measure:', '- **Measure**:').replace('Case:', '* Case:')) == [], 'as a bold list too')
ok(s.missing(wide.replace('Case:', 'Difference: sector rally | peers: the live rule moves to the group next month\nCase:')) == [], 'a reason given for a difference: the reviewer judges it')
ok(has(s.missing(HEAD + RULE + measure() + FILES), 'no Case line'), 'his case is asked for')
ok(s.missing(HEAD + RULE + measure() + 'No case raised: read this thread and the project chat.\n' + FILES) == [], 'none raised can be said')
ok(has(s.missing(HEAD + measure() + case() + FILES), 'no Rule line') and s.missing(HEAD + 'No rule tested: it counts how often it happens.\n' + measure() + case() + FILES) == [], 'a study of no rule says so')
ok(has(s.missing(HEAD + RULE + RULE.replace('sector gap', 'own gap') + measure() + case() + FILES), 'of:'), 'two rules: which one is judged')
ok(s.missing(HEAD + RULE + RULE.replace('sector gap', 'own gap').replace(NEAR, 'none, its own past') + measure(more=' | of: sector gap') + case() + FILES) == [], 'two rules, named')
ok(has(s.missing(HEAD + RULE + measure() + case(m='rally size') + FILES), 'not one of the Measure lines'), 'a case goes through a named measure')
ok(s.missing(HEAD + 'Measures nothing: it downloads prices.\n' + FILES) == [] and s.missing(HEAD + 'Measures nothing:\n' + FILES), 'a data pull says so, with its reason')
ok(s.missing(HEAD + 'Measurement unchanged: a crash on an empty file.\n' + FILES, True) == [] and s.missing(HEAD + 'Measurement unchanged: a crash.\n' + FILES), 'unchanged: only for code that exists')

# --- real words and real numbers ---
ok(s.unproven(GOOD, [HIS], [], WHERE) == [], 'the figure stands in the data file: ' + str(s.unproven(GOOD, [HIS], [], WHERE)))
ok(has(s.unproven(GOOD, ['something else'], [], WHERE), 'not his words'), 'made-up words are refused')
ok(has(s.unproven(GOOD.replace('3.8%', '4.1%'), [HIS], [], WHERE), '4.1'), 'a figure no source shows is refused')
ok(has(s.unproven(GOOD.replace('abt.csv', 'gone.csv'), [HIS], [], WHERE), 'gone.csv'), 'a source that is not there')
with open(WHERE, 'w') as f: f.write('3.8')
ok(has(s.unproven(GOOD.replace('abt.csv', 'DESIGN.md'), [HIS], [], WHERE), 'names no script'), 'the design is no source of itself')
py = os.path.join(T, 'case_abt.py')
with open(py, 'w') as f: f.write('print(3.8)\n')
bypy = GOOD.replace('abt.csv', py)
ok(has(s.unproven(bypy, [HIS], [], WHERE), '3.8'), 'a number typed into a script proves nothing')
ok(s.unproven(bypy, [HIS], [(f'python3 {py}', 'middle peer 3.8')], WHERE) == [], 'what the script printed does')
for c in (f'cat {py}', f'grep -n print {py}', f'sed -n 1,5p {py}', f'python3 /x/thread-guard/hooks/approach_gate.py try python3 {py}'):
    ok(has(s.unproven(bypy, [HIS], [(c, 'print(3.8)')], WHERE), '3.8'), 'nor what reading or trying it shows: ' + c)
ok(s.unproven(bypy, [HIS], [(f'cd {T} && python3 -u case_abt.py | tail -3', '3.8')], WHERE) == [], 'a run after a cd, piped, does')
ok(has(s.unproven(bypy, [HIS], [('python3 other.py', '3.8')], WHERE), '3.8'), 'what another one printed does not')
ok(s.figures('1,250 of 3.8% on 2026-11-04, 11.') == ['1250', '3.8', '11'], 'figures: ' + str(s.figures('1,250 of 3.8% on 2026-11-04, 11.')))


# --- the gate ---
class Rec:
    def __init__(self, wake=True):
        self.n, self.path = 0, os.path.join(os.environ['THREAD_GUARD_LOG_DIR'], f'scope-{len(os.listdir(os.environ["THREAD_GUARD_LOG_DIR"]))}.jsonl')
        open(self.path, 'w').close()
        if wake: self.w({'type': 'user', 'message': {'role': 'user', 'content': '<wake reason="mention"><message from="human" author="Kilian" id="cmsg_1">x</message></wake>'}})
        self.call('mcp__hearthbot__read_messages_by_id', {'message_ids': ['cmsg_1']}, json.dumps(dict(messages=[dict(id='cmsg_1', author='user', body=HIS, created_at='2026-12-24T15:28:00Z', thread_id='cmsg_T')])))
    def w(self, d):
        with open(self.path, 'a') as f: f.write(json.dumps(d) + '\n')
    def call(self, name, inp, out):
        self.n += 1
        self.w({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': f'u{self.n}', 'name': name, 'input': inp}]}})
        self.w({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f'u{self.n}', 'content': out}]}})
    def ask(self, tool, **inp): return g.check(tool, inp, self.path, T) or ''
    def cli(self, *a):
        o = io.StringIO()
        with contextlib.redirect_stdout(o): rc = g.main([*a, '--log', self.path])
        return rc, o.getvalue()


import subprocess
def git(*a): subprocess.run(['git', '-c', 'user.email=t@t', '-c', 'user.name=t', '-c', 'commit.gpgsign=false', '-C', D, *a], capture_output=True, check=True)
HIT = 'WHAT IS IT MEASURED OVER'
code, copy = os.path.join(D, 'analyze_rally.py'), os.path.join(T, 'scratch', 'analyze_rally.py'); os.makedirs(os.path.dirname(copy))
def put(p, t):
    with open(p, 'w') as f: f.write(t)
r = Rec(); put(WHERE, wide)
ok(HIT in r.ask('Write', file_path=copy, content='x = 1\n'), 'a scratch copy cannot be written first')
ok(HIT in r.ask('Bash', command=f"cat > {code} <<'E'\nx = 1\nE"), 'nor the study itself, by a command')
rc, out = r.cli('scope', WHERE); ok(rc == 1 and 'NOT RECORDED' in out and GROUP in out, 'abbott: its design is not recorded')
put(copy, 'print(1)\n')   # written by some way no check saw
TRY = 'python3 /x/thread-guard/hooks/approach_gate.py try '
RUNS = (f'python3 {copy}', f'cd {os.path.dirname(copy)} && python3 analyze_rally.py', TRY + f'python3 {copy}', f'cd {os.path.dirname(copy)} && ' + TRY + '--writes /tmp/o python3 analyze_rally.py')
for c in RUNS: ok(HIT in r.ask('Bash', command=c), 'not run either: ' + c)
ok(HIT not in r.ask('Write', file_path=py, content='x'), 'a scratch script that works the case is free')
ok(HIT not in r.ask('Write', file_path=WHERE, content='x') and HIT not in r.ask('Bash', command=f'grep -n x {copy}'), 'so are the design and reading')
put(WHERE, GOOD); rc, out = r.cli('scope', WHERE); ok(rc == 0 and 'analyze_rally.py' in out, 'a full design is recorded ' + out)
ok(HIT not in r.ask('Write', file_path=copy, content='x = 1\n') and not any(HIT in r.ask('Bash', command=c) for c in RUNS), 'and opens writing and running')
ok(HIT in r.ask('Write', file_path=os.path.join(D, 'analyze_other.py'), content='x'), 'of the files it names only')
ok(HIT not in Rec(False).ask('Write', file_path=copy, content='x'), 'a scheduled run with no thread is not held')

# --- a scratch copy of planned study code under a name no study has (chain.py) is held as well ---
r2 = Rec(); plan, home, scr = os.path.join(D, 'CHAIN.md'), os.path.join(D, 'chain.py'), os.path.join(T, 'scratch', 'chain.py')
CHAIN = GOOD.replace('analyze_rally.py', 'chain.py')
ok(HIT not in r2.ask('Write', file_path=scr, content='x'), 'before any design names it, it is a scratch file like any other')
for how in (lambda: r2.call('Write', {'file_path': plan, 'content': CHAIN}, 'ok'), lambda: r2.call('Bash', {'command': f"cat > {plan} <<'E'\nx\nE"}, '')):
    r2 = Rec(); put(plan, CHAIN); how(); put(scr, 'print(1)\n')
    ok(HIT in r2.ask('Write', file_path=scr, content='x') and HIT in r2.ask('Bash', command=f"cat > {scr} <<'E'\nx\nE"), 'its scratch copy cannot be written')
    ok(HIT in r2.ask('Bash', command=f'python3 {scr}') and HIT in r2.ask('Bash', command=f'cd {T}/scratch && python3 chain.py') and HIT in r2.ask('Bash', command=TRY + f'python3 {scr}'), 'nor run, nor tried')
    ok(HIT not in r2.ask('Bash', command=f'grep -n x {scr}') and HIT not in r2.ask('Write', file_path=os.path.join(T, 'scratch', 'other.py'), content='x'), 'reading it and other scratch files are free')
    rc, out = r2.cli('scope', plan)
    ok(rc == 0 and HIT not in r2.ask('Write', file_path=scr, content='x') and HIT not in r2.ask('Write', file_path=home, content='x') and HIT not in r2.ask('Bash', command=TRY + f'python3 {scr}'), 'until the design is recorded ' + out)
P = '/mnt/project-files/valuation/adhoc/'
row = [dict(files=['refresh.py'], paths=[P + 'a/refresh.py'])]
ok(s.covered(P + 'a/refresh.py', row) and s.covered('/tmp/x/refresh.py', row) and not s.covered(P + 'b/refresh.py', row), 'one name in two study folders is two files')
ok(s.covered(P + 'a/refresh.py', [dict(files=['adhoc/a/refresh.py'], paths=['/tmp/w/adhoc/a/refresh.py'])]) and not s.covered(P + 'b/refresh.py', [dict(files=['adhoc/a/refresh.py'], paths=['/tmp/w/adhoc/a/refresh.py'])]), 'a design kept in a scratch folder names it by its folder')

# --- code no design names is known by what it does: it computes on market history ---
s.STUDIES = os.path.join(T, 'wrds', 'code'); os.makedirs(s.STUDIES); put(os.path.join(s.STUDIES, 'panel.py'), 'x = 1\n')
W = "import pandas as pd\nd = pd.read_parquet('/mnt/project-files/wrds/work/crsp.parquet')\n"
STAT, LOOK = W + "print(d.groupby('peer').ret.median())\n", W + 'print(d.columns, len(d), d.head(), d.isna().sum())\n'
COUNT = "import glob\nprint(sum(1 for f in glob.glob('/mnt/project-files/valuation/runs/*/ABT/result.json')))\n"
sx, tool_, plan3 = os.path.join(T, 'scratch', 'x.py'), os.path.join(T, 'scratch', 'tool.py'), os.path.join(D, 'THIRD.md')
def inline(code): return f"cd {T} && python3 - <<'E'\n{code}E"
def held(r, code, name='x.py'):
    p = os.path.join(T, 'scratch', name); put(p, code)
    return [HIT in r.ask('Write', file_path=p, content=code), HIT in r.ask('Bash', command=f"cat > {p} <<'E'\n{code}E"), HIT in r.ask('Bash', command=f'python3 {p}'), HIT in r.ask('Bash', command=inline(code))]
r3 = Rec()
ok(all(held(r3, STAT)), 'gap: a scratch study is held before any design, written, run or typed in ' + str(held(r3, STAT)))
for n, c in (('a study loader', 'import panel as p\nprint(p.x.median())\n'), ('an earlier study', 'import analyze_sector_multiple as am\nprint(am.d.mean())\n'), ('our runs across dates', "import glob, statistics\nprint(statistics.median(len(f) for f in glob.glob('/mnt/project-files/valuation/runs/*/ABT/result.json')))\n"),
             ('a folder kept in a name', "import pandas as pd\nW = '/mnt/project-files/wrds'\nprint(pd.read_parquet(f'{W}/work/sectors.parquet').cap.sum())\n"), ('an earlier study run as text', "exec(open('/mnt/project-files/wrds/code/ma_wave_test.py').read())\nprint(c.mean())\n"),
             ('a replay of the book', 'import kelly_book_replay as KB\nprint(KB.x.std())\n'),
             ("the project's own price loader", "import multiple_remark as M, statistics\nprint(statistics.median(M.closes('ABT').values()))\n"), ('its saved prices', "import numpy as np, pandas as pd\nprint(np.nanmedian(pd.read_csv(f'{V}/data/daily_2026.csv')))\n"),
             ('prices from the web', "import yfinance as y\nprint(y.download('ABT').Close.pct_change())\n"), ('a joined path', "import os, pandas as pd\nprint(pd.read_parquet(os.path.join(R, 'wrds', 'work', 'c.parquet')).ret.corr(x))\n")):
    ok(all(held(r3, c)), f'gap: also by {n} ' + str(held(r3, c)))
ok(HIT in r3.ask('Bash', command=f'python3 -c "import pandas as pd; print(pd.read_parquet(\'/mnt/project-files/wrds/work/a.parquet\').ret.mean())"'), 'gap: and in one line')
ok(not any(held(r3, COUNT)), 'so is counting our runs')
ok(not any(held(r3, LOOK)), 'looking at the columns and rows is free ' + str(held(r3, LOOK)))
ok(not any(held(r3, "import pandas as pd\nprint(pd.read_csv('/mnt/project-files/wrds/results/a.csv').ret.mean())\n")), 'so are saved results')
ok(not any(held(r3, 'import statistics\nprint(statistics.mean([1, 2]))\n')), 'and sums on typed numbers')
put(tool_, W); put(sx, 'import tool\nprint(tool.d.ret.median())\n'); ok(HIT in r3.ask('Bash', command=f'python3 {sx}'), 'gap: the loading put into a second file')
late = "import pandas as pd\nprint(pd.read_pickle('/tmp/zz/s.pkl').ret.median())\n"
ok(not any(held(r3, late)), 'a file from elsewhere is free')
r3.call('Bash', {'command': inline(W + "d.to_pickle('/tmp/zz/s.pkl')\n")}, 'ok'); ok(all(held(r3, late)), 'gap: until this session took history out of its place')
ok(HIT not in r3.ask('Bash', command="cat > /tmp/zz/N.md <<'E'\n" + STAT + "E\ngrep -n median /tmp/zz/N.md"), 'a note about such code is no code')
ok(HIT not in r3.ask('Write', file_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_z.py'), content=STAT), 'nor is a test of the checks that quotes it')
put(plan3, wide); r3.call('Write', {'file_path': plan3, 'content': wide}, 'ok'); ok(all(held(r3, STAT)), 'gap: abbott: a design that measures on other peers does not open scratch code')
put(plan3, HEAD + 'Measures nothing: a pull.\n' + FILES); ok(all(held(r3, STAT)), 'gap: nor one that says it measures nothing')
put(plan3, HEAD + RULE + measure() + FILES); ok(not any(held(r3, STAT)) and HIT in r3.ask('Write', file_path=copy, content=STAT), 'its Rule and Measure lines open scratch code to work the case, not the study itself')
# saved code: its fix needs one line, and new project code is no saved code
live = os.path.join(T, 'live'); os.makedirs(live); put(os.path.join(live, 'remark.py'), STAT); D_, D = D, live; git('init', '-q'); git('add', '-A'); git('commit', '-qm', 'base'); D = D_
r4 = Rec(); fixd = os.path.join(live, 'FIX.md'); put(fixd, '# x\n'); r4.call('Write', {'file_path': fixd, 'content': 'x'}, 'ok')
ok(all(held(r4, STAT, 'remark.py')[:3]), 'a scratch copy of saved code that measures is held')
put(fixd, 'Measurement unchanged: a blank close crashed it.\n## Files\nremark.py\n'); ok(not any(held(r4, STAT, 'remark.py')[:3]), 'until a design says the fix changes no measurement ' + str(held(r4, STAT, 'remark.py')))
put(fixd, 'Measurement unchanged: a crash.\n## Files\nnever_saved.py\n'); ok(all(held(r4, STAT, 'never_saved.py')[:3]), 'which only saved code can be')
ok(HIT in r4.ask('Write', file_path='/mnt/project-files/valuation/zz_rally_case.py', content=STAT), 'gap: new code in the project folder, never saved')
os.chmod(sx, 0o755); put(sx, STAT); ok(HIT in r4.ask('Bash', command=f'cd {T}/scratch && ./x.py') and HIT in r4.ask('Bash', command=sx), 'gap: a script started by its own name')
put(sx, W); ok(HIT in r4.ask('Edit', file_path=sx, old_string='a', new_string='print(d.ret.median())') and HIT in r4.ask('MultiEdit', file_path=sx, edits=[dict(old_string='a', new_string='print(d.ret.median())')]), 'gap: put in by an edit')
ok(HIT not in Rec(False).ask('Bash', command=inline(STAT)), 'a scheduled run is not held')

# --- what the one review is told ---
ok(s.for_reviewer(r.path, [code], GOOD) == s.ASK, 'unchanged lines: the questions alone')
later = GOOD.replace('month-ends 2010-2024', 'month-ends 2017-2024')
ok('month-ends 2010-2024' in s.for_reviewer(r.path, [code], later), 'lines changed after the code was begun are shown')

# --- the review itself: refused without the lines, and told what to ask with them ---
put(code, 'x = 1\n'); git('init', '-q'); git('add', '-A'); git('commit', '-qm', 'base'); put(copy, 'x = 2\n')
h = g._sha(g.disk(copy)); os.makedirs(g.TEXTS, exist_ok=True); put(os.path.join(g.TEXTS, 'trial-s1'), '2'); g._put(g.TRIALS, dict(t=1, cmd='python3 x', rc=0, ran={copy: h}, crash={}, out='s1'))
g.RULES_MD = os.path.join(T, 'RULES.md'); put(g.RULES_MD, '# rules\n')
put(WHERE, wide); rc, out = r.cli('fix', WHERE, f'{code}={copy}'); ok(rc == 1 and HIT in out and GROUP in out, 'abbott: its design gets no review ' + out[:200])
put(WHERE, GOOD); rc, out = r.cli('fix', WHERE, f'{code}={copy}')
m = g.BRIEF_LINE.search(out); ok(rc == 0 and m and s.ASK in open(m[1]).read(), 'a full one does, with the questions for the reviewer ' + out[:300])

put(WHERE, wide); rc, out = r.cli('brief', WHERE); ok(rc == 1 and HIT in out, 'abbott: nor by a review of the plan ' + out[:200])
put(WHERE, GOOD); rc, out = r.cli('brief', WHERE); m = g.BRIEF_LINE.search(out); ok(rc == 0 and m and s.ASK in open(m[1]).read(), 'a full plan is asked the same ' + out[:200])

print('FAILED: ' + '; '.join(fails) if fails else 'ok'); sys.exit(bool(fails))
