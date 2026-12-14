#!/usr/bin/env python3
"""PreToolUse hook on decision cards and messages: RULES 53, recommendations are evidence-based and do not flip on a question.

Kilian 2026-12-14 (DY shares card: the thread recommended an option because it had been picked on 11-25, then switched
when he asked why): "Your recommendations have to be actual recommendations ... they need to stop ever being stuff where
it's like, if I ask you one question, you change your mind, or you just default to my original pick instead of doing the
evidence-based thing ... enforce it in code however you need to do it."

Refused, no override (text checks in valuation/rec_check.py, the live copy, so a fix there reaches every thread):
  1. a card whose recommendation reason is missing, names no evidence, or (valuation card, card_check.is_valuation) has no
     sizing (the recommended option's % effect or research target (12m)),
  2. a card reason, or a recommendation sentence in the card's context message or any message, that rests the call on an
     earlier pick or decision (Kilian's, a thread's, "what is booked") or on deferring to one,
  3. a changed recommendation: a card with the same options (or question) as one already posted in this session that
     recommends another option, or a message whose recommendation names another option of a posted card than the one
     recommended last, without a "New evidence: ..." line naming a link, project file or sized figure that the earlier
     recommendation's text did not hold. A question from Kilian is not new evidence: answer it and keep the call.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_rec_guard.py
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CARD_TOOL = 'mcp__hearthbot__request_decision'
MSG_TOOLS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message')


def _R():
    ed = os.environ.get('ESTIMATE_CHECK_DIR', '/mnt/project-files/valuation')
    if ed not in sys.path: sys.path.insert(0, ed)
    import rec_check as R
    return R


def _labels(inp):
    return [str(o.get('label', '')) for o in inp.get('options') or [] if isinstance(o, dict)]


def _rec_label(inp):
    labs, r = _labels(inp), inp.get('recommended')
    return labs[r] if isinstance(r, int) and 0 <= r < len(labs) else None


def _card_text(inp):
    return '\n'.join([str(inp.get('question', '')), str(inp.get('reason', ''))] +
                     [f"{o.get('label', '')}: {o.get('consequence', '')}" for o in inp.get('options') or [] if isinstance(o, dict)])


def history(path):
    """Posted cards and messages in order -> (anchors, last message since the last card).
    anchors: [{labels, question, rec, old}] where rec is the option recommended last and old the text it stood on."""
    import card_check as C
    uses, results = [], {}
    for e in C._entries(path):
        for b in C._blocks(e):
            if b.get('type') == 'tool_use': uses.append(b)
            elif b.get('type') == 'tool_result': results[b.get('tool_use_id')] = b
    ok = lambda u: u.get('id') in results and not results[u['id']].get('is_error')
    R = _R()
    anchors, last_msg = [], ''
    for u in uses:
        n, inp = u.get('name'), u.get('input') or {}
        if not ok(u): continue
        if n == CARD_TOOL:
            rec = _rec_label(inp)
            if rec is None: continue
            key = frozenset(l.lower() for l in _labels(inp))
            anchors = [a for a in anchors if a['key'] != key]
            anchors.append(dict(key=key, labels=_labels(inp), question=str(inp.get('question', '')).strip(), rec=rec,
                                old=_card_text(inp) + '\n' + last_msg))
            last_msg = ''
        elif n in MSG_TOOLS and inp.get('text'):
            t = str(inp['text'])
            last_msg = t
            for s in R.rec_sentences(t):
                for a in anchors:
                    lab = R.recommended_label(s, a['labels'])
                    if lab and lab != a['rec']:
                        a['rec'], a['old'] = lab, a['old'] + '\n' + t
    return anchors, last_msg


def card_problems(inp, path):
    import card_check as C
    R = _R()
    anchors, msg = history(path)
    P = R.reason_problems(str(inp.get('reason', '')), C.is_valuation(_card_text(inp) + ' ' + msg))
    for s in R.rec_sentences(msg):
        P += [f'"{p}" in the context message: a recommendation rests on the evidence and the sizing, never on an earlier pick'
              for p in R.prior_pick(s)]
    rec, key, q = _rec_label(inp), frozenset(l.lower() for l in _labels(inp)), str(inp.get('question', '')).strip()
    for a in anchors:
        if (a['key'] == key or (q and a['question'] == q)) and rec and rec != a['rec']:
            if not R.new_evidence(str(inp.get('reason', '')) + '\n' + msg, a['old']):
                P.append(f'this card recommends "{rec}" where the same card recommended "{a["rec"]}": a recommendation changes only on '
                         f'new evidence; add a line "New evidence: <the new source link, file or sized figure>" to the reason or the '
                         f'context message, or keep the recommendation')
    return list(dict.fromkeys(P))


def message_problems(text, path):
    R = _R()
    anchors, _ = history(path)
    P = []
    for s in R.rec_sentences(text):
        P += [f'"{p}": a recommendation rests on the evidence and the sizing, never on an earlier pick or on deferring to one'
              for p in R.prior_pick(s)]
        for a in anchors:
            lab = R.recommended_label(s, a['labels'])
            if lab and lab != a['rec'] and not R.new_evidence(text, a['old']):
                P.append(f'this message recommends "{lab}" where the card recommended "{a["rec"]}": a question is not new evidence. '
                         f'Answer it and keep the recommendation, or add "New evidence: <the new source link, file or sized figure>" '
                         f'naming what changed')
    return list(dict.fromkeys(P))


def deny(P):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
        'permissionDecisionReason': 'REFUSED (RULES 53, Kilian 2026-12-14: "your recommendations have to be actual recommendations", '
        'never a default to an earlier pick, never a switch because he asked a question). No override.\n- ' + '\n- '.join(P) +
        '\nFix: weigh the options on the evidence and their sizing, recommend the one that wins and say why in those terms.'}}))


def hook():
    try: ev = json.load(sys.stdin)
    except ValueError: return
    tool, inp = ev.get('tool_name'), ev.get('tool_input') or {}
    if tool not in (CARD_TOOL,) + MSG_TOOLS: return
    try:
        import card_check as C
        path = C.transcript(ev)
        P = card_problems(inp, path) if tool == CARD_TOOL else message_problems(str(inp.get('text', '')), path)
    except ImportError:
        return
    if P: deny(P)


if __name__ == '__main__':
    hook()
