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
os.environ.setdefault('THREAD_GUARD_REVIEW_CHAT', '1')   # the tests of the review drive it with plain posts, which it no longer reads live (test_chat_review.py)

# A Python file a test starts comes from one helper that is already running (testwarm.py), whichever test it is.
import subprocess, testwarm  # noqa: E402,E401
subprocess.run = testwarm.run
