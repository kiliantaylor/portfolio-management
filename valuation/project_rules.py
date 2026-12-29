"""The project's standing forecasting rules, put in front of every modeler and gate agent (Kilian 2026-11-09, after the VST
FY2027 back-solve passed the gate: "but clearly the gate checker needs to see it"). The agents only see their briefs, so the
rules that live in project memory are copied into each brief when it is written:

  {{PROJECT_RULES}} in agents/gate_shard.md, gate_text.md, gate_fix.md and name_update.md is filled by run_digest.py /
  name_update.py with text(); briefs an agent reads directly (driver_models/BRIEF.md, QBRIEF.md, GATE.md, GATE_Q.md,
  agents/model_inputs.md) tell it to read agents/project_rules.md first.

text() rebuilds agents/project_rules.md from RULES.md (the "Always-on rules" block; full rule text, moved out of the memory
index 2026-11-16 to save space) and the forecasting topic files in TOPICS from project memory when the memory folder is
readable, and falls back to the saved file when neither is. Edit the rules in RULES.md, not in agents/project_rules.md.

Task-scoped briefs (Kilian 2026-12-14, "each fix also takes too much usage", RULES 56): text(task) carries only the rules an
agent of that task acts on. Rules about how a thread behaves (THREAD_ONLY) go to no agent; a rule not listed anywhere goes to
every task, so a new rule is never dropped by accident. Each task's text is also saved as agents/project_rules_<task>.md.
  model   modeler / forecaster / gate-fix agent: every rule but THREAD_ONLY, every topic file
  fix     same as model
  text    gate text checker (prose, arithmetic, alternatives, cards): every rule but THREAD_ONLY, the TEXT_TOPICS files
  shard   citation-shard checker (opens sources, checks figures): every rule but THREAD_ONLY and CARD_ONLY, no topic files
  check   one-question verifier (explanations, source traces): CHECK_RULES only, no topic files

    python3 project_rules.py               rebuild agents/project_rules*.md and print their sizes
    python3 project_rules.py show [TASK]   print the full text, or one task's"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
OUT = os.path.join(HERE, 'agents', 'project_rules.md')
MEM = [os.environ.get('PROJECT_MEMORY_DIR', ''), '/tmp/claude/memory/team/silo']
TOPICS = ['no-solving-drivers-to-target', 'forecast-paths-need-real-world-case', 'no-carried-driver-paths', 'guidance-check',
          'drivers-economic-not-segments', 'seasonal-shapes-multiyear', 'every-assumption-sourced', 'primary-sources-not-relays',
          'peer-comps-rule', 'judgment-calls-vs-evidence-alternatives', 'cards-full-context-sources']
HEAD = """# Project rules (from project memory; Kilian's standing rules)

You are bound by these as much as by your brief. A forecast that breaks one is wrong even when every figure in it is cited.
Gate agents: a year or driver that breaks rule 7 (pure extrapolation) is `trend_only`; one that breaks rule 7 (set to the
guide or the guide x a usual beat, or a driver back-solved to reach any target) is `back_solved`. Both are failures.
forecast_lint.py also checks these by script and refuses the gate and finish; it cannot catch every wording, so you must.
A known item no source sizes yet (a deal, a price rise, a segment, a growth item) is estimated with a reasoned, cited figure,
never left out, at zero or flat (rule 46; estimate_check.py refuses the gate, finish and cards): flag one you find as `unsupported`.
A quoted relative date ("next year", "the back half of the year", "next quarter") is resolved against the day it was said on the
company's fiscal calendar and the absolute period written right after the quote, e.g. 'in the second half of next year' (said
2026-10-29: H2 2027); the event is placed in that period (rule 47; relative_dates.py refuses the gate, finish, fix and cards).
A wrong, missing or deleted period, or an event placed elsewhere, is `unsupported`; a fix never deletes a resolved date.
Judgment calls are sized against the evidence-based alternatives, never the guide (rule 4; judgment_check.py refuses the gate
and finish): a cited source that supports a build of a driver not in `judgment_alternatives` is `missing_alternative`.
A source on another product or basis than the row (an optical-module teardown on a copper-cable row) supports no build of it: not `missing_alternative`; it goes under `rejected_alternatives` with `mismatch` {source, row} and is never carded (RULES 51).
"""


def _mem_dir():
    for d in MEM:
        if d and os.path.exists(os.path.join(d, 'MEMORY.md')): return d


def _body(p, cap=2600):
    t = open(p).read()
    t = re.sub(r'\A---\n.*?\n---\n', '', t, flags=re.S).strip()
    return t if len(t) <= cap else t[:cap].rsplit(' ', 1)[0] + ' ...'


TASKS = ('model', 'fix', 'text', 'shard', 'check')
# conduct of the thread itself (wording to Kilian in chat, trades, scheduling, studies, stop, commits): no brief agent acts on these
THREAD_ONLY = {1, 2, 3, 5, 11, 13, 17, 20, 21, 23, 24, 26, 28, 30, 31, 32, 33, 34, 35, 36, 37, 38, 40, 41, 42, 43, 44, 55, 56}
CARD_ONLY = {4, 5, 6, 8, 9, 10, 12, 16, 25, 27, 29, 48, 49, 50, 51, 52, 53}  # cards, model structure, wording: not a source check
CHECK_RULES = {7, 14, 16, 18, 39, 45, 46, 47, 54}
TEXT_TOPICS = ['no-solving-drivers-to-target', 'every-assumption-sourced', 'judgment-calls-vs-evidence-alternatives',
               'cards-full-context-sources']


def _keep(n, task):
    if task in (None, 'full'): return True
    if task == 'check': return n in CHECK_RULES
    if n in THREAD_ONLY: return False
    return not (task == 'shard' and n in CARD_ONLY)


def _topics(task):
    return TOPICS if task in (None, 'full', 'model', 'fix') else TEXT_TOPICS if task == 'text' else []


RULES = os.path.join(HERE, 'RULES.md')
DETAIL = os.path.join(HERE, 'rules_detail')


def build(task=None):
    d = _mem_dir()
    try: m = open(RULES).read()
    except OSError: m = open(os.path.join(d, 'MEMORY.md')).read() if d else ''
    if not m: return None
    a = re.search(r'## Always-on rules[^\n]*\n(.*?)(?=\n## |\Z)', m, re.S)
    body = a.group(1).strip() if a else '(not found in the memory index)'
    if task not in (None, 'full') and a:
        keep, cur = [], True
        for ln in body.split('\n'):
            m_ = re.match(r'(\d+)\. ', ln)
            if m_: cur = _keep(int(m_.group(1)), task) and not re.match(r'(In code\b|See \d)', ln[m_.end():])  # nothing in it to act on
            if cur: keep.append(ln)
        body = '\n'.join(keep)
    parts = [HEAD, f'## Always-on rules{"" if task in (None, "full") else f" (the ones a {task} agent acts on; full list: valuation/RULES.md)"}\n' + body]
    for n in _topics(task):
        # since 2026-11-23 the topic files live in valuation/rules_detail (moved out of project memory); memory is the fallback
        p = os.path.join(DETAIL, n + '.md')
        if not os.path.exists(p) and d: p = os.path.join(d, n + '.md')
        if os.path.exists(p): parts.append(f'## {n}\n' + _body(p))
    t = '\n\n'.join(parts) + '\n'
    try: open(OUT if task in (None, 'full') else OUT.replace('.md', f'_{task}.md'), 'w').write(t)
    except OSError: pass
    return t


def text(short=False, task=None):
    """task: one of TASKS (RULES 56, task-scoped briefs); None = the full text. short=True (old callers) = task 'check'."""
    if short and task is None: task = 'check'
    if task is not None: short = False
    t = build(task)
    if not t:
        try: t = open(OUT if task in (None, 'full') else OUT.replace('.md', f'_{task}.md')).read()
        except OSError: return HEAD + '\n(agents/project_rules.md missing: ask the thread to run project_rules.py)\n'
    return t.split('\n\n## ', 2)[0] + '\n\n## ' + t.split('\n\n## ', 2)[1] + '\n' if short and t.count('\n\n## ') >= 2 else t


if __name__ == '__main__':
    if sys.argv[1:2] == ['show']: print(text(task=sys.argv[2] if len(sys.argv) > 2 else None))
    else:
        for k in (None,) + TASKS:
            t = build(k); print(f'{k or "full"}: {len(t)} chars' if t else 'RULES.md not readable; agents/project_rules*.md left as they are')
