"""Publish Price Targets in one go (Kilian 2026-11-30: "it takes you too long to publish to pt so figure it out").

    python3 publish_pt.py D DEST "why"      # before the Artifact publish
    -> one Artifact publish with the printed file_path, root and files (url https://claude.ai/artifact/9w9Hwe7BLfJyJLmC18Yps5,
       no capabilities, so the stored set carries over)
    python3 publish_pt.py --done DEST       # right after it went through

DEST is an empty scratch folder (the session's scratchpad/pt). The first call does, under the publish lock:
  1. takes the lock while rules_check runs (publish_check.check; a blocked build refuses here, nothing is pushed),
  2. copies report.html to DEST/price_targets.html,
  3. stamps it and pushes the live inputs (publish_check --stamp: live/nightly.sh push, the base-key check), with the
     live/verify.py wait moved to --done, so the live run (started by the push) and the upload overlap,
  4. stages the in-page sizing files (inpage_stage.py), listing only the files the artifact does not hold yet,
  5. in market hours (guards.session_open) waits for the live run the push started and embeds its patch in the page
     (publish_check.embed_live), so the page's first draw is already at live prices; no patch for this build within the
     wait (7 min, longer while the push's live run is still queued or running, at most 30; 2026-12-17) refuses, nothing goes up, the stamps go back (Kilian 2026-12-01: "you reset the page to yesterday's close
     that shouldn't even be possible"; RULES 33, publish_check.live_gate). This adds the live run's ~1-2 min in session.
--done records the files now on the artifact (data/published_files.json), releases the lock, then runs live/verify.py
for the push (usually done by then) (RULES 23: a push is live only with verify ok) and prints it with the total time.
It exits 1 when verify fails: say so and follow its fix.
If the Artifact publish fails, publish again with the same arguments, then --done. The lock frees itself after 43 min (20, plus the live wait's longest extension).
This replaces the old sequence (runlock take, copy, publish the page, publish_check --stamp, inpage_stage, publish again).
"""
import json, os, shutil, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import inpage_stage, publish_check, rules_check, runlock

PT_URL = 'https://claude.ai/artifact/9w9Hwe7BLfJyJLmC18Yps5'


def prepare(D, dest, why):
    t0 = time.time(); dest = os.path.abspath(dest); os.makedirs(dest, exist_ok=True); times = {}
    box = {}
    def lock():
        try: box['tok'] = runlock.take(f'publish {why}', D=D, wait_s=540, stale_s=1200 + 2 * publish_check.LIVE_JOB_S - publish_check.LIVE_WAIT_S)  # source: the existing 20-min publish lock plus the live-patch wait's extension (publish_check.fetch_live_patch)
        except SystemExit as e: box['err'] = str(e)
    th = threading.Thread(target=lock); th.start()
    chk = publish_check.check(D); times['rules_check_s'] = round(time.time() - t0)
    th.join(); times['lock_s'] = round(time.time() - t0)
    if 'err' in box: sys.exit(f'publish_pt: {box["err"]} (rerun later)')
    tok = box['tok']
    try:
        if times['lock_s'] > runlock.SETTLE + runlock.CONFIRM + 30:  # waited on another run: check the build it left
            chk = publish_check.check(D)
        if chk.get('blocked'):
            sys.exit('publish_pt: not publishing, rules_check blocks this build:\n' + '\n'.join(chk['why']))
        shutil.copyfile(os.path.join(HERE, 'report.html'), os.path.join(dest, 'price_targets.html'))
        old = {p: (open(p).read() if os.path.exists(p) else None) for p in (publish_check.STATE, publish_check.PUBLISHED)}
        t = time.time()
        json.dump(publish_check.snapshot(D), open(publish_check.STATE, 'w'))
        publish_check.stamp_published(os.path.join(dest, 'price_targets.html'))
        try: publish_check.push_live(verify_bg=dest)
        except SystemExit:
            for p, v in old.items():  # nothing was published: put the stamps back
                if v is None: os.path.exists(p) and os.remove(p)
                else: open(p, 'w').write(v)
            raise
        times['stamp_push_s'] = round(time.time() - t)
        t = time.time(); args = inpage_stage.stage(dest); times['stage_s'] = round(time.time() - t)
        page = os.path.join(dest, 'price_targets.html')
        if publish_check.in_session():  # RULES 33 live publish: the page goes up already carrying today's live patch
            t = time.time(); key = publish_check.page_key(page)
            since = json.load(open(os.path.join(dest, 'verify_since.json')))['since']
            lp = publish_check.fetch_live_patch(key, since)
            if lp: publish_check.embed_live(page, lp)
            why = publish_check.live_gate(page)
            if why:
                for p_, v in old.items():  # nothing goes up: the stamps go back, live_check then shows the pushed build as unpublished
                    if v is None: os.path.exists(p_) and os.remove(p_)
                    else: open(p_, 'w').write(v)
                os.remove(page)
                sys.exit(f'publish_pt: {why}\n(no live patch for {key} on live-out within the wait: check the live workflow, then rerun)')
            publish_check.stamp_published(page); times['live_patch_wait_s'] = round(time.time() - t)
            times['live_patch'] = lp.get('version')
    except BaseException:
        runlock.release(tok); raise
    json.dump(dict(token=tok, t0=t0, D=D, times=times), open(os.path.join(dest, 'publish_pt.json'), 'w'))
    json.dump(dict(url=PT_URL, file_path=args['file_path'], root=args['root'], files=args['files']),
              open(os.path.join(dest, 'publish_args.json'), 'w'), indent=0)  # the Artifact call's arguments, to copy
    times['total_s'] = round(time.time() - t0)
    print(json.dumps(dict(url=PT_URL, file_path=args['file_path'], root=args['root'], files=args['files'],
                          upload_mb=args['upload_mb'], kept_on_artifact=args['kept'], why=chk.get('why'), times=times,
                          size_flags=rules_check.size_flags(D),  # sizes no order can reach (rules_check.py): trace and report, not a block
                          next=f'publish, then python3 {os.path.abspath(__file__)} --done {dest}')))


def done(dest):
    dest = os.path.abspath(dest); st = json.load(open(os.path.join(dest, 'publish_pt.json')))
    why = publish_check.live_gate(os.path.join(dest, 'price_targets.html')) if 'live_patch' in st['times'] else None
    if why: print(f'publish_pt --done: {why}', file=sys.stderr)  # the file changed after prepare: republish from a fresh prepare
    pend = os.path.join(dest, 'published_files.pending.json')
    if os.path.exists(pend): shutil.move(pend, inpage_stage.RECORD)
    runlock.release(st['token'])
    t_pub = round(time.time() - st['t0'])
    import subprocess, tempfile
    since = json.load(open(os.path.join(dest, 'verify_since.json')))['since']; t = time.time(); w = tempfile.mkdtemp()
    r = subprocess.run(f'git clone -q --depth 1 https://github.com/kiliantaylor/portfolio-management-settings {w}/m && '
                       f'python3 {w}/m/live/verify.py --root {os.path.dirname(HERE)} --since {since}',
                       shell=True, capture_output=True, text=True, cwd=w)  # not the mount: git there fails getcwd()
    subprocess.run(['rm', '-rf', w], cwd='/')
    try: v = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError): v = dict(live_verify='FAIL', why=(r.stderr or r.stdout)[-500:])
    print(json.dumps(dict(published_s=t_pub, verify_wait_s=round(time.time() - t), total_s=round(time.time() - st['t0']),
                          prepare=st['times'], verify=v)))
    sys.exit(0 if v.get('live_verify') == 'ok' else 1)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['--done'] and len(a) == 2: done(a[1])
    elif len(a) == 3: prepare(*a)
    else: sys.exit(__doc__)
