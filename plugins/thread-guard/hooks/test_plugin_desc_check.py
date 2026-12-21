"""Tests for plugin_desc_check.py: python3 plugins/thread-guard/hooks/test_plugin_desc_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import plugin_desc_check as h
P = '/x/plugins/thread-guard/.claude-plugin/plugin.json'
OLD = json.dumps({'name': 'thread-guard', 'version': '0.2.18', 'description': 'short one'}, indent=2)
R = lambda p: OLD
C = lambda t, ti: h.check(t, ti, R)
assert C('Edit', {'file_path': P, 'old_string': '"short one"', 'new_string': '"short one, and more"'})
assert C('Write', {'file_path': P, 'content': OLD.replace('short one', 'a much longer one')})
assert C('Edit', {'file_path': P, 'old_string': '"version"', 'new_string': '"version'})                    # unparseable
assert C('Bash', {'command': "python3 -c \"import json; json.dump(d, open('plugins/thread-guard/.claude-plugin/plugin.json','w'))\""})
assert C('Edit', {'file_path': P, 'old_string': '0.2.18', 'new_string': '0.2.19'}) is None
assert C('Edit', {'file_path': P, 'old_string': '"short one"', 'new_string': '"short"'}) is None
assert C('Bash', {'command': 'cat plugins/thread-guard/.claude-plugin/plugin.json'}) is None
assert C('Edit', {'file_path': '/x/other/plugin.json', 'old_string': 'a', 'new_string': 'bbbb'}) is None
# shell writes aimed at the file are refused
F = 'plugins/thread-guard/.claude-plugin/plugin.json'
assert C('Bash', {'command': f"sed -i 's/0.2.85/0.2.86/' {F}"})
assert C('Bash', {'command': f"cd /h/repo && sed -i -E 's/x/y/' {F} && git diff"})
assert C('Bash', {'command': f'echo x > {F}'})
assert C('Bash', {'command': f'jq . a | tee {F}'})
assert C('Bash', {'command': f"python3 - <<'EOF'\nimport json\np='{F}'\nopen(p, 'w').write('x')\nEOF"})
# false blocks 12-17: reads, git add/commit and merges with an unrelated '>' (2>&1, heredoc tags) pass
assert C('Bash', {'command': f"cd /h/repo && git fetch -q origin main 2>&1|tail -2; git show origin/main:{F} | grep version"}) is None
assert C('Bash', {'command': f'cd /h/repo && git add plugins/thread-guard/hooks/a.py {F} && git commit -q -m "thread-guard 0.2.83: x -> y"'}) is None
assert C('Bash', {'command': "python3 session_log.py wake <<'WAKE_END'\n<relay from=\"coordinator\">bump plugin</relay>\nWAKE_END\n"
                             f"cd /h/repo && git fetch -q origin main && git merge --no-edit origin/main 2>&1 | tail -3; grep version {F}; git status --short | head"}) is None
# 12-17 replay: a heredoc script that feeds sample write commands to this check, as quoted strings, writes nothing
assert C('Bash', {'command': "cd h; python3 - <<'EOF'\nimport plugin_desc_check as h\nfor cmd in [\"sed -i 's/a/b/' " + F + "\",\n  \"echo x > " + F + "\",\n  \"python3 -c \\\"import json; json.dump(d, open('" + F + "','w'))\\\"\"]:\n    print(h.check('Bash', {'command': cmd}))\nEOF"}) is None
assert C('Bash', {'command': "bash <<'EOF'\nsed -i 's/a/b/' " + F + "\nEOF"})
# the shipped description stays at or under its 0.2.18 length
d = json.load(open(os.path.join(here, '..', '.claude-plugin', 'plugin.json')))['description']
assert len(d) <= 100, len(d)
print('plugin_desc_check tests passed')
