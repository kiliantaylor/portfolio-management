"""Tests for rule_check.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_rule_check.py (needs routines/rule_coverage.py from the project folder,
or RULE_CHECK_ROUTINES_DIR pointing at a copy)."""
import testenv  # first: a test never touches the live thread-guard record
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rule_check as h

m = h.rc()
T = tempfile.mkdtemp()
V = os.path.join(T, 'valuation'); os.makedirs(os.path.join(V, 'data'))
for f in ('rules_check.py', 'combine.py'): open(os.path.join(V, f), 'w').write('OWN_MODEL_FROM = 1\n')
m.ROOT, m.VAL, m.EXC, m._INDEX = T, V, os.path.join(V, 'data', 'rule_coverage.json'), None
m.SETTINGS, m.SETTINGS_RAW = [os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))], 'http://127.0.0.1:9/'  # settings repo root
RULES = os.path.join(V, 'RULES.md')
open(RULES, 'w').write('# r\n\n## Always-on rules\n0. No defense. [rules_check.py]\n1. Old rule with no check.\n')
m.RULES_MD = RULES

# parsing: bracket groups with nested [[links]], 28a-style sub-rules, (a)-style continuation
P = m.parse_rules('## A\n2. x [a.py, b.py; [[c-d]]]\n24. y\n (a) z [[q]]\n28. Model updates:\n a) p [x.py]\n b) q\n')
assert [i for i, _ in P] == ['2', '24', '28a', '28b'], P
assert m.check_refs('x [a.py, b.py; [[c-d]]]') and not m.check_refs('only [[link]]')

E = lambda o, n: {'file_path': RULES, 'old_string': o, 'new_string': n}
# a new rule with no check is refused; one naming an existing check passes; a missing file is refused
r = h.check('Edit', E('1. Old rule with no check.\n', '1. Old rule with no check.\n2. New rule.\n'), m); assert r and 'rule 2' in r, r
assert h.check('Edit', E('1. Old rule with no check.\n', '1. Old rule with no check.\n2. New rule. [rules_check.py]\n'), m) is None
r = h.check('Edit', E('1. Old rule with no check.\n', '1. Old rule with no check.\n2. New. [nope_check.py]\n'), m); assert r and 'nope_check.py' in r
assert h.check('Edit', E('1. Old rule with no check.\n', '1. Old. [combine.OWN_MODEL_FROM]\n'), m) is None
r = h.check('Edit', E('1. Old rule with no check.\n', '1. Old. [combine.NOT_THERE]\n'), m); assert r and 'NOT_THERE' in r
# changing an unchecked rule's text needs its check too; untouched unchecked rules do not block other edits
r = h.check('Edit', E('1. Old rule with no check.', '1. Old rule, reworded.'), m); assert r and 'rule 1' in r
assert h.check('Edit', E('0. No defense.', '0. No defense names.'), m) is None
# hooks in this repo count as checks
assert h.check('Edit', E('1. Old rule with no check.\n', '1. Old. [thread-guard plugin hooks/rule_check.py]\n'), m) is None
# Kilian's card exempts a rule; an entry without his answer does not
json.dump({'no_check': {'1': {'card': 'cmsg_x', 'option': 'No code check', 'decided_utc': '2026-11-30T20:00:00Z'}}}, open(m.EXC, 'w'))
assert h.check('Edit', E('1. Old rule with no check.', '1. Old rule, reworded.'), m) is None
json.dump({'no_check': {'1': {'card': 'cmsg_x'}}}, open(m.EXC, 'w'))
assert h.check('Edit', E('1. Old rule with no check.', '1. Old rule, reworded.'), m)

# memory: a new standing bullet must cite a checked RULES rule or name a [check: ...]
MD = os.path.join(T, 'memory', 'team', 'silo'); os.makedirs(MD); IDX = os.path.join(MD, 'MEMORY.md')
open(IDX, 'w').write('# P\n\n## Kilian standing rules (11-24)\n- A rule (RULES 0).\n\n## Open\n- x\n')
add = lambda b: {'file_path': IDX, 'old_string': '- A rule (RULES 0).\n', 'new_string': '- A rule (RULES 0).\n- ' + b + '\n'}
r = h.check('Edit', add('Never do X (Kilian 11-30).'), m); assert r and 'STANDING RULE' in r
r = h.check('Edit', add('Never do X (RULES 1).'), m); assert r and 'RULES 1' in r      # rule 1 has no check
assert h.check('Edit', add('Never do X (RULES 0).'), m) is None
assert h.check('Edit', add('Never do X [check: rules_check.py].'), m) is None
assert h.check('Edit', {'file_path': IDX, 'old_string': '- x\n', 'new_string': '- y\n'}, m) is None   # Open section: not a rule
FB = os.path.join(MD, 'new-rule.md')
fb = lambda body: {'file_path': FB, 'content': f'---\nname: new-rule\ndescription: d\nmetadata:\n  type: feedback\n---\n{body}\n'}
assert h.check('Write', fb('Kilian said never do X.'), m)
assert h.check('Write', fb('Kilian said never do X. RULES 0.'), m) is None
assert h.check('Write', {'file_path': os.path.join(MD, 'p.md'), 'content': '---\nmetadata:\n  type: project\n---\nstate'}, m) is None

# Bash writes around the hook are refused; reads are fine
for c in ("sed -i 's/a/b/' /mnt/project-files/valuation/RULES.md", 'echo "- x" >> /tmp/claude/memory/team/silo/MEMORY.md',
          "python3 -c \"open('/mnt/project-files/valuation/RULES.md','w').write('x')\"", 'cp /tmp/x.md /tmp/claude/memory/team/silo/a.md'):
    assert h.check('Bash', {'command': c}, m), c
for c in ('cat /mnt/project-files/valuation/RULES.md', 'grep -n RULES /tmp/claude/memory/team/silo/MEMORY.md',
          'git -C /mnt/project-files diff valuation/RULES.md', 'python3 /mnt/project-files/routines/memory_trim.py --apply'):
    assert h.check('Bash', {'command': c}, m) is None, c
assert h.check('Edit', {'file_path': '/mnt/project-files/valuation/METHOD.md', 'old_string': 'a', 'new_string': 'b'}, m) is None
# memory written with the memory tools (how threads and the coordinator write it): a Kilian rule note needs a check
import datetime as _dt
MI = '/channel_private/' + 'MEMORY.md'
TD = _dt.date(2026, 12, 17)
note = '- THINK BEFORE STARTING (Kilian 12-16 9:18 PM ET): before starting any found-work thread, ask if it touches a live number.\n'
r = h.check('mcp__memory__memory_append', {'path': MI, 'content': note}, m); assert r and 'RULE IN MEMORY WITHOUT A CHECK' in r, r
r = h.check('mcp__memory__memory_str_replace', {'path': MI, 'old_str': '## Open\n', 'new_str': '## Open\n' + note}, m); assert r, r
import tempfile as _tf0
h.MEMCACHE = _tf0.mkdtemp()  # no copy yet: a whole rewrite of the index asks for a read first
r = h.memory_tool('mcp__memory__memory_write', {'path': MI, 'content': '# P\n## Open\n' + note}, m, TD); assert r and 'memory_read' in r, r
# citing a checked rule or naming an existing check passes
assert h.check('mcp__memory__memory_append', {'path': MI, 'content': note.rstrip() + ' [check: rules_check.py]\n'}, m) is None
assert h.check('mcp__memory__memory_append', {'path': MI, 'content': note.rstrip() + ' RULES 0.\n'}, m) is None
r = h.check('mcp__memory__memory_append', {'path': MI, 'content': note.rstrip() + ' [check: nope_check.py]\n'}, m); assert r
# a whole-document write does not re-judge older bullets; a str_replace that leaves a bullet unchanged does not either
assert h.check('mcp__memory__memory_str_replace', {'path': MI, 'old_str': note + '- x\n', 'new_str': note + '- y\n'}, m) is None
# facts, decisions and status are not rules; other memory files are not checked unless type: feedback
for c in ('- REVENUE CONSENSUS = S&P Global via Stock Analysis (Kilian 12-07).\n', '- CRDO target 180.10 after the copper fix.\n',
          '- APP Criteo update: Kilian 12-16 "can happen after sunday at 6p".\n'):
    assert h.check('mcp__memory__memory_append', {'path': MI, 'content': c}, m) is None, c
assert h.check('mcp__memory__memory_write', {'path': '/channel_private/crdo-facts.md', 'content': note}, m) is None
r = h.check('mcp__memory__memory_write', {'path': '/channel_private/fb.md', 'content': '---\ntype: feedback\n---\nNever do x.\n'}, m); assert r
# a whole-document write is compared with the copy this session read: older uncited rule notes do not block it, a new one does
import tempfile as _tf
h.MEMCACHE = _tf.mkdtemp()
old_doc = '# P\n## Open\n' + note.replace('12-16', '12-01') + '- fact\n'
h.remember('mcp__memory__memory_read', {'path': MI}, [{'type': 'text', 'text': '[updated: x] [version: abc] (pass)\n' + old_doc}])
assert h.cached(MI) == old_doc
assert h.memory_tool('mcp__memory__memory_write', {'path': MI, 'content': old_doc + '- other fact\n'}, m, TD) is None
old_rule = '- NO X (Kilian 11-03): never do x.\n'
r = h.memory_tool('mcp__memory__memory_write', {'path': MI, 'content': old_doc + old_rule}, m, TD); assert r and 'NO X' in r, r  # older date, new bullet
h.remember('mcp__memory__memory_append', {'path': MI, 'content': '- appended\n'}, 'Appended. [version: x]')
assert h.cached(MI).endswith('- appended\n')
h.remember('mcp__memory__memory_str_replace', {'path': MI, 'old_str': '- fact\n', 'new_str': '- fact two\n'}, 'Edited. [version: y]')
assert '- fact two' in h.cached(MI)
h.remember('mcp__memory__memory_write', {'path': MI, 'content': 'bad'}, 'Rejected: stale version')
assert h.cached(MI) != 'bad'
# Bash: refused only when it writes the rules file or memory itself, not when it only mentions it (Kilian 2026-12-17)
import rule_check as RC
refuse = ["sed -i 's/a/b/' /mnt/project-files/valuation/RULES.md", "echo x >> valuation/RULES.md", "cat x | tee valuation/RULES.md",
          "cp /tmp/r.md valuation/RULES.md", "python3 -c \"open('/mnt/project-files/valuation/RULES.md','w').write('x')\"",
          "python3 - <<'EOF'\np='/mnt/project-files/valuation/RULES.md'\nopen(p,'wb').write(b)\nEOF",
          "python3 -c \"from pathlib import Path; Path('valuation/RULES.md').write_text('x')\"", "sed -i s/a/b/ /x/memory/note.md"]
allow = ["cat valuation/RULES.md", "grep -n '^62' valuation/RULES.md",
         "python3 - <<'EOF'\np='test_check_change_gate.py'; s=open(p).read()\ns=s.replace('a','-- valuation/RULES.md')\nopen(p,'w').write(s)\nEOF",
         "sed -i 's/x/y/' hooks/test_x.py  # see RULES.md", "sh valuation/vgit.sh commit -m \"msg\" -- valuation/RULES.md",
         "echo 'RULES.md mentioned' > /tmp/note.txt"]
assert all(RC.writes_rules(c) for c in refuse), [c for c in refuse if not RC.writes_rules(c)]
assert not any(RC.writes_rules(c) for c in allow), [c for c in allow if RC.writes_rules(c)]
assert not RC.writes_rules("cat > /tmp/zq/n.md <<'E'\nsed -i 's/a/b/' valuation/RULES.md\nE") and RC.writes_rules("bash -c \"sed -i 's/a/b/' valuation/RULES.md\"") and RC.writes_rules("cd /mnt/project-files/valuation && echo x >> RULES.md")  # 2026-12-22: a note naming the edit is no edit
assert RC.writes_rules("cat > /tmp/zq/e.py <<'E'\nopen('/mnt/project-files/valuation/RULES.md', 'a').write('x')\nE") and not RC.writes_rules("cat > /tmp/zq/e.py <<'E'\nprint(open('/mnt/project-files/valuation/RULES.md').read())\nE")  # a script for a later run
print('rule_check tests passed')
