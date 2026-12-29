"""quarter_path.denton_no_reversal: totals kept, no fall without a cause, falls allowed where a year's total is lower (2026-12-24)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quarter_path as QP
two = lambda a, b: [(0, 4, a), (4, 8, b)]
keeps = lambda x, y: all(round(sum(x[a:e]), 1) == round(t, 1) for a, e, t in y)
falls = lambda x, a: [i for i, (p, q) in enumerate(zip([a] + x, x)) if q < p - 1e-6]


def test_broadcom():
    y = two(216096.5, 224089.0); a = 41117.4; assert falls(QP.denton(a, [1.] * 8, y), a); x = QP.denton_no_reversal(a, [1.] * 8, y); assert keeps(x, y) and not falls(x, a); return x


def test_lower_year_may_fall():
    y = two(400., 300.); x = QP.denton_no_reversal(90., [1.] * 8, y); assert keeps(x, y) and falls(x, 90.) and not [i for i in falls(x, 90.) if i < 4]; return x


def test_dated_cut_stays():
    I = [1., 1., .5, 1., 1., 1., 1., 1.]; y = two(400., 480.); x = QP.denton_no_reversal(100., I, y); r = [v / i for v, i in zip(x, I)]; assert keeps(x, y) and x[2] < x[1] and not falls(r, 100.); return x


def test_same_as_denton_when_nothing_falls():
    y = two(460., 540.); p = QP.denton(100., [1.] * 8, y); assert not falls(p, 100.); assert p == QP.denton_no_reversal(100., [1.] * 8, y); return p


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): print(k, [round(v, 1) for v in f()])
