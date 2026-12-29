"""RULES 56 (Kilian 2026-12-14): briefs carry only the rules their task acts on; a rule not listed goes to every task."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project_rules as P
n = 0
def ok(c, m):
    global n; n += 1; assert c, m
full = P.text()
sizes = {k: len(P.text(task=k)) for k in P.TASKS}
ok(all(sizes[k] < len(full) for k in P.TASKS), f'every task text is smaller than the full text: {sizes}')
ok(sizes['shard'] < sizes['text'] <= sizes['model'], f'shard < text <= model: {sizes}')
ok('\n41. ' not in P.text(task='model') and '\n7. ' in P.text(task='model'), 'thread-only rule 41 out, rule 7 in for the modeler')
ok('\n4. ' not in P.text(task='shard') and '\n54. ' in P.text(task='shard'), 'card rule out, rule 54 in for a citation shard')
ok(P._keep(999, 'model') and P._keep(999, 'shard') and P._keep(999, 'text'), 'an unlisted (new) rule goes to every task')
ok(P.text(short=True) == P.text(task='check'), 'old short=True = check')
print('test_project_rules:', n, 'checks ok')
