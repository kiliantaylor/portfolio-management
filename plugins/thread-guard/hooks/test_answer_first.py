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
                         input=json.dumps(dict(inp, transcript_path=f.name)), capture_output=True, text=True).stdout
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
print('test_answer_first ok')
