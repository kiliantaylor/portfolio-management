#!/usr/bin/env python3
"""Tests for card_number_check.py (RULES 48). Run: python3 test_card_number_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import io, json, os, sys, tempfile
from contextlib import redirect_stdout

# An empty transcript falls back to session_log's log of this session; point it at an empty folder so a
# card posted in the session running the test is not counted (rule_coverage runs this inside live threads).
os.environ['THREAD_GUARD_LOG_DIR'] = tempfile.mkdtemp()
os.environ.pop('CLAUDE_CODE_SESSION_ID', None)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import card_number_check as C

CARD, MSG, CHK = C.CARD, 'mcp__hearthbot__post_message', 'mcp__hearthbot__update_progress_checklist'
_n = [0]


def card(q, cid, err=False):
    _n[0] += 1; u = f'tu{_n[0]}'
    return [{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': u, 'name': CARD,
                                                            'input': {'question': q, 'options': []}}]}},
            {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': u, 'is_error': err,
                                                      'content': 'refused' if err else json.dumps({'message_id': cid})}]}}]


def wake(text): return [{'type': 'user', 'message': {'content': text}}]


def path(rows):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False)
    for r in rows: f.write(json.dumps(r) + '\n')
    f.close(); return f.name


def run(tool, inp, rows):
    ev = {'tool_name': tool, 'tool_input': inp, 'transcript_path': path(rows)}
    sys.stdin = io.StringIO(json.dumps(ev)); out = io.StringIO()
    with redirect_stdout(out): C.hook()
    return out.getvalue()


ID1, ID2, ID3 = 'cmsg_' + 'a' * 20, 'cmsg_' + 'b' * 20, 'cmsg_' + 'c' * 20
CHECKS = 0


def ok(cond, name):
    global CHECKS; CHECKS += 1
    assert cond, name


# 1. letters refused everywhere, also with no card posted
ok('letter' in run(CARD, {'question': '1. Card B or not?'}, []), 'lettered card')
ok(run(MSG, {'text': 'Card B: x'}, []) == '', 'a message is not checked')
# 2. card questions carry their number
ok('does not open' in run(CARD, {'question': 'Keep the price path?'}, []), 'unnumbered card')
ok(run(CARD, {'question': '1. Keep the price path?'}, []) == '', 'first card 1')
ok(run(CARD, {'question': 'Card 1: Keep the price path?'}, []) == '', 'Card 1: form')
ok('card 1 of its round' in run(CARD, {'question': '2. Keep?'}, []), 'first card must be 1')
r1 = card('1. Keep price path?', ID1)
ok(run(CARD, {'question': '2. Amortize?'}, r1) == '', 'second card 2')
ok('card 2 of its round' in run(CARD, {'question': '3. Amortize?'}, r1), 'skipped number')
# a refused card does not count
ok(run(CARD, {'question': '1. Keep?'}, card('1. Keep?', '', err=True)) == '', 'refused card not counted')
# 3. his taps are not in the record, so card 1 may always open a new round
ok(run(CARD, {'question': '1. New?'}, r1 + card('2. Amortize?', ID2)) == '', 'new round')
print(f'card_number_check: {CHECKS} checks passed')
