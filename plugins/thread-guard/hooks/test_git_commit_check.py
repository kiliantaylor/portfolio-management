"""Tests for git_commit_check.py.  python3 plugins/thread-guard/hooks/test_git_commit_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from git_commit_check import check

B = lambda c, cwd='/home/user': check('Bash', {'command': c}, cwd)

REFUSED = [
    'cd /mnt/project-files && git add -A && git commit -m x',
    'git -C /mnt/project-files commit -am "x"',
    'git -c safe.directory=* -C /mnt/project-files add valuation/a.py',
    'cd /mnt/project-files/valuation; git commit -m x -- a.py',
    'git -C /mnt/attach/project-files commit-tree abc -p HEAD',
    'git -C /mnt/project-files update-ref HEAD abc',
    'git -C /mnt/project-files reset --hard HEAD',
    'git -C /mnt/project-files stash',
]
ALLOWED = [
    'git -C /mnt/project-files log --oneline -5',
        'git -C /mnt/project-files diff HEAD -- valuation/a.py',
    'python3 /mnt/project-files/valuation/safe_commit.py -m "x" valuation/a.py',
    'sh /mnt/project-files/valuation/vgit.sh commit -m "x" -- valuation/a.py',
    'cd /home/user/portfolio-management-settings && git add -A && git commit -m x',
    'git -C /mnt/project-files reset -q HEAD -- valuation/a.py',
    'git -C /mnt/project-files stash list',
]

P, S = '/mnt/project-files', '/home/user/portfolio-management-settings'
py = lambda code, d='/home/user': f"cd {d} && python3 - <<'EOF'\n{code}\nEOF"
REFUSED += [  # 2026-12-21: what the command runs, by any route
    f'D={P}; git -C $D add -A', f'cd {P} && if true; then git commit -m x; fi', f'bash -c "cd {P} && git add -A"',
    f'bash <<EOF\ncd {P}\ngit commit -am x\nEOF', f"cat > /tmp/zz.sh <<'EOF'\ncd {P}\ngit add -A\nEOF\nsh /tmp/zz.sh",
    f'git --git-dir={P}/.git commit -m x', f'git --git-dir {P}/.git --work-tree {P} add -A', f'ls {P}/valuation/*.py | xargs git -C {P} add',
    f'(cd {P}; git stash)', f'for d in {S} {P}; do git -C $d add -A; done', f'for d in {S} {P}; do cd $d; git add -A; done',
    f'for d in {S} {P}\ndo (cd "$d" && git commit -am x)\ndone', f'cd $(dirname {P}/valuation) && git add a.py', f'cd {P} && echo $(git commit -m x)',
    f'sh {P}/valuation/vgit.sh reset --hard HEAD', f'sh {P}/valuation/vgit.sh reset', f'cd {P}; sh valuation/vgit.sh -c x=y commit -m x',
    f'cd {P} && GIT_INDEX_FILE=.git/index git add a.py', f'cd {P} && git commit -m "a\nb" -- a.py', f'timeout 60 git -C {P} add a.py',
    f'pushd {S}; pushd {P}; popd; popd; cd {P}; cd /tmp; cd -; git add -A', f'cd {S}; pushd {P}; git add -A',
    f'. {P}/env.sh && cd {P} && git add -A && git commit -m x', f'bash -c "source {P}/v/bin/activate; cd {P}; git add -A"',
    f'cd $(find {P}/thread-guard -maxdepth 0); git commit -m x', f'find {P} -maxdepth 1 -name a.py -exec git -C {P} add {{}} +',
    f'cd -- {P} && git commit -m x', f'cd -P {P}/valuation && git add a.py', f'cd {P} && sudo -u bob git add -A', f'cd {P} && env -u GIT_DIR git add -A',
    f'cd {P} && timeout -s KILL 5 git add -A', f'cd {S} && env -C {P} git add -A', f'cd {P} && sudo -E -n git add -A',
    f'GIT_DIR={P}/.git git commit -m x', f'export GIT_DIR={P}/.git GIT_WORK_TREE={P}; cd /tmp; git add -A', f'env GIT_DIR={P}/.git git add a', f'GIT_INDEX_FILE={P}/.git/index git add a.py',
    py(f"import subprocess, os\nsubprocess.run(['git', 'add', '-A'], env=dict(os.environ, GIT_DIR='{P}/.git'))"), py(f"import os\nos.environ['GIT_DIR'] = '{P}/.git'\nos.system('git add -A')"),
    f'cd {P} && git log -1 && cd {S} && git add -A; git commit -m x',
    f'cd {P}; grep -q x f && cd {S}; git add -A', f'cd {P}; ls x && cd {S} && ls; git commit -m x', f'cd {P}; make || cd {S}; git add -A', f'cd {P}; cd {S} || echo no; git add -A',
    f'cd {P}; test -d x && {{ ls; cd {S}; }}; git add -A', f'cd {S} && ls || cd {P}; git add -A',
    f'if [ -f x ]; then cd {P} || exit 1; fi; git commit -am y', f'if c; then cd {P}; [ -f z ] || exit 1; fi; git add -A', f'case $1 in a) cd {P} || return ;; esac; git add -A',
    f'if c; then cd {P} || {{ echo no; exit 1; }}; fi; git add -A', f'if c; then cd {P}; (exit 1); fi; git add -A', f'if c; then cd {P}; ls && break; fi; git add -A',
    f'if [ -d x ]; then R={P}; else R={S}; fi; git -C $R add -A', f'if c; then\n  cd {P}\nelif d; then cd /tmp\nelse\n  cd {S}\nfi\ngit add -A',
    f'cd {P}; if c; then cd {S}; fi; git add -A', f'case $1 in\na) R={P} ;;\nb) R={S} ;;\nesac\ngit -C "$R" commit -m x', f'cd {P} || cd {S}; git add -A',
    f'R={P}; [ -n "$1" ] && R={S}; git -C $R add -A', f'for a in /tmp {P}; do for b in x valuation; do cd $a; git -C $b add y; done; done',
    f'for a in {S} /mnt; do for b in plugins x project-files; do cd $a; cd $b; git add y; done; done', f'if c; then if d; then cd {P}; else cd {S}; fi; else cd /tmp; fi; git add -A',
    py(f"import os, sys\nif sys.argv[1:]:\n    os.chdir('{P}')\nelse:\n    os.chdir('{S}')\nos.system('git add -A')"),
    f'cd {S}; git -C ../../../mnt/project-files add -A',
    py(f"import subprocess\nsubprocess.run(['git', '-C', '{P}', 'add', '-A'])"), py(f"import subprocess\nsubprocess.run(['git', 'commit', '-m', 'x'], cwd='{P}')"),
    py(f"import subprocess\nfor r in ('{S}', '{P}'):\n    subprocess.run(['git', 'add', '-A'], cwd=r)"),
    py(f"import subprocess\nfor r in ('{P}', '{S}', '/zz'):\n    subprocess.run('git add -A', shell=True, cwd=r)"),
    py(f"import os\nfor r in ('{S}', '{P}'):\n    os.chdir(r); os.system('git add -A')"),
    py("import os\nos.system('git add -A')", P), py("import os\nos.system('git add -A'", P),
]
ALLOWED += [
    f"cat > /tmp/zz_t.py <<'EOF'\nREFUSED = [\n'cd {P} && git add -A && git commit -m x',\n]\ncd {P}\ngit commit -m x\nEOF\nwc -l /tmp/zz_t.py",
    py(f"p = 'a.py'; s = open(p).read()\ns = s.replace('cd {P}', 'cd {P}; git commit -m x')\nopen(p, 'w').write(s)"),
    f'cd {S} && git commit -m "stop cd {P} && git add -A\ncd {P}\ngit commit"', f"cd {S} && git commit -F - <<'EOF'\ncd {P}\ngit add -A\nEOF",
    f'cd {S} && git commit -m "$(cat <<\'EOF\'\ncd {P}; git add -A\nEOF\n)"', f'grep -rn "git commit" {P}/valuation/RULES.md', f'cd {P} && grep -n "x; git commit -m" valuation/a.py',
    f'. {P}/env.sh && cd {S} && git add -A', f'cp $(find {P} -name a.py) /tmp/; cd {S}; git add -A',
    f'cd -- {S} && git add -A', f'cd {S}; env -C {P} ls; git add -A',
    f'if c; then R=/tmp/a; else R={S}; fi; git -C $R add -A', f'cd {P}; if c; then ls; fi; cd {S}; git add -A', f'if [ -d {P} ]; then ls {P}; fi; cd {S}; git add -A',
    f'cd {S}; if [ ! -d x ]; then cd {P}; ls; exit 1; fi; git add -A', f'cd {P}; if c; then cd {S}; else cd /tmp/a; fi; git add -A', f'cd {S} || exit 1; git add -A',
    f'for d in {S} /tmp/a; do cd $d; git -C $d add -A; done', f'case $1 in a) cd {P}; ls;; esac',
    f'cd {P}; cd {S} || exit 1; git add -A', f'cd {P}; cd {S} || {{ echo no; exit 1; }}; git add -A', f'cd {P}; cd {S} && ls && git add -A && git commit -m x; git push', f'cd {P}; cd {S} || {{\necho no\nexit 1\n}}\ngit add -A',
    f'cd {P}; ls && cd {S} && git add -A', f'cd {P}; [ -d x ] && {{ cd {S}; git add -A; }}', f'cd {P}; if ls && cd {S}; then git add -A; fi', f'cd {P}; GIT_DIR={S}/.git git add x', f'GIT_DIR={P}/.git git log; cd {S}; git add -A',
    f'cd {S}; (cd {P} && ls) && git add -A', f'cd {S} && ls; git add -A', f'cd {P}; ls && cd {S} || exit 1; git add -A',
    f'(cd {P} && ls); git commit -m x', f'cd {S}; pushd {P}; ls; popd; git add -A', f'cd {S}; cd {P}; ls; cd -; git add -A', f'cd {P}; echo "git add -A"', f'rm -f {P}/scratch/x.txt', f'cd {P} && python3 valuation/safe_commit.py -m "git add x" a.py',
    f'sh {P}/valuation/vgit.sh status', f'sh {P}/valuation/vgit.sh reset -q HEAD -- a.py', f'for d in {S} /home/user/other; do cd $d; git add -A; done',
    f'cd {P} && git log --grep "git commit" -3', f'cp {P}/a.py /tmp/a.py && cd {S} && git add -A', 'git -C /mnt/project-files-copy add -A',
    f'cd {P} && git show HEAD:valuation/a.py > /tmp/a.py; cd {S}; git add plugins',
]


def test():
    missed, wrong = [c for c in REFUSED if not B(c)], [c for c in ALLOWED if B(c)]
    assert not missed and not wrong, f'missed: {missed}; false blocks: {wrong}'
    # 2026-12-22: an index of the caller's own leaves the shared one alone
    own = lambda c, i='/tmp/idx2': f'cd /mnt/project-files && GIT_INDEX_FILE={i} git {c}'
    for c in ('read-tree HEAD', 'add valuation/a.py', 'write-tree', 'read-tree -m HEAD'): assert not B(own(c)), c
    for c in ('read-tree -um HEAD', 'read-tree -u -m HEAD', 'commit -m x', 'update-ref HEAD abc', 'reset --hard'): assert B(own(c)), c
    for i in ('.git/index', '/mnt/attach/project-files/.git/index', '"$IDX"', '$(cat /tmp/which)'): assert B(own('add a.py', i)), i
    for c in ('(export GIT_INDEX_FILE=/tmp/i; git read-tree HEAD); git add a.py', 'GIT_INDEX_FILE=/tmp/i; git add a.py', 'GIT_INDEX_FILE=/tmp/i git add a.py; git add a.py',
              'export GIT_INDEX_FILE=/tmp/i; git read-tree HEAD; unset GIT_INDEX_FILE; git add a.py', 'export GIT_INDEX_FILE=/tmp/i; env -u GIT_INDEX_FILE git add a.py',
              'cd /tmp && GIT_INDEX_FILE=.git/index git -C /mnt/project-files add -A', 'ln -s /mnt/project-files/.git/index /tmp/i && GIT_INDEX_FILE=/tmp/i git add a.py',
              'ln -s /mnt/project-files/.git /tmp/g && GIT_INDEX_FILE=/tmp/g/index git add a.py', 'GIT_INDEX_FILE=/tmp/i env -u GIT_INDEX_FILE git add a.py', 'bash <<E\nexport GIT_INDEX_FILE=/tmp/i\nE\ngit add a.py'):
        assert B('cd /mnt/project-files && ' + c), c
    assert B('git commit -m x', cwd='/mnt/project-files/valuation')  # shell already inside the folder
    assert not B('git commit -m x', cwd='/home/user/portfolio-management-settings')
    assert not check('Edit', {'command': 'git -C /mnt/project-files commit'})
    import git_commit_check as g
    P = '/mnt/project-files'
    for c in (f'cd {P} && git status', f'git -C {P} status --short', f'cd {P}/valuation; git status --porcelain 2>/dev/null | head', f'cd {P} && git -c safe.directory=* status -s > /tmp/x'):
        assert 'vgit.sh status' in (check('Bash', {'command': c}) or ''), c
    for c in (f'cd {P} && git status --short -- valuation/a.py', f'cd {P} && git status valuation/a.py', f'sh {P}/valuation/vgit.sh status', 'cd /home/user/portfolio-management-settings && git status', 'echo "git status"'):
        assert not check('Bash', {'command': c}), c
    real, g.runs = g.runs, lambda *a: 1 / 0  # a reader failure falls back to the word test, never to open
    assert B(REFUSED[0]) and not B('ls /tmp')
    g.runs = real
    print('git_commit_check tests passed')


if __name__ == '__main__':
    test()
