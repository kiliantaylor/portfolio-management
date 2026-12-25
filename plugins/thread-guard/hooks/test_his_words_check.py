#!/usr/bin/env python3
"""Tests for his_words_check.py. The texts are real hand-offs and messages of 2026-12-21/22, except "x y" forms and short lead-ins."""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import json, os, re, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import his_words_check as H

T, C, M = 'mcp__hearthbot__message_thread', 'mcp__hearthbot__message_coordinator', 'mcp__memory__memory_append'
PEER = ('Dead peers: we score each target by comparing the stock\u2019s move with its peers\u2019 moves. Some peers had already been bought out or '
        'delisted before the forecast was made, and the old code counted them as stocks that didn\u2019t move. I now skip them. This only changes '
        'the scoring figures in the table I sent, not any price target.')
MSGS = {
    'cmsg_peer': f"<!-- reply 1 -->\n> {PEER}\n\nthat's not true except for lumentum and modine maybe, and there's still usable data from before their acquisition announcements\n",
    'cmsg_halt': '<!-- reply 1 -->\n> I\u2019ve stopped, because your \u201cstop it\u201d in the Credo thread triggered the rule that halts my work until you write again.\n\nholy shit we JUST WENT OVER THIS THERE IS NO STOPPING WORK\n',
    'cmsg_why': 'why did that happen stop it',
    'cmsg_new1': 'new thread', 'cmsg_new2': 'ok. new thread',
    'cmsg_cant1': "it can't happen again", 'cmsg_cant2': "you can't take 7 minutes",
}
INCIDENT = ('Finish this before you pause, and fix it for every place that uses peer prices, not only the scoring table.\nHe also said "there\'s still usable '
            'data from before their acquisition announcements", so Roku, AES and Arcosa should count for forecasts whose window ran before their '
            'announcements. Say in your answer to him what you did with that data.')


def ref(tool, text, msgs=MSGS, **kw):
    inp = dict(kw); inp['content' if tool in H.MEMORY else 'text'] = text
    return H.check(tool, inp, msgs=msgs)


class HisWords(unittest.TestCase):
    def test_incident_refused_and_shows_the_line(self):
        r, _ = ref(T, INCIDENT)
        self.assertIn('not any price target', r); self.assertIn('cmsg_peer', r)

    def test_incident_passes_attached(self):
        self.assertEqual(ref(T, INCIDENT, context_message_ids=['cmsg_peer']), (None, None))

    def test_incident_other_message_attached_refused(self):
        self.assertTrue(ref(T, INCIDENT, context_message_ids=['cmsg_why'])[0])

    def test_whole_line_passes_part_does_not(self):
        self.assertIsNone(ref(T, INCIDENT + f'\ncmsg_peer. He was replying to: "{PEER}"')[0])
        self.assertTrue(ref(T, INCIDENT + '\ncmsg_peer. He was replying to: "Dead peers: we score each target"')[0])

    def test_printed_way_through_works_for_every_reply(self):
        """Every line the refusal prints can be pasted back: one sentence, inner quotes, several sentences."""
        one = dict(MSGS, cmsg_one='> Borrowing this session\u2019s own sign-in for a script isn\u2019t something I\u2019ll do.\n\ndo it now please')
        for i, q in (('cmsg_halt', 'THERE IS NO STOPPING WORK'), ('cmsg_one', 'do it now please'), ('cmsg_peer', 'not true except for lumentum and modine maybe')):
            for tool in (T, M):
                t = f'Kilian: "{q}"'
                r = ref(tool, t, one)[0]
                line = next(l for l in r.split('\n') if i in l).split('. ', 1)[1]
                self.assertTrue(line.startswith('He was replying to: "'))
                for sep in ('\n', ' '):
                    self.assertIsNone(ref(tool, f'{t}{sep}({i}) {line}', one)[0], (i, sep))
        t = 'He wrote "why did that happen stop it" (cmsg_why). He was answering: "Should I ship it?"'
        self.assertIsNone(ref(M, t)[0])
        self.assertTrue(ref(M, t + ' He also said "do more".')[0])  # what follows is still read

    def test_quote_of_several_sentences(self):
        for t in ('He said "that is wrong. I want the data from before the deal."', 'Kilian: "No. 12 is wrong. - Do it again" and go.'):
            self.assertTrue(ref(T, t, msgs={})[0], t)
        self.assertIsNone(ref(T, 'He is away. The log says "it failed. Try again."', msgs={})[0])

    def test_layouts(self):
        for t in ('Kilian\'s words:\n"x y"', 'His words:\n- "x y"\n- "z w"', '**His words:**\n\n1. "x y"', 'He wrote "x\ny" today.', 'Kilian said "that is wrong.\nI want z"'):
            self.assertTrue(ref(T, t, msgs={})[0], t)
        self.assertIn('z w', ref(T, 'His words:\n- "x y"\n- "z w"', msgs={})[0])
        for t in ('He is away.\n- "Fix X" is done', 'Kilian has three open threads:\n- Fix X\n\nThe log says "x y"', 'A 12" wafer for Kilian.\nThe log says "x y"'):
            self.assertIsNone(ref(T, t, msgs={})[0], t)

    def test_words_he_replied_to_are_still_his_when_he_wrote_them(self):
        m = dict(cmsg_a='stop quoting me', cmsg_b='> stop quoting me\n\nagain')
        self.assertTrue(ref(T, 'He wrote "stop quoting me".', m)[0])

    def test_not_introduced_as_his(self):
        self.assertTrue(ref(T, '"THERE IS NO STOPPING WORK" is his instruction.')[0])

    def test_non_reply(self):
        t = 'He wrote "why did that happen stop it" about a mistake.'
        self.assertTrue(ref(C, t)[0])
        self.assertIsNone(ref(C, t, context_message_ids=['cmsg_why'])[0])
        self.assertIsNone(ref(C, t + ' (cmsg_why) He was answering: the Credo message that used his scoring remark.')[0])
        self.assertTrue(ref(C, t + ' He was answering: the Credo message.')[0])  # no id

    def test_presented_as_his_but_not_held(self):
        for t in ('Kilian (02:47Z): "x y"', 'Kilian\'s words: "x y"', 'his instruction: "x y"', 'Kilian: "x y"', 'He also said "x y", so go.',
                  'Kilian 12-21 "x y"', '- Kilian 12-21 on the peers: "x y"', 'a coarser rounding, which Kilian rejected ("x y").',
                  'He added "x y".', 'Per Kilian "x y".', '"x y" (Kilian 12-21)'):
            self.assertTrue(ref(T, t, msgs={})[0], t)
        self.assertIsNone(ref(T, 'He said "x y".', msgs={}, context_message_ids=['cmsg_unknown'])[0])

    def test_plain_mentions_pass(self):
        for t in ('Kilian is waiting in your thread.', 'Kilian has just asked for something more urgent and I\'m keeping to his thread limit.',
                  'Kilian answered all three "On my own" items in "Fix the nine choices you flagged".', 'own choices go in his "On my own" list',
                  'On Dec 16 he was told: "The AI check that screened my messages is now turned off for every thread."',
                  'made-up cutoffs and untried "can\'t" claims go to him', 'The nightly step failed on "spread".'):
            self.assertIsNone(ref(T, t)[0], t)

    def test_repeated_words(self):
        t = 'He asked for a "new thread".'
        r, _ = ref(T, t); self.assertIn('cmsg_new1', r); self.assertIn('cmsg_new2', r)
        self.assertIsNone(ref(T, t, context_message_ids=['cmsg_new2'])[0])
        self.assertTrue(ref(T, 'He wrote "can\'t".')[0])

    def test_unquoted_credit_is_a_note(self):
        r, n = ref(T, 'Kilian has said not to over-process this kind of side detail.')
        self.assertIsNone(r); self.assertIn('carries none of his words', n)

    def test_memory_only_new_text(self):
        line = '- Kilian: "there\'s still usable data from before their acquisition announcements"'
        self.assertTrue(ref(M, line)[0])
        i = dict(path='/channel_private/x.md', old_str=line, new_str=line + '\n- done')
        self.assertIsNone(H.check('mcp__memory__memory_str_replace', i, msgs=MSGS)[0])
        i['old_str'] = '- a'
        self.assertTrue(H.check('mcp__memory__memory_str_replace', i, msgs=MSGS)[0])

    def test_other_tools_not_checked(self):
        self.assertEqual(H.check('mcp__hearthbot__post_message', {'text': 'You said "why did that happen stop it"'}, msgs=MSGS), (None, None))

    def test_message_known_only_from_the_wake(self):
        wake = '<message trigger="true" from="human" trust="principal" author="Kilian" id="cmsg_peer">' + MSGS['cmsg_peer'] + '</message>'
        entry = [e['hooks'][0]['command'] for e in self.entries()][0]
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, 's.jsonl')
            with open(log, 'w') as f: f.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': wake}}) + '\n')
            env = dict(os.environ, THREAD_GUARD_LOG_DIR=d, HIS_WORDS_COPY=os.path.join(d, 'none.json'), KILIAN_LOG=os.path.join(d, 'k.jsonl'),
                       CLAUDE_PLUGIN_ROOT=os.path.dirname(HERE))
            ev = dict(hook_event_name='PreToolUse', session_id='s', tool_name=T, tool_input={'text': INCIDENT}, transcript_path=log)
            p = subprocess.run(entry, shell=True, input=json.dumps(ev), capture_output=True, text=True, env=env)  # as registered: the refusal stays one
        self.assertEqual(p.stderr, '')
        o = json.loads(p.stdout)['hookSpecificOutput']
        self.assertEqual(o['permissionDecision'], 'deny'); self.assertIn('not any price target', o['permissionDecisionReason'])

    def test_a_threads_title_is_no_quote_of_him(self):
        """2026-12-22: "On Kilian's question here ...: "Speed up slow work" now has this run" was refused as a quote in no message of his."""
        d = tempfile.mkdtemp(); p = os.path.join(d, 's.jsonl')
        ls = json.dumps({'sessions': [{'thread_id': 'cmsg_a', 'title': 'Speed up slow work'}]})
        def row(name, i): return json.dumps({'message': {'content': [{'type': 'tool_use', 'id': i, 'name': name, 'input': {}}]}}) + '\n' + \
            json.dumps({'message': {'content': [{'type': 'tool_result', 'tool_use_id': i, 'content': ls}]}}) + '\n'
        open(p, 'w').write(row('mcp__hearthbot__list_threads', 't1'))
        r = lambda t, path=p: H.check(T, {'text': t}, path, MSGS)[0]
        for t in ('On Kilian\'s question about the hours: the thread "Speed up slow work" now has this run.', 'His hours question (thread "Speed up slow work") has this run.',
                  'On his question: "Speed up slow work" (cmsg_01HdhA) now has this run.', 'For Kilian (see "Speed up slow work" thread): this run is next.'):
            self.assertIsNone(r(t), t)
        for t in ('Kilian said "Speed up slow work" today.', 'His ask: "Speed up slow work".', 'His ask: "Speed up slow work" and do it today.', 'Kilian wants: "Speed up slow work" on every card.',
                  'Kilian said in chat: "Speed up slow work".', 'On his question: "Speed up all slow work" (cmsg_01HdhA) now has this run.'):
            self.assertTrue(r(t), t)
        self.assertIn('the thread "speed up slow work"', r('His ask: "Speed up slow work".'))
        open(p, 'w').write(row('Bash', 't2')); self.assertTrue(r('On his question: "Speed up slow work" (cmsg_01HdhA) now has this run.'), 'only a server listing counts')

    def test_a_real_quote_that_is_a_title_is_still_his(self):
        self.assertTrue(H.find(T, {'text': 'Kilian (thread "new thread idea"): "it can\'t happen again"'}, MSGS, {"it can't happen again"})[0])

    def test_the_line_he_answered_in_other_words(self):
        """2026-12-22: 'He was answering my line: "The stop check misread one bare "stop it" ..."' was refused as an invented quote."""
        line = 'The stop check misread one bare \u201cstop it\u201d in testing, so a halt now needs two separate readers to agree.'
        ms = dict(MSGS, cmsg_two=f'> {line}\n\nno. be more efficient')
        r = lambda t, **k: ref(T, t, ms, **k)[0]
        self.assertIsNone(r(f'Kilian rejected it. He was answering my line: "{line}" His answer: "no. be more efficient"', context_message_ids=['cmsg_two']))
        self.assertIsNone(r(f'He was replying to the thread\'s report that "{line}"', context_message_ids=['cmsg_two']))
        for t in (f'His words: "{line}"', f'Kilian said "{line}"', 'He was answering my card when he said "use half".', 'He was replying to the sizing post and wrote "drop the name".',
                  f'He was replying to the sizing post and wrote "{line}"', 'He was answering my line and said "no. be more efficient".', 'He was answering my line: "The stop check misread every bare word".'):
            self.assertTrue(r(t), t)

    def test_an_order_in_claudes_words_is_not_saved(self):
        """2026-12-24: a session saved and followed its own narrower version of his order on reviews."""
        ms = dict(MSGS, cmsg_rev='if you have already verified tests pass and that the code does what i asked then you\'re good no code review necessary')
        self.assertIn("IN CLAUDE'S WORDS", ref(M, 'Kilian said he wants no code review when he says so.', ms)[0])
        full = f'Kilian said "{ms["cmsg_rev"]}" (cmsg_rev). He was answering: the block on the Intel fix.'
        self.assertIsNone(ref(M, full, ms)[0])
        self.assertTrue(ref(M, full + '\nHe wants no more tests either.', ms)[0])
        for t in ('Start nothing until Kilian says so.', 'Kilian picked option 2 on the card.', 'The review takes 20 minutes.'): self.assertIsNone(ref(M, t, ms)[0], t)
        self.assertIsNone(ref(T, 'Kilian wants the fix today.', ms)[0])
        rules = {'file_path': '/mnt/project-files/valuation/RULES.md', 'old_string': '66. x'}
        self.assertTrue(H.check('Edit', dict(rules, new_string='66. Kilian wants a review of every build.'))[0])
        self.assertIsNone(H.check('Edit', dict(rules, new_string='66. Kilian said "no code review necessary".'))[0])
        self.assertIsNone(H.check('Edit', dict(rules, file_path='/tmp/x.py', new_string='# Kilian wants a review'))[0])

    def entries(self):
        with open(os.path.join(HERE, 'checks.json')) as f: h = json.load(f)['hooks']['PreToolUse']
        return [e for e in h if 'his_words_check' in e['hooks'][0]['command']]

    def test_registered(self):
        m = [e['matcher'] for e in self.entries()]
        self.assertEqual(len(m), 1)
        for t in (T, C, 'mcp__hearthbot__start_thread', 'mcp__claude-code-remote__create_trigger', M, 'mcp__memory__memory_write'):
            self.assertTrue(re.fullmatch(m[0], t), t)


if __name__ == '__main__': unittest.main()
