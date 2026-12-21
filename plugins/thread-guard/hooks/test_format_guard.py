"""Tests for format_guard.py (RULES 58): a formatting-only rewrite of a project file is refused right after the tool call."""
import testenv  # first: a test never touches the live thread-guard record
import os, sys, tempfile, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import format_guard as fg

# pre note: bulk write into the project gets the reminder, a read does not
assert fg.pre_note('Bash', {'command': "cd /mnt/project-files/valuation && python3 -c \"import json; json.dump(d, open('data/x.json','w'))\""})
assert fg.pre_note('Bash', {'command': 'cat /mnt/project-files/valuation/RULES.md'}) is None
assert fg.pre_note('Read', {'file_path': '/mnt/project-files/x'}) is None

# post check with a stand-in project root and format checker
tmp = tempfile.mkdtemp(); fg.ROOTS = (tmp, tmp + '_alias'); fg.VAL = os.path.join(tmp, 'valuation')
os.makedirs(os.path.join(tmp, 'valuation', 'data'))
f = os.path.join(tmp, 'valuation', 'data', 'log.csv')
open(f, 'wb').write(b'a,b\nABT,2\n')  # LF on disk
fc = types.SimpleNamespace(head_bytes=lambda p: b'a,b\r\nXEL,1\r\nABT,2\r\n',
                           problems=lambda path, old, new: (['RULES 58: line endings changed'] if old.count(b'\r\n') and not new.count(b'\r\n') else []))
P = fg.post_problems('Bash', {'command': f'python3 -c "open(\'{f}\',\'w\').write(s)"'}, fc=fc)
assert P and 'line endings' in P[0], P
# a script the command runs names the file by a relative quoted path
s = os.path.join(tmp, 'purge.py'); open(s, 'w').write("V='%s/valuation'\nJ=['data/log.csv']\n" % tmp)
P = fg.post_problems('Bash', {'command': f'cd {tmp}/valuation && python3 -I {s}'}, fc=fc)
assert P, 'script-named file not checked'
# Write tool path is checked; a file outside the project is not
assert fg.post_problems('Write', {'file_path': f}, fc=fc)
assert fg.post_problems('Write', {'file_path': '/tmp/elsewhere.csv'}, fc=fc) == []
print('test_format_guard: all passed (format-only rewrite refused after the call)')
