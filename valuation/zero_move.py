"""Zero-move and wrong-option cards never reach Kilian (RULES 51).

Kilian 2026-12-10 (META Meta One card, every option 0.00%): "why are you carding this to me? build a check if something doesn't move
the target at all so you can either check if something is wrong (i suspect your most common error would be not carrying it through
the model path properly) or decide it yourself as a small item". Same day, T card "Keep company-wide 500k" on a consumer-only row:
"please stop giving me options that are flatly wrong, don't do this again". Earlier cases: AMAT SEMI split (0.0% both options),
AVGO optics, GOOGL cpc / cloud_backlog (withdrawn at 0.00%), COHR market path (mis-wired option).

ZERO MOVE. A card whose options all move the research target (12m) by less than SKIP_PCT (small_flag.SKIP_PCT, Kilian's 2026-11-18
card "Skip under 0.5%, note it") is not a card. Before anything else the change is traced through the model path
(small_flag.feeds_forward on each option's patch: does the patched period move, does the path after it move):
  wiring   no_effect (the model does not use the input), no_feed_forward (the period moves, nothing after it does), error:
           a model error. Fix the model so the input carries through, re-size (judgment_check.py size), then decide again on the
           new sizes (card only if an option now moves >= SKIP_PCT).
  carries  every patch reaches the path after it (ok), or is the last period / a non-period input: the move is real and small.
           The thread decides it on the evidence: `decide` records the pick on the card (status decided, under Kilian's 12-10
           message), and the reply carries one line (item, pick, option range in %).
  A no_feed_forward stop that is by design (the later period is set by Kilian's own decided card, e.g. an annual total he picked)
  passes with --pinned CARD_ID: his tapped card of this set whose picked build sets the later periods of the same driver,
  proven from the server's copy of his tap (decision_proof.pin_problem, Kilian 2026-12-21).

WRONG OPTION. An option that contradicts the row's own definition or basis is never offered: the row's scope (consumer /
business / company-wide, US / international / worldwide, GAAP / non-GAAP, gross / net, basic / diluted) comes from the driver's
label and id, and from "the row is X-only" statements in the card; an option that books another scope of the same kind with no
conversion in its own text (share, split, less, excluding, leaving, net of, converted) is refused. Fix it (convert it to the row's
basis) or drop it; when one valid option is left, the thread books it and says so in one line, with no card.

Where it runs: judgment_check.check (gate, finish: rules zero-move-card, zero-move-decided, wrong-option); thread-guard
card_check.py refuses a decision card whose printed targets / % effects all sit under SKIP_PCT or whose option contradicts the
row scope the card states (zero-move, wrong-option). No override.

MANAGEMENT'S FIGURE (Kilian 2026-12-10, AMZN Leo "40% capitalized" against the CFO's "majority"). When the card quotes management
stating a figure or bound, each option says whether it fits it; one that departs cites the source disputing it (rule mgmt-figure).

FIGURE QUANTITY (Kilian 2026-12-10, DY card 1). On a card about a figure (revenue, margin, EBIT, adds ...), each option's own text
states the level of that figure it books, beside its target effect (rule option-quantity; card_check.py option-quantity).

    python3 zero_move.py trace D SYM [--card N]    trace every zero-move open card (or card N, 0-based) through the model path
    python3 zero_move.py decide D SYM --card N --pick "LABEL" --why "evidence for the pick" [--pinned CARD_ID]
    python3 zero_move.py check D SYM               problems (exit 1 if any)
    python3 zero_move.py sweep                     every name's newest round: open zero-move / wrong-option cards
"""
import datetime as dt, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
SKIP_PCT = 0.5  # = small_flag.SKIP_PCT (Kilian 2026-11-18 card "Skip under 0.5%, note it"); test_zero_move.py keeps them equal
STANDING = 'cmsg_01HdhANNPxz1f5xqDwR22cfL6aheHb9u7anjituVeAwXP1'  # Kilian 2026-12-10 "decide it yourself as a small item"
WIRING = ('no_effect', 'no_feed_forward', 'error')


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def _open(c):
    try:
        import judgment_check as JC  # the one card status every check reads (card_state: decided | withdrawn | open | unknown)
        return JC._card_open(c)
    except Exception:
        st = str((c or {}).get('status') or '').lower()
        return not (st.startswith('decided') or st.startswith('withdrawn'))


def _effects(c):
    return [o.get('fv_effect_pct') for o in c.get('options') or [] if isinstance(o, dict)]


def is_zero_move(c):
    """Card with 2+ options, every one engine-sized under SKIP_PCT."""
    fe = _effects(c)
    return len(fe) >= 2 and all(isinstance(e, (int, float)) and abs(e) < SKIP_PCT for e in fe)


# ------------------------------------------------------------------------------------------------------------- the trace
def _alt(d, item, aid):
    for it in d.get('judgment_alternatives') or []:
        if str(it.get('item')) == str(item):
            for a in it.get('alternatives') or []:
                if str(a.get('aid')) == str(aid): return a
    return None


def trace(D, s, c, d=None, ctx=None):
    """{verdict: wiring | carries | untraced, options: [{label, status, why, period, next_moved}], range_pct}."""
    import small_flag as SF
    if ctx is None: _, d, RI, ctx, _ = SF._ctx(D, s)
    else: RI = (d.get('model') or {}).get('reconciled_inputs') or {}
    base_v = None
    try: base_v = SF._engine(RI, *ctx)
    except Exception: pass
    out = []
    for o in c.get('options') or []:
        if not isinstance(o, dict): continue
        lab = str(o.get('label') or '')
        if o.get('booked') is True: out.append(dict(label=lab, status='booked')); continue
        a = _alt(d, c.get('item'), o.get('alt')) if o.get('alt') else None
        if a is None or not a.get('patch'):
            out.append(dict(label=lab, status='error', why='option has no linked alternative with a patch (alt): link it and re-size')); continue
        r = SF.feeds_forward(RI, a['patch'], ctx, base_v); r['label'] = lab; out.append(r)
    st = [x['status'] for x in out if x['status'] != 'booked']
    verdict = 'untraced' if not st else 'wiring' if any(x in WIRING for x in st) else 'carries'
    fe = [e for e in _effects(c) if isinstance(e, (int, float))]
    return dict(verdict=verdict, options=out, range_pct=[min(fe), max(fe)] if fe else None)


def _line(t):
    return '; '.join(f"{x['label'][:40]}: {x['status']}" + (f" ({x.get('why', '')[:120]})" if x['status'] in WIRING else
                     f" -> {', '.join(map(str, x.get('next_moved') or []))}" if x.get('next_moved') else '') for x in t['options'])


def decide(D, s, n, pick, why, pinned=None):
    import small_flag as SF, model_engine as ME
    p, d, RI, ctx, h = SF._ctx(D, s)
    cards = d.get('judgment_calls_for_kilian') or []
    if not (0 <= n < len(cards)): sys.exit(f'REFUSED: no card {n} in {p}')
    c = cards[n]
    if not _open(c): sys.exit(f'REFUSED: card {n} is already {c.get("status")}')
    if not is_zero_move(c): sys.exit(f'REFUSED: card {n} is not a zero-move card (options {_effects(c)}; line {SKIP_PCT}%): it stays a card (RULES 4)')
    labs = [str(o.get('label') or '') for o in c.get('options') or [] if isinstance(o, dict)]
    if pick not in labs: sys.exit(f'REFUSED: --pick must be one of the option labels: {labs}')
    if not (why or '').strip(): sys.exit('REFUSED: --why must give the evidence for the pick')
    t = trace(D, s, c, d, ctx)
    if t['verdict'] == 'untraced': sys.exit('REFUSED: no option could be traced (link each option to its alternative and re-size)')
    if t['verdict'] == 'wiring':
        bad = [x for x in t['options'] if x['status'] in WIRING]
        import decision_proof  # Kilian 2026-12-21: a pin is proven from the server's copy of his tap, never from an id the session wrote
        why_pin = decision_proof.pin_problem(D, s, d, c, pinned, t)
        if why_pin:
            sys.exit('REFUSED (RULES 51): the change does not carry through the model path: ' + _line(t) + f'\n{why_pin}.'
                     '\nFix the model so the input reaches the periods after it, re-size (judgment_check.py size), then decide again. '
                     'Only a no_feed_forward stop whose later periods are set by his own tapped card of this set passes: --pinned CARD_ID.')
    booked = next((str(o.get('label')) for o in c.get('options') or [] if isinstance(o, dict) and o.get('booked') is True), None)
    if pick != booked:  # judgment_check re-traces from the pre-pick build (decision_proof.zero_move_recheck): refuse here, not at finish
        import decision_proof
        if decision_proof._pre_pick(D, s, c)[0] is None:
            sys.exit('REFUSED: a zero-move decision on a non-booked option needs the pre-pick build on record (this round committed '
                     'with the card open, or its base round holding it open): commit the round, then decide again')
    utc = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    c['status'] = 'decided'
    c.setdefault('card_id', STANDING)
    c['decided'] = dict(chose=pick, by='thread under Kilian 2026-12-10 (zero_move.py, RULES 51)', card=STANDING, why=why.strip(), utc=utc)
    c['zero_move'] = dict(by='zero_move.py', verdict=t['verdict'], range_pct=t['range_pct'], set_hash=h, utc=utc,
                          options=[{k: x.get(k) for k in ('label', 'status', 'period', 'next_moved', 'why')} for x in t['options']],
                          pinned=pinned or None)
    json.dump(d, open(p, 'w'), indent=1)
    booked = next((str(o.get('label')) for o in c.get('options') or [] if isinstance(o, dict) and o.get('booked') is True), None)
    print(f'DECIDED card {n} ({c.get("item")}): {pick}. Range {t["range_pct"]}%. Trace: {_line(t)}')
    if booked != pick: print(f'The pick is not the booked option ({booked}): apply it to the set now (name_update.py fix U SYM BUILD.py) and finish.')
    print(f'Reply line: "{c.get("item")}: decided {pick} myself (every option moves the research target (12m) under {SKIP_PCT}%, '
          f'{t["range_pct"][0]:+.2f}% to {t["range_pct"][1]:+.2f}%; the change carries through the model path)."')


# ------------------------------------------------------------------------------------------------------- wrong options
# exclusive scope groups: a row books one term of a group; an option naming another term of the same group books another basis
SCOPES = {
    'segment': {'consumer': r'consumer|residential|retail', 'business': r'business|enterprise|commercial|wholesale',
                'company': r'company[- ]?wide|consolidated|total[- ]company|all[- ]segments?'},
    'geo': {'us': r'u\.?s\.?[- ]only|domestic|north america', 'intl': r'international|ex[- ]u\.?s\.?|overseas',
            'world': r'worldwide|global(?:ly)?'},
    'gaap': {'gaap': r'(?<!non-)(?<!non )\bgaap', 'nongaap': r'non[- ]?gaap|adjusted'},
    'grossnet': {'gross': r'gross(?=\s+(?:adds|additions|revenue|bookings|margin))', 'net': r'net(?=\s+(?:adds|additions|revenue|bookings))'},
    'shares': {'basic': r'basic', 'diluted': r'diluted'},
    # Kilian 2026-12-14 CRDO card 2: an optical-module teardown multiple offered on the copper-cable (AEC) row
    'product': {'copper': r'copper|active electrical cables?|AECs?\b|DACs?\b|direct[- ]attach',
                'optical': r'optical|optics|transceivers?|AOCs?\b|lasers?|(?:silicon )?photonics?'},
}
# an option or alternative whose own text admits it is on another basis (CRDO a12: the copper market "on the wrong basis")
SELF_WRONG = re.compile(r"\b(?:wrong|mismatched)\s+(?:basis|product|scope)\b|\bnot\s+(?:on\s+)?the\s+row'?s\s+(?:basis|product)\b|"
                        r"\b(?:does\s+not|doesn't)\s+(?:fit|match)\s+the\s+row\b|\bapples[- ]to[- ]oranges\b", re.I)
CONVERT = re.compile(r'\b(?:share|split|less|minus|excluding|excludes?|ex-|leaving|net of|converted|convert|portion|part of|of which|'
                     r'carve[sd]?|strip\w*|remov\w*|backs? out)\b', re.I)
ROW_SAYS = re.compile(r"\brow(?:'s basis)?\s+(?:is|stays|tracks|counts|holds|books)\s+(?:the\s+|a\s+)?([a-z.\- ]{2,40}?)(?:[- ]only)?\b(?:series|adds|figure|basis|row)?[.,;:)]"
                      r"|\b([a-z.\-]{2,30})[- ]only\s+row\b", re.I)


def _terms(text):
    """{group: {term}} the text names."""
    out = {}
    for g, T in SCOPES.items():
        for k, rx in T.items():
            if re.search(r'\b(?:' + rx + r')', text or '', re.I): out.setdefault(g, set()).add(k)
    return out


def row_scope(defn, card_text=''):
    """{group: term} the row books: from its definition (label, id) and 'the row is X-only' statements in the card."""
    S = {}
    for m in ROW_SAYS.finditer(card_text or ''):
        for g, ks in _terms(m.group(1) or m.group(2) or '').items():
            if len(ks) == 1: S[g] = next(iter(ks))
    for g, ks in _terms(re.sub(r'[_]', ' ', defn or '')).items():
        if len(ks) == 1: S.setdefault(g, next(iter(ks)))
    return S


def wrong_options(scope, options):
    """[(label, why)] options whose own text books another scope of a group the row fixes, with no conversion in the same text."""
    out = []
    for lab, txt in options:
        t = f'{lab} {txt}'
        if CONVERT.search(t): continue
        L, A = _terms(lab), _terms(t)
        for g in scope:
            if L.get(g) and scope[g] not in L[g]: other = sorted(L[g])  # the label books another basis, whatever the rest says
            elif not L.get(g) and A.get(g) and scope[g] not in A[g]: other = sorted(A[g])  # the text names only other bases
            else: continue
            out.append((lab, f'option books {"/".join(other)} ({g}) on a row whose basis is {scope[g]}: convert it to the row basis or drop it'))
            break
    return out


def self_wrong(options):
    """[(label, why)] options whose own text says they sit on another basis or product than the row (Kilian 2026-12-14 CRDO)."""
    out = []
    for lab, txt in options:
        m = SELF_WRONG.search(f'{lab} {txt}')
        if m: out.append((lab, f'the option\'s own text says "{m.group(0)}": an option on another basis or product is flatly wrong; record it under '
                               f'rejected_alternatives with its `mismatch` and never card it'))
    return out


def transferred(scope, text):
    """The phrase of a build that takes its ratio / multiple / price step / margin from another product of the row's product group
    ("1.6T AEC at ~3.5x the 800G price, the optical-module ratio in a low-weight teardown" on the copper AEC row, Kilian 2026-12-14
    CRDO card 2), or ''. Product group only: a passing GAAP / segment word in a build is common and not a transfer."""
    p = scope.get('product')
    if not p: return ''  # no CONVERT skip: the borrowed factor is the signal, whatever else the build converts
    other = '|'.join(rx for k, rx in SCOPES['product'].items() if k != p)
    m = re.search(r'\b(?:at|on|uses?|using|applies|applying|takes?|the)\s+(?:the\s+|an?\s+)?(?:' + other + r')[\w\- ]{0,20}?\b'
                  r'(?:ratio|multiple|price step|price ratio|step[- ]up|margin|growth rate|pricing)\b', text or '', re.I)
    return m.group(0) if m else ''


def _row_def(d, item):
    RI = (d.get('model') or {}).get('reconciled_inputs') or {}
    for x in RI.get('drivers') or []:
        if str(x.get('id')) == str(item): return f"{x.get('id')} {x.get('label') or ''}"
    for x in RI.get('inputs_detail') or []:
        if str(x.get('input')) == str(item): return f"{x.get('input')} {x.get('label') or x.get('what') or ''}"
    return str(item or '')


def card_wrong(d, c):
    txt = ' '.join(str(c.get(k) or '') for k in ('question', 'context'))
    sc = row_scope(_row_def(d, c.get('item')), txt)
    # labels only: a reasoning line names other bases in passing ('adjusted', 'GAAP') far more often than it books them
    O = [o for o in c.get('options') or [] if isinstance(o, dict)]
    W = wrong_options(sc, [(str(o.get('label') or ''), '') for o in O]) if sc else []
    full = [(str(o.get('label') or ''), ' '.join(str(v) for k, v in o.items() if k != 'label' and isinstance(v, str))) for o in O]
    return list(dict.fromkeys(W + self_wrong(full)))


# ------------------------------------------------------------------------------------------------------------- checks
def problems(D, s, d=None, trace_it=True):
    """judgment_check.check() rows: zero-move-card, zero-move-decided, wrong-option, option-quantity, mgmt-figure."""
    d = d if d is not None else _j(os.path.join(RUNS, D, s, 'supervisor.json'), {}) or {}
    V = []; ctx = None; open_ids = None
    for i, c in enumerate(d.get('judgment_calls_for_kilian') or []):
        if not isinstance(c, dict): continue
        w = f"card {i}: {str(c.get('question') or '')[:70]}"
        zm = c.get('zero_move')
        if not _open(c) and isinstance(zm, dict) and zm.get('by') == 'zero_move.py':
            if zm.get('verdict') != 'carries' and not zm.get('pinned'):
                V.append(dict(rule='zero-move-decided', where=w, why=f"decided by the thread with trace verdict {zm.get('verdict')} and no pin to Kilian's card"))
            # a pin new in this round is re-proven from the server's copy (decision_proof via judgment_check's decision-proof rule)
            continue
        if not _open(c): continue
        for lab in card_quantity(c):
            V.append(dict(rule='option-quantity', where=f'{w} option {lab}', why='a card about a figure: the option must say the level of that figure it books '
                          '(e.g. "FY2028 margin 11.8%"), not only its target effect (RULES 51; Kilian 2026-12-10 DY card 1)'))
        for lab, why in card_mgmt(c):
            V.append(dict(rule='mgmt-figure', where=f'{w} option {lab}', why=why + ' (RULES 51; Kilian 2026-12-10 AMZN Leo card)'))
        O = [o for o in c.get('options') or [] if isinstance(o, dict)]
        for lab in scenario_options([str(o.get('label') or '') for o in O],
                                    [' '.join(str(v) for k, v in o.items() if k != 'label' and isinstance(v, str)) for o in O]):
            V.append(dict(rule='scenario-option', where=f'{w} option {lab}', why='a downside / stress / sensitivity case is not an option a '
                          'forecaster books: give it as context and offer only builds (RULES 51; Kilian 2026-12-14 CRDO card 1)'))
        ctx_ = ' '.join(str(c.get(k) or '') for k in ('question', 'context', 'why', 'recommendation'))
        for lab, why in guide_zero(ctx_, [(str(o.get('label') or ''), ' '.join(str(v) for k, v in o.items() if k != 'label' and isinstance(v, str))) for o in O]):
            V.append(dict(rule='guide-zero-option', where=f'{w} option {lab}', why=why + ' (Kilian 2026-12-14 CRDO MaxLinear card)'))
        all_ = ctx_ + ' ' + ' '.join(' '.join(str(o.get(k) or '') for k in OPT_TEXT) for o in O)  # words shown to Kilian, not ids (aid, item)
        sy = undefined_symbols(all_, [str(o.get('label') or '') for o in O])
        if sy: V.append(dict(rule='card-undefined-symbol', where=w, why=f'names {", ".join(sy)} without saying in words what each is (RULES 4, 52; Kilian 2026-12-14 CRDO card 4)'))
        for lab, why in card_wrong(d, c):
            V.append(dict(rule='wrong-option', where=f'{w} option {lab}', why=why + ' (RULES 51); one valid option left = book it, no card'))
        if c.get('pick_check'):  # Kilian 2026-12-14 CRDO "WHY IS IT A CARD THEN STOP DOING THIS": no card for a hit the thread can close
            try:
                import pick_check as PC
                if open_ids is None: open_ids = {x for x, _ in PC.problems(D, s)}
                cp = PC.closable_pick(c, d.get('sources') or [], open_ids)
            except Exception: cp = None
            if cp:
                V.append(dict(rule='closable-pick-card', where=w, why=f'a re-check hit {"rebuilt from filed data" if cp[0] == "filed" else "sized as a sweep with its middle"} '
                              f'and no option over 5% or method change is not Kilian\'s choice: close it yourself: python3 {HERE}/pick_check.py close '
                              f'{D} {s} {i} --basis {cp[0]} --pick "{cp[1]}" --why "EVIDENCE", and tell him in one plain-English line what was booked and why (RULES 49)'))
                continue
        if is_zero_move(c):
            tl = ''
            if trace_it:
                try:
                    if ctx is None:
                        import small_flag as SF
                        _, _, _, ctx, _ = SF._ctx(D, s)
                    t = trace(D, s, c, d, ctx); tl = f" Trace: {t['verdict']}: {_line(t)}."
                except Exception as e: tl = f' Trace failed: {str(e)[:120]}.'
            V.append(dict(rule='zero-move-card', where=w, why=f'every option moves the research target (12m) under {SKIP_PCT}% ({_effects(c)}).{tl} '
                          f'Wiring: fix the model and re-size. Carries: decide it yourself: python3 {HERE}/zero_move.py decide {D} {s} --card {i} '
                          f'--pick "LABEL" --why "..." (RULES 51, no override)'))
    return V


# ------------------------------------------------------------------------------------------------- hook text (card_check)
MONEY = r'\$\s?(\d[\d,]*(?:\.\d+)?)(?![\d.,]*\d)(?!\s*(?:[MBKmbk]\b|bn|mn|million|billion|thousand|/))'
BARE = r'\$?\s?(\d[\d,]*\.\d{1,2})(?![\d.,]*\d)(?!\s*(?:[MBKmbk]\b|bn|mn|million|billion|thousand|/|%|x\b))'  # 'research target (12m) 168.29' (CRDO 2026-12-10)
TGT = re.compile(r'(?:research target \(12m\)|target)\s*(?:\(12m\))?[^\d$]{0,12}?' + BARE + r'|(?:research target \(12m\)|target)[^\d$]{0,12}?' + MONEY
                 + r'|' + MONEY + r'(?=\s*\((?:[-+\u2212]?\d|booked|set|current))'
                 r'|%\s*\(\s*' + MONEY + r'\s*\)', re.I)  # ABT 2026-12-10: "-0.01% ($118.15)"
PCT = re.compile(r'(?:\(|target\D{0,20}?|moves?\D{0,25}?|effect\D{0,10}?|^\W{0,3})([-+\u2212]?\d+(?:\.\d+)?)\s?%(?!\s*(?:of|share|y/y|growth|margin))'
                 r'|\(([-+\u2212]\d+(?:\.\d+)?)\s?%\)', re.I)
BOOKED = re.compile(r'\b(?:booked|set|current|keep)\b', re.I)


def _num(x): return float(str(x).replace(',', '').replace('−', '-'))


def option_moves(texts):
    """[(target or None, pct or None)] per option text (card consequence first, then its message section)."""
    out = []
    for t in texts:
        t = t or ''; tg = TGT.search(t)
        tgt = _num(next(g for g in tg.groups() if g)) if tg else None
        after = re.match(r'[^\w\-+−]{0,4}([-+\u2212]?\d+(?:\.\d+)?)\s?%', t[tg.end():]) if tg else None  # 'target (12m) 168.94, +0.39%' (CRDO)
        pc = PCT.search(t)
        pct = _num(after.group(1)) if after else _num(pc.group(1) or pc.group(2)) if pc else (0.0 if BOOKED.search(t) and tgt is not None else None)
        out.append((tgt, pct))
    return out


def text_zero_move(texts):
    """'' or why: every option under SKIP_PCT from the booked option's target (each printed target against it), else by the printed
    % effects, else (no booked option) by the spread of the targets."""
    mv = option_moves(texts)
    if len(mv) < 2: return ''
    T = [t for t, _ in mv]; P = [p for _, p in mv]
    base = next((t for t, p in mv if p == 0 and isinstance(t, float)), None)
    if base and all(isinstance(t, float) and t > 0 for t in T):
        E = [(t / base - 1) * 100 for t in T]
        if all(abs(e) < SKIP_PCT for e in E):
            return f'option targets {", ".join(f"{t:,.2f}" for t in T)} move {min(E):+.2f}% to {max(E):+.2f}% from the booked {base:,.2f}, under {SKIP_PCT}%'
        return ''
    if all(isinstance(p, float) for p in P):
        return f'option effects {", ".join(f"{p:+.2f}%" for p in P)} all under {SKIP_PCT}%' if all(abs(p) < SKIP_PCT for p in P) else ''
    if all(isinstance(t, float) and t > 0 for t in T):
        spread = (max(T) / min(T) - 1) * 100
        if spread < SKIP_PCT: return f'option targets {", ".join(f"{t:,.2f}" for t in T)} span {spread:.2f}%, under {SKIP_PCT}%'
    return ''


def text_wrong(card_text, options):
    """[(label, why)] for the hook: scope from 'the row is X-only' statements in the card and its message."""
    sc = {}
    for m in ROW_SAYS.finditer(card_text or ''):
        for g, ks in _terms(m.group(1) or m.group(2) or '').items():
            if len(ks) == 1: sc[g] = next(iter(ks))
    return list(dict.fromkeys((wrong_options(sc, options) if sc else []) + self_wrong(options)))


# ---------------------------------------------------------------------------------------------- the figure each option books
# Kilian 2026-12-10 (DY card 1, Communications margin: "if you bring me a card with a figure (revenue, margin, ebit, etc.), you must
# tell me explicitly the quantity each option you provide corresponds to"): on a card about a figure, every option's own text says
# the level of that figure it books (e.g. "FY2028 margin 11.8%", "Q4 adds 440k"), not only its research target (12m) or % effect.
FIGURE = re.compile(r'\b(?:revenue|sales|margin|ebit|ebitda|eps|earnings|fcf|free cash flow|cash flow|capex|opex|gross profit|'
                    r'operating income|net income|adds|subscribers|subs|users|units|shipments|volume|asp|price|backlog|bookings|'
                    r'growth|share|run[- ]rate|capacity|attach|take rate|arpu|cost|costs|expense|tax rate|multiple|yield)\b', re.I)
PERIOD = re.compile(r"\b(?:Q[1-4]|H[12]|FY|CY)\s?'?\d{2,4}(?:[-–/](?:Q[1-4]|FY)?\d{2,4})?\b|\b(?:19|20)\d{2}(?:[-–/]\d{2,4})?\b|"
                    r"\b(?:Q[1-4]|H[12])\b|\b\d{1,2}(?:st|nd|rd|th)\b|^\s*\d+\.\s", re.I)
QTY = re.compile(r'\d')


def quantity_missing(question, options):
    """[label] options of a figure card whose own text (label + line) names no quantity besides the target and % effect."""
    if not FIGURE.search(question or ''): return []
    out = []
    for lab, txt in options:
        t = f'{lab} {txt}'
        # the target and its effect go; a % that is the option's own figure ('No step (0%)', '(+8.4%)' in a label) stays
        t = re.sub(r'\$\s?[\d,.]+\s*\(\s*[-+−]?\d+(?:\.\d+)?\s?%\s*\)|[-+−]?\d+(?:\.\d+)?\s?%\s*\(\s*\$\s?[\d,.]+\s*\)', ' ', t)
        t = TGT.sub(' ', t)
        t = re.sub(r'(?:target|moves?|effect)\D{0,25}?[-+−]?\d+(?:\.\d+)?\s?%', ' ', t, flags=re.I)
        t = re.sub(r'\bsrcs?\.?\s*#?\d+(?:\s*[-,]\s*\d+)*', ' ', t, flags=re.I); t = PERIOD.sub(' ', t)
        if not QTY.search(t): out.append(lab)
    return out


def card_quantity(c):
    return quantity_missing(' '.join(str(c.get(k) or '') for k in ('question', 'item')),
                            [(str(o.get('label') or ''), str(o.get('reasoning') or '')) for o in c.get('options') or [] if isinstance(o, dict)])


# ------------------------------------------------------------------------------------------- management's own stated figure
# Kilian 2026-12-10 (AMZN Leo card, "40% capitalized" against the CFO's "continue to expense the majority of Leo-related costs in
# Q4"): "do you have anything that indicates the cfo might be wrong? otherwise why is the 40% option there". When the card or its
# message quotes management stating a figure or a bound, every option says whether it fits that statement, and an option that
# departs from it cites the source that disputes it (src id or link in its own line). Nothing disputing it = drop the option.
SPEAKER = re.compile(r'\b(?:CFO|CEO|COO|CTO|CCO|chief \w+ officer|management|the company|company guid\w*|guid(?:e|ance)|'
                     r'chair(?:man|woman)?|president)\b', re.I)
QUOTE = re.compile(r'["“]([^"”]{8,400})["”]')
BOUND = re.compile(r'\b(?:majority|minority|most|bulk|more than|less than|at least|at most|up to|no more than|over|under|above|below|'
                   r'exceed\w*|larger (?:share|part)|smaller (?:share|part)|half|all of|none of)\b|\d', re.I)
FIT = re.compile(r'\b(?:fits?|within|consistent with|in line with|matches|meets|inside|per the (?:CFO|CEO|company|guide)|as the (?:CFO|CEO|company) (?:said|stated|guided))\b', re.I)
DISPUTE = re.compile(r'\b(?:disput\w*|contradict\w*|departs? from|outside|despite|against|below the|above the|beyond)\b', re.I)
CITED = re.compile(r'\bsrcs?\.?\s*#?\d|https?://|\]\(', re.I)


def mgmt_statements(text):
    """Quoted management figures or bounds in the text (a quote within 200 chars after a management speaker, with a bound or number)."""
    out = []
    for m in QUOTE.finditer(text or ''):
        pre = (text or '')[max(0, m.start() - 200):m.start()]
        if SPEAKER.search(pre) and BOUND.search(PERIOD.sub(' ', m.group(1))): out.append(m.group(1))  # a date is not a figure
    return out


def mgmt_problems(text, options):
    """[(label, why)] options with no stance on the quoted management figure, or departing from it with no disputing source."""
    st = mgmt_statements(text)
    if not st: return []
    q = st[0][:120]; out = []
    for lab, sec in options:
        t = f'{lab} {sec}'
        if DISPUTE.search(t) and not FIT.search(t):
            if not CITED.search(t): out.append((lab, f'departs from management\'s stated "{q}" with no source disputing it: cite that source in the option\'s line, or drop the option'))
        elif not FIT.search(t):
            out.append((lab, f'does not say whether it fits management\'s stated "{q}": say it fits, or that it departs and cite the source that disputes it'))
    return out


def card_mgmt(c):
    txt = ' '.join(str(c.get(k) or '') for k in ('question', 'context'))
    return mgmt_problems(txt, [(str(o.get('label') or ''), str(o.get('reasoning') or '')) for o in c.get('options') or [] if isinstance(o, dict)])


# ------------------------------------------------------------------------------------------------------- the card hook
def _lre(lab):
    return re.compile(r'(?im)^[\s>*#\-\d.)]*(?:\*\*)?(?:option\s+\w+:\s*)?' + re.escape(lab))


SCENARIO = re.compile(r'\b(?:downside|stress(?:ed)?|bear(?:ish)? case|bull case|worst[- ]case|best[- ]case|sensitivity|what[- ]if|'
                      r'tail|shock)\b', re.I)


SCENARIO_SAYS = re.compile(r'\b(?:a|the|this|our)\s+(?:downside|stress(?:ed)?|bear(?:ish)?|bull|worst[- ]case|best[- ]case|tail|sensitivity)\s+'
                           r'(?:scenario|case|sensitivity)\b|\bscenario,?\s+not\s+a\s+(?:build|pick)\b', re.I)


def scenario_options(labels, texts=None):
    """Option labels that name a scenario, not a pick (Kilian 2026-12-14 CRDO card 1: "if it is a downside scenario you are violating
    the same rule"): a forecaster books a build, never a downside / stress / sensitivity case. `texts` (same order): the option's own
    line, refused when it calls the option a scenario or case ("the downside case"); a 'Pick if: downside risk ...' line is not."""
    T = list(texts or []) + [''] * len(labels)
    return [l for l, t in zip(labels, T) if SCENARIO.search(l or '') or SCENARIO_SAYS.search(t or '')]


# RULES 46 + 51 (Kilian 2026-12-14 CRDO MaxLinear card: "No MaxLinear loss: 0% loss, since no MaxLinear win is reported yet" against
# MaxLinear's own 1.6T cable guide, "falls under clearly wrong"): an option that zeroes a driver because nothing is reported YET, on a
# card whose evidence cites a company's guidance for it, is flatly wrong; the guide is the evidence, so estimate it, never zero it.
ZERO_OPT = re.compile(r'(?<![\d.])0(?:\.0+)?\s?%\s+(?:\w+\s+){0,2}?(?:loss|share|growth|revenue|impact|contribution|uptake|adoption)\b|'
                      r'\bno\s+(?:[\w\-]+\s+){0,2}(?:loss|revenue|impact|contribution|share\s+loss|ramp|uptake)\b|\bzero(?:es|ed)?\b|\bat\s+zero\b', re.I)
ABSENCE = re.compile(r"\b(?:no|not)\s+(?:[\w\-]+\s+){0,3}(?:reported|announced|disclosed|confirmed|booked|shown|seen)\s+yet\b|"
                     r"\b(?:not|nothing)\s+(?:is\s+)?yet\s+(?:reported|announced|disclosed|confirmed|booked)\b|\bnone\s+(?:is\s+)?reported\s+yet\b|"
                     r"\buntil\s+(?:it|they|one|a\s+win)\s+(?:is|are)\s+(?:reported|announced)\b|\bno\s+(?:[\w\-]+\s+){0,2}(?:win|award|order|design[- ]win)s?\s+(?:is\s+|are\s+)?(?:reported|announced)\b", re.I)
GUIDE = re.compile(r'\bguid(?:e|es|ed|ance|ing)\b|\boutlook\b|\bexpects?\b|\bplans?\s+to\b|\bsays?\s+it\s+will\b', re.I)


def guide_zero(card_text, options):
    """[(label, why)] options that zero a driver for lack of a report while the card cites guidance for it (RULES 46, 51)."""
    if not GUIDE.search(card_text or '') and not any(GUIDE.search(f'{l} {t}') for l, t in options): return []
    return [(l, 'zeroes the driver because nothing is reported yet, while the card cites guidance for it: the guide is evidence, so '
                'the option is flatly wrong (estimate, don\'t zero, RULES 46); drop it, or size a real lower case from a source')
            for l, t in options if ZERO_OPT.search(f'{l} {t}') and ABSENCE.search(f'{l} {t}')]


# RULES 4 + 52 (Kilian 2026-12-14 CRDO card 4: "what are d or e? you are not following the give me appropriate context rule"): a card
# never names a thing by a bare letter or a letter-number id (d, e, a16) unless the same card says in words what it is.
SYM = re.compile(r"(?<![\w$.'\u2019/#&-])(?:([b-hj-wyzB-HJ-WYZ])|([a-z]\d{1,2}))(?![\w'\u2019%$.&/-]|\.\d)")
OPT_TEXT = ('label', 'consequence', 'reasoning', 'why', 'pick_if', 'line', 'text', 'effect')
QUARTERS = re.compile(r'^[qh]\d$', re.I)


def _defined(sym, text):
    e = re.escape(sym)
    return bool(re.search(r'(?<![\w])' + e + r'\s*(?:=|:|\u2014|-)\s*[A-Za-z$\d]|\(\s*' + e + r'\s*\)\s+[A-Za-z]|'
                          r'(?<![\w])' + e + r'\s+(?:is (?:the|a|an|our)|means|stands for|denotes)\b|\b(?:call(?:ed)?|label(?:led)?|named?)\s+(?:it\s+)?["\u201c]?' + e +
                          r'\b|[A-Za-z]{3,}[^.;()]{0,40}\(\s*' + e + r'\s*\)', text))


def undefined_symbols(text, labels=()):
    """Bare letters / letter-number ids in a card's text that the card never defines in words (option labels themselves excepted)."""
    L = {str(l).strip() for l in labels}
    out = []
    for m in SYM.finditer(text or ''):
        t = m.group(1) or m.group(2)
        if t in L or QUARTERS.match(t) or t in out: continue
        pre = (text or '')[max(0, m.start() - 8):m.start()]
        if m.group(1) and re.search(r'(?:option|card|plan|class|tier|series|grade|Rule|RULES|item|part|step|phase|reg(?:ulation)?|form|schedule|exhibit|section|note)\.?\s+$', pre, re.I): continue  # "Option B", "Class A", "Reg T" (12-17)
        if m.group(1) and t.isupper() and os.path.isdir(os.path.join(HERE, 'driver_models', t)): continue  # a covered ticker (T) is a name
        if not _defined(t, text or ''): out.append(t)
    return out


def same_as_booked(texts, labels):
    """Labels of options, other than the booked one, whose printed target or % effect is exactly the booked option's (Kilian
    2026-12-14 COHR: "why do two of these options not move the target": an option that only changes a year outside the target's
    window moves it 0%, so the thread settles it on evidence, never on a card). Exact printed values, no tolerance (RULES 54)."""
    mv = option_moves(texts)
    bi = next((i for i, (tg, p) in enumerate(mv) if p == 0 and BOOKED.search(texts[i] or '')), None)
    if bi is None: return []
    bt, bp = mv[bi]
    return [labels[i] for i, (tg, p) in enumerate(mv) if i != bi and
            ((tg is not None and bt is not None and tg == bt) or (p is not None and p == bp and tg is None))]


def hook_problems(msg, labels, inp=None, valuation=True, label_re=None):
    """Every RULES 51 problem of a decision card and its context message. thread-guard card_check.py calls this live copy, so a fix
    here reaches threads whose synced plugin predates it (CRDO card 2, 2026-12-10, posted from a thread started before PR 108)."""
    lre = label_re or _lre
    opts = [(str(o.get('label', '')), str(o.get('consequence', ''))) for o in (inp or {}).get('options') or [] if isinstance(o, dict)]
    text = msg or ''
    starts = sorted((m.start(), m.end(), i) for i, lab in enumerate(labels) for m in [lre(lab).search(text)] if m)
    sec = {labels[i]: text[e:starts[k + 1][0] if k + 1 < len(starts) else len(text)] for k, (s_, e, i) in enumerate(starts)}
    q = str((inp or {}).get('question', ''))
    P = []
    if valuation:
        texts = [f'{l} {c}' if any(x is not None for x in option_moves([f'{l} {c}'])[0]) else f'{l} {c} {sec.get(l, "")}' for l, c in opts]
        why = text_zero_move(texts)
        if why: P.append(f'zero-move card: {why}. Trace it: python3 {HERE}/zero_move.py trace D SYM. If the change does not carry through '
                         f'the model path, fix the model and re-size; if it does, decide it yourself (zero_move.py decide) and say so in one line')
    for lab, w in text_wrong(q + '\n' + text, opts + [(l, sec.get(l, '')) for l, _ in opts]):
        P.append(f'option "{lab}" is flatly wrong for the row: {w}; when one valid option is left, book it and say so, no card')
    if valuation:
        for lab, w in mgmt_problems(q + '\n' + text, [(l, f'{c} {sec.get(l, "")}') for l, c in opts]):
            P.append(f'option "{lab}" {w}')
    if valuation:
        for lab in (scenario_options([l for l, _ in opts], [f'{c} {sec.get(l, "")}' for l, c in opts]) if opts else scenario_options(labels)):
            P.append(f'option "{lab}" is a scenario, not a pick: a downside / stress / sensitivity case is not an option a forecaster books '
                     f'(RULES 51, Kilian 2026-12-14 CRDO); give it as context in the message and offer only builds')
        texts = [f'{l} {c}' if any(x is not None for x in option_moves([f'{l} {c}'])[0]) else f'{l} {c} {sec.get(l, "")}' for l, c in opts]
        for lab in same_as_booked(texts, [l for l, _ in opts]):
            P.append(f'option "{lab}" moves the research target (12m) exactly as the booked option does: it changes nothing the target '
                     f'reads (e.g. a year outside the window), so settle it yourself on the evidence and say so in one line; no card '
                     f'(RULES 51, Kilian 2026-12-14 COHR)')
    for lab, w in guide_zero(q + '\n' + text, [(l, f'{c} {sec.get(l, "")}') for l, c in opts]):
        P.append(f'option "{lab}" {w} (Kilian 2026-12-14 CRDO MaxLinear card)')
    syms = undefined_symbols(q + '\n' + text + '\n' + '\n'.join(f'{l} {c}' for l, c in opts), [l for l, _ in opts] or labels)
    if syms:
        P.append(f'the card names {", ".join(repr(x) for x in syms)} without saying in words what each is (RULES 4, 52; Kilian 2026-12-14 CRDO '
                 f'card 4: "what are d or e?"): write the thing itself (e.g. "the 1.6T price ratio"), not a letter or id')
    for lab in quantity_missing(q, opts):
        P.append(f'option "{lab}": the card is about a figure, so its card line must say the level of that figure it books '
                 f'(e.g. "FY2028 margin 11.8%", "Q4 adds 440k"), not only its target effect')
    return list(dict.fromkeys(P))


# ------------------------------------------------------------------------------------------------------------- sweep
def sweep():
    import forecast_lint
    rep = {}
    for s, ra in sorted(forecast_lint.fixable_sets(None).items()):
        P = problems(ra, s, trace_it=True)
        if P: rep[s] = dict(round=ra, problems=P)
    try: json.dump(rep, open(os.path.join(HERE, 'data', 'zero_move_sweep.json'), 'w'), indent=1)
    except OSError: pass
    return rep


def main(a):
    if len(a) >= 3 and a[0] == 'trace':
        import small_flag as SF
        _, d, _, ctx, _ = SF._ctx(a[1], a[2])
        n = int(a[a.index('--card') + 1]) if '--card' in a else None
        for i, c in enumerate(d.get('judgment_calls_for_kilian') or []):
            if (n is None and _open(c) and is_zero_move(c)) or i == n:
                t = trace(a[1], a[2], c, d, ctx)
                print(f"card {i} {c.get('item')}: {t['verdict'].upper()} range {t['range_pct']}%\n  {_line(t)}")
        return
    if len(a) >= 3 and a[0] == 'decide':
        g = lambda k: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else None
        return decide(a[1], a[2], int(g('--card')), g('--pick') or '', g('--why') or '', g('--pinned'))
    if len(a) >= 3 and a[0] == 'check':
        P = problems(a[1], a[2])
        for p in P: print(f"[{p['rule']}] {p['where']}: {p['why']}")
        sys.exit(1 if P else 0)
    if a and a[0] == 'sweep':
        for s, r in sweep().items():
            for p in r['problems']: print(f"{s} {r['round']} [{p['rule']}] {p['where']}: {p['why'][:300]}")
        return
    sys.exit(__doc__)


if __name__ == '__main__':
    import cli_words; cli_words.only('trace D SYM [--card N]', 'decide D SYM [--card N] [--pick TEXT] [--why TEXT] [--pinned TEXT]', 'check D SYM', 'sweep')
    main(sys.argv[1:])
