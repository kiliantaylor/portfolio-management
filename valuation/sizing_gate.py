"""No Price Targets publish while more than one piece of work that would change a name's sizing is open, unless Kilian okays that publish.

Kilian 2026-12-24 (cmsg_01HdhANNPxz1f5xqDwR22cfLJQZFvSDtCcV4EQEB1YkTY5), to a plan to republish Broadcom's buy: "if there are multiple
pieces of work outstanding that would change a name's sizing, do not publish to price targets early without my explicit okay".

  python3 sizing_gate.py check [WHAT]                 JSON: held or not, the open work and why; exit 1 when held
  python3 sizing_gate.py add ID "what is open"        open work that is neither a model round nor a thread (a known fault, a card)
  python3 sizing_gate.py done ID "how it ended"       closes one: finished and on the page, or dropped by Kilian. A model round
                                                      that was dropped or replaced: its id from check, as round-SYM-DATE
  python3 sizing_gate.py thread CMSG_ID yes|no "why"  whether a thread's work would change a name's sizing
  python3 sizing_gate.py ask WHAT                     records the open work and prints the card to put to Kilian
  python3 sizing_gate.py okay ASK CMSG_ID "his words" his okay by message; a tap on the card needs no command
  python3 sizing_gate.py route push|research SYM..|tape   asked by live/nightly.sh before it changes what the page shows
  python3 sizing_gate.py pushed push|research SYM..|tape  told by it once that push is up: his okay for it is spent
WHAT is the publish: the page's run date, or "research SYM ..." or "tape".

OPEN WORK, counted across all names, since every size shares one book:
  - model rounds, read from the files: runs/D/SYM with a set (supervisor.json) later than the round data/name_updates.json holds as done,
    or a name whose status there is not done, less those closed by `done` (a later round of the name counts again). Frozen names (data/driver_model_wait.json) are left out.
  - data/sizing_work/: one file per piece (threads and other work), so two threads never write the same file.
  - when those two give one piece or none, every unresolved thread in the server's list_threads answer, read to its last page in the turn
    that publishes: one that is not in data/sizing_work yet counts as open. No such answer: held. A list that cannot be read never says "nothing open".
HIS OKAY is read from the server's own copy of his messages and taps (decision_proof.server; hooks refuse to write it), never from a note:
a tap on "Publish now" on the card `ask` printed, or a message of his after it that names the publish. It holds for that one WHAT, for
the work that was on the list he was shown (new work since: ask again), and until the page is up (publish_check.finish_live marks it used).
Asked by publish_check.check (publish_pt.py), live/nightly.sh, the plugin's live_publish_gate.py, and told by nightly.py and
routines/go_live_check.py. Anything that fails in here holds the publish. Tests: python3 test_sizing_gate.py
"""
import concurrent.futures as cf, datetime as dt, glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
LOGS = '/tmp/thread-guard-log'  # the session record the plugin keeps; fixed, as in decision_proof.py
YES, NO = 'Publish now', 'Keep holding'
NAMES_IT = re.compile(r"\b(?:re)?publish|\bprice targets\b|\bgo live\b|\bput (?:it|them|that|this) (?:up|live)\b", re.I)
HOLDS = re.compile(r"n't\b|\b(?:not|dont|cant|never|no|stop|hold|wait|until|unless|without|after|before|once|if|when|why|did|who)\b|\?", re.I)  # a message with any of these is not a plain okay: put the card
OTHER_WORK = re.compile(r"(?<=\w)[\s,.;]+(?:and |but )?(?:don't|dont|do not) (?:do|start|finish|touch) (?:the |any )?(?:remaining|rest|others?)(?: (?:work|ones|items))?(?: yet| now)?[\s.!]*$", re.I)  # a closing "don't do the remaining yet" holds the other work, not the publish (Kilian 2026-12-29, cmsg_01HdhANNPxz1f5xqDwR22cfLEXVSxpAGxsaWacA8r7HYzs)


def now(): return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _t(s):
    t = dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def _j(p):
    with open(p, encoding='utf-8') as f: return json.load(f)


def _dir(name): return os.path.join(HERE, 'data', name)


def _write(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True); t = f'{p}.{os.getpid()}.tmp'
    with open(t, 'w', encoding='utf-8') as f: json.dump(d, f, indent=1)
    os.replace(t, p)


def _all(name): return {os.path.basename(p)[:-5]: _j(p) for p in sorted(glob.glob(os.path.join(_dir(name), '*.json')))}  # source: the length of ".json"


def rounds():
    """{id: what} for each model round that is started and not live."""
    import shared_json
    names = shared_json.load(os.path.join(HERE, 'data', 'name_updates.json'))['names']
    try: frozen = {str(x).upper() for x in _j(os.path.join(HERE, 'data', 'driver_model_wait.json')).get('names') or []}
    except FileNotFoundError: frozen = set()
    out, closed = {}, {k for k, v in _all('sizing_work').items() if v.get('done_utc')}
    todo = [s for s in sorted(names) if s not in frozen]
    with cf.ThreadPoolExecutor(8) as ex:   # source: speed only; a name's folders are a wait on the network, a minute for all names one after another (2026-12-24)
        found = dict(zip(todo, ex.map(lambda s: glob.glob(os.path.join(HERE, 'runs', '20*', s, 'supervisor.json')), todo)))
    for s in todo:
        e = names[s]
        U = e.get('update_date') or ''
        late = sorted(D for D in (p.split(os.sep)[-3] for p in found[s]) if D > U)  # source: the folder layout runs/D/SYM/supervisor.json
        if e.get('status') != 'done': late = sorted({*late, U})
        late = [D for D in late if f'round-{s}-{D}' not in closed]
        if late: out[f'round-{s}-{late[-1]}'] = f'{s}: model update of {late[-1]} is not finished'
    return out


def _record():
    """The session record's rows, oldest first."""
    rows = []
    for p in glob.glob(os.path.join(LOGS, '*.jsonl')):
        if os.path.basename(p).startswith('kilian_'): continue
        with open(p, encoding='utf-8') as f:
            for l in f:
                try: r = json.loads(l)
                except ValueError: continue
                if r.get('timestamp'): rows.append(r)
    return sorted(rows, key=lambda r: _t(r['timestamp']))


def _objects(text):
    dec, i = json.JSONDecoder(), 0
    while (i := text.find('{"', i)) >= 0:
        try: o, i = dec.raw_decode(text, i)
        except ValueError: i += 2; continue
        yield o


def threads():
    """{thread id: row} from the list_threads pages read since the last wake, followed to the end; None when that was not done."""
    uses, pages = {}, {}
    for r in _record():
        c = (r.get('message') or {}).get('content')
        if isinstance(c, str):
            if '<wake' in c: uses, pages = {}, {}
            continue
        for b in c or []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use' and b.get('name') == 'mcp__hearthbot__list_threads': uses[b.get('id')] = b.get('input') or {}
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in uses and not b.get('is_error'):
                q = uses[b['tool_use_id']]
                if q.get('state') or q.get('since'): continue  # a part of the list only
                x = b.get('content')
                for o in _objects(x if isinstance(x, str) else '\n'.join(str(y.get('text') or '') for y in x or [] if isinstance(y, dict))):
                    if isinstance(o.get('sessions'), list): pages[q.get('cursor') or ''] = o; break
    out, cur, seen = {}, '', set()
    while cur not in seen:
        seen.add(cur)
        if cur not in pages: return None
        for t in pages[cur]['sessions']: out[t['thread_id']] = t
        cur = pages[cur].get('next_cursor') or ''
        if not cur: return out
    return None


def open_work():
    """({id: what} open, a line on what could not be told, or None)."""
    out, L = rounds(), _all('sizing_work')
    T = threads()
    ended = {k for k, t in (T or {}).items() if t.get('resolved')}
    out.update({k: v['what'] for k, v in L.items() if v.get('sizing') and not v.get('done_utc') and k not in ended})
    if len(out) > 1: return out, None  # source: his "multiple": more than one
    if T is None: return out, 'the project\'s threads were not read in this turn: call mcp__hearthbot__list_threads with limit 100 and no state or since, follow every next_cursor, then run this again'
    out.update({k: f'thread "{t.get("title")}": nobody has said whether it changes a name\'s sizing (sizing_gate.py thread {k} yes|no "why")'
                for k, t in T.items() if not t.get('resolved') and k not in L})
    return out, None


def question(what, n): return f'Publish Price Targets ({what}) with {n} pieces of sizing work open?'


def okay(what, work):
    """The ask Kilian said yes to for this publish and this open work, else None."""
    import decision_proof as P
    asks, S = _all('sizing_asks'), P.server()
    good = lambda a: a['what'] == what and not a.get('used_utc') and set(work) <= set(a['open'])
    for cid, card in S['cards'].items():
        t = P.tap_of(cid, S)
        if not t or t[0] != YES: continue
        mine = [k for k, a in asks.items() if P.qnorm(card['question']) == question(a['what'], len(a['open'])) and _t(a['at']) <= _t(card['at'])]
        k = max(mine, key=lambda k: _t(asks[k]['at']), default=None)  # the list he was shown: the last one made before the card
        if k and good(asks[k]): return k
    for k, a in asks.items():
        if good(a) and a.get('message') and not words_problem(a, a['message'], a.get('words') or '', S, P): return k
    return None


def words_problem(a, mid, words, S, P):
    m = S['msgs'].get(mid)
    if not m: return f'{mid} is not a message of Kilian\'s that this container read from the server: read it with mcp__hearthbot__read_messages_by_id first'
    if _t(m['at']) <= _t(a['at']): return 'he wrote that before this list of open work was made'
    if not P.whole_clauses(words, m['body']): return 'those are not his words in that message'
    if not NAMES_IT.search(words) or HOLDS.search(OTHER_WORK.sub('', P.norm(m['body']))): return 'that message is not a plain okay to publish: put the card to him instead'
    return None


def verdict(what):
    """{held, known, open, okay, why}. Never raises: what fails holds. known: more than one open piece was found. Held and not known means only that
    nobody has looked yet (or the look failed): whoever publishes looks first, and a script that only reports never calls that "held"."""
    try:
        work, gap = open_work()
        k = None if len(work) <= 1 and not gap else okay(what, work)  # source: his "multiple"
        held = bool(k is None and (len(work) > 1 or gap))
        why = None if not held else gap or f'{len(work)} pieces of work that would change a name\'s sizing are open: ' + '; '.join(work.values())
        return dict(held=held, known=held and not gap, open=work, okay=k, why=why)
    except Exception as e: return dict(held=True, known=False, open={}, okay=None, why=f'the open work could not be read ({type(e).__name__}: {e})')


def refusal(what, v=None):
    v = v or verdict(what)
    if not v['held']: return None
    if not v['known']: return f'NOT CHECKED YET ({what}): Price Targets goes up only once the open work that would change a name\'s sizing has been looked at. {v["why"]}.'
    return (f'HELD, not a failure: Price Targets is not published without Kilian\'s own okay ({what}). {v["why"]}. His words, 2026-12-24: "do not publish '
            f'to price targets early without my explicit okay". The page that is up stays, with its live prices; everything else goes on. For his okay: '
            f'python3 {HERE}/sizing_gate.py ask "{what}" prints the card. A note from the coordinator or a thread is not his okay.')


def used(what):
    """The page is up: his okay for this publish is spent."""
    for k, a in _all('sizing_asks').items():
        if a['what'] == what and not a.get('used_utc'): _write(os.path.join(_dir('sizing_asks'), k + '.json'), dict(a, used_utc=now()))


def route(kind, syms):
    """The publish that a live/nightly.sh push is."""
    if kind != 'push': return ' '.join([kind, *syms])
    import publish_check  # sends every sizing input as it is on disk now: a publish like any other. publish_pt.py --done moves its own staged inputs, not this
    return publish_check.page_key(os.path.join(HERE, 'report.html')).split('|')[0]


def main(a):
    c, r = (a[0] if a else ''), a[1:]
    if c == 'check' and len(r) <= 1:
        v = verdict(r[0] if r else ''); print(json.dumps(v, indent=1)); return int(v['held'])
    if c == 'route' and r and r[0] in ('push', 'research', 'tape'):
        no = refusal(route(r[0], r[1:]))
        if no: print(no, file=sys.stderr)
        return 1 if no else 0
    if c == 'pushed' and r and r[0] in ('push', 'research', 'tape'): used(route(r[0], r[1:])); return 0
    idp = lambda k: re.fullmatch(r'[\w-]+', k) or sys.exit(f'not an id: {k}')
    if c == 'add' and len(r) == 2:
        idp(r[0]); _write(os.path.join(_dir('sizing_work'), r[0] + '.json'), dict(what=r[1], sizing=True, at=now())); return 0
    if c == 'thread' and len(r) == 3 and r[1] in ('yes', 'no') and r[0].startswith('cmsg_'):  # source: the three arguments in the usage above
        idp(r[0]); _write(os.path.join(_dir('sizing_work'), r[0] + '.json'), dict(what=r[2], sizing=r[1] == 'yes', at=now())); return 0
    if c == 'done' and len(r) == 2 and r[1].strip():
        idp(r[0]); p = os.path.join(_dir('sizing_work'), r[0] + '.json'); w = rounds().get(r[0])
        if not w and not os.path.exists(p): print(f'nothing open is called {r[0]}: see check'); return 1
        _write(p, dict(_j(p) if os.path.exists(p) else dict(what=w, sizing=True), done_utc=now(), done=r[1])); return 0
    if c == 'ask' and len(r) == 1:
        v = verdict(r[0])
        if not v['held']: print('Nothing to ask: this publish is not held.'); return 0
        if not v['open']: print(v['why']); return 1
        k = 'ask-' + re.sub(r'\W', '', now()); _write(os.path.join(_dir('sizing_asks'), k + '.json'), dict(what=r[0], at=now(), open=v['open']))
        print(json.dumps(dict(ask=k, question='1. ' + question(r[0], len(v['open'])), options=[YES, NO], tell_him=list(v['open'].values()),
                              then='read the card\'s thread with mcp__hearthbot__read_thread in the thread that publishes, then publish'), indent=1)); return 0
    if c == 'okay' and len(r) == 3:  # source: the three arguments in the usage above
        import decision_proof as P
        idp(r[0]); p = os.path.join(_dir('sizing_asks'), r[0] + '.json'); a_ = _j(p); no = words_problem(a_, r[1], r[2], P.server(), P)
        if no: print('NOT AN OKAY: ' + no); return 1
        _write(p, dict(a_, message=r[1], words=r[2])); return 0
    print(__doc__, file=sys.stderr); return 2


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
