#!/usr/bin/env python3
"""PreToolUse hook: cards are always numbered, and every reference to a card uses the number the card carries (RULES 48).

Kilian 2026-12-10 (NFLX): the checklist said lettered cards while the posted cards were numbered 1-3: "be consistent in
always numbering cards since you number them below so why is there a discrepancy?" ... "do this always".

Checked on request_decision, post_message, edit_message, update_progress_checklist and post_widget. Refused when:
  1. letter: the text names a card by a letter ("card B", "Cards A, B and C", "Card-A:"). Option labels are not cards
     and are not checked.
  2. unnumbered: a request_decision question does not open with its number ("1. Keep ..." or "Card 1: Keep ...").
  3. wrong number: the question's number is not the next one in its round. A round starts with the first card posted
     while no card is open (numbered 1) and runs until every card in it is answered; each further card takes the next
     number. A card is answered when close_decision ran on it or a later wake carries its id (as open_cards_stop.py).
  4. unknown number: once this session has posted a card, a "card N" reference names a number that no card of this
     session carries, unless it is one of the next cards of the round, named together with every number before it
     (a context message for cards 1-3 before they go out). A session with no card yet is only checked for letters.
Hooks run one tool call at a time, so cards posted in one batch see the earlier ones.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_card_number_check.py
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass  # a copy of this one file alone (tests)

CARD = 'mcp__hearthbot__request_decision'
CLOSE = 'mcp__hearthbot__close_decision'
TOOLS = {CARD} | {'mcp__hearthbot__' + n for n in ('post_message', 'edit_message', 'update_progress_checklist',
                                                   'post_widget')}
CMSG = re.compile(r'cmsg_[A-Za-z0-9]{10,}')
SEP = r'(?:\s*(?:,|/|&|\+)\s*(?:and\s+|or\s+)?|\s+(?:and|or)\s+)'
# a card named by a capital letter ("I" left out: "the card I posted")
LETTER = re.compile(r'\b[Cc]ards?[\s-]+#?([A-HJ-Z])(?![A-Za-z0-9])((?:' + SEP + r'[A-HJ-Z](?![A-Za-z0-9]))*)')
NUM = r'\d{1,2}(?![\d.,]?\d|[%$A-Za-z])'
RANGE = r'(' + NUM + r')(?:\s*(?:-|–|to|through)\s*(' + NUM + r'))?'
REF = re.compile(r'\b[Cc]ards?[\s-]+#?' + RANGE + r'((?:' + SEP + r'#?' + NUM + r'(?:\s*(?:-|–)\s*' + NUM + r')?)*)')
LEAD = re.compile(r'^\s*(?:\*\*)?(?:[Cc]ard\s*)?#?(\d{1,2})\s*(?:\*\*)?\s*(?:[.:)\-–]|\s+-)\s*\S')


def _entries(path):
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                try: yield json.loads(line)
                except ValueError: continue
    except (OSError, TypeError):
        return


def _text(x):
    if isinstance(x, str): return x
    if isinstance(x, list): return ' '.join(_text(b.get('text', '') if isinstance(b, dict) else b) for b in x)
    if isinstance(x, dict): return _text(x.get('text', ''))
    return ''


def strings(x):
    if isinstance(x, str): yield x
    elif isinstance(x, dict):
        for v in x.values(): yield from strings(v)
    elif isinstance(x, list):
        for v in x: yield from strings(v)


def lead_number(question):
    m = LEAD.match(str(question or ''))
    return int(m.group(1)) if m else None


def scan(path):
    """-> dict(known: numbers of every card this session posted, round: numbers in the open round, posted: any card)."""
    uses, results, order = {}, {}, []
    for e in _entries(path):
        if e.get('isSidechain'): continue
        m = e.get('message') if isinstance(e.get('message'), dict) else {}
        c = m.get('content')
        if e.get('type') == 'user':
            if isinstance(c, list) and any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in c):
                for b in c:
                    if isinstance(b, dict) and b.get('type') == 'tool_result': results[b.get('tool_use_id')] = b
            elif not e.get('isMeta'):
                order.append(('user', _text(c)))
        elif e.get('type') == 'assistant' and isinstance(c, list):
            for b in c:
                if isinstance(b, dict) and b.get('type') == 'tool_use':
                    uses[b.get('id')] = b; order.append(('use', b.get('id')))
    known, rnd, open_ids, posted = set(), [], set(), False
    for kind, v in order:
        if kind == 'user':
            open_ids -= set(CMSG.findall(v))
            continue
        u = uses.get(v) or {}
        r = results.get(v)
        if r is None or r.get('is_error'): continue
        inp = u.get('input') or {}
        if u.get('name') == CARD:
            ids = CMSG.findall(_text(r.get('content')))
            if not ids: continue
            if not open_ids: rnd = []
            open_ids.add(ids[0]); posted = True
            n = lead_number(inp.get('question'))
            rnd.append(n)
            if n: known.add(n)
        elif u.get('name') == CLOSE and inp.get('message_id'):
            open_ids.discard(inp['message_id'])
    if not open_ids: rnd = []
    return dict(known=known, round=rnd, posted=posted)


def _refs(text):
    out = []
    for m in REF.finditer(text):
        a, b = int(m.group(1)), m.group(2)
        out += list(range(a, int(b) + 1)) if b and int(b) >= a and int(b) - a < 20 else [a] + ([int(b)] if b else [])
        for x in re.finditer(r'(\d{1,2})(?:\s*(?:-|–)\s*(\d{1,2}))?', m.group(3) or ''):
            p, q = int(x.group(1)), x.group(2)
            out += list(range(p, int(q) + 1)) if q and int(q) >= p and int(q) - p < 20 else [p]
    return out


def problems(tool, inp, st):
    P = []
    text = '\n'.join(strings(inp))
    for m in LETTER.finditer(text):
        P.append(f'"{m.group(0).strip()}" names a card by a letter: cards carry numbers, refer to each by its number')
    nxt = len(st['round']) + 1
    if tool == CARD:
        n = lead_number(inp.get('question'))
        if n is None:
            P.append(f'the question does not open with its card number: start it "{nxt}. <question>"')
        elif n != nxt:
            have = ', '.join(str(x) for x in st['round'] if x) or 'none'
            P.append(f'this card is numbered {n}, but it is card {nxt} of its round (open round numbers: {have}); '
                     f'start the question "{nxt}. "')
    if st['posted']:
        refs = set(_refs(text))
        if tool == CARD and lead_number(inp.get('question')) is not None: refs.add(lead_number(inp.get('question')))
        ahead = set(range(len(st['round']) + 1, len(st['round']) + 1 + 20))
        upcoming = sorted(r for r in refs if r not in st['known'] and r in ahead)
        ok_up = set()
        for r in upcoming:
            if all(k in refs or k in st['round'] for k in range(len(st['round']) + 1, r)): ok_up.add(r)
        bad = sorted(r for r in refs if r not in st['known'] and r not in ok_up)
        if bad:
            kn = ', '.join(map(str, sorted(st['known']))) or 'none numbered'
            P.append('card number(s) ' + ', '.join(map(str, bad)) + f' match no card this session posted ({kn}) and '
                     'are not the next cards of the round; use the number each card carries')
    return list(dict.fromkeys(P))


def transcript(ev):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import session_log
    return session_log.transcript(ev)


def hook():
    try: ev = json.load(sys.stdin)
    except ValueError: return
    tool = ev.get('tool_name')
    if tool not in TOOLS: return
    inp = ev.get('tool_input') or {}
    st = scan(transcript(ev))
    P = problems(tool, inp, st)
    if P:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
            'permissionDecisionReason': 'CARD NUMBERS (RULES 48, Kilian 2026-12-10: "be consistent in always numbering '
            'cards" ... "do this always"):\n- ' + '\n- '.join(P)}}))


def main(a):
    if a and a[0] == 'status':
        print(json.dumps(scan(a[1]))); return 0
    hook(); return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
