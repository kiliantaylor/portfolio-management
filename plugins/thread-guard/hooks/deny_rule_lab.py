#!/usr/bin/env python3
"""What the installed Claude Code app really refuses for a deny rule, compared with what deny_rule_check.py says beforehand.

A refusal the app makes and the check doesn't know reaches a thread without its reason (Alphabet, 2026-12-29; Kilian 2026-12-27: "you should also never write
permissions that block without giving claude a reason so it knows what exactly to fix"). So the app is asked: it runs on this machine against a stub model that
proposes the commands. Nothing leaves the machine and no real model is called.
SAFE BY CONSTRUCTION: the rules and commands name /zz-none in place of /mnt/project-files, a folder that does not exist (it stops if it does), and everything
else is relative to an empty temporary folder; the app gets no permission to run anything (dontAsk, no allow rule); and its shell prefix is a script that
does nothing.
    python3 deny_rule_lab.py [N [SEED]]   known cases and N made-up commands; exit 1 when the app refuses one the check lets by
Without the app on the machine (GitHub) there is nothing to compare: it says so and exits 0.
"""
import http.server, json, os, random, shutil, subprocess, sys, tempfile, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glob_args  # noqa: E402,F401
BATCH, NONE = 150, '/zz-none'   # commands put to the app in one run; the folder that stands for the project's


class Stub(http.server.BaseHTTPRequestHandler):
    """A model that answers the first request with one Bash call per command and every later one with a word."""
    cmds = []
    def log_message(self, *a): pass
    def send(self, body, kind='application/json'):
        self.send_response(200); self.send_header('content-type', kind); self.send_header('content-length', str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self): self.send(b'{}')
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers.get('content-length', 0))) or '{}')
        if '/v1/messages' not in self.path or 'count_tokens' in self.path: return self.send(b'{"input_tokens": 10}')
        first = 'tool_result' not in json.dumps(b.get('messages')) and any(t.get('name') == 'Bash' for t in b.get('tools') or [])
        blocks = [{'type': 'tool_use', 'id': f'toolu_{i:04d}', 'name': 'Bash', 'input': {'command': c}} for i, c in enumerate(self.cmds)] if first else [{'type': 'text', 'text': 'done'}]
        stop = 'tool_use' if first else 'end_turn'
        msg = {'id': 'msg_1', 'type': 'message', 'role': 'assistant', 'model': b.get('model'), 'content': [], 'stop_reason': None, 'stop_sequence': None, 'usage': {'input_tokens': 1, 'output_tokens': 1}}
        if not b.get('stream'): return self.send(json.dumps({**msg, 'content': blocks, 'stop_reason': stop}).encode())
        ev = [('message_start', {'message': msg})]
        for i, x in enumerate(blocks):
            text = x['type'] == 'text'
            ev += [('content_block_start', {'index': i, 'content_block': {**x, 'text': ''} if text else {**x, 'input': {}}}),
                   ('content_block_delta', {'index': i, 'delta': {'type': 'text_delta', 'text': x['text']} if text else {'type': 'input_json_delta', 'partial_json': json.dumps(x['input'])}}),
                   ('content_block_stop', {'index': i})]
        ev += [('message_delta', {'delta': {'stop_reason': stop, 'stop_sequence': None}, 'usage': {'output_tokens': 1}}), ('message_stop', {})]
        self.send(''.join(f'event: {t}\ndata: {json.dumps({"type": t, **k})}\n\n' for t, k in ev).encode(), 'text/event-stream')


def probe(cmds, deny):
    """For each command: did the app refuse it for one of these deny rules."""
    if os.path.exists(NONE) or any('project-files' in x for x in list(cmds) + list(deny)): raise SystemExit(f'deny_rule_lab: only paths under {NONE}, which must not exist')
    if len(cmds) > BATCH: return [x for i in range(0, len(cmds), BATCH) for x in probe(cmds[i:i + BATCH], deny)]
    with tempfile.TemporaryDirectory() as d:
        noop, sets, work = (os.path.join(d, n) for n in ('noop', 's.json', 'work'))
        with open(noop, 'w') as f: f.write('#!/bin/sh\nexit 0\n')
        with open(sets, 'w') as f: json.dump({'permissions': {'deny': deny}}, f)
        os.chmod(noop, 0o755); os.makedirs(work)
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), type('S', (Stub,), {'cmds': cmds}))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        env = {'PATH': os.environ['PATH'], 'HOME': d, 'ANTHROPIC_BASE_URL': f'http://127.0.0.1:{srv.server_port}', 'ANTHROPIC_API_KEY': 'stub', 'NO_PROXY': '127.0.0.1', 'IS_SANDBOX': '1',
               'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1', 'CLAUDE_CODE_SHELL_PREFIX': noop}
        try: p = subprocess.run(['claude', '-p', 'go', '--output-format', 'stream-json', '--verbose', '--permission-mode', 'dontAsk', '--settings', sets, '--setting-sources', ''],
                                cwd=work, env=env, capture_output=True, text=True, timeout=100, stdin=subprocess.DEVNULL)
        finally: srv.shutdown()
    got = {}
    for ln in p.stdout.splitlines():
        try: e = json.loads(ln)
        except ValueError: continue
        for b in (e.get('message') or {}).get('content') or [] if e.get('type') == 'user' else []:
            if isinstance(b, dict) and b.get('type') == 'tool_result': got[b['tool_use_id']] = str(b['content'])
    if len(got) != len(cmds): raise RuntimeError(f'the app answered {len(got)} of {len(cmds)} commands: {p.stdout[-300:]} {p.stderr[-300:]}')
    said = [got[f'toolu_{i:04d}'] for i in range(len(cmds))]
    return ['Permission to use Bash with command' in s and s.rstrip().endswith('has been denied.') for s in said]


T = 'rm -f a runs/x'
CASES = [T, 'rm -f a; ls runs/x', 'rm -f a\nls runs/x', 'cd b; rm -f a; ls runs/x', '{ rm -f a; }; ls runs/x', '(rm -f a); ls runs/x', '! rm -f a; ls runs/x', 'rm -f a; ls > runs/x', 'rm -f a >x; ls runs/x',
         'env rm -f a; ls runs/x', 'nice -n 5 rm -f a; ls runs/x', '# c\nA=1 rm -f a; ls runs/x', '\\rm -f a runs/x', '"rm" -f a; ls runs/x', '/bin/' + T, 'f() { rm -f a runs/x; }', 'rm -f a; echo $(ls runs/x)',
         "cat <<'E'\n" + T + '\nE', f'echo "{T}"', 'echo a # ' + T, f'cp -r {NONE} b', f'cp -r {NONE}/a b', f'find {NONE}/valuation/runs -name x -delete', 'git commit --no-verify -m x', 'echo ok'] + \
        [f'{w} {T}' for w in ('sudo', 'env A=1', 'env -u X', 'xargs -n1', 'ls | xargs', 'timeout -k 1 5', 'command', 'exec', 'setsid', 'flock l', 'X=1', 'echo b |', 'time', 'bash -c')]
LONG = ['# ' + 'x' * 10100 + '\n' + t for t in ('ls runs/x', 'rm -f a', T, f"cat > f <<'E'\n{T}\nE", 'echo "arm -f a runs/x"', 'echo x.rm b runs/x', 'echo x-rm b runs/x', 'echo "rm b" "runs/x"',
        f'cp -r runs/a b; python3 {NONE}/valuation/q.py', 'cp -r runs/a b; ls c', "python3 - <<'E'\nimport shutil  # find the valuation/runs folder, then -delete\nE")]


def made_up(n, seed=1):
    """Commands put together at random from the pieces threads use, on paths that don't exist."""
    R, out = random.Random(seed), []
    do = ['rm -f', 'rm -r', 'cp -r', 'cp', 'ls', 'cat', 'git rm', 'git add', 'python3', 'mkdir -p', 'unlink', 'echo', 'git -C c rm', 'rsync -a']
    at = ['a', 'runs/2026-11-27/GOOGL', NONE, NONE + '/valuation/runs/a', NONE + '/w/runs/a', 'scoring/b', '"q r"', 'trades.json', NONE + '/valuation', "'runs/a'", 'x']
    front = [''] * 8 + ['timeout 5 ', 'env A=1 ', 'A=1 ', 'sudo ', 'nohup ', 'xargs ', 'time ']
    for _ in range(n):
        line = ''
        for i in range(R.randint(1, 4)):
            c = R.choice(front) + ' '.join([R.choice(do)] + R.sample(at, R.randint(1, 3))) + R.choice([''] * 5 + [' > o', ' 2>/dev/null', " <<'E'\nrm x runs/a\nE"])
            if R.random() < .12 and '<<' not in c: c = R.choice(['({})', 'if true; then {}; fi', 'echo $({})', '{{ {}; }}']).format(c)
            line += (('\n' if '<<' in line else R.choice(['; ', ' && ', '\n', ' | '])) if i else '') + c
        out.append(line if R.random() < .75 else '# ' + 'x' * 10100 + '\n' + line)
    return out


def compare(cmds, deny):
    """(refused by the app and not explained, explained and not refused by the app, how many the app refused, how many of those had only the note)."""
    import deny_rule_check as C
    app, ours = probe(cmds, deny), [bool(C.check('Bash', {'command': c}, deny)) for c in cmds]
    noted = [c for c, a, o in zip(cmds, app, ours) if a and not o and C.note('Bash', {'command': c}, deny)]
    return [c for c, a, o in zip(cmds, app, ours) if a and not o and c not in noted], [c for c, a, o in zip(cmds, app, ours) if o and not a], sum(app), len(noted)


def rules():
    import deny_rule_check as C
    return list(dict.fromkeys(r.replace('/mnt/attach/project-files', NONE).replace('/mnt/project-files', NONE).replace('project-files', NONE[1:]) for r in C.rules()))


def main():
    if not shutil.which('claude'): print('deny_rule_lab: no Claude Code app on this machine, nothing to compare'); return 0
    n, seed = (int(x) for x in (sys.argv[1:3] + ['250', '1'][len(sys.argv) - 1:])[:2])
    cmds = CASES + LONG + made_up(n, seed)
    silent, extra, refused, noted = compare(cmds, rules())
    show = lambda c: repr(c if len(c) < 10000 else '<10,100 characters> ' + c[10103:])
    print(f'{len(cmds)} commands, {refused} refused by the app: {len(silent)} of those without a reason, {noted} explained by the note alone; {len(extra)} refused by the check alone')
    for t, xs in (('NO REASON', silent), ('CHECK ALONE', extra)):
        for c in xs[:15]: print(f'  {t} {show(c)}')
    return 1 if silent else 0


if __name__ == '__main__': sys.exit(main())
