"""Tests for project_cfg.py: python3 plugins/thread-guard/hooks/test_project_cfg.py"""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import importlib, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)

with tempfile.TemporaryDirectory() as T:
    os.environ.update(THREAD_GUARD_SHARED=T, THREAD_GUARD_LOG_DIR=T + '/logs')
    import project_cfg as C, approach_gate as g, study_results as s

    # no file: every project behaves as before
    assert C.load() == {} and C.study_dirs() == [] and C.study_rules() == '' and C.primer() == '' and C.folders() == C.BUILT_IN
    assert g.protected('/mnt/project-files/valuation/adhoc/x.py') and g.protected('/mnt/project-files/valuation/analyze_x.py')
    assert not g.protected('/mnt/project-files/book-odds/books.py') and not s.is_study('/mnt/project-files/book-odds/books.py')   # 2026-12-28: the study that got no review
    assert g._tail().startswith('=== RULES ON HOW FORECASTS') and 'THIS PROJECT' not in g._tail() and s._own_rules() == ''

    # a broken file, or wrong kinds in it, is no settings
    for bad in ('{', '[]', '{"study_dirs": "book-odds", "study_rules": 3, "primer": "x"}'):
        open(C.path(), 'w').write(bad)
        assert C.study_dirs() == [] and C.study_rules() == '' and C.primer() == '', bad
    # a name that is not a plain folder name cannot change the pattern
    json.dump({'study_dirs': ['book-odds', '.*', 'a/b', 'x|y', 7, 'epl-refine']}, open(C.path(), 'w'))
    assert C.study_dirs() == ['book-odds', 'epl-refine']

    rules = T + '/STUDY_RULES.md'
    open(rules, 'w').write('1. A rule tuned on data is judged on later data only.\n')
    json.dump({'study_dirs': ['book-odds', 'epl-refine'], 'study_rules': rules, 'primer': ['- Betting study: design first.', '- Second line.']}, open(C.path(), 'w'))
    assert C.primer() == '- Betting study: design first.\n- Second line.'
    g = importlib.reload(g); s = importlib.reload(s)   # the patterns are built when the checks load, once per hook call
    assert g.protected('/mnt/project-files/book-odds/books.py') and g.protected('/mnt/project-files/epl-refine/rotation/rotation.py')
    assert s.is_study('/mnt/project-files/book-odds/books.py') and not s.is_study('/mnt/project-files/book-odds/test_books.py')
    assert not g.protected('/mnt/project-files/portfolio-dashboard/build_artifact.py'), 'a tool folder the project did not name'
    assert g.protected('/mnt/project-files/valuation/adhoc/x.py'), 'the built-in folders stay'
    assert g.STUDY_RUN.search('python3 /mnt/project-files/book-odds/books.py nfl') and not g.STUDY_RUN.search('python3 /mnt/project-files/portfolio-dashboard/build_artifact.py')
    t = g._tail()
    assert 'THIS PROJECT\'S RULES FOR STUDIES' in t and 'judged on later data only' in t and '(RULES.md missing)' not in t, t
    assert 'THIS PROJECT' not in g._tail(rules=False) and 'judged on later data only' in s._own_rules()
    json.dump({'study_rules': 'thread-guard/none.md'}, open(C.path(), 'w'))
    assert C.study_rules() == '', 'a rules file that is not there'

    # the session-start rules: the project's own in place of the built-in ones
    import io, contextlib, rules_primer as R
    json.dump({'primer': ['- Betting study: design first.']}, open(C.path(), 'w'))
    R.leave_archive = lambda *a, **k: None; sys.modules['code_copy'] = type(sys)('code_copy'); sys.modules['code_copy'].begin = lambda: None
    def start():
        sys.stdin = io.StringIO('{}'); b = io.StringIO()
        with contextlib.redirect_stdout(b): R.main()
        return json.loads(b.getvalue())['hookSpecificOutput']['additionalContext']
    out = start()
    assert '- Betting study: design first.' in out and 'edgar_filings' not in out and 'stop_check.py' in out, out
    os.remove(C.path())
    assert 'edgar_filings' in start()
# a session with no project folder reads the repository's own settings
with tempfile.TemporaryDirectory() as T:
    os.environ.pop('THREAD_GUARD_SHARED'); real = C.path
    os.makedirs(T + '/repo/.claude'); os.makedirs(T + '/repo/backend/tools'); os.makedirs(T + '/other')
    json.dump({'study_dirs': ['research']}, open(T + '/repo/.claude/thread-guard.json', 'w'))
    C.path = lambda: T + '/none/project.json'
    assert C.in_repo(T + '/repo/backend/tools') == T + '/repo/.claude/thread-guard.json' and C.in_repo(T + '/other') == ''
    os.environ['CLAUDE_PROJECT_DIR'] = T + '/repo/backend'
    assert C.study_dirs() == ['research']
    json.dump({'study_dirs': ['book-odds']}, open(T + '/project.json', 'w')); C.path = lambda: T + '/project.json'
    assert C.study_dirs() == ['book-odds'], 'the project folder comes first'
    os.environ['CLAUDE_PROJECT_DIR'] = T + '/other'; C.path = lambda: T + '/none/project.json'
    assert C.load() == {}
    os.environ['THREAD_GUARD_SHARED'] = T; C.path = real; del os.environ['CLAUDE_PROJECT_DIR']
print('ok')
