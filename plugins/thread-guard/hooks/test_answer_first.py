"""Tests for answer_first.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_answer_first.py"""
import testenv  # first: a test never touches the live thread-guard record
import datetime as dt, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import answer_first as a

T0 = dt.datetime(2026, 11, 30, 15, 27, tzinfo=dt.timezone.utc)
def at(m): return (T0 + dt.timedelta(minutes=m)).isoformat().replace('+00:00', 'Z')
def human(m): return dict(type='user', timestamp=at(m), message=dict(role='user', content='<wake><message from="human" trust="principal" author="K">why</message></wake>'))
def relay(m): return dict(type='user', timestamp=at(m), message=dict(role='user', content='<relay from="coordinator">note</relay>'))
def tool(m, name): return dict(type='assistant', timestamp=at(m), message=dict(role='assistant', content=[dict(type='tool_use', name=name, input={})]))
def result(m): return dict(type='user', timestamp=at(m), message=dict(role='user', content=[dict(type='tool_result', content='from="human" trust="principal"')]))

def owed(entries, now_min):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False); f.write('\n'.join(json.dumps(e) for e in entries)); f.close()
    try: return a.reply_owed(f.name, T0 + dt.timedelta(minutes=now_min))
    finally: os.unlink(f.name)

assert owed([human(0), tool(1, 'Bash')], 4) is None                                   # inside 5 minutes
assert owed([human(0), tool(1, 'Bash'), result(2)], 6) == 360                          # late, a tool result is not a human message
assert owed([human(0), tool(1, 'mcp__hearthbot__update_progress_checklist')], 6)       # a checklist is not a reply
assert owed([human(0), tool(1, 'mcp__hearthbot__react')], 6)                           # nor a reaction
assert owed([human(0), tool(3, 'mcp__hearthbot__post_message')], 30) is None           # replied
assert owed([human(0), tool(3, 'mcp__hearthbot__post_message'), human(10)], 16)        # a new message resets it
assert owed([human(0), tool(3, 'mcp__hearthbot__post_message'), relay(10)], 30) is None  # coordinator notes don't
assert owed([relay(0)], 30) is None
assert owed([], 30) is None

S = lambda c: bool(a.mount_search('Bash', {'command': c}))
assert S('cd /mnt/project-files/ && ls && grep -rln foo --include=*.py . | head')
assert S('grep -rn foo /mnt/project-files/') and S('find /mnt/attach/project-files -name x') and S('du -sh /mnt/project-files')
assert not S('cd /mnt/project-files/valuation && grep -rn foo .')
assert not S('grep -rn foo /mnt/project-files/valuation') and not S('ls /mnt/project-files/') and not S('du -sh /mnt/project-files/risk')
# false blocks 12-17: a word inside a heredoc script or pasted text is not a search; a cd plus named files is not one
assert not S("mkdir -p /tmp/s && cat > /tmp/s/p.py <<'EOF'\nimport ast\ntree = ast.parse(src)\nfiles = find(x)\nEOF\ncd /mnt/project-files && timeout 110 python3 /tmp/s/p.py > /tmp/s/o.txt 2>&1; head -3 /tmp/s/o.txt")
assert not S('cd /mnt/project-files && git status --short | head -50; ls valuation/safe_commit.py valuation/vgit.sh')
assert not S('echo "find other uncommitted code" ; cd /mnt/project-files && git status')
assert S("cd /mnt/project-files && timeout 60 grep -rn x . | head") and S('if true; then find /mnt/project-files -name x; fi')
assert S("cat <<'EOF' > /tmp/x\nhi\nEOF\ncd /mnt/project-files/ && grep -rln foo .")
assert a.mount_search('Grep', {'path': '/mnt/project-files/'}) and not a.mount_search('Grep', {'path': '/mnt/project-files/valuation'})

# SUBAGENTS (2026-12-02): a checker subagent can't post, so ANSWER WITHIN 5 MINUTES must not refuse its calls; the
# whole-mount search refusal still applies to it.
import subprocess
def hook(inp, entries):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False); f.write('\n'.join(json.dumps(e) for e in entries)); f.close()
    out = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'answer_first.py')],
                         input=json.dumps(dict(dict(session_id=f'h{os.getpid()}'), **inp, transcript_path=f.name)), capture_output=True, text=True).stdout
    os.unlink(f.name); return out.strip()
old = dict(type='user', timestamp=(dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=20)).isoformat().replace('+00:00', 'Z'),
           message=dict(role='user', content='<wake><message from="human" trust="principal" author="K">why</message></wake>'))
assert 'REPLY FIRST' in hook(dict(tool_name='Read', tool_input={}), [old])                     # parent still bound
assert hook(dict(tool_name='Read', tool_input={}, agent_id='a1'), [old]) == ''                # subagent not
assert 'WHOLE-MOUNT' in hook(dict(tool_name='Grep', tool_input={'path': '/mnt/project-files/'}, agent_id='a1'), [old])
# KEEP HIM POSTED (Kilian 2026-12-15, INTC audit silent 6+ min after one line)
def ck(m, text): return dict(type='assistant', timestamp=at(m), message=dict(role='assistant', content=[dict(type='tool_use', name='mcp__hearthbot__update_progress_checklist', input={'text': text})]))
def pt(m, name, pid): e = tool(m, name); e['promptId'] = pid; return e
def quiet(entries, now_min, pid=None):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False); f.write('\n'.join(json.dumps(e) for e in entries)); f.close()
    try: return a.silent_for(f.name, pid, T0 + dt.timedelta(minutes=now_min))
    finally: os.unlink(f.name)
P = 'mcp__hearthbot__post_message'
assert quiet([human(0), tool(1, P), tool(2, 'Bash')], 5) is None                        # 4 min since the post
assert quiet([human(0), tool(1, P), tool(2, 'Bash'), result(3), tool(6, 'Bash')], 7) == 360   # the INTC case: one line, then silence
assert quiet([human(0), tool(1, P), tool(5, P), tool(8, 'Bash')], 9) is None            # kept posting
assert quiet([relay(0), tool(1, 'Bash')], 6) == 360                                      # any turn, not only Kilian's
assert quiet([human(0), ck(1, 'a'), ck(4, 'b')], 8) is None                              # a changed checklist counts
assert quiet([human(0), ck(1, 'a'), ck(4, 'a')], 8) == 420                               # the same checklist again does not
assert quiet([human(0), tool(1, P), human(20)], 22) is None                              # a new wake starts a new turn
assert quiet([pt(0, 'Bash', 'p1'), pt(9, 'Bash', 'p1')], 10, 'p2') is None               # this call opens a new turn
assert quiet([pt(0, 'Bash', 'p1'), pt(9, 'Bash', 'p2')], 10, 'p2') is None               # promptId change = new turn
assert quiet([pt(0, 'Bash', 'p1'), pt(3, 'Bash', 'p1')], 10, 'p1') == 600
assert quiet([], 30) is None
recent = lambda mins: (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=mins)).isoformat().replace('+00:00', 'Z')
turn = [dict(old, timestamp=recent(9)), dict(type='assistant', timestamp=recent(8), message=dict(role='assistant', content=[dict(type='tool_use', name=P, input={})]))]
assert 'POST A STATUS' in hook(dict(tool_name='Bash', tool_input={'command': 'ls'}), turn)
assert hook(dict(tool_name='mcp__hearthbot__post_message', tool_input={}), turn) == ''  # the thread tools pass
assert hook(dict(tool_name='Bash', tool_input={'command': 'ls'}, agent_id='a1'), turn) == ''  # subagents can't post
# held again since 2026-12-23 ("you shouldn't be able to not update me"): one changed checklist line, sent beside the call, clears it
import session_log as SL
PID = os.getpid()   # a status call's mark is kept by session name: one left by a run just before must not count
H_ = os.path.dirname(os.path.abspath(__file__)); U = [0]
def add(sid, mins, name, inp=None, error=False, agent=None):
    U[0] += 1; ev = {'session_id': f'{sid}-{PID}', **({'agent_id': agent} if agent else {})}
    SL._append(SL.log_path(ev), [dict(type='assistant', timestamp=recent(mins), message=dict(role='assistant', content=[dict(type='tool_use', id=f'u{U[0]}', name=name, input=inp or {})])),
                                 dict(type='user', timestamp=recent(mins), message=dict(role='user', content=[dict(type='tool_result', tool_use_id=f'u{U[0]}', content='x', is_error=error)]))])
def live(sid, tool='Bash', inp=None):
    o = subprocess.run([sys.executable, os.path.join(H_, 'run.py'), 'answer_first.py'], capture_output=True, text=True,
                       input=json.dumps(dict(session_id=f'{sid}-{PID}', tool_name=tool, tool_input=inp or {'command': 'ls'}, hook_event_name='PreToolUse'))).stdout
    h = json.loads(o)['hookSpecificOutput'] if o.strip() else {}
    return h.get('permissionDecision') or ('note' if h.get('additionalContext') else None)
def begin(sid, his=True):
    w = dict(old, timestamp=recent(20)) if his else dict(old, timestamp=recent(20), message=dict(role='user', content='<wake reason="scheduled">nightly</wake>'))
    if his: w['message'] = dict(role='user', content='<wake><message trigger="true" from="human" trust="principal" id="k1">why</message></wake>')
    SL._append(SL.main_log({'session_id': f'{sid}-{PID}'}), [w]); add(sid, 9, P, {'text': 'Started.'}); add(sid, 8, 'Bash')
LIST = 'mcp__hearthbot__update_progress_checklist'
begin('q1'); assert live('q1') == 'deny' and live('q1') == 'deny'                      # 9 quiet minutes: until he is updated
assert live('q1', LIST, {'text': 'b'}) is None and live('q1') is None                 # the call sent beside the change goes on
begin('q2'); add('q2', 1, LIST, {'text': 'b'}); assert live('q2') is None              # changed a minute ago
begin('q3'); add('q3', 1, LIST, {'text': 'b'}, error=True); assert live('q3') == 'deny'   # a held one reached nobody
begin('q4'); add('q4', 1, LIST, {'text': 'b'}, agent='h1'); assert live('q4') is None  # a helper's change counts
begin('q5', his=False); assert live('q5') == 'note' and live('q5') is None             # a nightly job: one reminder
begin('q6'); add('q6', 1, P, {'text': 'Found it.'}, error=True)                         # its post is in review: the review is never held
assert live('q6', 'Write', {'file_path': '/tmp/d.md', 'content': 'Found it.'}) is None and live('q6') == 'deny'
# a session without a checklist (the project chat, 2026-12-23) is told what to send instead, and that post's review goes through
import audit_gate as AG
def said(sid, tool='Bash', inp=None):
    o = subprocess.run([sys.executable, os.path.join(H_, 'run.py'), 'answer_first.py'], capture_output=True, text=True,
                       input=json.dumps(dict(session_id=f'{sid}-{PID}', tool_name=tool, tool_input=inp or {'command': 'ls'}, hook_event_name='PreToolUse'))).stdout
    return (json.loads(o)['hookSpecificOutput'].get('permissionDecisionReason') or '') if o.strip() else ''
AUD = {'subagent_type': 'thread-guard:pre-send-auditor', 'prompt': 'x'}
begin('c1')
for t, i in (('Bash', None), ('Agent', AUD)):   # the second is the incident: a review begun before the post was tried
    r = said('c1', t, i); assert 'POST A STATUS' in r and 'post_message' in r and 'before you start its review' in r and 'Change the checklist' in r, r
assert live('c1', 'ToolSearch', {'query': 'select:x'}) is None and live('c1', P, {'text': 'Checking.'}) is None
LINE_ = 'I am checking the figures of the Broadcom update; the result comes next.'
import glob, tempfile
for p_ in glob.glob(tempfile.gettempdir() + '/answer_first_*'): os.utime(p_, (os.path.getmtime(p_) - 5.1,) * 2)   # past the batch of the call just made
add('c1', 0.1, P, {'text': LINE_}, error=True); k = AG.key(LINE_)   # tried, and held for its review
for t, i in (('Write', {'file_path': '/tmp/d.md', 'content': LINE_}), ('Bash', {'command': 'python3 /x/hooks/audit_gate.py brief /tmp/d.md'}),
             ('Agent', dict(AUD, prompt=f'Audit key: {k}\nAudit brief: {AG.BRIEF_DIR}/{k}-1.txt'))): assert live('c1', t, i) is None, t
assert live('c1') == 'deny'
add('c1', 0.05, P, {'text': LINE_}); assert live('c1') is None
print('test_answer_first ok')
