"""Imported first by every test_*.py: points the folders thread-guard keeps its live record in at a fresh temporary
folder, so a test run never reads or writes the live record (2026-12-21: test_figure_check passed or failed on figures a
real hand-off had put in the shared vetted-figure record, and test_run_soften wrote test refusals into the live refusal
review; until 2026-12-22 session files such as s9.json went into the live usage records). A folder already set to a non-live path is kept; a test that sets its own folder after this import still wins.
"""
import testrun  # noqa: F401  (first: a test started by hand goes through run_tests.py, which keeps its result)
import os, tempfile

_d = tempfile.mkdtemp(prefix='tg_test_')
LIVE = ('/mnt/', '/tmp/thread-guard-log', '/tmp/thread-guard-figs', '/tmp/thread-guard-code')  # the modules' live defaults
for k, sub in (('THREAD_GUARD_SHARED', 'shared'), ('THREAD_GUARD_LOG_DIR', 'logs'), ('FIGURE_CHECK_DIR', 'figs'), ('USAGE_ROOT', 'usage_root'), ('THREAD_GUARD_CODE_COPY', 'code'),
               ('CARD_CHECK_LOG', 'rule_overrides.jsonl'), ('KILIAN_LOG', os.path.join('logs', 'kilian_messages.jsonl'))):
    v = os.environ.get(k, '')
    if not v or v.startswith(LIVE):
        os.environ[k] = os.path.join(_d, sub)
for k in ('THREAD_GUARD_SHARED', 'THREAD_GUARD_LOG_DIR', 'FIGURE_CHECK_DIR'):
    os.makedirs(os.environ[k], exist_ok=True)
os.environ.setdefault('THREAD_GUARD_BATCH_WAIT_S', '0')   # no call beside another is on its way in a test: 1.6 s at each turn's first call
os.environ.setdefault('THREAD_GUARD_NO_ORDER', '1')   # a made-up thread nobody read counted as his order, and every refusal became a note (0.3.139); a test of his orders takes this away
os.environ.setdefault('THREAD_GUARD_REVIEW_CHAT', '1')   # the tests of the review drive it with plain posts, which it no longer reads live (test_chat_review.py)

# A Python file a test starts comes from one helper that is already running (testwarm.py), whichever test it is.
import subprocess, testwarm  # noqa: E402,E401
subprocess.run, subprocess.Popen = testwarm.run, testwarm.popen
testwarm.ALONE[0] = True   # what the checks started here find in the slow shared folder today is no part of a test; one that needs the folder sets this to False


def small_repo():
    """A repository with one commit and no server, in place of the settings repo: reading that one asks GitHub for news each time."""
    d = tempfile.mkdtemp(prefix='tg_repo_'); g = ['git', '-C', d, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false']
    for a in (['init', '-q'], ['commit', '-q', '--allow-empty', '-m', 'first']): subprocess.run(g + a, check=True, env=dict(os.environ, GIT_COMMITTER_DATE='2026-12-01T00:00:00Z'))   # older than any record: no later work to look up
    return d
