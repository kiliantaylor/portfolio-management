import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import weak_spot_check as c
MT = 'mcp__hearthbot__message_thread'
assert c.check(MT, {'text': 'Done. On my own: a task marked as his request passes in any session he wrote in.'})
assert c.check('mcp__hearthbot__message_coordinator', {'text': 'Merged. The check does not cover scheduled tasks yet.'})
assert c.check('mcp__hearthbot__start_thread', {'text': 'Build it. Known gap: the hook only checks posts.'})
assert c.check(MT, {'text': 'The check does not cover scheduled tasks yet. Thanks for testing it.'})
# a brief that orders the fix of the gap it names passes (12-17 replay: briefs asking for a rule were refused)
assert c.check('mcp__hearthbot__start_thread', {'text': 'Build it. Known gap: the hook only checks posts. Fix that too.'}) is None
assert c.check(MT, {'text': 'Make the hook also check cards; today the hook only checks posts.'}) is None
assert c.check(MT, {'text': 'Please fix the check so it covers scheduled tasks, which it does not cover yet.'}) is None
assert c.check(MT, {'text': 'Merged; scheduled tasks are now covered and the loose pass is fixed.'}) is None
assert c.check(MT, {'text': 'A session he never wrote in must attach his message, because the check cannot see other sessions.'}) is None
assert c.check(MT, {'text': '<cited id="x" author="user">the check does not cover this</cited> Fix that.'}) is None
assert c.check(MT, {'text': 'Please update the AVGO round; the INTC round does not cover FY2030 either.'}) is None
assert c.check('mcp__hearthbot__post_message', {'text': 'Limitation: the hook only checks posts.'}) is None  # wording_check covers posts
import tempfile
f = os.path.join(tempfile.mkdtemp(), 'pr.md'); open(f, 'w').write('Adds the hook.\nLimitation: it only checks posts.\n')
assert c.check('Bash', {'command': f'gh api repos/o/r/pulls -f title=x -F body=@{f} --jq .number'})
open(f, 'w').write('Adds the hook. Scheduled tasks are now covered.\n')
assert c.check('Bash', {'command': f'gh api -X PATCH repos/o/r/pulls/5 -F body=@{f}'}) is None
assert c.check('Bash', {'command': 'gh api repos/o/r/pulls/5 --jq .mergeable_state'}) is None
assert c.check('Bash', {'command': 'ls'}) is None
# a quote of Kilian's words is not a weak spot we report (12-17 replay: a PR description opening with his words was refused)
assert c.check(MT, {'text': 'Kilian: "avoid false positives as much as false negatives, hitting blocks unnecessarily slows down work". Done.'}) is None
assert c.check(MT, {'text': 'Known gap: the hook only checks posts.'})
# a check named by its own words, and a valuation round waiting on its gate, are not weak spots (12-17 replay)
assert c.check(MT, {'text': "The can't check now also treats \"impossible\" as a can't claim."}) is None
assert c.check(MT, {'text': "Also, the 12-11 round has no finished gate yet, so this change still needs the thread's gate before it goes live."}) is None
assert c.check(MT, {'text': 'The merge gate still needs a test for cards.'})
print('weak_spot_check tests passed')
# 12-18 replay review: a brief's goal about false blocks is not a weak spot it reports
assert c.check('mcp__hearthbot__start_thread', {'instructions': "Build the scope gate. Keep false blocks as low as missed ones; test against today's cases. Merge it."}) is None
assert c.check('mcp__hearthbot__start_thread', {'instructions': 'Build the scope gate. It can still falsely block a routine brief.'})
assert c.check(MT, {'text': 'PR 131 is held by the check-change gate on wrongful refusals, and batch a27 still needs independent verdicts. After PR 180 merges, clear whatever remains, then merge PR 131.'}) is None
assert c.check(MT, {'text': 'PR 131 is held by the gate. The check does not cover scheduled tasks yet. After PR 180 merges, merge PR 131.'})
