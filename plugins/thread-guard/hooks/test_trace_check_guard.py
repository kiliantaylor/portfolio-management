"""Tests for trace_check_guard.py: python3 plugins/thread-guard/hooks/test_trace_check_guard.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trace_check_guard as h
D = '/mnt/project-files/valuation/data/source_trace_checks'
RES = f'{D}/2026-11-16_T_result_1.json'
# the thread itself cannot answer for its own reasons
assert h.check('Write', {'file_path': RES, 'content': '{"results": []}'})
assert h.check('Bash', {'command': f"echo '{{}}' > {RES}"})
assert h.check('Bash', {'command': f"python3 -c \"import json; json.dump({{}}, open('{RES}','w'))\""})
assert h.check('Bash', {'command': f'cp /tmp/r.json {RES}'})
assert h.check('Write', {'file_path': '/tmp/ok.py', 'content': f"import json; json.dump(x, open('{D}/U_T_result_1.json','w'))"})
# nobody writes the store or the brief by hand
assert h.check('Write', {'file_path': f'{D}/2026-11-16_T.json', 'content': '{}'}, sub=True)
assert h.check('Edit', {'file_path': f'{D}/brief_2026-11-16_T.md', 'old_string': 'a', 'new_string': 'b'}, sub=True)
# a checker subagent writes its result; anyone reads
assert h.check('Write', {'file_path': RES, 'content': '{"results": []}'}, sub=True) is None
assert h.check('Bash', {'command': f'cat {D}/brief_2026-11-16_T.md'}) is None
assert h.check('Bash', {'command': f'ls {D}'}) is None
assert h.check('Bash', {'command': 'python3 valuation/source_trace.py check 2026-11-16 T'}) is None
# 12-21 false-block class: naming the folder while writing elsewhere passes; a real write into it is still refused
assert h.check('Bash', {'command': f"cat > /tmp/edit.py <<'EOF'\nDIR = '{D}'\nEOF\npython3 /tmp/edit.py"}) is None
assert h.check('Bash', {'command': f'grep -l unchanged {D}/*.json > /tmp/list.txt'}) is None
assert h.check('Bash', {'command': f'rm {D}/2026-11-16_T_result_1.json'})
assert h.check('Bash', {'command': f"python3 - <<'EOF'\nimport json\np = '{RES}'\njson.dump({{}}, open(p, 'w'))\nEOF"})
# a helper script that writes a result is refused; a file that only names the folder (this guard's own code, a doc) passes
assert h.check('Write', {'file_path': '/tmp/w.py', 'content': f"import json\njson.dump({{'ok': 1}}, open('{RES}', 'w'))\n"})
assert h.check('Write', {'file_path': '/tmp/w.sh', 'content': f"echo '{{}}' > {RES}\n"})
assert h.check('Edit', {'file_path': 'hooks/trace_check_guard.py', 'old_string': 'x',
                        'new_string': f"PROBES = ('{RES}',)\nRESULT_SEEN = 'checked'\n"}) is None
assert h.check('Write', {'file_path': '/tmp/notes.md', 'content': f'Results live in {RES}; checked by an agent.\n'}) is None
assert h.check('Write', {'file_path': '/tmp/x.py', 'content': 'print(1)'}) is None
# 12-22: a link that points into the folder writes only where the link is; one made in the folder, or written through, is refused
assert h.check('Bash', {'command': f'mkdir -p /tmp/v/data; ln -sfn {D} /tmp/v/data/source_trace_checks2; ln -s {RES} /tmp/r.json'}, cwd='/tmp') is None
assert h.check('Bash', {'command': f'ln -s /tmp/r.json {RES}'}, cwd='/tmp')
assert h.check('Bash', {'command': f'ln -s {D} /tmp/zz_t; echo x > /tmp/zz_t/2026-11-16_T_result_1.json'}, cwd='/tmp')
# end to end: the hook prints a deny for the thread, nothing for a subagent
import json, subprocess
run = lambda d: subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'trace_check_guard.py')],
                               input=json.dumps(d), capture_output=True, text=True).stdout
out = run(dict(tool_name='Write', tool_input={'file_path': RES, 'content': '{}'}, transcript_path='/x/session.jsonl'))
assert json.loads(out)['hookSpecificOutput']['permissionDecision'] == 'deny'
assert run(dict(tool_name='Write', tool_input={'file_path': RES, 'content': '{}'}, agent_id='a1', transcript_path='/x/subagents/a1.jsonl')) == ''
print('ok')
