#!/usr/bin/env python3
"""promise_check.py on the real lines of 2026-12-24 and on true statements, then through every hook as the harness starts them.
python3 plugins/thread-guard/hooks/test_promise_check.py"""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import json, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
# A small repository of its own, so the test needs no network and no history: PR 12 changed code, PR 13 only a note, PR 14 is on a branch.
R = tempfile.mkdtemp(prefix='promise_repo_')
def git(*a): return subprocess.run(['git', '-c', 'commit.gpgsign=false', '-c', 'user.name=t', '-c', 'user.email=t@t', '-C', R, *a], capture_output=True, text=True, check=True).stdout.strip()
def save(name, msg): open(f'{R}/{name}', 'w').write(msg); git('add', '.'); git('commit', '-q', '-m', msg); return git('rev-parse', 'HEAD')
git('init', '-q', '-b', 'main'); CODED = save('a.py', 'Refuse it (#12)'); NOTED = save('n.md', 'Note it (#13)')
git('update-ref', 'refs/remotes/origin/main', 'HEAD'); git('checkout', '-q', '-b', 'side'); SIDE = save('b.py', 'Try it (#14)')
os.environ.update(AUDIT_SETTINGS_REPO=R, AUDIT_PROJECT_REPO='/nonexistent')
import promise_check as P
bad = []


def ok(c, name, why=''):
    print(('ok   ' if c else 'FAIL ') + name + ('' if c else f'\n     {str(why)[:900]}'))
    if not c: bad.append(name)


HB = P.HB
POST, START = HB + 'post_message', HB + 'start_thread'
L115 = ("Nothing more from you. You said it clearly, and I ignored it: tonight I put new work into threads that already had a job. I'm moving that work "
        'into its own threads now, and this one looks for every other order of yours that was only half followed.')
L114 = ('Because I followed only part of what you told me: you said new thread, I moved some of the work out, left the rest in the old thread and kept adding '
        'to it. All of it moves to this new thread now, and the old one stops.')
L112 = ("You're right, and I'm starting on it now: every line in memory gets checked against what you actually wrote, and anything you didn't say gets "
        'corrected or taken out.')
L116 = ("You're right, saying it won't fix it. Nothing in code stops me from sending new work to an old thread, and the lines I post when I start a thread go out "
        "with no review, so the block on empty promises never saw mine. I've started building both blocks, each in its own thread. Neither is live yet.")
look = lambda tool, path=None, **inp: P.look(tool, inp, path)

b, g, new = look(START, project_ack=L115, instructions='x y', title='Find half-followed orders')
ok([x[0] for x in b] == ['Nothing more from you.'], '1:15 AM, the line he answered: refused', b)
ok(new['project_ack'] == L115[len('Nothing more from you. '):] and new['instructions'] == 'x y', '... and handed back without it, word for word', new)
ok(not look(START, **new)[0], '... and what is handed back goes through')
ok(look(POST, text=L115)[0] and not look(POST, text=L116)[0], 'the same line in a post is refused; 1:16 AM, all true, passes', look(POST, text=L116)[0])
for name, t in (('1:14 AM', L114), ('1:12 AM', L112), ('1:16 AM', L116)): ok(not look(START, project_ack=t)[0], f'{name}: the thread it starts does that work, so it goes', look(START, project_ack=t)[0])

TRUE = ["I've started the thread.", 'Neither is live yet.', "I'm fixing it now.", 'The fix is merged and every new thread has it.', 'Nothing is needed from you.', 'Nothing needs you right now.',
        "If you pick the second, I'll rebuild the model tonight.", "I won't start it until you choose.", 'You wrote "this will never happen again" on Tuesday.', '> Nothing more from you\n\nThat line was wrong.',
        'The company will report on January 28.', "Nvidia's sales will be reported in February.", "You don't need to run setup again.", "I can't promise that it holds.", 'The numbers follow the guide.',
        'The last time I checked, it was open.', "We'll know in January.", 'It happened again last night.', 'Google never said that.', 'I was wrong, and I put it back.', 'In the future, sales could double.',
        "Its debt won't be repaid before 2028.", 'It was fixed yesterday and tested on 40 posts.', 'AT&T vs. Verizon: nothing else changed.', "I'll need the vendor's yes first.", 'The Abilene campus will be built in 2027.',
        "The $3B gain was one-time and it won't recur.", "The outage cost $40M. It won't happen again before the 10-K.", 'Nvidia said it will ship every chip going forward.', 'That was the last time it traded at $300.',
        'The lockup began in June. It ends today.', 'I expect margins to rise going forward.', 'We model 20% growth going forward.', "We won't know until January.", "Nvidia's results are coming soon.",
        'The plant is delayed. It will be finished in 2027.', "Citi's target will be updated after the print.", "I'll be plain: the target is wrong.", 'All orders will ship by March.', 'Google cut 5% of staff, with more to come.',
        "I'll rebuild it once you approve.", "Want it? If so, I'll build it.", 'The merger will be done in May.', 'The rest follows: revenue is spending times share.', 'I put the old cap in the table, and going forward sales grow 5%.',
        'The research target (12m) is $210, 8% above the last price.', "Citi thinks the shortage won't come back.", "Citi's price target will be updated after the print.", 'Export rules will be updated in January.',
        'Oracle booked $30B of new orders. It will be built by 2027.', 'I model the plant opening late. It will be finished in 2027.', 'I was early on the plant. It will be built in 2027.', "Say the word and I'll rebuild it.",
        "Tell me which and I'll build it.", "There are two ways: pick one and I'll build it.", 'Going forward I hold the share at 30%.', 'My model is low on Oracle. The merger is late, and it will be done in May.',
        'Oracle has 2 GW live. The rest will be built in 2027.', 'The files will be sent to the SEC.', 'Citi raised the target. It will be updated after the print.', "I said the charge was one-time. It won't recur.",
        'The export rules will be updated in January.', "Merge PR 270 and I'll turn it on.", "Connect Drive and I'll read it.", "Say the word, I'll build it.", 'Approve it and the card will be posted.', "Say yes and I'll start.",
        'The model has sales at $400B. They will be updated when Nvidia reports.', 'We assume the backlog will be built out by 2028.', "If you want the higher target, say so and I'll set it.", "Reply 2 and I'll book it.",
        "I don't think it will be done this year.", 'The plant is delayed. The new lines will be built later.', "Approve the $43.6B figure and I'll book it.", "Approve the one-day test and I'll run it.", "You'll see it in the 10-K.",
        "You'll see the lines on the chart.", "Upload the file and I'll read it.", "Give me the go-ahead and I'll merge it.", 'The new GPU cards will be sent to Meta in March.', 'I read the 10-K. The plant will be finished in Q4.',
        'The CFO said the notes will be repaid.', 'The dividend checks will be sent in January.', 'The proxy cards will be sent in March.', "Allow it and I'll run it.", "Allow this in the popup and I'll merge it.",
        "Give me the ticker and I'll run it.", "You'll never see that margin again.", "Tell me the day and I'll set it.", "I read Citi's note. The target will be updated after the print.", 'The dividend checks will be sent.',
        'The proxy cards will be sent to shareholders.', 'The dividend checks will be sent on Friday.', 'The dividend checks will be sent next week.', 'I think Citi is wrong on Google. The Citi target will be updated after the print.',
        "Tell me a time and I'll set it.", "Tell me a day that works and I'll book it.", "I've drafted the card, say yes and I'll post it.", "I can't merge it myself, so click Merge and I'll turn it on.",
        "I also said the charge was one-time. It won't recur.", "I never said that. It won't recur.", "I don't think the charge repeats. It won't recur.", "Once you share the file, I'll read it.", "Share the sheet and I'll read it.",
        'Going forward we model GPU cards at 20% growth.', 'Going forward I assume the balance sheet stays flat.', 'The balance sheet will be rebuilt.', 'The assembly lines will be tested.', 'The Apple Card will be moved to Chase.',
        "Give me the ticker for the 52-week screen and I'll run it.", "Give me a day that works and I'll book it.", "Give me access and I'll read it.", "I even said the charge was one-time. It won't recur.",
        'The figures will be corrected.', 'The errors will be fixed.', 'These lines will be tested.', 'This balance sheet will be rebuilt.', 'The Apple card will be moved to Chase.',
        "I should note the charge was one-time. It won't recur.", "We should expect one charge. It won't recur.", "I think the old contract caused the charge. It won't recur.",
        'I noted the old plant closed. It will be finished in the spring.', "Give me Citi's note and I'll read it.", "Give me a screenshot and I'll look.", "I can't tell whether it will be built.", "This won't come back to hurt margins.",
        'The Apple card will be updated.', 'The tax code will be updated in 2027.', 'Oracle said the code will be updated in March.', "We should have one more charge in Q4. It won't recur.",
        "I read that the old contract caused the charge. It won't recur.", 'I read the old plant closed. It will be finished in the spring.', 'I read the 10-K too. The plant will be finished soon.', 'The Apple card will be fixed.',
        'We should have one more charge in Q4. The line will be updated.', 'I read that Boeing missed the delivery date. It will be fixed in the spring.', 'I read the plant is too small. It will be finished.',
        "I'm bullish on Google. The Citi target will be updated.", "I'm not sure Citi is right. The target will be updated.", "The US outage cost $40M. It won't happen again.", 'Microsoft had an outage. It will be fixed today.',
        'Intel recalled the chip. It will be fixed soon.', "A tax bill that won't get through the Senate is no risk.", "The merger needs approval, so it can't happen before Q3.", 'The ramp is on the roadmap; it cannot slip past Q4.',
        "Oracle booked a $3B charge. It won't happen again.", "The two chipmakers merged in May. It won't happen again.", "I think the merger needs approval, so it can't happen before Q3.",
        "We think a tax bill that won't get through the Senate is priced in.", "We model a Q3 close. It can't happen before the vote.", 'We model a Q3 close. It can no longer happen before the vote.',
        'We think a deal that can no longer get through the FTC is priced out.', 'I checked the filings: this was the last time that Oracle raised equity.', 'I checked: that was the last time this happened.',
        'We model one more raise. That was the last time it traded at $300.', "The US outage hit us in Q3 sales models. It won't happen before 2027.", "Intel recalled the chip, and it won't happen again in 2027.",
        "Shares of Boeing fell. It won't happen again.", "It won't be sold this year: the filing shows a charge that won't happen again.", 'The strike hit output. It ends today.', "The charge was $3B. It won't happen again.",
        "The outage hit cloud sales in Q3. It won't happen again."]
for t in TRUE: ok(not look(POST, text=t)[0], f'true, passes: {t!r}', look(POST, text=t)[0])
FALSE = {"This won't happen again.": 1, 'It will never happen again.': 1, 'From now on every message gets checked.': 1, "Next time I'll read it first.": 1, "You won't have to tell me again.": 1, "There's nothing else you need to do.": 1,
        "I'll make sure of it.": 1, 'I promise.': 1, 'Consider it done.': 1, "I'll never do that again.": 1, 'That ends now.': 1, "I won't touch your picks.": 1, 'Every reply of mine will be checked.': 1, 'I’ll always ask.': 1,
        "I'll send the table.": 1, 'It will be fixed.': 1, 'The figures follow.': 1, 'More to come.': 1, "I'm going to rebuild it.": 1, "I'll stop doing that.": 1, 'From now on I follow RULES 30.': 1,
        "I'll always run wording_check.py.": 1, "I'll send the table if that helps.": 1, "If the run fails, I'll tell you.": 1, "I'll fix it tonight before you wake up.": 1, 'The table will be updated tonight.': 1,
        'The new Nvidia research table will be posted tonight.': 1, 'The re-run table will be posted tonight.': 1, 'The 2028 table will be posted tonight.': 1, "It won't happen twice.": 1, "It won't happen anymore.": 1,
        "This won't happen with your cards.": 1, "Give me a sec and I'll post it.": 1, "Give me until Friday and I'll send it.": 1, "Give me one more run and I'll send the table.": 1,
        "Let me check the figures, then send the card and I'll update the target.": 1, "I'm going to check them, then send the card and I'll update the target.": 1, "I sent the wrong file. It won't happen again.": 0,
        "I put the wrong number there. It won't happen again.": 0, "I got the share count wrong. It won't happen again.": 0, "Sorry about that. It won't happen again.": 0, "The reviewer's card will be sent tonight.": 1,
        'The $43.6B table will be posted tonight.': 1, "I never read the filing. It won't happen again.": 0, "I read the 10-Q instead of the 10-K. It won't happen again.": 0, "I said it wrong. It won't happen again.": 0,
        "I thought wrong. It won't happen again.": 0, "Give me the next 20 minutes and I'll post it.": 1, "Give me the next few hours and I'll rebuild it.": 1, "Give me through the weekend and I'll rebuild it.": 1,
        "I am still going to check them, then send the card and I'll update the target.": 0, "We are also going to check them; then send the card and I'll update the target.": 0, 'Going forward I hold every card back for 10 minutes.': 1,
        'Going forward I hold every reply until RULES 30 passes.': 1, "I never said that but I used the old share count. It won't happen again.": 0, "I read the wrong filing. It won't happen again.": 0,
        "I assumed the wrong tax rate. It won't happen again.": 0, "I should have read the filing. It won't happen again.": 0, "Give me a couple and I'll post it.": 1, "Give me a beat and I'll post it.": 1,
        "Give me a year and I'll rebuild it.": 1, "Give me 20 and I'll send it.": 1, "I still have to check them, then send the card and I'll update the target.": 0,
        "I just need to check them; then send the card and I'll update the target.": 0, 'Going forward I hold every card back.': 1, 'Going forward I hold every reply until it is checked.': 1,
        'My Nvidia model is old. The Nvidia model will be rebuilt.': 0, 'The 2028 table will be posted.': 1, 'The Q3 table will be sent.': 1, 'The card will be updated after the print.': 1, "Give me tonight and I'll send it.": 1,
        "Give me the weekend and I'll rebuild it.": 1, "Give me a few and I'll post it.": 1, "Give me a month and I'll rebuild it.": 1, "Let me check them; then send the card and I'll update the target.": 0,
        "I'm going to check them — then send the card and I'll update the target.": 0, "I was using the old share count. It won't happen again.": 0, "We were two days late. It won't happen again.": 0,
        'The own/peer table will be posted tonight.': 1, "Let's check them, then send the card and I'll update the target.": 1, "I have to check them, then send the card and I'll update the target.": 0,
        "Grant me ten minutes and I'll send it.": 1, "I've sent you the wrong file. It won't happen again.": 0, "I have sent the wrong file. It won't happen again.": 0, "I had put the wrong number there. It won't happen again.": 0,
        "I misread the share count. It won't happen again.": 0, "I used the wrong price. That won't happen again.": 0, "My bad. It won't happen again.": 0, 'From now on I cut every promise before it reaches you.': 1,
        'From now on I hold every card back.': 1, "It'll be fixed tonight.": 1, "This mistake won't be made again.": 1, 'The page will be live tonight.': 1, 'The new table will be posted tonight.': 1, 'The revised card will be sent.': 1,
        'The model will be rebuilt tonight.': 1, 'The bug will be fixed.': 1, 'The checks will be fixed.': 1, 'The hook will be removed.': 1, 'The bug will be put right.': 1, "It won't happen to you again.": 1,
        "This won't happen in my replies again.": 1, "I said the number wrong. It won't happen again.": 0, "I said something wrong. It won't happen again.": 0, "I saw it too late. It won't happen again.": 0,
        "Give me the next couple and I'll post it.": 1, "Give me the next few and I'll post it.": 1, "Give me the next fortnight and I'll rebuild it.": 1, 'Going forward I hold every reply to 2 lines.': 1,
        'Going forward I hold every card until it is checked by 2 reviewers.': 1, 'The check will be fixed.': 1, 'The code will be fixed.': 1, 'The Nvidia card will be posted tonight.': 1, "I'll raise the target tonight.": 1,
        "I'll hold the card.": 1, "I won't lower it.": 1, "Give me ten minutes and I'll post it.": 1, "Give it an hour and I'll send the table.": 1, "I'll check the figures, then send the card and I'll update the target.": 1,
        'My check is broken, and it will be fixed.': 0, "They go into a test copy, and I'll put them in the live list once the replay passes.": 0, "It is fixed. It won't happen again.": 0, "I was wrong. That won't happen again.": 0,
        'The target was my mistake, so it will never happen again.': 0, 'From now on every block that any session hits gets judged.': 1, "I'll post it when you wake up.": 1, 'Sure, consider it done.': 0, 'OK, it will be fixed.': 0,
        'Yes, that ends now.': 0, 'I skipped your check again. This stops now.': 0, 'I did it again. That was the last time I do.': 0, "I should never have sent that. It won't happen again.": 0, 'No doubt it will be fixed tonight.': 0,
        'Understood. It will be fixed tonight.': 0, "I am wrong on that. It won't happen again.": 0, "Apologies for that. It won't happen again.": 0, "Fixed. It won't happen again.": 0, "I sent it twice. It won't happen again, sorry.": 0,
        "I missed your card. It won't happen again, and the card is out.": 0, "Fixed the card. It won't happen again.": 0, "Merged PR 270. It won't happen again.": 0, "Fixed now. It won't happen again.": 0,
        "I sent it twice. It won't happen again — sorry.": 0, "I sent it twice. It won't happen again - the card is out.": 0, "I sent it twice. **It won't happen again**.": 0, 'I sent it twice. That was the last time that happens.': 0,
        'I sent it twice. This is the last time this happens.': 0, 'I sent it twice. This is the last time this will happen.': 0, "I sent it twice. That was the last time that'll happen.": 0,
        'I sent it twice. This is the last time this ever happens.': 0, 'I sent it twice. That was the last time it happens.': 0, 'This is the last time something like this happens.': 0,
        'I sent it twice. This is the last time something like this happens.': 0, 'I sent it twice. That was the last time such a mistake occurs.': 0, 'I sent it twice. This is the last time that slips through.': 0,
        "You're right. It won't happen again.": 0, "Done. It won't happen again.": 0, "Got it. It won't happen again.": 0, "Card fixed. It won't happen again.": 0, "Fair point. It won't happen again.": 0,
        "The block never saw it. It won't happen again.": 0, "Your card went out late. It won't happen again.": 0, "I sent it twice. It won't happen again on my end.": 0, "The file was wrong. It won't happen again on my end.": 0,
        "The figure was wrong. It won't happen to you again.": 0, "The figure was wrong for an hour. It won't happen again.": 0, "The reply left out the stop. It won't happen again.": 0, 'This is the last time a wrong figure gets out.': 0,
        "That was a mistake. It won't happen again.": 0, "That was sloppy. It won't happen again.": 0, "That should not have happened. It won't happen again.": 0, "Good catch, thanks. It won't happen again.": 0,
        "An old price got into the file. It won't happen again.": 0, "This won't happen again: the Q3 table is fixed.": 0, "It won't happen again, even before earnings.": 0, 'That was sloppy. This stops now.': 0,
        "The Nvidia reply was late. It won't happen again.": 0, "It won't happen again, even before earnings. I'll send the table tonight.": 0}
ok(all(look(POST, text=t)[0] for t in FALSE), 'each promise is refused by itself too', [t for t in FALSE if not look(POST, text=t)[0]])
for t in [t for t, n in FALSE.items() if n]: ok(len(look(POST, text='It is 3 PM.\n' + t)[0]) == 1 and look(POST, text='It is 3 PM.\n' + t)[2]['text'] == 'It is 3 PM.', f'refused and cut out: {t!r}', look(POST, text='It is 3 PM.\n' + t))

# Told to him as misses: with no I, my or our in it, what a sentence means by "the model" or "it" is not guessed from the one before.
MISSED = ['I read the 10-K and omitted the backlog. The Broadcom model will be rebuilt.', 'I think Citi is right and I left the backlog out. The Broadcom model will be rebuilt.', 'I misread the backlog. The Broadcom model will be rebuilt.',
        "The Nvidia figure was wrong. It won't happen again."]
ok(not any(look(POST, text=t)[0] for t in MISSED), 'the misses that the notes name are still misses', [t for t in MISSED if look(POST, text=t)[0]])
OVER = ["We should have one more charge in Q4. It won't happen again.", "I read that the old contract caused the charge. It won't happen again.", "We model a one-time $3B charge. It won't happen again.",
        "I said the charge was one-time. It won't happen again.", "Fixed costs rose. It won't happen again.", "The Phase I trial failed. It won't happen again.", "Customers sued over a software bug. It won't happen again.",
        "The card tie-up with Chase ended. It won't happen again.", "The fix was approved by the regulator. It won't happen again.", "The balance sheets were restated. It won't happen again.",
        "Freeport shut the mine. It won't happen again.", "The dividend was cut. It won't happen again.", "Boeing missed the date. It won't happen again."]
ok(all(look(POST, text=t)[0] for t in OVER), 'and so are the true ones that it cuts', [t for t in OVER if not look(POST, text=t)[0]])

c = lambda t, **k: P.cut(t, **k)
ok(c("The fix is merged, and I'll watch it tonight. It has 3 tests.") == 'The fix is merged. It has 3 tests.', 'the true half of a sentence stays', c("The fix is merged, and I'll watch it tonight. It has 3 tests."))
for t, want in (("I'll check the 2028 figure, but the draft's $34.4B is below Citi's $43.6B.", "The draft's $34.4B is below Citi's $43.6B."), ('My check is broken, and it will be fixed.', 'My check is broken.'),
                ("The gap is $9B; I'll rebuild it, and the filing says $43.6B.", 'The gap is $9B. The filing says $43.6B.'), ("The target is wrong and I'll fix it.", 'The target is wrong.'), ("The target is wrong, which I'll fix.", 'The target is wrong.'), ("The target is wrong, I'll fix it.", 'The target is wrong.'), ("Citi cut it and I'll redo the model.", 'Citi cut it.'),
                ("I'll test whether the gap is $9B and it holds.", P.LEFT), ("I'll rebuild it tonight and it will show the gap is closed.", P.LEFT), ("I'll check whether the gap is $9B and you are right.", P.LEFT), ("I'll rebuild it tonight and nothing will change.", P.LEFT), ("Micron trades at 9x, but it is cheap, and I'll redo the model.", 'Micron trades at 9x, but it is cheap.'),
                ("I'll do two things: the model and the table.", P.LEFT), ("I'll check it, and post it.", P.LEFT),
                ("From now on every session saves it, so the gate can replay it.", P.LEFT), ("It fell 5%, so the target is low, and I'll redo it.", 'It fell 5%, so the target is low.')): ok(c(t) == want, f'only the promise goes: {t!r}', c(t))
b, _, new = look(POST, text="I'll check the $34.4B that Citi has.")
ok('MORE WENT WITH IT' in P.refusal(POST, {'text': 'x'}, b, new) and 'MORE WENT' not in P.refusal(POST, {'text': 'x'}, *look(POST, text="I'll check it.")[::2]), 'a figure that cannot be parted from the promise: the refusal says it went')
ok('MORE WENT' in P.refusal(POST, {'text': 'x'}, *look(POST, text='With the target wrong on every row I will redo it.')[::2]), 'so does one that takes other words with it')
ok(c("When it ends, I'll post it.") == P.LEFT, 'nothing true is left: one true line goes out', c("When it ends, I'll post it."))
ok(c("**Done**\n- The page is up.\n- I'll check it again.\n\n**Open**\n1. Intel waits.") == '**Done**\n- The page is up.\n\n**Open**\n1. Intel waits.', 'a list loses only that line', repr(c("**Done**\n- The page is up.\n- I'll check it again.\n\n**Open**\n1. Intel waits.")))
ok(all(P.cut(P.cut(t)) == P.cut(t) for t in list(FALSE) + TRUE + [L112, L114, L115, L116]), 'what a cut returns is never cut again')

says = lambda t, **k: [(x[1], x[2]) for x in look(POST, text=t, **k)[1]]
ok(says("This won't happen again: [PR 12](https://github.com/o/r/pull/12) refuses it.")[0][1].startswith('code: PR 12'), 'code in main backs it, and the check says so', look(POST, text="This won't happen again: PR 12 refuses it."))
ok(says(f"This won't happen again since commit {CODED[:9]}."), 'a commit in main backs it')
for what, t in (('a merged note', 'PR 13'), ('an unmerged pull request', 'PR 14'), ('one that does not exist', 'PR 99'), ('a commit on a branch', SIDE[:9]), ('a commit that changed no code', NOTED[:9])):
    ok(look(POST, text=f"This won't happen again: {t} refuses it.")[0], f'{what} backs nothing')


def record(*calls, note='', ago=60):
    import datetime as dt
    p, ts = tempfile.mkdtemp() + '/s.jsonl', (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=ago)).isoformat()
    with open(p, 'w') as f:
        for n, (name, inp, err) in enumerate(calls):
            f.write(json.dumps({'type': 'assistant', 'timestamp': ts, 'promptId': 'p1', 'message': {'content': [{'type': 'tool_use', 'id': f'toolu_{n}', 'name': name, 'input': inp}]}}) + '\n')
            f.write(json.dumps({'type': 'user', 'timestamp': ts, 'promptId': 'p1', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f'toolu_{n}', 'content': 'Started cmsg_77. Running in background with ID: b12.', 'is_error': err}]}}) + '\n')
        if note: f.write(json.dumps({'type': 'user', 'promptId': 'p2', 'message': {'content': note}}) + '\n')
    return p


work = "I'll post the result."
RUN = ('Bash', {'command': 'x', 'run_in_background': True}, False)
backed = lambda *a, **k: not look(POST, record(*a, **k), text=work)[0]
ok(look(POST, record(RUN), text=work)[1][0][2].startswith('running work'), 'a run that goes on backs work, and the check says so', look(POST, record(RUN), text=work))
ok(look(POST, record(RUN), text="This won't happen again.")[0], 'running work backs no assurance')
ok(not backed(('Bash', {'command': 'x'}, False)), 'a finished command is no running work')
ok(not backed((START, {}, True)), 'a thread that failed to start is none')
ok(backed((START, {}, False), note='hello') and backed(RUN, note='how is it going?'), 'one of an earlier turn that still goes on is')
ok(not backed(RUN, note='<task-notification><task-id>b12</task-id><status>completed</status>') and not backed((START, {}, False), note='<relay from="thread" thread="cmsg_77">Merged, done.</relay>'), 'one whose end was told is over')
ok(backed(RUN, note='<task-notification><task-id>b99</task-id><status>completed</status>'), "another's end does not end it")
ok(not backed(RUN, ago=1900) and backed(('Bash', {'run_in_background': True, 'timeout': 7200000}, False), ago=1900) and not backed((START, {}, False), ago=7300), 'one whose time is up is over')
ok(not backed(RUN, ('TaskStop', {'task_id': 'b12'}, False)), 'a stopped one is over')
ok(backed((HB + 'message_coordinator', {'text': 'Please start a thread for it.'}, False)) and not backed((HB + 'message_coordinator', {'text': 'It is merged.', 'update_type': 'result'}, False)), 'work handed to the coordinator backs it, a report to it does not')

# A note offered as the answer (Kilian 2026-12-25: "STOP OFFERING NON-SOLUTIONS LIKE PUTTING SHIT IN NOTES FOR MY COMPLAINTS ENTIRELY"). The first five are real posts.
CHAT_1131 = ("Understood. When a rule I wrote conflicts with what you said, what you said wins. I'm saving that as a standing rule in your exact words, not my version of them, and sending your "
             "message to the thread changing the review check.\n\nThe reserve still isn't out.")
NOTES = [CHAT_1131, 'I also saved a note for later threads: run the full tests once, in the way that keeps the record the merge needs.', "I've saved a note for every thread: no emoji reactions to your messages.",
         "I've saved your instruction to project memory as a standing rule: each correction gets a general rule for its whole class.", "I'm also saving a standing note: when the evidence answers a card, I decide it myself.",
         "I've saved it to memory.", 'Noted for later threads.', "I've updated the memory note.", "I'm updating memory with your words.", 'Updated the standing rules.', 'I changed the project rule to say so.', "It's in memory now.", "That's now a standing rule.", "I've noted that.", "I'll remember that.", 'Saved to memory.', 'I put it in the notes.', 'I wrote it into RULES.md.',
         'I made a note of it.', "I'm writing that down as a rule.", 'I\u2019ve saved that as a rule.', 'The rule is saved in memory.', 'Your words are saved as a standing rule.', "I've recorded your words in project memory so every new thread reads them."]
NO_NOTE = ['The fix is code, not a note.', 'I did not save a note.', "I won't start until you pick, and I won't put it in a note.", 'I saved a note instead of fixing it.', 'I removed the note from memory.', 'AT&T sold $2B of notes.', 'I updated the memory price in the model.', 'I updated the memory chip forecast.', 'I updated the notes on the page.',
           'I put memory prices up 10%.', "I added a note to the model's sheet.", 'I added a note on the page.', 'I noted that the plant closed.', 'The rule sells at 10% down.', 'I kept the stop as a rule of the backtest.', 'The block is live for every new thread.',
           'I took the debt from the notes to the 10-K.', 'Every line in memory gets checked against what you wrote.', 'I had written them into the rules myself.', "I'm putting it into the reviewer so that each new objection becomes an example it reads, with no Claude rewriting it as a rule.",
           "It's now described as an odds rule: at Entry below, the stock has a 50% chance of beating its required return."]
notes = lambda t, tool=POST, path=None: [x for x in look(tool, path, text=t)[0] if x[1] == P.NOTE]
# The same words said of debt, filings, chips, trading and rules of a model (Kilian 2026-12-25: "I JUST GAVE CONVERTIBLE NOTES AS AN EXAMPLE"); the first four are real posts.
NO_NOTE += '''\
Your order was only written down as a rule, and nothing in the nightly list enforced it.
You said yes on October 22 and again on November 4, it was written in the project's notes, and I asked without looking there.
The model charged 5.18% on the $13.0B of notes; the filing says 0.75%.
The notes add no shares below $524.96.
I've added a convertible note to the debt table.
I added the convertible note to Snowflake's share count.
I'm adding the 2030 notes to net debt.
I've added the notes to the model.
I made a note conversion schedule for Coherent.
I've saved the convertible notes in the debt file.
I took the convertible note out of net debt.
I left the convertible note in debt.
I left the note out of the share count.
I left a convertible note out of net debt.
I've added a note maturing in 2029.
I've added a senior note of $500M.
I've added a $1.15B convertible note.
I'm treating the convertible note as shares.
I've updated the convertible note.
I've updated the note.
I've updated the notes for the new conversion price.
I updated the note's conversion price to $157.50.
I've corrected the convertible note count.
I recorded the 2027 notes at face value.
I wrote the note down to face value.
I wrote off the note.
The note is saved in the debt table.
The convertible note is now in the model.
The company issued a convertible note.
The notes convert at $157.50 a share.
I've put the notes in as shares above the conversion price.
I've put a note into the diluted count.
I'm adding a zero-coupon note to the debt schedule.
I've added one convertible note and removed the other.
We added a note to the debt list.
I've noted the conversion price from the 10-Q.
I've added the rule for when the notes convert.
I've saved the rule that notes count as shares above the strike.
I've written a rule that converts notes to shares once the price passes the strike.
I've added footnote 9 of the 10-K as the source.
Memory prices rise next year, so I've raised Micron's memory revenue.
I've updated the memory revenue line.
I took a note payable out of debt.
I added a note payable to the balance sheet.
I made the note senior to the bonds.
I put another note into the 2031 maturities.
I wrote a rule for the tax credit into the model.
The lease is recorded in the notes.
The $4.5B is recorded in the notes to the 10-K.
I put $2B of the total in notes and the rest in bank debt.
I recorded the interest in the notes payable line.
I added a footnote on the share count.
I left a note on the page that the figure is from Q3.
I took a note from Goldman as the source for the 40% share.
I've added a research note from Citi as a source.
I added the export rule to Nvidia's China revenue.
I've added a permanent rule from the Commerce Department to the China case.
I've put the stop in as a rule of the strategy.
I kept 40x as a rule of thumb.
I moved 30% of the spending into memory.
I put the extra $3B of capex in memory.
I raised memory. It adds $4 to the target.
I updated memory and storage revenue.
I changed memory to 40% growth.
I've updated Micron's memory.
I left the order open for the next session.
I noted the stop for the next session.
I've saved the limit order for the next session.
I added a standing order from Microsoft to the backlog.
I recorded a written order for 40 units.
I left that fix for the thread on Amazon.
I've written the loan down as a loss.
I wrote it off.
I noted it in the table.
I've saved the chart in the project folder.
I've saved the results to the project folder.
I changed the project file that holds the trades.
I made a rule-based version of the sizing.
I've added the lesson costs to Duolingo's expenses.
Your order is in the book now.
I've recorded your trade in the book.
I put your Nvidia pick in the model.
I've saved your picks for Nvidia.
I added a note under the chart.
I added a note that Q4 includes a one-time gain.
The convertible is 0.75% through 2031. I've added a note.
I added a mortgage note and a term loan.
I've taken the 2028 notes out, because they were repaid.
The memory shortage is in the forecast now.
I only wrote it down as a rule, and nothing checks it.
I saved a note about that in November and never read it.
The rule I wrote is saved in memory, and nothing enforced it.
I've recorded this quarter's sales.
I've noted that the notes convert above $157.50.
Sales will be updated in the 10-K.
The company won't issue notes again.'''.split('\n')
NOTES += '''\
I've written this down for future threads.
I've added a reminder for every new thread.
I've saved your correction to memory.
I put a note in project memory about this.
I've made it a standing rule.
I added this to the project rules.
This is now in the project's rules.
I've logged your feedback in memory.
I left a note for the next thread.
I've made a note to check both sides next time.
I've added a note so I don't repeat it.
I wrote myself a note.
I've saved a note about your preference.
I've saved a note.
I've noted your complaint.
Your correction is saved for every thread.
I've recorded the lesson in memory.
I updated the project notes.
I've added a line to the rules file.
I'm keeping that in memory for later.
I've turned it into a permanent rule.
I've stored your words in my notes.
It's saved as a standing instruction.
Added to the rulebook.
I've updated RULES.md so it covers this.
I've made a note of what you said.
I've added it to my notes.
I wrote a memory entry about it.
I put a reminder in memory.
I'm adding a permanent note on this.
I saved this lesson so later threads know.'''.split('\n')
for t in NOTES: ok(notes(t) and not look(POST, text=look(POST, text=t)[2]['text'])[0], f'a note offered as the answer is refused, and what is handed back goes through: {t[:70]!r}', look(POST, text=t))
for t in NO_NOTE: ok(not notes(t), f'offers no note: {t[:70]!r}', notes(t))
ok(look(POST, text=CHAT_1131)[2]['text'] == "Understood. When a rule I wrote conflicts with what you said, what you said wins.\n\nThe reserve still isn't out.", 'the rest of the 11:31 PM post stays', look(POST, text=CHAT_1131)[2])
ok('A NOTE IS NO FIX' in P.refusal(POST, {'text': NOTES[1]}, *look(POST, text=NOTES[1])[::2]) and 'PROMISE WITH' not in P.refusal(POST, {'text': NOTES[1]}, *look(POST, text=NOTES[1])[::2]), 'its refusal says so, and says nothing of a promise')
ok(not look(POST, text='I saved it to memory, and PR 12 refuses it in code.')[0] and notes('I saved it to memory, and PR 13 has it.') and notes('I saved it to memory, and PR 14 refuses it.'), 'merged code in the sentence backs it, a merged note or an open pull request does not')
LINK = 'I saved it to memory, and [the block](#cmsg_%s) is being built.'
ok(not notes(LINK % 77, path=record((START, {}, False))) and notes(LINK % 78, path=record((START, {}, False))) and notes(LINK % 77) and notes('I saved it to memory.', path=record((START, {}, False), RUN)), 'so does a named thread at work, not one the record lacks, and not work that the sentence leaves out')
def HIS(t):
    """His newest message, as the server returned it."""
    import kilian_log
    kilian_log.load = lambda path=None: {'cmsg_8': {'id': 'cmsg_8', 'at': '2026-12-24T01:00:00Z', 'body': 'why'}, 'cmsg_9': {'id': 'cmsg_9', 'at': '2026-12-24T02:00:00Z', 'body': t}}
    return record((START, {}, True))
for t in ("Remember that I'm away until Monday", 'please save that in your notes', 'where did you save that rule?'): ok(not notes('I saved it to memory.', path=HIS(t)), f'he asked: {t!r}')
for t in ('STOP OFFERING NON-SOLUTIONS LIKE PUTTING SHIT IN NOTES FOR MY COMPLAINTS ENTIRELY', 'man hard enforce that shit stop lying to me about notes', 'why do you keep saving notes', 'this is wrong again'): ok(notes('I saved it to memory.', path=HIS(t)), f'he did not ask: {t!r}')
ok(any(x[1] == P.SURE for x in look(POST, HIS('Remember that'), text="I saved it to memory and this won't happen again.")[0]), 'his ask for a note backs no promise beside it')
ok(notes('Fix it\n\n\u2713 Save it to memory', HB + 'update_progress_checklist') and not notes(NOTES[1], HB + 'message_thread'), 'a checklist line is refused too, a note told to another thread is not')

gone = lambda t: 'MORE WENT' in P.refusal(POST, {'text': t}, *look(POST, text=t)[::2])
ok(all(map(gone, ("I'll test whether the gap is $9B and it holds.", "I'll rebuild it tonight and it will show the gap is closed.", "Citi low, I'll redo it.", "No, I'll rebuild it.", "Done, and I'll send the table.", "I'll redo it because the cap is wrong."))) and not any(map(gone, ("I'll fix it.", "The target is wrong, I'll fix it.", "Got it, I'll start."))), 'every other piece that went is named, a filler is not')

for tool, inp in ((HB + 'edit_message', {'message_id': 'm', 'text': 'Done. ' + work}), (HB + 'update_progress_checklist', {'text': "Fix it\n\n\u2713 Found\n\u25cb This won't happen again"}),
                  (HB + 'rename_thread', {'title': 'Nothing more from you'}), (HB + 'message_thread', {'thread_id': 't', 'text': "Stop there. I'll never send you that again."}),
                  (HB + 'request_decision', {'question': '1. Which one?', 'options': [{'label': 'A b', 'consequence': "Booked. This won't happen again."}], 'recommended': 0, 'reason': 'It is filed.'}),
                  (HB + 'post_widget', {'widget': 'show_widget', 'text': 'A chart.', 'input': {'title': 't', 'widget_code': "<div><b>Sales</b><p>I'll update it.</p></div>"}}), (HB + 'brand_new_post', {'note': 'Nothing more from you.'})):
    b, _, new = P.look(tool, inp, None)
    ok(b and not P.look(tool, new, None)[0] and set(new) == set(inp), f'read and cut: {tool[len(HB):]}', (b, new))
w = P.look(HB + 'post_widget', {'widget': 'show_widget', 'text': 'A chart.', 'input': {'title': 't', 'widget_code': "<div><b>Sales</b><p>I'll update it.</p></div>"}}, None)[2]
ok(w['input']['widget_code'] == '<div><b>Sales</b><p></p></div>', "a widget's code keeps its tags", w)
for tool, inp in ((HB + 'post_widget', {'widget': 'message_compose_v1', 'text': 'A draft for you.', 'input': {'variants': [{'body': "I'll send it Monday."}]}}), (HB + 'message_coordinator', {'text': "I'll merge it."}),
                  (HB + 'request_decision', {'question': '1. Pick one', 'options': [{'label': 'A b', 'consequence': "From now on every build uses it, and I'll rebuild all of them."}]}), (HB + 'update_progress_checklist', {'text': "x y\n\u25cb Then I'll merge it"})):
    ok(not P.look(tool, inp, None)[0], f'left alone: {tool[len(HB):]}', P.look(tool, inp, None)[0])

# ---- through every hook, as the harness starts them ----
import test_lockout as T
T.HOOKS = T.TABLE   # each check started on its own here, so a refusal names the check that made it; test_every.py holds the two ways to the same answers
T.Thread.every = False
def ready(no): return re.search(r'=== WITHOUT THE PROMISE ===\n(?:text|project_ack):\n(.*?)\n=== END ===', ' '.join(no), re.S)
t = T.Thread('promise', 0)
no = T.send(t, 'The cap was my own pick. ' + "This won't happen again.")
ok(no and all('promise_check.py' in x for x in no), 'an answer with a promise: refused, by this check alone', no)
m = ready(no); ok(m and m[1] == 'The cap was my own pick.', 'the refusal holds the answer without it', no)
again = T.send(t, m[1]) if m else ['none']; ok(not again, 'HE NEVER WAITS: sent again at once, it goes out', again)
t = T.Thread('marked', 0)
no = T.send(t, "Not reviewed yet. The cap was my own pick. Nothing more from you.")
m = ready(no); ok(m and m[1] == 'The cap was my own pick.', 'a reply that begins "Not reviewed yet" is refused too, and handed back without that line', no)
again = T.send(t, m[1]) if m else ['none']; ok(not again, '... and that goes out at once', again)
for line in (CHAT_1131, NOTES[1]):
    t = T.Thread('note', 0); no = T.send(t, line); m = ready(no)
    ok('A NOTE IS NO FIX' in ' '.join(no) and m and not T.send(t, m[1]), f'through every hook: the real post is refused, what is handed back goes out at once: {line[:40]!r}', no)
t = T.Thread('ack', 0)
no = [x for x in t.call(START, {'project_ack': L115, 'title': 'Find half-followed orders', 'instructions': 'Look.', 'message_id': 'cmsg_1'}, 'ok') if 'promise_check' in x]
ok(ready(no), "a new thread's first line meets the check", no)
t = T.Thread('later', 20).later()
no = T.send(t, "The cap was my own pick. This won't happen again.")
ok('PROMISE WITH NOTHING' in ' '.join(no) and 'AGENT PROMPT' not in ' '.join(no), 'an unprompted post: no review starts on words that will not go out', no)

import audit_gate as A
rep = '- "x": no\n=== CORRECTED TEXT ===\n- The cap was my own pick.\n- I\'ll test others.\n=== END CORRECTED TEXT ===\nAudit verdict: fail'
ok(A.unpromised('- The cap was my own pick.', A.raw_fix(rep), None) and not A.unpromised('- The cap was his own pick.', A.raw_fix(rep), None), "a reviewer's own wording less its promise needs no second review; any other change does")

broken = T.tree('this is not python (', ['promise_check.py']); T.ROOT = broken
no = T.send(T.Thread('broken', 0), "The cap was my own pick. Nothing more from you."); ok(not no, 'this file broken: the answer goes out', no)

print(f'FAILED: {len(bad)}' if bad else 'test_promise_check ok')
sys.exit(bool(bad))
