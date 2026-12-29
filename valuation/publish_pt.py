"""Publish Price Targets in one go (Kilian 2026-11-30: "it takes you too long to publish to pt so figure it out").

    python3 publish_pt.py D DEST "why" [--wait]      # before the Artifact publish; --wait: wait for a run that holds the lock
    -> one Artifact publish with the printed file_path, root and files (url https://claude.ai/artifact/9w9Hwe7BLfJyJLmC18Yps5,
       no capabilities, so the stored set carries over)
    python3 publish_pt.py --done DEST       # right after it went through

Run the first call in the background: it can wait on another run or on GitHub. DEST is a scratch folder (the session's
scratchpad/pt). Until the page is uploaded nothing the old page uses changes, so a run that stops anywhere leaves the old
page and its live prices working (publish_check.stage_live). The same command again picks up where it stopped: with the same
DEST and an unchanged build it keeps the lock and the inputs it had already built. The first call, under the publish lock:
  0. says who holds the lock when someone does, and whether that run is alive, and stops at once so the thread can tell
     Kilian (exit 3, nothing is refused). Then run it in the background with --wait.
  1. takes the lock while rules_check runs (publish_check.check; a blocked build stops here, and so does any build while more than
     one piece of sizing work is open and Kilian has not okayed this publish: sizing_gate.py, 2026-12-24),
  2. copies report.html to DEST/price_targets.html,
  3. builds the new live inputs and the stamps in DEST (live/nightly.sh push on a local copy; no push to GitHub),
  4. stages the in-page sizing files (inpage_stage.py), listing only the files the artifact does not hold yet,
  5. in market hours (guards.session_open) has a live run make the new page's patch on a branch of its own and embeds it in
     the page (publish_check.embed_live), so its first draw is at live prices; no patch for this build within the wait
     (7 min, longer while a live run is still queued or running, at most 30; 2026-12-17) refuses and nothing goes up (Kilian
     2026-12-01: "you reset the page to yesterday's close that shouldn't even be possible"; RULES 33, publish_check.live_gate).
--done writes the stamps, moves live-data to the new inputs, records the files now on the artifact
(data/published_files.json), releases the lock, then runs live/verify.py (RULES 23: a push is live only with verify ok)
and prints it with the total time. It can be run again after a cut. It exits 1 when verify fails: say so and follow its fix.
If the Artifact publish fails, publish again with the same arguments, then --done. After the first call the lock frees itself
in 20 minutes.
This replaces the old sequence (runlock take, copy, publish the page, publish_check --stamp, inpage_stage, publish again).
"""
import json, os, shutil, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inpage_stage, publish_check, rules_check, runlock

PT_URL = 'https://claude.ai/artifact/9w9Hwe7BLfJyJLmC18Yps5'


UPLOAD_S = 1200  # source: the 20-minute publish lock this script has always had, now counted from when the page is ready
WAIT_S = 5400  # source: runlock.take's own default wait
USUAL_S = 120  # source: a live run's usual 1 to 2 minutes; past that the command ends, so its thread can say so


def say(m): print(m, file=sys.stderr, flush=True)


def _stopped_here(dest, D, key):
    """The record of an earlier call in DEST that built the live inputs for this same build, else None."""
    try:
        st = json.load(open(os.path.join(dest, 'publish_pt.json'))); snap = json.load(open(os.path.join(dest, 'stamps', 'hourly_publish_state.json')))
        rec = json.load(open(os.path.join(dest, 'stamps', 'published_page.json')))
        same = st.get('staged') and not st.get('done') and st['D'] == D and st['key'] == key and publish_check.page_key(os.path.join(dest, 'price_targets.html')) == key
    except (OSError, ValueError, KeyError): return None
    return st if same and snap['trades_sha256'] == publish_check.trades_sha() and rec['page_files'] == publish_check.page_file_hashes() else None


def prepare(D, dest, why, wait=False):
    t0 = time.time(); dest = os.path.abspath(dest); os.makedirs(dest, exist_ok=True); times = {}
    runlock.on_cut()  # stopped by a time limit: release the lock on the way out
    try: tok = json.load(open(os.path.join(dest, 'publish_pt.json'))).get('token')
    except (OSError, ValueError): tok = None
    mine = bool(tok) and runlock.held(tok)  # this publish's own lock, still waiting for its upload
    def held_by(line):
        print(f'{line}\nNothing is refused: run this in the background, it goes ahead as soon as the lock is free: python3 {os.path.abspath(__file__)} {D} {dest} "{why}" --wait')
        sys.exit(3)
    q = [] if mine or wait else runlock.queue(say)
    if q:
        held_by(f'WAITING for the lock (tell Kilian now, in one plain line). Held by {runlock.describe(q[0])}')
    box = {}
    def lock():
        try: box['tok'] = (runlock.adopt(tok) if mine else None) or runlock.take(f'publish {why}', D=D, wait_s=WAIT_S if wait else 0, stale_s=10800)  # while this runs the ticket lives by its heartbeat; UPLOAD_S starts when the page is ready
        except SystemExit as e: box['err'] = str(e)
    th = threading.Thread(target=lock, daemon=True); th.start()
    chk = publish_check.check(D); times['rules_check_s'] = round(time.time() - t0)
    while th.is_alive(): th.join(1)  # in short steps, so a stop signal is handled at once
    times['lock_s'] = round(time.time() - t0)
    if 'err' in box and not wait: held_by(box['err'])  # someone took it in the same minute
    if 'err' in box: sys.exit(f'publish_pt: {box["err"]} (rerun later)')
    if 'tok' not in box: sys.exit('publish_pt: the lock could not be taken (error above); rerun')
    tok = box['tok']
    rec, page = os.path.join(dest, 'publish_pt.json'), os.path.join(dest, 'price_targets.html')
    def note(**k):  # how far this publish has got
        st.update(k)
        with open(rec, 'w') as f: json.dump(st, f)
    try:
        if times['lock_s'] > runlock.SETTLE + runlock.CONFIRM + 30:  # waited on another run: check the build it left
            chk = publish_check.check(D)
        if chk.get('blocked'):
            sys.exit('publish_pt: not publishing' + ('' if chk.get('held') else ', this build is blocked') + ':\n' + '\n'.join(chk['why']))
        key = publish_check.page_key(os.path.join(HERE, 'report.html'))
        st = _stopped_here(dest, D, key)
        if st: say('picking up where the last try stopped: its live inputs are already built'); note(token=tok)
        else:
            if os.path.exists(os.path.join(dest, 'verify_since.json')): os.remove(os.path.join(dest, 'verify_since.json'))  # an earlier publish's
            st = {}; note(token=tok, t0=t0, D=D, key=key, times=times)
            shutil.copyfile(os.path.join(HERE, 'report.html'), page)
            stamps = os.path.join(dest, 'stamps'); os.makedirs(stamps, exist_ok=True)
            with open(os.path.join(stamps, 'hourly_publish_state.json'), 'w') as f: json.dump(publish_check.snapshot(D), f)
            publish_check.stamp_published(page, os.path.join(stamps, 'published_page.json'))
            t = time.time(); say('building the new live inputs'); publish_check.stage_live(dest, key); times['stage_live_s'] = round(time.time() - t)
            note(staged=True)
        t = time.time(); args = inpage_stage.stage(dest); times['stage_s'] = round(time.time() - t)
        if publish_check.in_session():  # RULES 33 live publish: the page goes up already carrying today's live patch
            t = time.time(); line = 'WAITING for a live run on GitHub to price the new page, usually 1 to 2 minutes; the old page stays live meanwhile'; say(line); runlock.notice(line)
            again = st.get('told')  # an earlier call said this wait and ended: wait in full now. One cut before it said so doesn't count
            if not st.get('offered'): note(offered=publish_check.offer_next(dest))  # else the same GitHub run is still awaited
            lp = publish_check.fetch_live_patch(key, st['offered'], branch='live-out-next', **({} if again else dict(wait_s=USUAL_S, max_s=USUAL_S)))
            if not lp and not again:
                note(told=True); runlock.hand_off(tok, UPLOAD_S)  # the lock stays this publish's own
                print(f'WAITING (tell Kilian now, in one plain line): GitHub has not priced the new page after {USUAL_S / 60:.0f} minutes; the page that is up keeps its live prices.\n'  # source: minutes from seconds
                      f'Go on waiting in the background: python3 {os.path.abspath(__file__)} {D} {dest} "{why}" --wait')
                sys.exit(3)
            note(offered=None, told=None)  # a later call asks for fresh prices
            runlock.notice(None)
            if lp: publish_check.embed_live(page, lp)
            no = publish_check.live_gate(page) if lp else 'REFUSED (RULES 33, live publish): market is open and no live run priced the new page.'
            if no: sys.exit(f'publish_pt: {no}\n(no live patch for {key} on live-out-next within the wait: check the live workflow, then rerun. The page that is up keeps its live prices.)')
            publish_check.stamp_published(page, os.path.join(dest, 'stamps', 'published_page.json')); times['live_patch_wait_s'] = round(time.time() - t)
            times['live_patch'] = lp.get('version')
        note(times=times, sizing=dict(okay=chk['sizing']['okay'], open=chk['sizing']['open']))  # what let it through
        with open(os.path.join(dest, 'publish_args.json'), 'w') as f:
            json.dump(dict(url=PT_URL, file_path=args['file_path'], root=args['root'], files=args['files']), f, indent=0)  # the Artifact call's arguments, to copy
        with open(publish_check.PENDING, 'w') as f: json.dump(dict(key=key, dest=dest, why=why, at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())), f)
        times['total_s'] = round(time.time() - t0)
        out = json.dumps(dict(url=PT_URL, file_path=args['file_path'], root=args['root'], files=args['files'],
                              upload_mb=args['upload_mb'], kept_on_artifact=args['kept'], why=chk.get('why'), times=times,
                              size_flags=rules_check.size_flags(D),  # sizes no order can reach (rules_check.py): trace and report, not a block
                              next=f'publish, then python3 {os.path.abspath(__file__)} --done {dest}'))
        runlock.hand_off(tok, UPLOAD_S)
    except BaseException as e:
        if not (isinstance(e, SystemExit) and e.code == 3): runlock.release(tok)  # source: 3 is this script's own code for a wait: it waits on, and keeps its place
        raise
    print(out)


def done(dest):
    dest = os.path.abspath(dest); rec = os.path.join(dest, 'publish_pt.json'); st = json.load(open(rec))
    why = publish_check.live_gate(os.path.join(dest, 'price_targets.html')) if 'live_patch' in st['times'] else None
    if why: print(f'publish_pt --done: {why}', file=sys.stderr)  # the file changed after prepare: republish from a fresh prepare
    st['live_inputs'] = publish_check.finish_live(dest)
    pend = os.path.join(dest, 'published_files.pending.json')
    if os.path.exists(pend): shutil.move(pend, inpage_stage.RECORD)
    if (publish_check.pending() or {}).get('key') == st['key']: os.remove(publish_check.PENDING)
    st['done'] = True
    with open(rec, 'w') as f: json.dump(st, f)
    runlock.release(st['token'])
    t_pub = round(time.time() - st['t0'])
    import subprocess, tempfile
    try: since = json.load(open(os.path.join(dest, 'verify_since.json')))['since']
    except OSError: since = ''  # a cut came right after the move: any run on this build counts
    t = time.time(); w = tempfile.mkdtemp()
    r = subprocess.run(f'git clone -q --depth 1 {publish_check.REPO} {w}/m && '
                       f'python3 {w}/m/live/verify.py --root {os.path.dirname(HERE)} ' + (f'--since {since}' if since else ''),
                       shell=True, capture_output=True, text=True, cwd=w)  # not the mount: git there fails getcwd()
    subprocess.run(['rm', '-rf', w], cwd='/')
    try: v = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError): v = dict(live_verify='FAIL', why=(r.stderr or r.stdout)[-500:])
    print(json.dumps(dict(published_s=t_pub, verify_wait_s=round(time.time() - t), total_s=round(time.time() - st['t0']),
                          prepare=st['times'], live_inputs=st['live_inputs'], verify=v)))
    try: import rec_log; print(json.dumps(dict(size_flags=rec_log.untold(), once_told='python3 rec_log.py sizes --posted SYM ...')))  # sizes no order can reach on the price update just waited for: trace and report
    except Exception as e: print(json.dumps(dict(size_flags=f'not checked: {e!r}')))  # the publish itself is done either way
    sys.exit(0 if v.get('live_verify') == 'ok' else 1)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['--done'] and len(a) == 2: done(a[1])
    elif len(a) == 3 or len(a) == 4 and a[3] == '--wait': prepare(*a[:3], wait=len(a) == 4)  # source: the number of words on the command line
    else: sys.exit(__doc__)
