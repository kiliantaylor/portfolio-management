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
  4. FULL CASE (stops the card; the others reach the session as a note, run.py). Kilian 2026-12-21: "what is the rigorous case for
     your recommended option ... I have asked you to have one in the past so if you do not have one ready this is a process
     failure". A recommendation card (card_check.recommends) needs a file in valuation/cases/ holding the case for that question,
     its options as the card prints them and that recommendation, whose exact text passed the pre-send audit. When he asks, it
     goes out only with a "Newer evidence since the card:" line, so what is sent was looked at and audited after he asked.
     What makes a case complete is judged by the auditor (valuation/complaints_digest.md), not by a word test here.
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


def cases_dir():
    return os.environ.get('RULES53_CASES') or os.path.join(os.environ.get('ESTIMATE_CHECK_DIR', '/mnt/project-files/valuation'), 'cases')


def _flat(t): return re.sub(r'\s+', ' ', re.sub(r'[*_]', '', str(t or ''))).strip().lower()


def _q(t): return re.sub(r'^\d+\.\s*', '', _flat(t))


def _fits(text, inp):
    """What keeps a case file from being the case for this card ('' = it fits)."""
    lines = [_flat(l) for l in text.split('\n')]
    for o in inp.get('options') or []:
        if not isinstance(o, dict): continue
        head = _flat(o.get('label')) + ': ' + _flat(o.get('consequence'))
        if not any(re.sub(r'^[-•]\s*', '', l).startswith(head) for l in lines):
            return f'it does not hold the option line "{o.get("label")}: {o.get("consequence")}" as the card prints it'
    if 'recommended: ' + _flat(_rec_label(inp)) not in [l.rstrip('.') for l in lines]:
        return f'it has no line "Recommended: {_rec_label(inp)}"'
    return ''


def case_problem(inp, path):
    """RULES 53, FULL CASE: why this recommendation card has no full, checked case behind it ('' = it has, or needs none)."""
    return case_for(inp, path)[1]


def case_for(inp, path):
    """(is a full case owed for this card, what is wrong with it or '', the passed case's text or '')."""
    import audit_gate as A, card_check as C
    if _rec_label(inp) is None: return False, '', ''  # no recommendation: reason_problems names that
    msg = C.scan(path)[0] or C.scan_shared(path)[0] or ''
    if not C.recommends(_labels(inp), _card_text(inp), msg): return False, '', ''
    # options that change neither a model nor a holding (which thread fixes a page) say so on every line: nothing to argue
    if all(re.search(r'\bno model or trade change\b', str(o.get('consequence', '')), re.I) for o in inp.get('options') or [] if isinstance(o, dict)): return False, '', ''
    d, q, why = cases_dir(), _q(inp.get('question')), ''
    try: names = sorted(n for n in os.listdir(d) if n.endswith('.md'))
    except FileNotFoundError: names = []
    except OSError as e: return True, f'the case folder {d} could not be read ({e})', ''
    for n in names:
        try: text = open(os.path.join(d, n), encoding='utf-8').read()
        except OSError as e: why = why or f'{n} could not be read ({e})'; continue
        head = A.full_case(text)
        if head is None or _q(head) != q: continue
        bad = _fits(text, inp)
        if not bad:
            v, reason = A.verdicts(path, text)
            if v == 'pass': return True, '', text
            bad = 'the audit failed this text' if v == 'fail' else 'its exact text has not passed the pre-send audit in this session' + (f' ({reason})' if reason else '')
        why = f'{n}: {bad}'
    return True, why or 'no case is written for this question', ''


def ask_problem(text):
    """A full case sent to him says what was looked at since the card, so the stored text never goes out as it stands."""
    import audit_gate as A
    if A.full_case(text) is None or re.search(r'^\W*Newer evidence since the card:\W*\w', text, re.I | re.M): return ''
    return ('it has no line "Newer evidence since the card: <what was looked at, when (ET), what was found>". Look for news and filings after '
            'the card, re-size the options if the live research target has moved, add the line and have the new text audited with --prior')


def deny_case(why, rest):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
        'permissionDecisionReason': 'FULL CASE (RULES 53, Kilian 2026-12-21: "what is the rigorous case for your recommended option ... if you '
        f'do not have one ready this is a process failure"). No override.\n- {why}\n' + (CASE_HOW.format(d=cases_dir(), here=HERE) if rest is not None else '')
        + ('\nAlso (RULES 53):\n- ' + '\n- '.join(rest) if rest else '')}}))


CASE_HOW = ('Fix: write {d}/<date>_<SYM>_<topic>.md as the message he would get: "**Full case: <the card question>**", one line per option '
            '"**<label>**: <the card\'s own line> Pick if: <...>", "Recommended: <label>", then the evidence with a link each, the strongest '
            'evidence against the pick, why it beats each other option, what each assumption is worth on the research target (12m), and what '
            'would change the call. Run python3 {here}/audit_gate.py brief on that file and give the printout to the pre-send auditor. On a '
            'fail do the missing work and audit the new text with --prior; a corrected text does not clear a case. Then send the card again; '
            'the context message stays as posted. Only a card whose every option changes no model and no holding needs no case (a commit, which '
            'thread does a job): each option\'s line then says "no model or trade change".')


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
        try: why = case_problem(inp, path) if tool == CARD_TOOL else ask_problem(str(inp.get('text', '')))
        except ImportError: raise
        except Exception as e: why = f'the case could not be checked ({e!r})'  # a failed read is not a pass
        if why: deny_case(why, P if tool == CARD_TOOL else None); return
    except ImportError:
        return
    if P: deny(P)


if __name__ == '__main__':
    hook()
