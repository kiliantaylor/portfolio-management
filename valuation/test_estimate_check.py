"""Definition tests for estimate_check.py (RULES 46: estimate, don't zero)."""
import estimate_check as E

FAIL = ["Licensed amortization follows the licensed balance, which grew only +2.7% in the year to 9/30/26; no 2027 live-rights growth is counted because none is sized by a source.",
        "Germany's is not counted (no Germany revenue figure was found).",
        "NBA on Prime Video starts in Q4 (call, src 79) but no source sizes it.",
        "Two unsized forces are left out on both sides: custom-silicon mix and operating leverage.",
        "TXU's organic residential count growth (src 69) is not sized (no count disclosed).",
        "Interest-rate cap benefit left out (1 in Q1, strike and expiry not disclosed).",
        "Abbott share: none booked; the CEO's launches point to a gain, but no source sizes it.",
        "Timing and payments at zero because no source sizes them.",
        "FY27-FY29 held at the FY26 level: no source sizes a rising share;",
        "Not forecast: the rest of other income (filed other income less interest income: Q1 -1, Q2 +14, Q3 +49; FX, non-strategic investment income and other, no steady sign or size); its mean +20.7 a quarter is sized as an alternative."]
PASS = ["Excluded from non-GAAP EBIT; with sbc_treatment 'dilution' it enters no number.",
        "Equity remeasurement gains and FX are not forecast: they are marks with no expected value.",
        "Information only: net debt at the horizon is set to 0 because the adjustment carries the cash, counted once.",
        "No source sizes Abbott's Q4 test volume, so the booked +5% is estimated from the low end of Roche's outlook.",
        "Microsoft's delayed capacity (unsized by the call; estimate, flagged) adds $3.9B.",
        "The actual yields assume 0.52 throughout (no earlier share is disclosed).",
        "No source gives a forward opex plan, and the call names no further cut or rise.",
        "It had been held flat because no source was found; it now steps up with the disclosed ISO-NE prices.",
        "Kilian: 'never leave an item unsized because there is no source for it yet'.",
        "BEFORE (gate fix round 3): FY2027 +4.5% with an unsized +1pt for the formulary.",
        "The gate found the LightCounting series cited but unsized.",
        "Microsoft's 2026 base includes ~$3.9B of delayed third-party capacity (unsized by the call);",
        "Click-mix shares swept (no source splits Google's clicks by surface; screen on the set): research target (12m) 0.00% at every value, so the booked shares carry no value."]


def test_fail():
    for s in FAIL: assert E.phrases(s), s


def test_pass():
    for s in PASS: assert not E.phrases(s), (s, E.phrases(s))


def test_structural_zero():
    RI = dict(quarters=dict(labels=[f'Q{i}' for i in range(12)], actual=8),
              drivers=[dict(id='x', unit='$M', basis='estimate', quarters=[5, 6, 7, 8, 9, 10, 11, 12, 0, 0, 0, 0], derivation='built')])
    assert any(f['rule'] == 'no-estimate-zero' for f in E.structural(RI))
    RI['drivers'][0]['quarters'][8:] = [13, 14, 15, 16]
    assert not E.structural(RI)


if __name__ == '__main__':
    test_fail(); test_pass(); test_structural_zero(); print('ok')
