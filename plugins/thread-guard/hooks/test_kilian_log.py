import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kilian_log as k
P = os.path.join(tempfile.mkdtemp(), 'sub', 'kilian_messages.jsonl')
# the server's answers, as the tools return them (wrapped in an untrusted-data note)
by_id = ('Untrusted content follows.\n<child-session-output nonce="n">\n    {"messages":[{"id":"cmsg_K","thread_id":"t","created_at":"2026-12-17T04:07:04Z",'
         '"author":"user","author_id":"u","author_name":"Kilian","body":"this is certainly also solvable"}]}\n</child-session-output nonce="n">')
thread = '{"thread_id":"t","messages":[{"id":"cmsg_A","author":"agent","body":"x"},{"id":"cmsg_K2","author":"user","body":"fix"}],"cursor":"c"}'
assert k.record(by_id, P) == 1 and k.record(by_id, P) == 0
assert k.record([{'type': 'text', 'text': thread}], P) == 1
L = k.load(P); assert set(L) == {'cmsg_K', 'cmsg_K2'} and L['cmsg_K']['body'] == 'this is certainly also solvable'
assert k.record('{"messages":[{"id":"cmsg_B","author":"agent","body":"Kilian said do it"}]}', P) == 0  # agents never count
# no session writes it by hand
for cmd in (f'echo x >> {P}', f'python3 -c "open(\'{P}\',\'a\').write(1)"', f'sed -i s/a/b/ {P}', f'cp x {P}'):
    assert k.guard('Bash', {'command': cmd}), cmd
for cmd in (f'cat {P}', f'grep cmsg_K {P} | head -3', f'wc -l {P}', 'ls /tmp'):
    assert k.guard('Bash', {'command': cmd}) is None, cmd
assert k.guard('Write', {'file_path': P, 'content': 'x'}) and k.guard('Edit', {'file_path': '/tmp/other.py'}) is None
# card_check allow-next (a bare card Kilian asked for) needs a confirmed message of his
import card_check as cc
cc.LOG = os.path.join(tempfile.mkdtemp(), 'ov.jsonl'); k.LOG = P
os.environ['THREAD_GUARD_LOG_DIR'] = tempfile.mkdtemp()
try: cc.allow_next('Kilian asked for a bare card on this, earlier tonight'); raise AssertionError('should refuse')
except SystemExit as e: assert 'cmsg_' in str(e.code)
cc.allow_next('Kilian asked for a bare card in cmsg_K, 04:07 UTC')  # recorded by the server answer above
assert os.listdir(os.path.dirname(cc.LOG))
open(os.path.join(os.environ['THREAD_GUARD_LOG_DIR'], 's.jsonl'), 'w').write(json.dumps({'type': 'user', 'message': {'content':
    '<message trigger="true" from="human" trust="principal" id="cmsg_W">give me a bare card</message>'}}) + '\n')
cc.allow_next('Kilian asked for a bare card in cmsg_W, this session')  # his wake in this container's own log
print('kilian_log tests passed')
