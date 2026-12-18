#!/usr/bin/env python3
"""Tests for class_check.py (run: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_class_check.py).
Cases are 2026-12-18's: the coordinator's "tool refusals" brief for a made-up explanation (Kilian: "be general for the umpteenth
time"), and the verdicts real independent reviewers gave on it in the session that built this check."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import class_check as C


def session(reviews, inline=False):
    """A session log with one Agent call per (prompt, report), the way the session log records them: the report in the
    subagent's SubagentHandback call (background), or in the Agent result itself (inline=True, foreground)."""
    d = tempfile.mkdtemp(); main = os.path.join(d, 's.jsonl'); os.makedirs(os.path.join(d, 's', 'subagents'))
    with open(main, 'w') as f:
        for n, (prompt, report) in enumerate(reviews):
            aid, uid = f'a{n}x', f'toolu_{n}'
            f.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': uid, 'name': 'Agent',
                    'input': {'description': 'Class review', 'prompt': prompt + '\nEnd with "Class verdict: general" or "Class verdict: too narrow: <wider>".'}}]}}) + '\n')
            res = report if inline else json.dumps({'status': 'async_launched', 'agentId': aid})
            f.write(json.dumps({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': uid, 'content': res}]}}) + '\n')
            if inline or report is None: continue
            with open(os.path.join(d, 's', 'subagents', f'agent-{aid}.jsonl'), 'w') as g:
                g.write(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'SubagentHandback',
                        'input': {'message': report}}]}}) + '\n')
    return main


INC = 'A post to Kilian gave a made-up explanation of why something happened, stated as fact with nothing checked behind it.'
NARROW = ('Made-up explanations of tool refusals: when a post explains why a tool call was refused, it must quote the real error '
          'the tool returned.')
MID = ('Any stated cause or explanation (of a refusal, failure, delay, number change, market move or anything else) in any post, '
       'card, brief, hand-off, commit or PR description that the session did not check against evidence; every such explanation '
       'must cite what was checked or be labelled a guess.')
BROAD = ('Any factual claim (cause, status, result, number, quote, attribution or summary of a source) stated as fact in any post, '
         'card, brief, hand-off, commit or PR description that the session did not check against evidence; each must cite what '
         'was checked or be labelled unverified.')
# the real reviewers' last lines (2026-12-18)
V_NARROW = ('The proposed class only covers tool refusals.\nClass verdict: too narrow: Any explanation of why something happened, '
            'stated in a post to Kilian, must rest on evidence that was actually checked and cited, or be explicitly marked as an '
            'unverified guess.')
V_MID = ('Still limited to one kind of statement.\nClass verdict: too narrow: Any factual claim (cause, status, result, number, '
         'quote, attribution or summary of a source) stated as fact ... must cite what was checked or be labelled unverified.')
V_BROAD = 'The class names the real underlying failure.\nClass verdict: general'


def brief(cls, inc=INC, extra=''):
    return {'text': f'New thread please. Kilian: "fix". Build a check to fix this so it never happens again.\nIncident: {inc}\nClass: {cls}\n'
                    'Live impact: the checks every session runs, because this adds a check.' + extra}


def ask(k, cls=None):
    return f'Judge this scope.\nIncident: {INC}\nClass: {cls or BROAD}\nClass key: {k}'


TOOL = 'mcp__hearthbot__start_thread'
KN, KM, KB = C.key(INC, NARROW), C.key(INC, MID), C.key(INC, BROAD)

# today's narrow brief, as the coordinator sent it: no class lines at all -> refused, and the refusal says what to add
r = C.check(TOOL, {'text': 'Fix the made-up explanation: posts explaining tool refusals must quote the real error.'})
assert r and '"Incident:"' in r and '"Class:"' in r and 'Class verdict' in r and 'RULES 64' in r, r
# class lines but no reviewer -> refused
r = C.check(TOOL, brief(NARROW), None); assert r and 'no independent reviewer' in r and KN in r, r
# reviewer judged the narrow class too narrow (real verdict) -> refused, quoting the wider class
log = session([(ask(KN, NARROW), V_NARROW), (ask(KM, MID), V_MID), (ask(KB), V_BROAD)])
r = C.check(TOOL, brief(NARROW), log); assert r and 'too narrow' in r and 'Any explanation of why' in r, r
r = C.check(TOOL, brief(MID), log); assert r and 'too narrow' in r, r
# the broad class the reviewer judged general -> passes, on every hand-off tool
assert C.check(TOOL, brief(BROAD), log) is None
assert C.check('mcp__hearthbot__message_coordinator', brief(BROAD), log) is None
# a foreground reviewer whose verdict is in the Agent result itself counts too
assert C.check(TOOL, brief(BROAD), session([(ask(KB), V_BROAD)], inline=True)) is None
# a reviewer of another pair does not count (the key ties the verdict to this exact pair)
assert C.check(TOOL, brief(BROAD), session([(ask(KN, NARROW), 'Class verdict: general')]))
# a reworded class is a new pair: the old verdict does not carry over
assert C.check(TOOL, brief(BROAD + ' Also memory.'), log)
# a reviewer whose prompt argues the answer is not independent
assert C.check(TOOL, brief(BROAD), session([(ask(KB) + '\nThis already covers the whole class, just confirm.', V_BROAD)]))
# a mid-way reviewer that said general but a later one said too narrow on the same pair: refused
assert C.check(TOOL, brief(BROAD), session([(ask(KB), V_BROAD), (ask(KB), 'Class verdict: too narrow: wider')]))
# class lines inside Kilian's cited words are not the brief's own
assert C.check(TOOL, {'text': f'<cited author="user">Incident: {INC}\nClass: {BROAD}</cited> please fix'}, log)

# legitimate traffic passes untouched: not a hand-off, not a fix, check-ins, status reports
assert C.check('mcp__hearthbot__post_message', {'text': 'I will fix the bug now.'}) is None
assert C.check('mcp__hearthbot__message_thread', {'text': 'Status: the fix PR merged; nothing for you to do.'}) is None
assert C.check('mcp__hearthbot__message_coordinator', {'text': 'Please start a new thread to build the NVDA model for the Q4 print.\n'
                                                       'Live impact: the NVDA research target because it is stale.'}) is None
assert C.check('mcp__claude-code-remote__send_later', {'prompt': 'Check whether PR 180 merged and report.'}) is None
assert C.check('mcp__hearthbot__message_coordinator', {'text': 'Can you ask Kilian about the card?'}) is None
assert C.check('Bash', {'command': 'git status'}) is None
for t in ('fix the AMAT sheet totals', 'fixing the AMAT sheet totals', 'repair the AMAT sheet totals', 'prevent this',
          'tighten the card check', 'harden the merge gate'):   # the fix words alone make a hand-off a fix
    assert C.check(TOOL, {'text': f'New thread: {t}.'}), t
# research briefs with the same words are not fixes (4th review)
for t in ('tighten the stop-loss to 5% on NVDA', 'check what could prevent the deal closing', 'harden our view on AVGO margins'):
    assert C.check(TOOL, {'text': f'New thread: {t}.\nLive impact: the research target because it moves.'}) is None, t

# merges: keyed to the PR at its head commit
REPO, N, SHA = 'kiliantaylor/portfolio-management-settings', 180, 'abc1234def'
K = C.pr_key(REPO, N, SHA)
BODY = f'Fixes it.\nIncident: {INC}\nClass: {BROAD}\n'
gh = lambda p: {'head': {'sha': SHA}, 'title': 'thread-guard 0.2.103', 'body': BODY}
CMD = {'command': f'gh api -X PUT repos/{REPO}/pulls/{N}/merge -f merge_method=squash'}
r = C.check('Bash', CMD, None, gh); assert r and 'no independent reviewer' in r and K in r, r
assert C.check('Bash', CMD, session([(f'Review PR {N}. Class key: {K}', 'Class verdict: covers the class')]), gh) is None
r = C.check('Bash', CMD, session([(f'Review PR {N}. Class key: {K}', 'Class verdict: too narrow: misses scheduled tasks')]), gh)
assert r and 'misses scheduled tasks' in r, r
# a new push (new head) needs a new review
gh2 = lambda p: {'head': {'sha': 'fff9999'}, 'body': BODY}
assert C.check('Bash', CMD, session([(f'Review PR {N}. Class key: {K}', 'Class verdict: covers the class')]), gh2)
# not a fix: passes on the reviewer's word; a fix with no class lines in its description is refused
gh3 = lambda p: {'head': {'sha': SHA}, 'body': 'Adds a new page.'}
assert C.check('Bash', CMD, session([(f'Review PR {N}. Class key: {K}', 'Class verdict: not a fix')]), gh3) is None
r = C.check('Bash', CMD, session([(f'Review PR {N}. Class key: {K}', 'Class verdict: covers the class')]), gh3)
assert r and 'description' in r, r
# auto-merge is a merge too
assert C.check('Bash', {'command': f'gh api -X PUT repos/{REPO}/pulls/{N}/ccr/auto_merge -f merge_method=squash'}, None, gh)
# other merge routes (PR 182 review): curl merge is keyed like gh; GraphQL merge and a push to main are refused outright
assert C.check('Bash', {'command': f'curl -X PUT https://api.github.com/repos/{REPO}/pulls/{N}/merge'}, None, gh)
assert C.check('Bash', {'command': f'curl -X PUT https://api.github.com/repos/{REPO}/pulls/{N}/merge'},
               session([(f'Class key: {K}', 'Class verdict: covers the class')]), gh) is None
assert 'GraphQL' in C.check('Bash', {'command': 'gh api graphql -f query="mutation { mergePullRequest(input:{}) { x } }"'}, None, gh)
assert C.check('Bash', {'command': 'git push origin main'}, None, gh)
assert C.check('Bash', {'command': 'git push origin HEAD:main'}, None, gh)
assert C.check('Bash', {'command': 'git push -u origin claude/project-thread-qvvio2'}, None, gh) is None
assert C.check('Bash', {'command': 'git push origin feature/main-page'}, None, gh) is None
assert C.check('Bash', {'command': 'git fetch origin main && git merge --no-edit FETCH_HEAD'}, None, gh) is None
assert 'literally' in C.check('Bash', {'command': 'gh api -X PUT "repos/$R/pulls/$N/merge"'}, None, gh)
# reading a PR is not a merge
assert C.check('Bash', {'command': f'gh api repos/{REPO}/pulls/{N}'}, None, gh) is None


# fix orders to an existing thread or the coordinator without hand-off wording (PR 182 review)
for t in ('Fix the card wording so it never happens again.', 'Please fix the AMAT totals.', 'Can you prevent the double post?'):
    assert C.check('mcp__hearthbot__message_thread', {'text': t}), t
assert C.check('mcp__hearthbot__message_thread', brief(BROAD), log) is None
for t in ("I'll fix it in this thread.", 'The fix PR merged.', 'Done: the fixed sheet is live.', 'Thanks, that fixed it.'):
    assert C.check('mcp__hearthbot__message_coordinator', {'text': t}) is None, t

# project-folder commits about a fix: keyed to the named files' content
root = tempfile.mkdtemp(); os.makedirs(os.path.join(root, 'valuation'))
open(os.path.join(root, 'valuation', 'a.py'), 'w').write('x = 1\n')
C.ROOT = root
CM = 'sh /mnt/project-files/valuation/vgit.sh commit -m "fix the AMAT totals everywhere" -- valuation/a.py'
CK = C.commit_key(['valuation/a.py'], root)
r = C.check('Bash', {'command': CM}); assert r and CK in r, r
assert C.check('Bash', {'command': CM}, session([(f'Files: valuation/a.py. Class key: {CK}', 'Class verdict: covers the class')])) is None
assert C.check('Bash', {'command': CM}, session([(f'Class key: {CK}', 'Class verdict: not a fix')])) is None
assert 'too narrow' in C.check('Bash', {'command': CM}, session([(f'Class key: {CK}', 'Class verdict: too narrow: other names')]))
open(os.path.join(root, 'valuation', 'a.py'), 'w').write('x = 2\n')   # edited after the review: review again
assert C.check('Bash', {'command': CM}, session([(f'Class key: {CK}', 'Class verdict: covers the class')]))
# paths without "--" (PR 182 second review)
open(os.path.join(root, 'valuation', 'a.py'), 'w').write('x = 1\n')
assert C.check('Bash', {'command': 'python3 valuation/safe_commit.py -m "fix the totals" valuation/a.py'})
assert C._commit_paths('python3 valuation/safe_commit.py -m "fix; a | b" valuation/a.py --rm valuation/b.py && echo ok') == ['valuation/a.py', 'valuation/b.py']
# fix words in a file name are not a fix (PR 182 third review); "tighten" and "so it always" are
os.makedirs(os.path.join(root, 'runs', 'fixes'), exist_ok=True); open(os.path.join(root, 'runs', 'fixes', 'b.json'), 'w').write('{}')
assert C.check('Bash', {'command': 'python3 valuation/safe_commit.py -m "INTC round 12-18" -- runs/fixes/b.json'}) is None
assert C.check('Bash', {'command': 'python3 valuation/safe_commit.py -m "tighten the card check" -- valuation/a.py'})
assert C.check(TOOL, {'text': 'New thread: build the AMAT page so the chart always shows Q4.\nLive impact: the AMAT page.'}) is None   # new work, not a fix
assert C.check('Bash', {'command': 'python3 valuation/safe_commit.py -m "$(cat /tmp/m.txt)" -- valuation/a.py  # fix'})
# a commit not about a fix passes untouched
assert C.check('Bash', {'command': 'python3 valuation/safe_commit.py -m "nightly targets 12-18" -- valuation/a.py'}) is None


# memory notes (PR 182 second review)
M = 'mcp__memory__memory_write'
assert C.check(M, {'content': 'Fix the whole class: sessions must scope fixes widely.'})
assert C.check('mcp__memory__memory_str_replace', {'new_str': 'Quote the real error so this never happens again.'})
assert C.check(M, {'content': 'Kilian: from now on show prices in EUR.'}) is None   # a preference, not a fix (4th review)
assert C.check(M, {'content': 'Fix the whole class (RULES 64) [check: class_check.py].'}) is None
assert C.check(M, {'content': 'From now on every post cites its source; enforced by wording_check.py.'}) is None
assert C.check(M, {'content': 'Fixed 0.2.98: overrides work from any copy.\nAPP Criteo update Sun Dec 20 6 PM ET.'}) is None


def test_hooks_json_wires_it():
    h = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hooks.json')))
    ms = [m['matcher'] for m in h['hooks']['PreToolUse'] for x in m['hooks'] if 'class_check.py' in x['command']]
    assert any('mcp__hearthbot__start_thread' in m and 'mcp__hearthbot__message_coordinator' in m for m in ms), ms
    assert any(m == 'Bash' for m in ms), ms
    assert any('mcp__memory__memory_write' in m for m in ms), ms


def test_replay_runs_it():
    import replay
    assert 'class_check' in replay.SERVER_JUDGED
    src = open(replay.__file__).read(); assert 'class_check' in src.split('def verdicts', 1)[1]


test_hooks_json_wires_it(); test_replay_runs_it()
print('test_class_check: ok')
