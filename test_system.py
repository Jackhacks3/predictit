#!/usr/bin/env python3
"""
Comprehensive System Test for PredictIt-Polymarket Arbitrage Scanner

Runs through all components to verify the entire system works correctly.
"""

import sys
from datetime import datetime

# Track test results
results = {
    "passed": 0,
    "failed": 0,
    "tests": []
}


def record_result(test_name: str, passed: bool, details: str = ""):
    """Record a test result."""
    results["tests"].append({
        "name": test_name,
        "passed": passed,
        "details": details
    })
    if passed:
        results["passed"] += 1
    else:
        results["failed"] += 1


def print_header(test_num: int, title: str):
    """Print a test section header."""
    print(f"\n{'=' * 70}")
    print(f"TEST {test_num}: {title}")
    print(f"{'=' * 70}")


def print_subtest(name: str, passed: bool):
    """Print a subtest result."""
    status = "PASS" if passed else "FAIL"
    symbol = "[OK]" if passed else "[X]"
    print(f"  {symbol} {name}: {status}")


# ============================================================================
# TEST 1: API Connectivity
# ============================================================================
def test_api_connectivity():
    print_header(1, "API Connectivity")

    # Test PredictIt
    print("\nTesting PredictIt API...")
    try:
        from src.clients.predictit import PredictItClient
        pi_client = PredictItClient()
        pi_markets = pi_client.get_all_markets()

        if len(pi_markets) > 0:
            print(f"  PredictIt: {len(pi_markets)} markets fetched")
            print(f"  First market: {pi_markets[0]['name'][:60]}...")
            print_subtest("PredictIt API", True)
            record_result("PredictIt API", True, f"{len(pi_markets)} markets")
        else:
            print("  ERROR: PredictIt returned 0 markets")
            print_subtest("PredictIt API", False)
            record_result("PredictIt API", False, "0 markets returned")
            return None, None

    except Exception as e:
        print(f"  ERROR: {type(e).__name__}: {e}")
        print_subtest("PredictIt API", False)
        record_result("PredictIt API", False, str(e))
        return None, None

    # Test Polymarket
    print("\nTesting Polymarket API...")
    try:
        from src.clients.polymarket import PolymarketClient
        pm_client = PolymarketClient()
        pm_markets = pm_client.get_all_markets(limit=100)

        if len(pm_markets) > 0:
            print(f"  Polymarket: {len(pm_markets)} markets fetched")
            print(f"  First market: {pm_markets[0]['question'][:60]}...")
            print_subtest("Polymarket API", True)
            record_result("Polymarket API", True, f"{len(pm_markets)} markets")
        else:
            print("  ERROR: Polymarket returned 0 markets")
            print_subtest("Polymarket API", False)
            record_result("Polymarket API", False, "0 markets returned")
            return pi_markets, None

    except Exception as e:
        print(f"  ERROR: {type(e).__name__}: {e}")
        print_subtest("Polymarket API", False)
        record_result("Polymarket API", False, str(e))
        return pi_markets, None

    return pi_markets, pm_markets


# ============================================================================
# TEST 2: Data Model Validation
# ============================================================================
def test_data_models():
    print_header(2, "Data Model Validation")

    try:
        from src.models.signals import (
            PredictItContract,
            PolymarketContract,
            MatchedPair,
            Signal,
        )

        # Create PredictItContract
        pi_contract = PredictItContract(
            market_id=8152,
            market_name="2028 Republican Presidential Nomination",
            contract_id=12345,
            contract_name="JD Vance",
            last_price=0.51,
            buy_yes_price=0.52,
            buy_no_price=0.49,
            url="https://www.predictit.org/markets/detail/8152"
        )
        assert pi_contract.market_id == 8152
        assert pi_contract.contract_name == "JD Vance"
        print(f"  PredictItContract: {pi_contract.contract_name} @ ${pi_contract.buy_yes_price}")

        # Create PolymarketContract
        pm_contract = PolymarketContract(
            condition_id="0xabc123",
            question="Will JD Vance win the 2028 Republican nomination?",
            slug="will-jd-vance-win-2028-republican-nomination",
            yes_price=0.515,
            no_price=0.485,
            volume=3_500_000.0
        )
        assert pm_contract.yes_price == 0.515
        assert pm_contract.volume == 3_500_000.0
        print(f"  PolymarketContract: {pm_contract.slug[:40]}... @ ${pm_contract.yes_price}")

        # Create MatchedPair
        pair = MatchedPair(
            predictit=pi_contract,
            polymarket=pm_contract,
            match_confidence=1.0
        )
        assert pair.match_confidence == 1.0
        assert pair.predictit.contract_name == "JD Vance"
        print(f"  MatchedPair: confidence={pair.match_confidence}")

        # Create Signal
        signal = Signal(
            timestamp=datetime.now(),
            market_name="2028 Republican Presidential Nomination",
            contract_name="JD Vance",
            predictit_price=0.52,
            polymarket_price=0.515,
            spread=-0.005,
            spread_pct=-0.96,
            net_ev=-0.01,
            net_ev_pct=-1.92,
            action="BUY_NO",
            confidence="LOW",
            predictit_url="https://www.predictit.org/markets/detail/8152",
            polymarket_slug="will-jd-vance-win-2028-republican-nomination"
        )
        assert signal.action == "BUY_NO"
        assert signal.confidence == "LOW"
        print(f"  Signal: {signal.action} - {signal.contract_name}")

        print("\n  Models OK")
        print_subtest("Data Models", True)
        record_result("Data Models", True)

    except Exception as e:
        print(f"\n  ERROR: {type(e).__name__}: {e}")
        print_subtest("Data Models", False)
        record_result("Data Models", False, str(e))


# ============================================================================
# TEST 3: Mappings Load
# ============================================================================
def test_mappings_load():
    print_header(3, "Mappings Load")

    try:
        from src.utils.config import load_mappings

        mappings = load_mappings()
        market_mappings = mappings.get("mappings", [])
        nickname_mappings = mappings.get("nickname_mappings", {})

        print(f"  Found {len(market_mappings)} market mappings")
        print(f"  Found {len(nickname_mappings)} nickname mappings")

        if len(market_mappings) < 3:
            print(f"\n  WARNING: Expected at least 3 mappings, got {len(market_mappings)}")
            print_subtest("Mappings Load", False)
            record_result("Mappings Load", False, f"Only {len(market_mappings)} mappings")
            return mappings

        print("\n  Market Mappings:")
        for m in market_mappings[:10]:  # Show first 10
            name = m.get("name", "Unknown")
            contracts = m.get("contracts", [])
            print(f"    - {name[:50]}: {len(contracts)} contract(s)")

        print_subtest("Mappings Load", True)
        record_result("Mappings Load", True, f"{len(market_mappings)} mappings")
        return mappings

    except Exception as e:
        print(f"\n  ERROR: {type(e).__name__}: {e}")
        print_subtest("Mappings Load", False)
        record_result("Mappings Load", False, str(e))
        return None


# ============================================================================
# TEST 4: Matcher Integration
# ============================================================================
def test_matcher_integration(mappings):
    print_header(4, "Matcher Integration")

    if mappings is None:
        print("  SKIPPED: No mappings loaded")
        record_result("Matcher Integration", False, "No mappings")
        return []

    try:
        from src.clients.predictit import PredictItClient
        from src.clients.polymarket import PolymarketClient
        from src.core.matcher import ContractMatcher

        print("  Fetching fresh market data...")
        pi_client = PredictItClient()
        pm_client = PolymarketClient()

        pi_markets = pi_client.get_all_markets()
        print(f"    PredictIt: {len(pi_markets)} markets")

        pm_markets = pm_client.get_all_markets(limit=2000)
        print(f"    Polymarket: {len(pm_markets)} markets")

        print("\n  Running matcher...")
        matcher = ContractMatcher(mappings)
        matched_pairs = matcher.match_contracts(pi_markets, pm_markets)

        print(f"\n  MATCHED PAIRS: {len(matched_pairs)}")

        if len(matched_pairs) == 0:
            print("\n  FAILURE: Zero matches found!")
            print("  This likely means market IDs or slugs are wrong.")

            # Debug info
            print("\n  Debug - Checking if mapped markets exist:")
            pi_ids = [m["id"] for m in pi_markets]
            pm_slugs = [m["slug"] for m in pm_markets]

            for mapping in mappings.get("mappings", [])[:5]:
                pi_id = mapping.get("predictit_market_id")
                pm_slug = mapping.get("polymarket_slug")
                pi_found = pi_id in pi_ids
                pm_found = pm_slug in pm_slugs
                print(f"    {mapping.get('name', 'Unknown')[:40]}:")
                print(f"      PredictIt ID {pi_id}: {'FOUND' if pi_found else 'NOT FOUND'}")
                print(f"      Polymarket slug: {'FOUND' if pm_found else 'NOT FOUND'}")

            print_subtest("Matcher Integration", False)
            record_result("Matcher Integration", False, "0 matches")
            return []

        # Display matched pairs
        print("\n  Matched Pair Details:")
        print("-" * 70)
        for i, pair in enumerate(matched_pairs[:15], 1):  # Show first 15
            pi = pair.predictit
            pm = pair.polymarket

            pi_price = pi.buy_yes_price or pi.last_price or 0
            pm_price = pm.yes_price

            print(f"  {i}. {pi.contract_name}")
            print(f"     Market: {pi.market_name[:45]}...")
            print(f"     PredictIt: ${pi_price:.2f}  |  Polymarket: ${pm_price:.4f}")
            print()

        print_subtest("Matcher Integration", True)
        record_result("Matcher Integration", True, f"{len(matched_pairs)} matches")
        return matched_pairs

    except Exception as e:
        print(f"\n  ERROR: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        print_subtest("Matcher Integration", False)
        record_result("Matcher Integration", False, str(e))
        return []


# ============================================================================
# TEST 5: Calculator Verification
# ============================================================================
def test_calculator():
    print_header(5, "Calculator Verification")

    try:
        from src.core.calculator import calculate_net_ev

        all_passed = True

        # Case A: buy_price=0.30, win_prob=0.40
        print("\n  Case A: buy_price=0.30, win_prob=0.40")
        result_a = calculate_net_ev(0.30, 0.40)

        # Expected gross profit if win: $1 - $0.30 = $0.70
        expected_gross = 0.70
        actual_gross = result_a["gross_profit_if_win"]
        gross_pass = abs(actual_gross - expected_gross) < 0.01
        print(f"    Gross profit if win: ${actual_gross:.4f} (expected ~${expected_gross:.2f}) {'PASS' if gross_pass else 'FAIL'}")

        # Expected net profit if win (with "standard" fee mode - 2.5% effective withdrawal fee):
        # $0.70 * 0.90 = $0.63, then ($0.30 + $0.63) * 0.975 - $0.30 = $0.6067
        expected_net = 0.6067
        actual_net = result_a["net_profit_if_win"]
        net_pass = abs(actual_net - expected_net) < 0.01
        print(f"    Net profit if win: ${actual_net:.4f} (expected ~${expected_net:.4f}) {'PASS' if net_pass else 'FAIL'}")

        # EV should be positive (around +$0.06)
        ev = result_a["expected_value"]
        ev_pass = ev > 0
        print(f"    Expected value: ${ev:.4f} (expected POSITIVE) {'PASS' if ev_pass else 'FAIL'}")

        case_a_pass = gross_pass and net_pass and ev_pass
        print(f"    Case A Overall: {'PASS' if case_a_pass else 'FAIL'}")
        all_passed = all_passed and case_a_pass

        # Case B: buy_price=0.50, win_prob=0.50
        print("\n  Case B: buy_price=0.50, win_prob=0.50")
        result_b = calculate_net_ev(0.50, 0.50)

        # EV should be negative (fees make 50/50 unprofitable)
        ev_b = result_b["expected_value"]
        ev_b_pass = ev_b < 0
        print(f"    Expected value: ${ev_b:.4f} (expected NEGATIVE) {'PASS' if ev_b_pass else 'FAIL'}")
        print(f"    Case B Overall: {'PASS' if ev_b_pass else 'FAIL'}")
        all_passed = all_passed and ev_b_pass

        # Summary
        if all_passed:
            print("\n  Calculator: ALL TESTS PASSED")
            print_subtest("Calculator", True)
            record_result("Calculator", True)
        else:
            print("\n  Calculator: SOME TESTS FAILED")
            print_subtest("Calculator", False)
            record_result("Calculator", False, "Some tests failed")

    except Exception as e:
        print(f"\n  ERROR: {type(e).__name__}: {e}")
        print_subtest("Calculator", False)
        record_result("Calculator", False, str(e))


# ============================================================================
# TEST 6: Full Scan
# ============================================================================
def test_full_scan(matched_pairs):
    print_header(6, "Full Scan (Detector)")

    if not matched_pairs:
        print("  SKIPPED: No matched pairs to scan")
        record_result("Full Scan", False, "No matched pairs")
        return []

    try:
        from src.core.detector import scan

        # Run with relaxed thresholds to catch everything
        print("  Running detector.scan() with relaxed thresholds...")
        print("    min_spread=0.01, min_ev=-1.0 (to catch all)")

        signals = scan(matched_pairs, min_spread_pct=0.01, min_ev_pct=-100.0)

        print(f"\n  Total signals generated: {len(signals)}")

        if signals:
            print("\n  Top Signal Details:")
            top = signals[0]
            print(f"    Contract: {top.contract_name}")
            print(f"    Market: {top.market_name[:50]}...")
            print(f"    Action: {top.action}")
            print(f"    PredictIt: ${top.predictit_price:.2f}")
            print(f"    Polymarket: ${top.polymarket_price:.4f}")
            print(f"    Spread: {top.spread_pct:+.2f}%")
            print(f"    Net EV: {top.net_ev_pct:+.2f}%")
            print(f"    Confidence: {top.confidence}")

            print_subtest("Full Scan", True)
            record_result("Full Scan", True, f"{len(signals)} signals")
        else:
            print("\n  WARNING: Zero signals even with relaxed thresholds")
            print("  Investigating why...")

            # Check if prices are available
            for pair in matched_pairs[:3]:
                pi = pair.predictit
                pm = pair.polymarket
                print(f"\n    {pi.contract_name}:")
                print(f"      PI buy_yes: {pi.buy_yes_price}")
                print(f"      PI last: {pi.last_price}")
                print(f"      PM yes: {pm.yes_price}")

            print_subtest("Full Scan", False)
            record_result("Full Scan", False, "0 signals with relaxed thresholds")

        return signals

    except Exception as e:
        print(f"\n  ERROR: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        print_subtest("Full Scan", False)
        record_result("Full Scan", False, str(e))
        return []


# ============================================================================
# TEST 7: Output Formatting
# ============================================================================
def test_output_formatting(signals):
    print_header(7, "Output Formatting")

    try:
        from src.core.detector import format_signal, display_signals

        if signals:
            print("  Testing format_signal()...")
            formatted = format_signal(signals[0])
            assert len(formatted) > 100, "Formatted output too short"
            print("    format_signal() OK")

            print("\n  Testing display_signals() (showing 1 signal)...")
            display_signals(signals[:1])
            print("    display_signals() OK")

        else:
            print("  No signals to format, testing with empty list...")
            display_signals([])
            print("    display_signals([]) OK")

        print("\n  Display OK")
        print_subtest("Output Formatting", True)
        record_result("Output Formatting", True)

    except Exception as e:
        print(f"\n  ERROR: {type(e).__name__}: {e}")
        print_subtest("Output Formatting", False)
        record_result("Output Formatting", False, str(e))


# ============================================================================
# SUMMARY
# ============================================================================
def print_summary():
    print("\n")
    print("#" * 70)
    print("#" + " " * 68 + "#")
    print("#" + "SYSTEM TEST SUMMARY".center(68) + "#")
    print("#" + " " * 68 + "#")
    print("#" * 70)

    total = results["passed"] + results["failed"]
    print(f"\n  Total Tests: {total}")
    print(f"  Passed: {results['passed']}")
    print(f"  Failed: {results['failed']}")

    print("\n  Results by Test:")
    print("-" * 50)
    for test in results["tests"]:
        status = "PASS" if test["passed"] else "FAIL"
        symbol = "[OK]" if test["passed"] else "[X]"
        details = f" ({test['details']})" if test["details"] else ""
        print(f"  {symbol} {test['name']}: {status}{details}")

    print("\n" + "-" * 50)
    if results["failed"] == 0:
        print("  STATUS: ALL SYSTEMS OPERATIONAL")
        print("-" * 50)
        return 0
    else:
        print(f"  STATUS: {results['failed']} TEST(S) FAILED")
        print("-" * 50)
        return 1


# ============================================================================
# MAIN
# ============================================================================
def main():
    print("\n")
    print("*" * 70)
    print("*" + " " * 68 + "*")
    print("*" + "PREDICTIT-POLYMARKET ARBITRAGE SCANNER".center(68) + "*")
    print("*" + "Comprehensive System Test".center(68) + "*")
    print("*" + " " * 68 + "*")
    print("*" * 70)
    print(f"\nTimestamp: {datetime.now().isoformat()}")

    # Run tests
    pi_markets, pm_markets = test_api_connectivity()

    if pi_markets is None or pm_markets is None:
        print("\n\nCRITICAL: API connectivity failed. Stopping tests.")
        return print_summary()

    test_data_models()

    mappings = test_mappings_load()

    matched_pairs = test_matcher_integration(mappings)

    test_calculator()

    signals = test_full_scan(matched_pairs)

    test_output_formatting(signals)

    return print_summary()


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
