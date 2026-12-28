"""What one project sets for itself, so that the same plugin serves projects laid out differently (Kilian 2026-12-28, in his sports betting
project, after a study's result reached him with no walk-forward: "copy the thread-guard thing from portfolio management so you don't do
idiotic study design like just now"). The plugin was installed there, but it knows a study by the folders of the Portfolio Management project
(audit, adhoc, risk, wrds, *backtest*, analyze_*.py), so the betting studies in book-odds/ and epl-refine/ got no design review and no results review.

The file is thread-guard/project.json in the project's shared folder. A project without one, Portfolio Management included, behaves as before.
A session with no project folder (one on his own computer) reads the same settings from .claude/thread-guard.json of the repository it stands in.
  "study_dirs":  ["book-odds", ...]   folder names whose .py files are studies, beside the built-in ones
  "study_rules": "thread-guard/STUDY_RULES.md"   a text the approach reviewer is given whole, beside valuation/RULES.md (path under the project folder)
  "primer":      ["- line", ...]   the session-start rules in place of the Portfolio Management ones
Tests: python3 test_project_cfg.py
"""
import json, os, re

ROOT = '/mnt/project-files'
BUILT_IN = r'audit|adhoc|risk|wrds|[\w-]*backtest[\w-]*'


def path(): return os.path.join(os.environ.get('THREAD_GUARD_SHARED', ROOT + '/thread-guard'), 'project.json')


def in_repo(start=None):
    """The settings a repository carries for sessions that have no project folder, such as one on Kilian's own computer: .claude/thread-guard.json in the
    folder the session stands in or in one above it. '' when there is none, and in the tests, which name their own shared folder."""
    if 'THREAD_GUARD_SHARED' in os.environ: return ''
    d = os.path.abspath(start or os.environ.get('CLAUDE_PROJECT_DIR') or os.getcwd())
    for _ in range(12):
        p = os.path.join(d, '.claude', 'thread-guard.json')
        if os.path.isfile(p): return p
        up = os.path.dirname(d)
        if up == d: break
        d = up
    return ''


def load():
    """The project folder's settings; where that folder has none, the repository's own."""
    for p in (path(), in_repo()):
        if not p: continue
        try:
            with open(p, encoding='utf-8') as f: d = json.load(f)
        except (OSError, ValueError): continue
        if isinstance(d, dict): return d
    return {}


def study_dirs():
    """The project's own study folder names; only plain names, so that none can change the pattern they go into."""
    d = load().get('study_dirs')
    return [x for x in d if isinstance(x, str) and re.fullmatch(r'[\w-]+', x)] if isinstance(d, list) else []


def folders():
    """The alternation of study folder names, built-in ones first."""
    return '|'.join([BUILT_IN] + [re.escape(x) for x in study_dirs()])


def study_rules():
    """The project's rules for studies, whole, or '' when it has none."""
    p = load().get('study_rules')
    if not isinstance(p, str) or not p: return ''
    try:
        with open(p if os.path.isabs(p) else os.path.join(ROOT, p), encoding='utf-8') as f: return f.read().strip()
    except OSError: return ''


def primer():
    """The project's own session-start lines as one text, or '' to keep the built-in ones."""
    d = load().get('primer')
    return '\n'.join(x for x in d if isinstance(x, str)) if isinstance(d, list) and d else ''
