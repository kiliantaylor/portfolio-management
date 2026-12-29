"""sizing_gate.py: Price Targets is held while more than one piece of sizing work is open, unless Kilian himself okays that publish.
Scratch folders; nothing real is read or written. python3 test_sizing_gate.py"""
import contextlib, io, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'routines')]
import sizing_gate as g, decision_proof as P, publish_check

T = tempfile.mkdtemp(); L = tempfile.mkdtemp(); g.HERE, g.LOGS = T, L
P.set_sources(msgs=f'{L}/kilian_messages.jsonl', cards=f'{L}/kilian_cards.jsonl')


def put(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w').write(json.dumps(d))


def rows(p, *R): open(f'{L}/{p}', 'a').write(''.join(json.dumps(r) + '\n' for r in R))


def cli(*a):
    o = io.StringIO()
    with contextlib.redirect_stdout(o): rc = g.main(list(a))
    return rc, o.getvalue()


D = '2026-12-24'
names = lambda **k: put(f'{T}/data/name_updates.json', dict(names={s: dict(status=v[0], update_date=v[1]) for s, v in k.items()}, history=[]))
n = 0


def listing(sessions, cursor=None, nxt=None, at='2026-12-24T20:00:00Z', **q):
    global n; n += 1
    rows('s.jsonl', dict(timestamp=at, message=dict(content=[dict(type='tool_use', id=f'u{n}', name='mcp__hearthbot__list_threads', input=dict(q, **({'cursor': cursor} if cursor else {})))])),
         dict(timestamp=at, message=dict(content=[dict(type='tool_result', tool_use_id=f'u{n}', content='Notice {x\n' + json.dumps(dict(sessions=sessions, next_cursor=nxt)))])))


wake = lambda at: rows('s.jsonl', dict(timestamp=at, message=dict(content='<wake reason="mention">')))
th = lambda i, **k: dict(dict(thread_id=f'cmsg_{i}', title=f'T{i}', state='working'), **k)

# nothing readable: held, never "nothing open"
v = g.verdict(D); assert v['held'] and 'could not be read' in v['why'], v
# rounds from the files: a set later than the finished round, and a pending name; a frozen name and an older set don't count
names(AAA=('done', '2026-12-01'), BBB=('done', '2026-12-10'), CCC=('done', '2026-12-10'), FFF=('done', '2026-01-01'))
put(f'{T}/data/driver_model_wait.json', dict(names=['FFF']))
for d, s in (('2026-12-08', 'AAA'), ('2026-12-10', 'BBB'), ('2026-12-01', 'CCC'), ('2026-12-09', 'FFF')): put(f'{T}/runs/{d}/{s}/supervisor.json', {})
assert list(g.rounds()) == ['round-AAA-2026-12-08'], g.rounds()
names(AAA=('done', '2026-12-01'), BBB=('pending', '2026-12-10'), CCC=('done', '2026-12-10')); assert list(g.rounds()) == ['round-AAA-2026-12-08', 'round-BBB-2026-12-10']
v = g.verdict(D); assert v['held'] and len(v['open']) == 2 and 'AAA' in g.refusal(D, v), v        # two pieces: held with no thread list needed
assert v['known']
assert cli('done', 'round-ZZZ-2026-12-08', 'x')[0] == 1 and cli('done', 'nothing', 'x')[0] == 1
cli('done', 'round-AAA-2026-12-08', 'replaced'); assert list(g.rounds()) == ['round-BBB-2026-12-10']     # dropped or replaced
put(f'{T}/runs/2026-12-12/AAA/supervisor.json', {}); assert 'round-AAA-2026-12-12' in g.rounds()        # a later one counts again
# one piece: the threads must have been read, in this turn and to the last page
names(AAA=('done', '2026-12-01'), BBB=('done', '2026-12-10'), CCC=('done', '2026-12-10'))
v = g.verdict(D); assert v['held'] and not v['known'] and 'list_threads' in v['why'] and g.refusal(D, v).startswith('NOT CHECKED YET'), v
wake('2026-12-24T19:00:00Z'); listing([th(1, resolved=True)], nxt='c2'); assert g.verdict(D)['held']   # a page is missing
listing([th(2, resolved=True)], cursor='c2'); v = g.verdict(D); assert not v['held'] and g.refusal(D, v) is None, v   # one piece, all threads ended
wake('2026-12-24T21:00:00Z'); assert g.verdict(D)['held']                                              # a new turn: read again
listing([th(1, resolved=True)], at='2026-12-24T21:01:00Z', state='working'); assert g.verdict(D)['held']   # one state only is not the list
listing([th(1, resolved=True), th(3)], at='2026-12-24T21:02:00Z'); v = g.verdict(D); assert v['held'] and 'T3' in v['why'], v   # nobody said what thread 3 does
cli('thread', 'cmsg_3', 'no', 'wording only'); assert not g.verdict(D)['held']
cli('thread', 'cmsg_3', 'yes', 'T sizing'); assert g.verdict(D)['held']
listing([th(3, resolved=True)], at='2026-12-24T21:03:00Z'); assert not g.verdict(D)['held']            # it ended
cli('add', 'found-1', 'a fault in BBB'); assert g.verdict(D)['held']
cli('done', 'found-1', 'fixed and live'); assert not g.verdict(D)['held']
# his okay
cli('add', 'found-2', 'a fault in CCC'); g.now = lambda: '2026-12-24T22:00:00Z'
rc, o = cli('ask', D); A = json.loads(o); assert rc == 0 and A['question'] == f'1. Publish Price Targets ({D}) with 2 pieces of sizing work open?' and len(A['tell_him']) == 2
card = lambda i, q, at: rows('kilian_cards.jsonl', dict(kind='card', id=i, question=q, labels=[g.YES, g.NO], at=at))
tap = lambda c, i, at, by='K': rows('kilian_cards.jsonl', dict(kind='tap', id=f't{c}{at}', decision_id=c, option_index=i, chosen_by=by, at=at))
msg = lambda i, b, at: rows('kilian_messages.jsonl', dict(id=i, body=b, at=at, author_id='K'))
msg('m0', 'publish it', '2026-12-24T21:30:00Z')
card('c0', A['question'], '2026-12-24T21:50:00Z'); tap('c0', 0, '2026-12-24T22:09:00Z'); assert g.verdict(D)['held']   # a card from before this list
card('c1', A['question'], '2026-12-24T22:05:00Z'); assert g.verdict(D)['held']                          # posted, not answered
tap('c1', 0, '2026-12-24T22:06:00Z', by='someone'); assert g.verdict(D)['held']                         # not his tap
tap('c1', 1, '2026-12-24T22:07:00Z'); assert g.verdict(D)['held']                                       # "Keep holding"
tap('c1', 0, '2026-12-24T22:08:00Z'); v = g.verdict(D); assert not v['held'] and v['okay'] == A['ask'], v
assert g.verdict('2026-12-25')['held'] and g.verdict('research AAA')['held']                            # another publish
cli('add', 'found-3', 'new since'); assert g.verdict(D)['held']; cli('done', 'found-3', 'x')            # work he was not shown
assert not g.verdict(D)['held']; g.used(D); assert g.verdict(D)['held']                                 # spent once the page is up
# by message
g.now = lambda: '2026-12-24T23:00:00Z'; A = json.loads(cli('ask', D)[1])
say = lambda i, w: cli('okay', A['ask'], i, w)
assert 'before this list' in say('m0', 'publish it')[1] and 'not a message' in say('mx', 'publish it')[1]
for i, b in enumerate(('don’t publish it', 'did you publish it?', 'yes', 'publish it after INTC is done', 'why publish it', 'do not publish to price targets early', "don't publish what you have, don't do the remaining yet", "publish it once INTC is in, don't do the rest", "don't do the remaining yet")):
    msg(f'n{i}', b, '2026-12-24T23:05:00Z'); rc, o = say(f'n{i}', b); assert rc == 1 and 'plain okay' in o, (b, o)
msg('m1', 'ok, publish it. thanks', '2026-12-24T23:06:00Z'); assert 'not his words' in say('m1', 'go ahead and publish')[1]
assert g.verdict(D)['held']; assert say('m1', 'publish it')[0] == 0; assert not g.verdict(D)['held']
g.used(D); assert g.verdict(D)['held']
g.now = lambda: '2026-12-24T23:10:00Z'; A = json.loads(cli('ask', D)[1]); w = "publish what you have now don't do the remaining yet"; msg('m2', w, '2026-12-24T23:11:00Z')
assert say('m2', w)[0] == 0 and not g.verdict(D)['held']; g.used(D); assert g.verdict(D)['held']   # the hold is on the other work
# the nightly's list: only the Price Targets publish is taken off it
import nightly
B = ['2 x', '4 publish report.html to Price Targets and archive.html to the archive page, and the dashboard (y)', '4h z']
t = list(B); h = nightly.hold_page(t, D); assert h and t[0] == B[0] and t[2] == B[2] and t[1].startswith('4 DO NOT publish') and t[1].endswith(': publish archive.html to the archive page, and the dashboard (y)'), t
t = ['4 publish report.html to Price Targets']; nightly.hold_page(t, D); assert t[0].endswith('goes on as usual')
cli('done', 'found-2', 'x'); listing([th(3, resolved=True)], at='2026-12-24T21:04:00Z'); t = list(B); assert nightly.hold_page(t, D) is None and t == B
cli('done', 'cmsg_3', 'x'); wake('2026-12-24T21:05:00Z'); t = list(B); assert nightly.hold_page(t, D) is None and t[1].startswith('4 first: NOT CHECKED YET') and 'Then publish report.html to Price Targets and archive.html' in t[1], t   # not looked at yet: the publish stays on the list
names(AAA=('done', '2026-12-01'), BBB=('pending', '2026-12-10'), CCC=('done', '2026-12-10'))
# live/nightly.sh: research and the cleared hold are held; so is a push, which sends today's sizing inputs
assert g.main(['route', 'research', 'AAA']) == 1 and g.main(['route', 'tape']) == 1
g.now = lambda: '2026-12-25T01:00:00Z'; A = json.loads(cli('ask', 'research AAA')[1]); card('c9', A['question'], '2026-12-25T01:01:00Z'); tap('c9', 0, '2026-12-25T01:02:00Z')
assert g.main(['route', 'research', 'AAA']) == 0 and g.main(['route', 'research', 'AAA']) == 0            # his okay stands until the push is up
assert g.main(['pushed', 'research', 'AAA']) == 0 and g.main(['route', 'research', 'AAA']) == 1           # and lets one through
publish_check.page_key = lambda p: f'{D}|g|None'; assert g.main(['route', 'push']) == 1
names(AAA=('done', '2026-12-12'), BBB=('done', '2026-12-10'), CCC=('done', '2026-12-10')); wake('2026-12-24T21:06:00Z'); listing([], at='2026-12-24T21:07:00Z')
assert g.main(['route', 'push']) == 0 and g.main(['route', 'research', 'AAA']) == 0                       # nothing open
print('test_sizing_gate: ok')
