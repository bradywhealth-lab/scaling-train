"""
test_math.py - Tests for the math functions.

Run with:  python3 -m pytest tests/test_math.py -v
   or:     python3 tests/test_math.py

These tests verify the core math is correct BEFORE you risk real money.
"""
import sys
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from src.utils.kelly import kelly_bet_size
from src.utils.math_helpers import expected_value, is_arbitrage, lmsr_probability


def test_expected_value_positive():
    """If you think 70% and market says 50%, EV should be positive."""
    ev = expected_value(0.70, 0.50)
    assert ev > 0, f"EV should be positive, got {ev}"
    print(f"✅ EV(prob=70%, price=$0.50) = ${ev:.4f} per share")


def test_expected_value_negative():
    """If you think 30% and market says 50%, EV should be negative."""
    ev = expected_value(0.30, 0.50)
    assert ev < 0, f"EV should be negative, got {ev}"
    print(f"✅ EV(prob=30%, price=$0.50) = ${ev:.4f} per share (correctly negative)")


def test_expected_value_breakeven():
    """If your probability matches the price, EV should be ~zero."""
    ev = expected_value(0.50, 0.50)
    assert abs(ev) < 0.001, f"EV should be ~0 at breakeven, got {ev}"
    print(f"✅ EV(prob=50%, price=$0.50) = ${ev:.4f} (breakeven)")


def test_kelly_positive_edge():
    """Kelly should recommend a bet when you have an edge."""
    result = kelly_bet_size(0.70, 0.50, bankroll=1000.0, kelly_fraction=0.25)
    assert result["should_bet"] is True
    assert result["bet_size"] > 0
    assert result["edge"] > 0
    print(f"✅ Kelly(70% vs $0.50, $1000 bankroll, quarter-Kelly):")
    print(f"   Bet: ${result['bet_size']:.2f} | Edge: {result['edge']:.2%} "
          f"| Fraction: {result['fraction']:.2%}")


def test_kelly_no_edge():
    """Kelly should NOT recommend betting when market is correct."""
    result = kelly_bet_size(0.50, 0.50, bankroll=1000.0, kelly_fraction=0.25)
    assert result["should_bet"] is False
    assert result["bet_size"] == 0
    print(f"✅ Kelly correctly says don't bet when no edge")


def test_kelly_negative_edge():
    """Kelly should NOT bet when market is overpriced."""
    result = kelly_bet_size(0.30, 0.50, bankroll=1000.0, kelly_fraction=0.25)
    assert result["should_bet"] is False
    print(f"✅ Kelly correctly rejects negative edge (30% vs $0.50)")


def test_arbitrage_exists():
    """Detect arbitrage when YES + NO < $1.00."""
    result = is_arbitrage(0.45, 0.50)
    assert result["is_arb"] is True
    assert result["profit_per_pair"] > 0
    print(f"✅ Arbitrage found: YES=$0.45 + NO=$0.50 = ${result['total_cost']:.2f}")
    print(f"   Guaranteed profit: ${result['profit_per_pair']:.4f} "
          f"({result['return_pct']:.2f}%)")


def test_no_arbitrage():
    """No arbitrage when prices are fair."""
    result = is_arbitrage(0.55, 0.45)
    assert result["is_arb"] is False
    print(f"✅ Correctly no arb: YES=$0.55 + NO=$0.45 = $1.00")


def test_lmsr_probability():
    """LMSR probabilities should sum to 1.0."""
    quantities = [100, 100]
    p0 = lmsr_probability(quantities, 0)
    p1 = lmsr_probability(quantities, 1)
    total = p0 + p1
    assert abs(total - 1.0) < 0.001, f"LMSR probs should sum to 1, got {total}"
    print(f"✅ LMSR probabilities: {p0:.4f} + {p1:.4f} = {total:.4f}")


def test_kelly_small_bankroll():
    """Quarter-Kelly on $50 with small edge should give tiny bet."""
    result = kelly_bet_size(0.55, 0.50, bankroll=50.0, kelly_fraction=0.25)
    if result["should_bet"]:
        assert result["bet_size"] <= 50.0
    print(f"✅ Small bankroll Kelly: ${result['bet_size']:.2f} on $50 bankroll")


# ─── Run all tests ───────────────────────────────────────
if __name__ == "__main__":
    print("\n" + "=" * 50)
    print("  👑 KING MONEY MAKER — Math Tests")
    print("=" * 50 + "\n")
    
    tests = [
        test_expected_value_positive,
        test_expected_value_negative,
        test_expected_value_breakeven,
        test_kelly_positive_edge,
        test_kelly_no_edge,
        test_kelly_negative_edge,
        test_arbitrage_exists,
        test_no_arbitrage,
        test_lmsr_probability,
        test_kelly_small_bankroll,
    ]
    
    passed = 0
    failed = 0
    for test in tests:
        try:
            test()
            passed += 1
        except AssertionError as e:
            print(f"❌ FAILED: {test.__name__} — {e}")
            failed += 1
        except Exception as e:
            print(f"❌ ERROR: {test.__name__} — {e}")
            failed += 1
        print()
    print("=" * 50)
    print(f"  Results: {passed} passed, {failed} failed")
    if failed == 0:
        print("  🎉 All tests passed! Math is solid.")
    else:
        print("  ⚠️  Some tests failed. Fix before trading!")
    print("=" * 50 + "\n")
