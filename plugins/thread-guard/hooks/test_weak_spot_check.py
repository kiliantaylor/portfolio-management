import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import weak_spot_check as c
MT = 'mcp__hearthbot__message_thread'
assert c.check(MT, {'text': 'Done. On my own: a task marked as his request passes in any session he wrote in.'})
assert c.check('mcp__hearthbot__message_coordinator', {'text': 'Merged. The check does not cover scheduled tasks yet.'})
# a brief that hands work to a thread describes what is missing so the thread builds it (12-17 replay: briefs asking for a rule were refused)
assert c.check('mcp__hearthbot__start_thread', {'text': 'Build it. Known gap: the hook only checks posts.'}) is None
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
print('weak_spot_check tests passed')
