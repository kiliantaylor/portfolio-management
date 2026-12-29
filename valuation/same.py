"""One way to say two figures are the same (RULES 54): exact equality, after putting both through the same rounding when one
side is a printed figure. No tolerance anywhere.

  printed(x, dec)            x rounded half-up to `dec` decimals, as a Decimal (the way a filing or page prints it)
  decimals(x)                the decimals x is written with ('64282.75' -> 2, 64283.0 -> 1, 55192 -> 0, 1e-05 -> 5)
  same_printed(a, b, dec)    a and b print the same at `dec` decimals (default: the coarser of the two as written)
  same_rounded(ours, shown)  `ours` printed at the decimals `shown` is written with equals `shown` exactly
  is_rounding_of(v, a)       v is a rounded copy of a (at v's decimals, or a's significant digits)
  exact_sum / exact          sums and ratios of written figures as exact fractions
  float_eq(a, b)             one formula, two arithmetic engines (Sheet vs engine): 64 ulp, the only float bound allowed
Tests: python3 valuation/test_tolerance_check.py
"""
import functools
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation


def _d(x):
    if isinstance(x, Decimal): return x
    if isinstance(x, int) and not isinstance(x, bool): return Decimal(x)
    try: return Decimal(x.strip().replace(',', '')) if isinstance(x, str) else Decimal(repr(float(x)))
    except (InvalidOperation, ValueError, TypeError): raise ValueError(f'not a number: {x!r}')


def decimals(x):
    e = _d(x).as_tuple().exponent  # as written: a string keeps its zeros, a float its repr (64283.0 -> 1, 55192 -> 0)
    return max(0, -e) if isinstance(e, int) else 0


@functools.lru_cache(1 << 17, typed=True)  # source: memory only, about 20 MB when full; typed keeps 1, 1.0 and '1' apart
def _printed(x, dec): return _d(x).quantize(Decimal(1).scaleb(-dec), rounding=ROUND_HALF_UP)


def printed(x, dec):
    """Worked out once a figure: a check of one model asks for the same few thousand figures millions of times (2026-12-24)."""
    return _printed(x, dec) if type(x) in (float, int, str) and x != 0 else _printed.__wrapped__(x, dec)  # 0.0 and -0.0 are equal but print apart


def same_printed(a, b, dec=None):
    if dec is None: dec = min(decimals(a), decimals(b))
    return printed(a, dec) == printed(b, dec)


def same_rounded(ours, shown):
    return printed(ours, decimals(shown)) == _d(shown)


def sig(x, n):
    """x rounded half-up to n significant digits, as a Decimal."""
    d = _d(x)
    if d == 0: return d
    return d.quantize(Decimal(1).scaleb(d.adjusted() - n + 1), rounding=ROUND_HALF_UP)


def is_rounding_of(v, a, min_sig=3):
    """v as written is a rounded copy of a: a printed at v's own written decimals, or a at some n >= min_sig significant digits,
    equals v exactly. Exact equality of the same rounding, never a band (RULES 54). min_sig=None: only a printed at v's own
    written decimals (no significant-digit floor; Kilian 2026-12-21 on unsourced cutoffs: "GET RID OF THEM")."""
    dv = _d(v)
    if printed(a, decimals(v)) == dv: return True
    if min_sig is None: return False
    return any(sig(a, n) == dv for n in range(min_sig, 18))


def written_decimals(v, like=()):
    """v's written decimals. A whole float's '.0' is how a float prints, not a written digit, and does not say how v was rounded;
    the figures v would be a copy of do (a guide copy is written at the guide's precision): a whole float is read at the finest
    written decimals among like (0 for a whole figure), 0 when like is empty. Anything else: decimals(v). Design review 2026-12-21
    (CRDO Q2 FY27 revenue 540.0 = guide midpoint x beat 540.12); no digit floor (Kilian 2026-12-21 "GET RID OF THEM")."""
    if isinstance(v, float) and v.is_integer():
        return max([0 if (isinstance(x, float) and x.is_integer()) else decimals(x) for x in like if x is not None] or [0])
    return decimals(v)


def _unit_exp(x):
    """The exponent of a figure's own unit: its last nonzero digit if whole (22800 -> 2), its last written decimal if not."""
    d = _d(x)
    if d == d.to_integral_value(): return max(0, d.normalize().as_tuple().exponent)
    return -decimals(x)


def _evidence(like):
    """Figures that show how coarsely a quantity is written: zeros say nothing; beside a fractional figure a whole float's '.0'
    is how a float prints, so it is left out too."""
    L = [x for x in like if x is not None and x != 0]
    if any(_d(x) != _d(x).to_integral_value() for x in L): L = [x for x in L if not (isinstance(x, float) and x.is_integer())]
    return L


def is_copy(v, a, like=(), ends=None):
    """v as written is a rounded copy of a (design review 2026-12-21, no digit floor: Kilian 2026-12-21 "GET RID OF THEM"):
    a printed at v's written decimals (written_decimals) equals v; and, when ends (the guide's own low and high) are given and v
    is whole, a rounded half-up at a coarser unit up to the lesser of v's last nonzero digit and U equals v, where U is the
    coarsest unit every like figure is a multiple of (the rounding habit the figures show). A coarse unit is not used where an
    end that is a different figure from a also rounds to v (v could be that end). For detectors only; acceptance tests keep
    is_rounding_of."""
    dv = _d(v)
    if printed(a, written_decimals(v, like)) == dv: return True
    if ends is None or not (isinstance(v, (int, float)) and float(v).is_integer()) or v == 0: return False
    ev = _evidence(like)
    if not ev: return False
    top = min(_unit_exp(v), min(_unit_exp(x) for x in ev))
    base = -written_decimals(v, like)
    for e in range(max(base + 1, 1), top + 1):
        q = lambda x: _d(x).quantize(Decimal(1).scaleb(e), rounding=ROUND_HALF_UP)
        if q(a) != dv: continue
        if any(x is not None and _d(x) != _d(a) and q(x) == dv for x in ends): continue
        return True
    return False


def exact_sum(xs):
    """The sum of figures as written (Fractions of their decimal text): 0.1 + 0.2 + 0.7 == 1 exactly."""
    from fractions import Fraction
    return sum((Fraction(str(_d(x))) for x in xs), Fraction(0))


def exact(x):
    """x as written, as an exact Fraction (for exact ratios of written figures)."""
    from fractions import Fraction
    return Fraction(str(_d(x)))



EPS = 2.220446049250313e-16  # sys.float_info.epsilon: one unit in the last place of a double at 1.0


def float_eq(a, b, terms=()):
    """The same formula evaluated by two arithmetic engines (a LibreOffice recalculation vs the Python engine): equal but for
    the order of floating-point operations, i.e. within 64 units in the last place (1.4e-14 relative; 0.0000000035 cents on
    a $250 target). Not a figure tolerance: two engines cannot round each operation identically. Use only across two engines.
    terms: the numbers a sum was made of. A sum rounds at the size of its largest term, not of its result: Intel's Q4 FY2028
    free cash flow, -68.3 from a 6,656 capex and three more terms, came out 2e-12 apart and was refused (2026-12-28)."""
    a, b = float(a), float(b)
    return a == b or abs(a - b) <= 64 * EPS * max(abs(a), abs(b), *(abs(float(t)) for t in terms))  # tol-ok: float two engines' operation-order rounding, 64 ulp; source: RULES 54 (the 64 last places, unchanged)


def rounds_to_parts(total, parts, dec, fixed=0):
    """True when `total` can be the exact sum of values that print as `parts` at `dec` decimals: it lies in the exact
    interval [sum(part - half unit), sum(part + half unit)], in fractions. Each stored part is a printed figure, so
    this is the set of totals those prints allow, not a tolerance (RULES 54)."""
    from fractions import Fraction
    h = Fraction(1, 2 * 10 ** dec)
    s = sum((exact(p) for p in parts), Fraction(0)) + fixed   # fixed: the exact part of the total with no rounding (reported quarters)
    return s - len(parts) * h <= exact(total) <= s + len(parts) * h


def printed_range(x):
    """(lo, hi) exact Fractions: every value that prints as x at the decimals x is written with (half-up)."""
    from fractions import Fraction
    h = Fraction(1, 2 * 10 ** decimals(x))
    return exact(x) - h, exact(x) + h


def parts_add_up(total, parts):
    """Stored (printed) parts can add to a stored (printed) total: the exact range of each, summed, meets the total's range."""
    lo = sum(printed_range(p)[0] for p in parts); hi = sum(printed_range(p)[1] for p in parts)
    tl, th = printed_range(total)
    return tl <= hi and lo <= th
