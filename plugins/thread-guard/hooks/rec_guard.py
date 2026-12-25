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
  5. SUPPORT (stops cards and messages). A recommendation to change a method (sizing, valuation, trading) goes out only with a study result
     file or a published source behind it. Kilian 2026-12-25, on "I'd switch to a fixed split: half of stock money to AI, half to the rest ...
     That is the most your 50% AI cap allows": "and don't suggest shit like this without empirical support please, you just made this up".
     It had passed because 1 to 3 never asked a message for evidence, did not know "I'd switch to", and only left a note.
     Words find the recommendation (rec_check.method_changes); support() looks up the rest: the file exists, the page was opened in this session.
     A test Kilian has rejected is no support, and a post, card or case that links one is refused whatever it recommends: "didn't i tell you to
     stop using these and use books that resemble ours", "you used this in the at&t thread too" (2026-12-25). The rejected ones stand in REJECTED,
     one file each, with his words: rec_guard.py reject (below). A test counts by its path, or by a line its output holds, so a rerun counts too.
     Not seen here: a rejected test told without a link; and whether a real study answers this very question. The refusal asks for it, and a card's case is read by the auditor.
  python3 rec_guard.py reject --message ID --words "HIS WORDS" --what "the test, in plain words" [--holds "a line only such output has"] FILE...
Tests: python3 plugins/thread-guard/hooks/test_rec_guard.py
"""
import fnmatch, functools, json, os, re, sys

try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass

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


# ---- 5. support for a change of method ----
NO_TEST = 'NO TEST BEHIND IT'   # run.py keeps a refusal that starts so
RESULT = re.compile(r'\.(?:md|txt|csv|jsonl?|html|xlsx|pdf)$', re.I)
PAPERWORK = re.compile(r'^(?:DESIGN|NEXT|STATUS|STATE|REVIEW|BRIEF|REPORT_(?:v?\d|BUILD))', re.I)   # a study's plans and reviews, not what it found
PATH = re.compile(r'(?:/mnt/(?:attach/)?project-files/|(?<![\w/])(?:valuation|wrds|audit|risk|sizing_backtest)/)[^\s)\]>"\'`|;,]+')
REJECT = 'REJECTED TEST'
CUT = 'chars cut by thread-guard log'


def _root(): return os.environ.get('RULES53_ROOT', '/mnt/project-files')


def _rejected_dir(): return os.environ.get('RULES53_REJECTED', os.path.join(_root(), 'thread-guard/rejected_tests'))


def _rel(name): return os.path.normpath(re.sub(r'^/mnt/(?:attach/)?project-files/', '', name.rstrip('.:*_')))


@functools.lru_cache(None)
def rejections():
    """The tests Kilian rejected: [{what, files, holds, words, message}]. One that cannot be read is told, not skipped in silence."""
    d, out = _rejected_dir(), []
    try: names = sorted(n for n in os.listdir(d) if n.endswith('.json'))
    except OSError: return out
    for n in names:
        try: out.append(json.load(open(os.path.join(d, n), encoding='utf-8')))
        except (OSError, ValueError) as e: sys.stderr.write(f'rec_guard.py: {n} cannot be read ({e})\n')
    return out


@functools.lru_cache(None)
def rejected(name):
    """The rejection that covers this project file, else None."""
    rel = _rel(name)
    for r in rejections():
        if any(fnmatch.fnmatch(rel, f) for f in r['files']): return r
    marks = [r for r in rejections() if r.get('holds')]
    if marks and RESULT.search(rel) and os.path.isfile(os.path.join(_root(), rel)):
        text = _read(os.path.join(_root(), rel))
        return next((r for r in marks if r['holds'] in text), None)


def rejected_links(text):
    """[(start, end, block start, block end, rejection)] of the sentences that link a test he rejected."""
    R, out = _R(), []
    for m in PATH.finditer(text or ''):
        r = rejected(m.group(0))
        if r and not any(a <= m.start() < b for a, b, _, _, _ in out):
            a, b = next(((x, y) for x, y in R._spans(text) if x <= m.start() < y), (m.start(), m.end()))
            out.append((a, b, *R._block(text, a, b), r))
    return out


def study_file(name):
    """The study result file this path names, when it is there and he has not rejected the test, else None."""
    import study_results as S
    rel = _rel(name)
    p = os.path.normpath(os.path.join(_root(), rel))
    ok = p.startswith(_root() + '/') and re.search(S.FOLDER, p) and RESULT.search(p) and not PAPERWORK.match(os.path.basename(p))
    return p if ok and os.path.isfile(p) and not rejected(name) else None


def _url(u): return re.sub(r'^https?://(?:www\.)?', '', str(u).split('#')[0]).rstrip('/.,;:*_').lower()


def opened(path):
    """What this session's tools opened: ({page: what came back}, {study result files})."""
    import card_check as C
    R, calls, pages, files = _R(), {}, {}, set()
    for e in C._entries(path):
        for b in C._blocks(e):
            if b.get('type') == 'tool_use':
                n, i = str(b.get('name')), b.get('input') or {}
                if n == 'WebFetch': calls[b.get('id')] = str(i.get('url') or '')
                elif n in ('Bash', 'Read'): calls[b.get('id')] = str(i.get('command') or i.get('file_path') or '')
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in calls and not b.get('is_error'):
                said = calls.pop(b['tool_use_id']); c = b.get('content')
                got = c if isinstance(c, str) else ' '.join(str(x.get('text') or '') for x in c or [] if isinstance(x, dict))
                for u in R.URL.findall(said): pages[_url(u.strip('\'"'))] = pages.get(_url(u.strip('\'"')), '') + ' ' + got
                files |= {f for f in map(study_file, PATH.findall(said)) if f}
    return pages, files


def _holds(text, figs):
    """Which of these figures stand in the text."""
    return {f for f in figs if re.search(r'(?<![\d.])' + re.escape(f.rstrip('%')) + r'(?![\d]|\.\d)' + (r'\s?(?:%|percent|per cent)' if f.endswith('%') else ''), text.replace(',', ''))}


def _read(p):
    try: return open(p, encoding='utf-8', errors='replace').read()
    except OSError: return ''


def support(text, spot, path, seen=None):
    """Does a source stand behind the recommendation at this spot? One linked in its own paragraph; or one linked elsewhere in the text, or a study
    file opened in this session, that holds two figures the paragraph argues with (when nothing is linked, years and percents under 10 don't count: they repeat by chance)."""
    R = _R(); a, b, A, B = spot
    pages, files = seen or opened(path)
    figs = R.figures(R.claims(text, a, b, A, B))
    for m in list(R.URL.finditer(text)) + list(PATH.finditer(text)):
        u = _url(m.group(0)); f = None if m.group(0).startswith('http') else study_file(m.group(0))
        if f is None and u not in pages: continue
        if A <= m.start() < B: return True
        if len(_holds(_read(f) if f else pages[u], figs)) > 1 or not f and CUT in pages[u]: return True
    rare = {x for x in figs if not re.fullmatch(r'(?:19|20)\d\d|\d%', x)}
    return any(len(_holds(_read(f), rare)) > 1 for f in files)


def unsupported(text, path):
    """The recommendations to change a method that nothing supports, as rec_check.method_changes() gives them."""
    spots = _R().method_changes(text)
    if not spots: return []
    seen = opened(path)
    return [s for s in spots if not support(text, s, path, seen)]


def cut(text, path):
    """The text without them and without the sentences that link a rejected test (way_out.py hands this over), unchanged when there is neither."""
    bad = unsupported(text, path) + [x[:4] for x in rejected_links(text)]
    return (_R().without(text, bad) or 'I have no tested recommendation on this yet.') if bad else text


def card_unsupported(inp, path, case=''):
    """The recommended option when it changes a method and neither its case, its reason nor its context names a source, else ''."""
    import card_check as C
    R, rec = _R(), _rec_label(inp)
    o = next((o for o in inp.get('options') or [] if isinstance(o, dict) and o.get('label') == rec), {})
    if rec is None or R.STAYS.search(rec) or re.search(r'\bno model or trade change\b', str(o.get('consequence', '')), re.I): return ''
    said = f"{inp.get('question', '')} {rec} {str(o.get('consequence', '')).replace('research target (12m)', '').replace('Research target (12m)', '')}"
    if R.OURS.search(said) or not (R.SURE.search(said) or R.LOOSE.search(said) and R.MARKET.search(said)): return ''
    text = '\n'.join([str(inp.get('reason', '')), C.scan(path)[0] or C.scan_shared(path)[0] or '', case])
    pages, _ = opened(path)
    if any(_url(u) in pages for u in R.URL.findall(text)) or any(map(study_file, PATH.findall(text))): return ''
    return rec


def deny_support(names, ready=None):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
        'permissionDecisionReason': NO_TEST + ' (RULES 53; Kilian 2026-12-25: "don\'t suggest shit like this without empirical support please, you just made this up").\n'
        + '\n'.join(f'- "{n}": recommends changing a method, with no study result file and no published source opened in this session behind it' for n in names)
        + '\nA cap it fits, a size it reaches or "it seems fairer" is no support. Either link, in the paragraph that recommends it, the result file '
        '(/mnt/project-files/.../RESULTS.md) or the page that tested this very change, opened here first; or leave the recommendation out, say there is '
        'no evidence for it yet, and name the test that is running, if one is. Never link a study of something else.' +
        (f' The text without it can go now:\n=== WITHOUT THE RECOMMENDATION ===\n{ready}\n=== END ===' if ready is not None else ' A card can recommend what is live now instead.')}}))


def deny_rejected(found, ready=None):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
        'permissionDecisionReason': REJECT + ' (RULES 53; Kilian 2026-12-25: "didn\'t i tell you to stop using these", "you used this in the at&t thread too").\n'
        + '\n'.join(dict.fromkeys(f'- {r["what"]}: he rejected it, "{r["words"]}" ({r["message"]})' for r in found))
        + '\nTake it out whole, with its figures and what rests on them, also as background or a caveat. If the recommendation has nothing else behind it, take that out too.' +
        (f' What stands without the sentences that link it (take out any table or figure of that test left in it):\n=== WITHOUT THE REJECTED TEST ===\n{ready}\n=== END ===' if ready is not None else '')}}))


def reject(argv):
    """The command: records that he rejected a test. His words have to stand in that message of his, as the server gave it."""
    import argparse, hashlib, kilian_log as K
    p = argparse.ArgumentParser(prog='rec_guard.py reject')
    for k in ('message', 'words', 'what'): p.add_argument('--' + k, required=True)
    p.add_argument('--holds', default=''); p.add_argument('files', nargs='+')
    a = p.parse_args(argv)
    his = [str(m.get('body') or '') for m in (lambda x: x.values() if isinstance(x, dict) else x)(K.load()) if m.get('id') == a.message]
    if not his: sys.exit(f'{a.message} is not in the record of his messages: read it with mcp__hearthbot__read_messages_by_id, then run this again.')
    own = '\n'.join(l for l in his[0].split('\n') if not l.lstrip().startswith('>'))
    if K.norm(a.words) not in K.norm(own): sys.exit('Those words are not his in that message (a line he quotes is not his).')
    files = [os.path.normpath(re.sub(r'^/mnt/(?:attach/)?project-files/', '', f)) for f in a.files]
    for f in files:
        if '*' not in f and not os.path.isfile(os.path.join(_root(), f)): sys.exit(f'{f} is not in the project folder.')
        if '*' in f and f.split('*')[0].count('/') < 2: sys.exit(f'{f}: name files inside one study folder, not a whole area.')
    row = dict(what=a.what, files=files, holds=a.holds, words=a.words, message=a.message)
    d = _rejected_dir(); os.makedirs(d, exist_ok=True)   # one new file each: such a file is never lost on this mount (shared_json.py)
    out = os.path.join(d, hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()[:12] + '.json')
    with open(out, 'w', encoding='utf-8') as f: json.dump(row, f, indent=1, ensure_ascii=False); f.write('\n')
    print('Saved: no post, card or case can link it, and it supports no recommendation. ' + out)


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
        if tool != CARD_TOOL:   # first and by itself: a fault in the older parts must not let it through
            text = str(inp.get('text', '')); gone = rejected_links(text)
            if gone: deny_rejected([x[4] for x in gone], cut(text, path)); return
            bad = unsupported(text, path)
            if bad: deny_support([' '.join(text[a:b].split()) for a, b, _, _ in bad], cut(text, path)); return
        P = card_problems(inp, path) if tool == CARD_TOOL else message_problems(str(inp.get('text', '')), path)
        try: why = case_problem(inp, path) if tool == CARD_TOOL else ask_problem(str(inp.get('text', '')))
        except ImportError: raise
        except Exception as e: why = f'the case could not be checked ({e!r})'  # a failed read is not a pass
        if why: deny_case(why, P if tool == CARD_TOOL else None); return
        if tool == CARD_TOOL:
            case = case_for(inp, path)[2]
            gone = rejected_links('\n'.join([_card_text(inp), case]))
            if gone: deny_rejected([x[4] for x in gone]); return
            rec = card_unsupported(inp, path, case)
            if rec: deny_support([rec]); return
    except ImportError:
        return
    if P: deny(P)


if __name__ == '__main__':
    if sys.argv[1:2] == ['reject']: reject(sys.argv[2:])
    else: hook()
