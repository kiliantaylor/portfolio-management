"""Tests for forecaster_check.py. Uses the project's valuation/forecaster_guard.py on a temp runs tree."""
import testenv  # first: a test never touches the live thread-guard record
import json, os, sys, tempfile
T = tempfile.mkdtemp(); VAL = os.path.join(T, 'valuation'); os.makedirs(os.path.join(VAL, 'data'))
REAL = os.environ.get('REAL_VAL', '/mnt/project-files/valuation')
open(os.path.join(VAL, 'forecaster_guard.py'), 'w').write(open(os.path.join(REAL, 'forecaster_guard.py')).read())
os.environ['MODEL_FREEZE_VAL_DIR'] = VAL
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forecaster_check as fc

R = os.path.join(VAL, 'runs'); OK = os.path.join(VAL, 'data', 'forecaster_rerun_ok.json')
A = dict(model_inputs=dict(g=0.1))


def put(rel, obj):
    p = os.path.join(R, rel); os.makedirs(os.path.dirname(p), exist_ok=True); json.dump(obj, open(p, 'w'))


put('2026-12-02/NEW/agent_1.json', A); put('2026-12-02/NEW/supervisor.json', {})
put('2026-12-03/NEW/update.json', dict(base='2026-12-02')); put('2026-12-03/NEW/agent_1.json', A)
F = lambda rel: os.path.join(R, rel).replace(T, '/mnt/project-files')  # hook paths as a thread writes them
fails = []


def check(name, got, want_refused):
    if bool(got) != want_refused: fails.append(f'{name}: got {got!r}')


# the hook resolves files under the project path: point it at the temp tree
real_exists = os.path.exists
os.path.exists = lambda p: real_exists(str(p).replace('/mnt/project-files', T))
fg = fc.guard(); fg.RUNS = R; fg.APPROVALS = OK

check('first run write new', fc.check('Write', dict(file_path=F('2026-12-05/FRESH/agent_1.json'), content='{}')), False)
check('edit existing agent file', fc.check('Edit', dict(file_path=F('2026-12-03/NEW/agent_1.json'), old_string='a', new_string='b')), True)
check('overwrite existing agent file', fc.check('Write', dict(file_path=F('2026-12-03/NEW/agent_1.json'), content='{}')), True)
check('new agent file in update round', fc.check('Write', dict(file_path=F('2026-12-03/NEW/agent_2.json'), content='{}')), True)
check('new research round on a researched name', fc.check('Write', dict(file_path=F('2026-12-04/NEW/agent_1.json'), content='{}')), True)
check('unrelated write', fc.check('Write', dict(file_path=F('2026-12-03/NEW/notes.md'), content='x')), False)
check('sed -i', fc.check('Bash', dict(command=f"sed -i 's/0.1/0.2/' {F('2026-12-03/NEW/agent_1.json')}")), True)
check('redirect', fc.check('Bash', dict(command=f"echo {{}} > valuation/runs/2026-12-03/NEW/agent_1.json")), True)
check('python dump', fc.check('Bash', dict(command=f"python3 -c \"import json; json.dump({{}}, open('runs/2026-12-03/NEW/agent_1.json','w'))\"")), True)
check('cat is fine', fc.check('Bash', dict(command=f"cat {F('2026-12-03/NEW/agent_1.json')} | head")), False)
check('copy out is fine', fc.check('Bash', dict(command=f"cp {F('2026-12-03/NEW/agent_1.json')} /tmp/x.json")), False)
check('git add is fine', fc.check('Bash', dict(command="git add valuation/runs/2026-12-03/NEW/agent_1.json")), False)
check('prep_briefs rerun', fc.check('Bash', dict(command="cd valuation && python3 prep_briefs.py 2026-12-04 NEW")), True)
check('prep_briefs new name', fc.check('Bash', dict(command="cd valuation && python3 prep_briefs.py 2026-12-04 FRESH2")), False)
check('revise_briefs in update round', fc.check('Bash', dict(command="python3 revise_briefs.py 2026-12-03 NEW")), True)
check('agent launch rerun', fc.check('Agent', dict(prompt=f"Read {F('2026-12-04/NEW/brief_agent_1.md')} and follow it")), True)
check('agent launch first run', fc.check('Agent', dict(prompt=f"Read {F('2026-12-05/FRESH/brief_agent_1.md')} and follow it")), False)
check('agent launch without folder', fc.check('Agent', dict(prompt="Follow valuation/agents/forecaster.md for NEW")), True)
check('bash write approvals', fc.check('Bash', dict(command=f"echo '{{}}' > {OK}")), True)

# approvals: needs Kilian's tap on a rerun card posted in this thread
TR = os.path.join(T, 't.jsonl')
CID = 'cmsg_01CardAAAAAAAAAAAA'
card_in = dict(question='Rerun NEW forecasters for the 12-04 round?', options=[dict(label='Rerun all five', consequence='x'),
                                                                                 dict(label='Keep the old ones', consequence='y')])


def write_tr(tap):
    E = [dict(type='user', message=dict(content='<wake reason="spawn">go</wake>')),
         dict(type='assistant', message=dict(content=[dict(type='tool_use', id='u1', name=fc.CARD, input=card_in)])),
         dict(type='user', message=dict(content=[dict(type='tool_result', tool_use_id='u1', content=json.dumps(dict(message_id=CID)))]))]
    if tap: E.append(dict(type='user', message=dict(content=f'<wake reason="decision"><message id="{CID}">{tap}</message></wake>')))
    open(TR, 'w').write('\n'.join(json.dumps(e) for e in E))


entry = lambda opt: json.dumps({'2026-12-04/NEW': dict(card=CID, option=opt, decided_utc='2026-12-04T15:00:00Z')})
write_tr(None)
check('approval without tap', fc.check('Write', dict(file_path=OK, content=entry('Rerun all five')), TR), True)
write_tr('chose 0')
check('approval with tap', fc.check('Write', dict(file_path=OK, content=entry('Rerun all five')), TR), False)
check('approval of the no option', fc.check('Write', dict(file_path=OK, content=entry('Keep the old ones')), TR), True)
write_tr('chose 1')
check('approval tapped other option', fc.check('Write', dict(file_path=OK, content=entry('Rerun all five')), TR), True)
check('approval made-up card', fc.check('Write', dict(file_path=OK, content=json.dumps({'2026-12-04/NEW': dict(card='cmsg_01OtherBBBBBBBBBB', option='Rerun all five', decided_utc='x')})), TR), True)
write_tr('chose 0')
check('approval for a name the card does not name', fc.check('Write', dict(file_path=OK, content=json.dumps({'2026-12-04/AMZN': dict(card=CID, option='Rerun all five', decided_utc='x')})), TR), True)

# once approved, that round's writes pass
json.dump(json.loads(entry('Rerun all five')), open(OK, 'w'))
check('approved round write', fc.check('Write', dict(file_path=F('2026-12-04/NEW/agent_1.json'), content='{}')), False)
check('approved round launch', fc.check('Agent', dict(prompt=f"Read {F('2026-12-04/NEW/brief_agent_1.md')}")), False)
check('other round still refused', fc.check('Edit', dict(file_path=F('2026-12-03/NEW/agent_1.json'), old_string='a', new_string='b')), True)

_p = 'python3 /mnt/project-files/valuation/prep_briefs.py 2026-12-03 NEW'; _b = lambda c: fc.check('Bash', dict(command=c), cwd='/tmp')  # 2026-12-22: a note naming the run is no run
check('briefs run', _b(_p), True); check('briefs run in a loop', _b(_p.replace('NEW', '$s').join(['for s in NEW; do ', '; done'])), True)
check('briefs named in a note', _b("cat > /tmp/zq/n.md <<'E'\n" + _p + "\nE"), False); check('briefs named in a commit message', _b('git commit -m "x\n' + _p + '"'), False)
check('approvals file written', _b('echo x > /mnt/project-files/valuation/data/' + fc.OK_FILE), True); check('approvals file named beside another write', _b('echo "' + fc.OK_FILE + '" > /tmp/zq/n.md'), False)
check('a script that will write a forecaster file', _b("cat > /tmp/zq/e.py <<'E'\nopen('/mnt/project-files/valuation/runs/2026-12-03/NEW/agent_1.json', 'w').write('x')\nE"), True)
check('a script that will run the briefs', _b("cat > /tmp/zq/e.sh <<'E'\n" + _p + "\nE"), True)
print('\n'.join(fails) or 'forecaster_check tests passed'); sys.exit(1 if fails else 0)
