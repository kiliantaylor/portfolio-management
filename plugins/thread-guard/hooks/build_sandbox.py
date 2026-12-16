#!/usr/bin/env python3
"""Run a round's fix build on a temporary copy without touching live project files (2026-12-16).

Why: pick_check_guard test-ran a fix build "on a copy" of the round, but builds name their files by absolute path
(V = '/mnt/project-files/valuation'; runs/U/SYM/supervisor.json), so the test run also wrote the LIVE round; name_update.py
then applied the build again and a build that is not idempotent landed twice (NVDA 2026-12-04, alternative a2).

How, two layers:
1. Redirect. The build (and any Python it starts) runs with a sitecustomize that maps file calls (open, os.open, os.stat,
   os.listdir, os.scandir, os.replace, os.rename, os.remove, os.unlink, os.mkdir, os.rmdir) on the live round to the copy, and
   any write elsewhere in the project folder to a scratch overlay, so the build sees its own writes and live files see none.
2. Snapshot and restore. Every file of the live round is snapshotted (size, mtime, bytes) before the build; anything the build
   still changed there (a write the redirect missed) is put back afterwards, and the run is reported as a failure that says so.

Any guard or check that test-runs a build must use run_builds() here (test_build_sandbox.py asserts it).
"""
import json, os, shutil, subprocess, sys

SKIP = ('*.xlsx', 'sources', 'round1')  # not copied (size); still snapshotted and restored when changed

SHIM = r'''
import builtins, io, json, os, sys
_C = json.loads(os.environ['BUILD_SANDBOX'])
_RO, _CP, _PR, _OV, _TMP = _C['round'], _C['copy'], _C['project'], _C['overlay'], _C['scratch']
_open, _osopen, _stat, _lstat, _listdir, _scandir = builtins.open, os.open, os.stat, os.lstat, os.listdir, os.scandir
_replace, _rename, _remove, _unlink, _mkdir, _rmdir = os.replace, os.rename, os.remove, os.unlink, os.mkdir, os.rmdir
_exists = lambda p: _try(lambda: _stat(p))
def _try(f):
    try: f(); return True
    except OSError: return False
def _under(a, roots):
    for r in roots:
        if a == r or a.startswith(r + os.sep): return r
def _map(p, write=False):
    if isinstance(p, int) or isinstance(p, bytes): return p
    try: s = os.fspath(p)
    except TypeError: return p
    if not isinstance(s, str): return p
    a = os.path.abspath(s)
    if _under(a, [_TMP]) is not None: return p  # the copy and overlay themselves
    r = _under(a, _RO)
    if r is not None:
        t = _CP + a[len(r):]
        if write or _exists(t) or not _exists(a): return t
        return a  # a file the copy leaves out (sheets, sources): read live
    r = _under(a, _PR)
    if r is not None:
        t = _OV + a[len(r):]
        if write:
            _makedirs(os.path.dirname(t))
            if not _exists(t) and os.path.isfile(a):
                with _open(a, 'rb') as i, _open(t, 'wb') as o: o.write(i.read())
            return t
        return t if _exists(t) else a
    return p
def _makedirs(d):
    if d and not _exists(d):
        _makedirs(os.path.dirname(d))
        try: _mkdir(d)
        except FileExistsError: pass
def _wmode(m): return any(c in m for c in 'wax+')
def _wflags(f): return bool(f & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC))
def open(file, mode='r', *a, **k): return _open(_map(file, _wmode(mode)), mode, *a, **k)
builtins.open = io.open = open
os.open = lambda p, flags, *a, **k: _osopen(_map(p, _wflags(flags)), flags, *a, **k)
os.stat = lambda p, *a, **k: _stat(_map(p), *a, **k)
os.lstat = lambda p, *a, **k: _lstat(_map(p), *a, **k)
os.listdir = lambda p='.', *a, **k: _listdir(_map(p), *a, **k)
os.scandir = lambda p='.', *a, **k: _scandir(_map(p), *a, **k)
os.replace = lambda s, d, *a, **k: _replace(_map(s, True), _map(d, True), *a, **k)
os.rename = lambda s, d, *a, **k: _rename(_map(s, True), _map(d, True), *a, **k)
os.remove = lambda p, *a, **k: _remove(_map(p, True), *a, **k)
os.unlink = lambda p, *a, **k: _unlink(_map(p, True), *a, **k)
os.mkdir = lambda p, *a, **k: _mkdir(_map(p, True), *a, **k)
os.rmdir = lambda p, *a, **k: _rmdir(_map(p, True), *a, **k)
'''


def _files(d):
    out = {}
    for base, dirs, fs in os.walk(d):
        for f in fs:
            p = os.path.join(base, f)
            try: st = os.stat(p)
            except OSError: continue
            out[os.path.relpath(p, d)] = (st.st_size, st.st_mtime_ns)
    return out


def _aliases(path, roots):
    """path spelled under each alias of the project folder (e.g. /mnt/project-files and /mnt/attach/project-files)."""
    out = {os.path.abspath(path), os.path.realpath(path)}
    for a in list(out):
        for r in roots:
            if a == r or a.startswith(r + os.sep):
                out |= {x + a[len(r):] for x in roots}
    return sorted(out, key=len, reverse=True)


def project_roots(val):
    p = os.path.dirname(os.path.abspath(val)); real = os.path.realpath(p)
    out = {p, real} | {x for x in ('/mnt/project-files', '/mnt/attach/project-files') if os.path.exists(x) and os.path.realpath(x) == real}
    return sorted(out, key=len, reverse=True)


def copy_round(rd, cp):
    shutil.copytree(rd, cp, ignore=shutil.ignore_patterns(*SKIP))


def run_builds(rd, cp, tmp, builds, val, roots_from=None, timeout=120):
    """Run each build (path inside the live round rd) on the copy cp. Returns (ok, message).
    rd: live round (as named by the caller, real or alias); cp: its copy (copy_round); tmp: scratch dir for the shim and overlay."""
    roots = project_roots(roots_from or val)
    rd_real = os.path.realpath(rd)
    snap = _files(rd_real); keep = os.path.join(tmp, '_live_snapshot')
    shutil.copytree(cp, keep, symlinks=True)  # the untouched copy: bytes to put back if a write escapes the redirect (local disk, no second read)
    shim = os.path.join(tmp, '_shim'); os.makedirs(shim, exist_ok=True)
    with open(os.path.join(shim, 'sitecustomize.py'), 'w') as f: f.write(SHIM)
    cfg = dict(round=sorted(set(_aliases(rd_real, roots)) | {os.path.abspath(rd)}, key=len, reverse=True), copy=os.path.realpath(cp), project=roots, overlay=os.path.join(os.path.realpath(tmp), '_overlay'), scratch=os.path.realpath(tmp))
    env = dict(os.environ, BUILD_SANDBOX=json.dumps(cfg),
               PYTHONPATH=os.pathsep.join([shim, val] + ([os.environ['PYTHONPATH']] if os.environ.get('PYTHONPATH') else [])))
    msg = None
    try:
        for b in builds:
            rel = os.path.relpath(os.path.realpath(b), rd_real)
            if rel.startswith('..'): msg = f'build {b} is not inside the round'; break
            # the build runs from its own spot in the copy, so __file__-relative paths land in the copy too
            r = subprocess.run([sys.executable, os.path.join(cp, rel)], cwd=os.path.dirname(os.path.join(cp, rel)), capture_output=True,
                               text=True, timeout=timeout, env=env)
            if r.returncode: msg = f'build {b} failed on a copy of the round:\n{(r.stderr or r.stdout)[-1500:]}'; break
    finally:
        changed = restore(rd_real, snap, keep)
    if changed:
        return False, ('build test run wrote to the live round (' + ', '.join(changed[:8]) + '); those files were put back as they were. '
                       'Write the round through a path built from the build\'s own location (os.path.dirname(__file__)), not a fixed path.')
    return (msg is None), (msg or '')


def restore(rd, snap, keep):
    """Put the live round back to its snapshot; returns the files that had changed."""
    now = _files(rd); changed = []
    for rel in sorted(set(snap) | set(now)):
        if snap.get(rel) == now.get(rel): continue
        changed.append(rel); p = os.path.join(rd, rel)
        if rel not in snap: os.remove(p)
        elif os.path.exists(os.path.join(keep, rel)):
            os.makedirs(os.path.dirname(p), exist_ok=True); shutil.copy2(os.path.join(keep, rel), p)
        else: changed[-1] += ' (not restorable: the copy leaves it out)'
    return changed
