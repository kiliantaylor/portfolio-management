"""Definition tests for share_check.py (RULES 50: round shares and one-period ratios need a source)."""
import share_check as S

# NVDA round 2026-12-04 (Kilian 2026-12-10) and its own audit, verbatim from runs/2026-12-04/NVDA/supervisor.json
FAIL = {
    'round-share': [
        "Half of TPU growth off ACIE: the Piper/Evercore totals [src 181] are displaced from ACIE at half.",
        "Quarter of TPU growth off ACIE: Anthropic runs its TPUs through Google (src 180), so a quarter fits.",
        "FY29 0.718 (ESTIMATE, RULES 46, 2026-12-09: the two CY2028 forces sized and netted on FY28's 0.72): memory relief +1.5 pt = half of the 3.0 pt memory step in FY28 (0.72 vs the Q1-Q2 FY27 75.0%), because TrendForce's base case has conventional DRAM contract prices 'declining across all product categories beginning in 1Q28' (2026-11-27 [src 274]) while HBM is contracted ahead.",
        "We assume 50% of neocloud TPU buyers would otherwise buy NVIDIA.",
        "The licensing step is taken at 0.5 of the FY26 gain.",
        "Revenue splits 50/50 between the two plants.",
        "A third of the backlog converts in FY28.",
        "HBM cost relief x 0.5 in FY29.",
        "A quarter of FY2028 revenue shifts to the new plant.",
        "Gaming takes a quarter of the consumer path's growth.",
    ],
    'one-point-ratio': [
        "Two timing terms are then estimated from the filed accounts (RULES 46, 2026-12-09): (1) taxes payable grow with tax: payable 6,660 at 2026-10-25 is 0.485 of Q3 FY2027 book tax 13,730 [src 276]; held at that ratio, 0.485 of each quarter's rise in book tax is still unpaid at quarter end.",
        "plus RTX Spark's first full quarter (on sale October 16 [src 275], i.e. Q3 carried only launch sell-in), taken at the size of Q3's gain over its seasonal level, 8,218 - 7,198 x 27.05 / 24.60 = 303.1 (estimate, low confidence: the CFO credits Q3's gain to Blackwell workstations and Physical AI edge compute [src 149], so Spark's step is taken at that scale, not more).",
        "The attach rate is set from Q2 FY2027 alone.",
    ],
}
PASS = [
    "current fiscal year FY27 ($9.31 S&P Global consensus via Stock Analysis [src 129], half already reported) = 25.4x",
    "current fiscal-year basis with half the year reported; not comparable with NTM",
    "2 tranches over ~6 weeks: half now, half after the Oct 27-30 hyperscaler capex guides",
    "HBM +50% in 2027 (TrendForce [src 69]); IDC: no memory relief before end-2027.",
    "FY28 0.72 is the 0.5 pt memory-cost haircut below it (HBM +50% in 2027, TrendForce 2026-08-25, 'HBM Prices Potentially Up 50%+ in 2027' [src 69]).",
    "Every reported quarter's Zacks residual is named to half a cent.",
    "Demand lands in the second half of FY2028 and the back half of next year.",
    "Q4 is the fourth quarter of FY2027 and the first half of FY2028 is guided.",
    "Piper estimates half of external TPU volume goes to neoclouds [src 181], so half of TPU growth comes off ACIE.",
    "Management said 'about half of the backlog ships next year' (call, src 12).",
    "The payable ratio is fitted on the last 8 quarters' filed payables (src 276): 0.41.",
    "Displacement share swept from a quarter to three-quarters of TPU growth: target $240-$246 (judgment_check.py).",
    "Window 0.25 (Kilian's NVDA timing card 2026-11-04, option 'Window 0.25'): a quarter of the early-stage Texas/PJM deployments delayed.",
    "GAMING 1,959.7 = Q3 gaming ~1,835.2 (84% of 2,184.8) x 1.0678, one quarter of the +30% a year FY2027 gaming path below (src 51).",
    "CONSUMER 467.0 = Q3 consumer ~349.6 (16%) x 1.1502 (one quarter of the +75% a year FY2027 consumer path: new advertisers, src 51).",
    "5.64% Q3 FY2027 alone: no established trend, so the 9M FY2027 accrual rate is used.",
    "Rather than half of the step, the conventional-DRAM share of memory cost (src 274) sizes the relief.",
    "Kilian: 'half of TPU growth off ACIE is assumed'.",
]


def test_fail():
    for k, L in FAIL.items():
        for s in L:
            got = [p[0] for p in S.text_problems(s)]
            assert k in got, (k, s, S.text_problems(s))


def test_pass():
    for s in PASS: assert not S.text_problems(s), (s, S.text_problems(s))


def test_card_option_label():
    d = dict(judgment_calls_for_kilian=[dict(question='1. TPU vs ACIE', options=[
        dict(label='Half of TPU growth off ACIE', reasoning='Piper/Evercore give totals only [src 181].'),
        dict(label='Hyperscale only', reasoning='Kilian 11-18 placement.')])])
    P = S.card_problems(d)
    assert len(P) == 1 and P[0]['rule'] == 'round-share' and 'option 0' in P[0]['where'], P


if __name__ == '__main__':
    test_fail(); test_pass(); test_card_option_label(); print('ok')
