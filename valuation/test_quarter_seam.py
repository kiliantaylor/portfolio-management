"""Definition tests for quarter_seam.py and quarter_path.py (RULES 8: no unsourced step at a fiscal-year start)."""
import quarter_seam as QS, quarter_path as QP

L = [f'Q{k} FY{y}' for y in range(2025, 2030) for k in range(1, 5)]
FILED = [4100, 4400, 5200, 6460, 8400, 10800, 16700, 21496]  # AVGO AI revenue FY25-FY26 (round 2026-11-20)
# AVGO round 2026-11-20 as booked before 2026-12-15: each year spread at fixed shares
SAW = FILED + [19841.1, 20786.8, 24704.3, 33687.1, 28890.7, 36786.3, 43182.7, 53058.6, 26091.1, 33286.1, 41690.2, 53180.1]


def test_avgo_sawtooth_refused():
    p = QS.series_problems('ai_rev', SAW, L, 7)
    assert {f['key'].split(':')[-1] for f in p} >= {'Q1 FY2028', 'Q1 FY2029'}


def test_copied_flat_years_with_step_refused():
    q = FILED + [21496.0] * 4 + [19000.0] * 4 + [19000.0] * 4
    assert [f['key'].split(':')[-1] for f in QS.series_problems('x', q, L, 8)] == ['Q1 FY2028']


def test_cited_step_passes():
    q = FILED + [21496.0] * 4 + [19000.0] * 4 + [19000.0] * 4
    assert not QS.series_problems('x', q, L, 8, {'Q1 FY2028': 'price rise from January 2028 (src 12)'})
    assert QS.series_problems('x', q, L, 8, {'Q1 FY2028': 'judgment'})


def test_filed_seasonal_drop_passes():
    q = [100, 110, 120, 150, 120, 132, 144, 180] + [144, 158, 173, 216] * 3
    assert not QS.series_problems('x', q, L, 8)


def test_continuous_path_passes_and_keeps_totals():
    yrs = [(0, 4, 98454.0), (4, 8, 161918.3), (8, 12, 154247.5)]
    x = QP.rounded(QP.denton(21496.0, [1.0] * 12, yrs), yrs)
    for a, e, t in yrs: assert round(sum(x[a:e]), 1) == t
    # AVGO as rebuilt 2026-12-15 (FY27 keeps its dated cuts as the indicator)
    fixed = [23462.6, 21284.5, 23476.4, 30230.5, 36396.2, 40495.9, 42529.4, 42496.8, 40398.2, 38824.2, 37774.9, 37250.2]
    assert not QS.series_problems('ai_rev', FILED + fixed, L, 7)
