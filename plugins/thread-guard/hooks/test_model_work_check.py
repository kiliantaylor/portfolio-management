"""Tests for model_work_check.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_model_work_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ['MODEL_FREEZE_VAL_DIR'] = tempfile.mkdtemp()  # no data files: frozen falls back to BE, TT
import model_work_check as m

FZ = {'BE', 'TT'}
WAKE = dict(type='user', message=dict(role='user', content='<wake reason="spawn"><message from="human">go</message></wake>'))
def post(text): return dict(type='assistant', message=dict(role='assistant', content=[dict(type='tool_use', name=m.POST, input=dict(text=text))]))
def tr(*entries):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False); f.write('\n'.join(json.dumps(e) for e in entries)); f.close(); return f.name
B = lambda c: ('Bash', {'command': c})
def ref(call, path, fz=FZ): return m.check(call[0], call[1], path, fz)

assert m.frozen() == FZ  # fail closed
announced_tt = tr(WAKE, post('Rerunning the TT model engine now'))
# 1. freeze: refused even when announced
for c in ['cd /mnt/project-files/valuation && python3 model_engine.py run 2026-11-27 TT',
          'python3 model_sheet.py 2026-10-30 TT', 'python3 name_update.py start TT --why x', 'python3 name_update.py fix 2026-11-27 BE b.py',
          'python3 name_update.py sheet 2026-10-30 TT', 'python3 combine.py 2026-11-27 TT NVDA --research 2026-10-30',
          'python3 nightly.py 2026-11-27 --after-targets NVDA TT', 'python3 driver_sensitivity/sens.py run TT',
          'python3 driver_models/BE/legs_1130/build.py', 'python3 -c "import model_engine; model_engine.run_set(x, \'TT\')"']:
    r = ref(B(c), announced_tt); assert r and r.startswith('MODEL FREEZE'), c
assert ref(('Write', {'file_path': '/mnt/project-files/valuation/runs/2026-11-27/TT/supervisor.json'}), announced_tt).startswith('MODEL FREEZE')
assert ref(('Edit', {'file_path': '/mnt/attach/project-files/valuation/driver_models/BE/x.py'}), announced_tt).startswith('MODEL FREEZE')
assert ref(('Artifact', {'type_url': 'x', 'title': 'TT driver model (2026-11-30)'}), announced_tt).startswith('MODEL FREEZE')
assert ref(('Artifact', {'url': 'https://claude.ai/artifact/a', 'asset': True, 'file_path': '/x/driver_model_BE.xlsx'}), announced_tt).startswith('MODEL FREEZE')
# not frozen work: verify, plain nightly re-mark, other names, read-only
nightly = tr(WAKE, post('Running the nightly combine re-mark'))
for c in ['python3 model_sheet.py verify 2026-10-30 TT', 'python3 combine.py 2026-11-27 TT NVDA', 'python3 nightly.py 2026-11-27',
          'cat /mnt/project-files/valuation/runs/2026-11-27/TT/result.json', 'git checkout HEAD -- valuation/runs/2026-11-27/TT']:
    r = ref(B(c), nightly); assert r is None or not r.startswith('MODEL FREEZE'), (c, r)
assert ref(B('python3 model_engine.py run 2026-11-27 TT'), announced_tt, fz=set()) is None  # unfrozen + announced
# 2. say it first
silent = tr(WAKE)
assert ref(B('python3 model_engine.py run 2026-11-27 NVDA'), silent).startswith('SAY IT FIRST')
assert ref(B('python3 model_engine.py run 2026-11-27 NVDA'), tr(WAKE, post('Rerunning the model engine for AMAT'))).startswith('SAY IT FIRST')  # wrong ticker
assert ref(B('python3 model_engine.py run 2026-11-27 NVDA'), tr(WAKE, post('Rerunning the NVDA model engine to apply the fix'))) is None
assert ref(B('python3 model_engine.py run 2026-11-27 NVDA'), tr(WAKE, post('Rerunning the NVDA model engine'), post('Done.'))).startswith('SAY IT FIRST')  # latest line only
assert ref(B('git commit -m x -- a.py'), tr(WAKE, post('Writing the hook'))).startswith('SAY IT FIRST')
assert ref(B('git add a && git commit -m x'), tr(WAKE, post('Committing the hook and opening a PR'))) is None
assert ref(B('git commit -m x && git push -u origin b'), tr(WAKE, post('Committing the hook'))).startswith('SAY IT FIRST')  # push not named
assert ref(B('gh api -X POST repos/o/r/pulls -f title=x'), tr(WAKE, post('Opening the PR now'))) is None
assert ref(('Write', {'file_path': '/mnt/project-files/valuation/data/trades.json'}), tr(WAKE, post('Writing the data'))).startswith('SAY IT FIRST')
assert ref(('Write', {'file_path': '/mnt/project-files/valuation/data/trades.json'}), tr(WAKE, post('Adding the fill to trades.json'))) is None
assert ref(('Edit', {'file_path': '/mnt/project-files/valuation/model_engine.py'}), silent) is None  # code edits are not data writes
assert ref(('Artifact', {'file_path': '/x/p.html'}), tr(WAKE, post('Republishing Price Targets with the fix'))) is None
assert ref(('Artifact', {'file_path': '/x/p.html'}), silent).startswith('SAY IT FIRST')
assert ref(('Artifact', {'action': 'read', 'url': 'u'}), silent) is None
assert ref(B('python3 model_engine.py run 2026-11-27 NVDA'), tr()) is None  # no thread (scheduled nightly): part 2 off
assert ref(('mcp__hearthbot__post_message', {'text': 'x'}), silent) is None
# 2b. a read, grep or test that only NAMES a script is not the action (2026-12-01 false positives); running it still is
for c in ['python3 /mnt/project-files/valuation/test_publish_check.py', 'cd /mnt/project-files/valuation && python3 test_publish_check.py -v',
          'grep -n "market" /mnt/project-files/valuation/nightly.py', 'sed -n 320,335p valuation/nightly.py', 'cat publish_pt.py | head',
          'python3 publish_check.py 2026-11-30', 'python3 publish_check.py --live-check', 'grep -rn "python3 nightly.py" valuation/RULES.md',
          'echo "python3 nightly.py 2026-11-30 --after-targets NVDA"', 'grep "model_engine.py run 2026-11-27 NVDA" notes.md',
          'cat /mnt/project-files/valuation/driver_models/NVDA/build.py', 'python3 -m py_compile nightly_audit.py build_report_test.py',
          'git log --oneline -- valuation/nightly.py', 'wc -l combine.py']:
    assert ref(B(c), silent) is None, c
for c in ['python3 nightly.py 2026-11-30', 'cd /mnt/project-files/valuation && python3 nightly.py 2026-11-30 --after-targets NVDA --why x',
          'timeout 500 python3 /mnt/project-files/valuation/nightly.py 2026-11-30', 'VAL=x python3 -u build_report.py 2026-11-30',
          './publish_pt.py 2026-11-30', 'python3 publish_check.py 2026-11-30 --stamp', 'python3 publish_check.py 2026-11-30 --page p.html --stamp --no-push',
          '(cd valuation; python3 publish_pt.py 2026-11-30)', 'grep x a.txt && python3 nightly.py 2026-11-30', 'python3 combine.py 2026-11-27 NVDA',
          'python3 valuation/driver_models/NVDA/legs/build.py', 'nohup python3 model_engine.py run 2026-11-27 NVDA > /tmp/l 2>&1']:
    r = ref(B(c), silent); assert r and r.startswith('SAY IT FIRST'), c
# freeze still catches the runs through the new matcher
assert ref(B('cd v && timeout 900 python3 -u nightly.py 2026-11-27 --after-targets TT'), announced_tt).startswith('MODEL FREEZE')
assert ref(B('/usr/bin/python3 /mnt/project-files/valuation/model_engine.py run 2026-11-27 TT'), announced_tt).startswith('MODEL FREEZE')

# SUBAGENTS (2026-12-02): a citation-gate checker writes its own gate/shard_N.json without a chat line naming it; anything
# else a subagent changes still needs the parent's line; the freeze binds subagents too.
import subprocess
def hook(inp, path):
    out = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model_work_check.py')],
                         input=json.dumps(dict(inp, transcript_path=path)), capture_output=True, text=True).stdout
    return json.loads(out)['hookSpecificOutput']['permissionDecisionReason'] if out.strip() else None
gate_line = tr(WAKE, post('Starting the CRDO citation gate: 4 checker agents in parallel'))
SH = '/mnt/project-files/valuation/runs/2026-12-01/CRDO/gate/shard_2.json'
assert hook(dict(tool_name='Write', tool_input={'file_path': SH}, agent_id='a1'), gate_line) is None
assert hook(dict(tool_name='Write', tool_input={'file_path': SH.replace('shard_2', 'shard_text_1')}, agent_id='a1'), gate_line) is None
assert hook(dict(tool_name='Write', tool_input={'file_path': SH}), gate_line).startswith('SAY IT FIRST')   # parent: still names it
assert hook(dict(tool_name='Write', tool_input={'file_path': SH.replace('gate/shard_2', 'supervisor')}, agent_id='a1'), gate_line).startswith('SAY IT FIRST')
assert hook(dict(tool_name='Bash', tool_input={'command': 'git ' + 'push'}, agent_id='a1'), gate_line).startswith('SAY IT FIRST')
assert hook(dict(tool_name='Write', tool_input={'file_path': SH.replace('CRDO', 'TT')}, agent_id='a1'), gate_line).startswith('MODEL FREEZE')

# WHAT RUNS, NOT WHAT THE TEXT SAYS (2026-12-22: a design note written to a scratch file was refused as TT work)
_n = 'python3 nightly.py 2026-12-22 --after-targets TT'; _s = 'python3 name_update.py start TT --why x'; _w = "cat > /tmp/zq/s.sh <<'E'\n" + _n + "\nE\n"
frz = lambda c, cwd='/tmp': bool(m.freeze_hit('Bash', {'command': c}, FZ, cwd))
for c in ["cat > /tmp/zq/n.md <<'E'\n" + _n + "\nE", "python3 - <<'E'\nopen('/tmp/zq/n.md', 'w').write(\'\'\'x\n" + _n + "\n\'\'\')\nE", 'echo "note\n' + _n + '\n" > /tmp/zq/n.md',
          'git commit -m "why\n' + _n + '\n"', _w.replace('s.sh', 's.md') + 'wc -l /tmp/zq/s.md', "sh /mnt/project-files/valuation/vgit.sh commit -m 'TT stays frozen\npython3 sens.py run TT is not run' -- a.md", "python3 /x/hooks/wording_check.py allow-next --why 'the note names python3 sens.py run TT'", "python3 - <<'E'\nimport subprocess\nopen('/tmp/zq/n.md', 'w').write('''\npython3 sens.py run TT\n''')\nsubprocess.run(['git', 'status'])\nE", 'cat /mnt/project-files/valuation/driver_models/TT/build.py | python3 -c "import sys; print(len(sys.stdin.read()))"', 'cd /mnt/project-files/valuation/driver_models/TT && ls -l; cat build.py | head', 'find /tmp/zq -name "*.md"; echo "next: python3 sens.py run TT once it has a driver" >> /tmp/zq/n.md', 'D=$(date +%F); python3 nightly.py $D --after-targets NVDA; git commit -m "NVDA page; TT stays frozen"', 'python3 nightly.py $(date +%F) && echo "next: --after-targets TT once it has a driver" >> notes.md', 'python3 nightly.py 2026-12-22 --after-targets $(cat names.txt); git commit -m "TT stays frozen"', 'git commit -m "TT stays frozen\npython was not run on driver_models/TT/build.py"', 'git commit -m "name_update.start is unchanged\nso is \'TT\'"',
          "python3 - <<'E'\nopen('/tmp/zq/n.md', 'w').write('see driver_models/TT/build.py')\nE", "python3 - <<'E'\nprint(open('/x/driver_models/TT/build.py').read())\nE", "cat > /tmp/zq/test_a.py <<'E'\nC = \"import model_engine; model_engine.run_set(x, 'TT')\"\nF = {'TT'}\nE\npython3 /tmp/zq/test_a.py"]:
    assert not frz(c), c
for c in [_n, _w + 'wc -l /tmp/zq/s.sh', "echo '" + _n + "' > /tmp/zq/u.sh; bash /tmp/zq/u.sh", "echo '" + _n + "' > /tmp/zq/u; sh /tmp/zq/u", 'python3 nightly.py 2026-12-22 --after-targets $(echo TT)', 'for x in $(echo TT NVDA); do python3 nightly.py 2026-12-22 --after-targets $x; done', 'echo TT | while read x; do python3 nightly.py 2026-12-22 --after-targets $x; done', 'echo TT | xargs python3 nightly.py 2026-12-22 --after-targets', 'python3 combine.py 2026-12-22 $(echo TT) --research', 'python3 sens.py run $(echo TT)', 'python3 sens.py run TT', 'setsid bash -c "python3 /mnt/project-files/valuation/driver_models/TT/build.py"', 'setsid bash -c "python3 sens.py run TT"', 'setsid python3 sens.py run TT', 'tmux new -d "python3 sens.py run TT"', "trap 'python3 sens.py run TT' EXIT", 'python3 - <<\'E\'\nimport subprocess\nscript = """\npython3 sens.py run TT\n"""\nsubprocess.run(script, shell=True)\nE', 'python3 -c "import os; os.system(\'python3 sens.py run TT\')"', "python3 - <<'E'\nimport subprocess, sys\nsubprocess.run([sys.executable, 'sens.py', 'run', 'TT'])\nE", 'cd /mnt/project-files/valuation/driver_models/TT/ && python3 build.py', 'cd /mnt/project-files/valuation/driver_models/TT; ./build.py', 'cd /mnt/project-files/valuation/driver_models; python3 TT/build.py', 'python3 < /mnt/project-files/valuation/driver_models/TT/build.py', 'cat /mnt/project-files/valuation/driver_models/TT/build.py | python3', 'cat /mnt/project-files/valuation/driver_models/TT/build.py | python3 -', 'PYTHONPATH=/mnt/project-files/valuation/driver_models/TT/ python3 -c "import build"', 'export PYTHONPATH=/mnt/project-files/valuation/driver_models/TT; python3 -c "import build"', "python3 - <<'E'\nopen('/tmp/zq/s.sh','w').write('''\npython3 name_update.py start TT --why x\n''')\nE\nbash /tmp/zq/s.sh", "printf '\\npython3 sens.py run TT\\n' | tee /tmp/zq/s.sh; bash /tmp/zq/s.sh", "watch 'python3 sens.py run TT'", "cat > /tmp/zq/a.py <<'E'\nimport name_update\nname_update.start('TT')\nE",
          "python3 - <<'E'\nopen('/mnt/project-files/valuation/driver_models/TT/x.py', 'w').write('')\nE", "python3 - <<'E'\nimport sys\nsys.path.insert(0, '/x/driver_models/TT/')\nimport build\nE", "bash <<'E'\n" + _n + "\nE", _w + 'bash /tmp/zq/s.sh', _w + 'bash /tmp/zq/*.sh', _w + 'cd /tmp/zq && bash ./s.sh', _w + 'for f in /tmp/zq/s.sh; do bash $f; done', _w + 'for f in /tmp/zq/*; do bash $f; done',
          _w + 'chmod +x /tmp/zq/s.sh; /tmp/zq/s.sh', _w + '. /tmp/zq/s.sh', _w + 'X=/tmp/zq/s.sh; bash $X', _w + "find /tmp/zq -name '*.sh' -exec bash {} \\;", _w + 'cp /tmp/zq/s.sh /tmp/zq/t.sh; bash /tmp/zq/t.sh',
          'x=$(cd valuation && ' + _s + ')', 'x=`' + _s + '`', "cat <<'E' | bash\n" + _n + "\nE", 'echo "' + _n + '" | sh', 'bash -c "' + _n + '"', 'nohup sh -c "' + _n + '" &', 'eval "' + _n + '"', 'if true; then ' + _n + '; fi',
          'for s in NVDA TT; do python3 name_update.py start $s --why x; done', 'diff <(' + _s + ') /dev/null', 'echo TT | xargs -I% python3 name_update.py start TT', "cat > /tmp/zq/n.md <<'E'\nnote\nE\n" + _s,
          "python3 - <<'E'\nimport model_engine as e\ne.run_set(1, 'TT')\nE", "python3 - <<'E'\nfrom valuation import name_update\nname_update.start('TT')\nE", "cat > /tmp/zq/a.py <<'E'\nimport name_update\nname_update.start('TT')\nE\npython3 /tmp/zq/a.py",
          "python3 - <<'E'\nimport subprocess\nsubprocess.run(['python3', 'name_update.py', 'start', 'TT'])\nE", 'python3 -c "import os; os.system(\'' + _s + '\')"', "python3 - <<'E'\nexec(\"import model_engine; model_engine.run('TT')\"); x = 'TT'\nE"]:
    assert frz(c), c
assert m.bash_actions("cat > /tmp/zq/t.py <<'E'\nx = 1\ngit commit -m x\nE") == [] and m.bash_actions('cd /tmp && git commit -m x')
# a program that moves into a frozen model's folder and loads what is there (2026-12-22), with and without the slash
for d in ['driver_models/TT/', 'driver_models/TT', 'driver_models/TT/legs']:
    for c in ["import os\nos.chdir('/mnt/project-files/valuation/%s')\nimport build", "from os import chdir\nchdir('/mnt/project-files/valuation/%s')\nimport build",
              "import sys\nsys.path.insert(0, '/mnt/project-files/valuation/%s')\nimport build"]: assert frz("python3 - <<'E'\n" + c % d + "\nE"), (c, d)
for c in ["import os\nos.chdir('/mnt/project-files/valuation/driver_models/TTX')\nimport build", "import os\nos.chdir('/tmp')\nprint('TT')", "print(open('/mnt/project-files/valuation/driver_models/TT/notes.md').read())"]:
    assert not frz("python3 - <<'E'\n" + c + "\nE"), c
print('test_model_work_check ok')
import tempfile as _tf2
_s = _tf2.mkdtemp() + '/s.sh'; open(_s, 'w').write('echo hello\n')  # a script that is already there, written again by this call and run
for c in ["python3 - <<'E'\nopen('%s', 'w').write(\'\'\'\npython3 sens.py run TT\n\'\'\')\nE\nbash %s" % (_s, _s), "sed -i 's/hello/x\\npython3 sens.py run TT/' %s; bash %s" % (_s, _s)]: assert frz(c), c
assert not frz("bash %s; echo 'next: python3 sens.py run TT' >> /tmp/zq/n.md" % _s), 'a script that was there, run beside a note'
