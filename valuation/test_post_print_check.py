"""python3 test_post_print_check.py"""
import post_print_check as p
L = {'X 2026-11-30': {'ours_eps': 1.234}}
good = '| Q | Ours | Street | Actual |\n|---|---|---|---|\n| Revenue | 10 | 9 | 11 |\n| EPS | 1.23 | 1.1 | 1.3 |\nWrong: the margin driver.'
assert p.problems('2026-12-01', 'X', {'what_changed': good}, '2026-11-30', L) == []
assert len(p.problems('2026-12-01', 'X', {'what_changed': good.replace('1.23', '1.20')}, '2026-11-30', L)) == 1
assert len(p.problems('2026-12-01', 'X', {'what_changed': good.replace('Wrong: the margin driver.', '')}, '2026-11-30', L)) == 1
assert len(p.problems('2026-12-01', 'X', {'what_changed': 'Revenue beat.'}, '2026-11-30', L)) == 5
assert p.problems('2026-12-01', 'X', {'what_changed': ''}, '', L) == []   # not a post-print round
print('post_print_check tests passed')
