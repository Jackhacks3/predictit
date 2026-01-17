#!/usr/bin/env python3
"""
System Evaluation Script
Analyzes the arbitrage scanner for production readiness.
"""

from dotenv import load_dotenv
load_dotenv()

from src.clients.predictit import PredictItClient
from src.clients.polymarket import PolymarketClient
from src.core.matcher import ContractMatcher
from src.core.calculator import calculate_net_ev, calculate_spread
from src.utils.config import load_mappings


def main():
    print("=" * 80)
    print("COMPREHENSIVE SYSTEM EVALUATION")
    print("=" * 80)

    # Load data
    print("\nLoading data...")
    mappings = load_mappings()
    pi_client = PredictItClient()
    pm_client = PolymarketClient()
    matcher = ContractMatcher(mappings)

    pi_markets = pi_client.get_all_markets()
    pm_markets = pm_client.get_all_markets(limit=2000)
    matched_pairs = matcher.match_contracts(pi_markets, pm_markets)

    print(f"PredictIt Markets: {len(pi_markets)}")
    print(f"Polymarket Markets: {len(pm_markets)}")
    print(f"Matched Pairs: {len(matched_pairs)}")

    # Analyze ALL pairs
    print("\n" + "=" * 80)
    print("FULL PRICE ANALYSIS - ALL MATCHED PAIRS")
    print("=" * 80)

    analysis_results = []

    for pair in matched_pairs:
        pi = pair.predictit
        pm = pair.polymarket

        pi_yes = pi.buy_yes_price or pi.last_price or 0
        pm_yes = pm.yes_price

        if pi_yes > 0 and pm_yes > 0:
            spread = calculate_spread(pi_yes, pm_yes)
            ev_yes = calculate_net_ev(pi_yes, pm_yes)

            no_price = 1.0 - pi_yes
            no_win_prob = 1.0 - pm_yes
            ev_no = calculate_net_ev(no_price, no_win_prob)

            best_ev = max(ev_yes['ev_percentage'], ev_no['ev_percentage'])
            best_action = 'BUY_YES' if ev_yes['ev_percentage'] > ev_no['ev_percentage'] else 'BUY_NO'

            analysis_results.append({
                'name': pi.contract_name,
                'market': pi.market_name[:40],
                'pi_yes': pi_yes,
                'pm_yes': pm_yes,
                'spread_pct': spread['percentage_spread'],
                'ev_yes_pct': ev_yes['ev_percentage'],
                'ev_no_pct': ev_no['ev_percentage'],
                'best_action': best_action,
                'best_ev': best_ev,
                'volume': pm.volume,
                'breakeven_yes': ev_yes['breakeven_probability'],
                'breakeven_no': ev_no['breakeven_probability'],
            })

    # Sort by best EV
    analysis_results.sort(key=lambda x: x['best_ev'], reverse=True)

    # Print detailed analysis
    print(f"\n{'Contract':<20} {'PI':>6} {'PM':>6} {'Spread':>8} {'EV_YES':>8} {'EV_NO':>8} {'Best':>8} {'Volume':>12}")
    print("-" * 90)

    for r in analysis_results:
        print(f"{r['name']:<20} {r['pi_yes']:>6.2f} {r['pm_yes']:>6.4f} {r['spread_pct']:>+7.1f}% {r['ev_yes_pct']:>+7.2f}% {r['ev_no_pct']:>+7.2f}% {r['best_action']:>8} ${r['volume']:>10,.0f}")

    # Key findings
    print("\n" + "=" * 80)
    print("KEY FINDINGS")
    print("=" * 80)

    positive_ev = [r for r in analysis_results if r['best_ev'] > 0]
    high_ev = [r for r in analysis_results if r['best_ev'] >= 3.0]
    very_high_ev = [r for r in analysis_results if r['best_ev'] >= 5.0]
    high_volume = [r for r in analysis_results if r['volume'] >= 100000]

    print(f"\nOpportunity Summary:")
    print(f"  Positive EV (>0%):  {len(positive_ev)}/{len(analysis_results)}")
    print(f"  High EV (>=3%):     {len(high_ev)}/{len(analysis_results)}")
    print(f"  Very High EV (>=5%): {len(very_high_ev)}/{len(analysis_results)}")
    print(f"  High Volume (>$100k): {len(high_volume)}/{len(analysis_results)}")

    if positive_ev:
        avg_ev = sum(r['best_ev'] for r in positive_ev) / len(positive_ev)
        max_ev = max(r['best_ev'] for r in positive_ev)
        print(f"\n  Average positive EV: {avg_ev:.2f}%")
        print(f"  Maximum EV found: {max_ev:.2f}%")

    # Problem identification
    print("\n" + "=" * 80)
    print("PROBLEM ANALYSIS")
    print("=" * 80)

    # Check price alignment
    aligned = [r for r in analysis_results if abs(r['spread_pct']) < 5]
    misaligned = [r for r in analysis_results if abs(r['spread_pct']) >= 5]

    print(f"\nPrice Alignment:")
    print(f"  Closely aligned (<5% spread): {len(aligned)}/{len(analysis_results)}")
    print(f"  Significant spread (>=5%): {len(misaligned)}/{len(analysis_results)}")

    if misaligned:
        print("\n  Contracts with significant spread:")
        for r in sorted(misaligned, key=lambda x: abs(x['spread_pct']), reverse=True)[:5]:
            print(f"    {r['name']}: PI={r['pi_yes']:.2f} PM={r['pm_yes']:.4f} Spread={r['spread_pct']:+.1f}%")

    # Why EV is low despite spread
    print("\n" + "=" * 80)
    print("WHY EV IS LOW DESPITE SPREADS")
    print("=" * 80)

    for r in analysis_results[:3]:
        print(f"\n{r['name']}:")
        print(f"  PredictIt YES: ${r['pi_yes']:.2f}")
        print(f"  Polymarket YES: ${r['pm_yes']:.4f}")
        print(f"  Spread: {r['spread_pct']:+.1f}%")
        print(f"  ")
        print(f"  BUY_YES Analysis:")
        print(f"    Win prob (PM): {r['pm_yes']*100:.1f}%")
        print(f"    Breakeven prob needed: {r['breakeven_yes']*100:.1f}%")
        print(f"    EV: {r['ev_yes_pct']:+.2f}%")
        print(f"  ")
        print(f"  BUY_NO Analysis:")
        print(f"    Win prob (PM): {(1-r['pm_yes'])*100:.1f}%")
        print(f"    Breakeven prob needed: {r['breakeven_no']*100:.1f}%")
        print(f"    EV: {r['ev_no_pct']:+.2f}%")

    # Recommendations
    print("\n" + "=" * 80)
    print("RECOMMENDATIONS FOR PRODUCTION READINESS")
    print("=" * 80)

    print("""
1. COVERAGE GAP: Only 14 contract mappings exist
   - PredictIt has 218 markets with many more contracts
   - Need automated mapping or expanded manual mappings
   - Potential: 50+ more matchable contracts

2. THRESHOLD ISSUE: Current thresholds may be too low
   - Default MIN_SPREAD=5%, MIN_EV=3%
   - But fees eat ~12.5% of profits
   - Recommend: MIN_SPREAD=10%, MIN_EV=5% for actionable signals

3. FEE MODEL: Current "standard" mode uses 2.5% withdrawal fee
   - Conservative mode (5% full fee) may be more realistic
   - Consider making this configurable per trade

4. MISSING FEATURES FOR PRODUCTION:
   - Order book depth analysis (liquidity check)
   - Historical price tracking (trend detection)
   - Position tracking with P&L
   - Risk limits and position sizing rules
   - Duplicate signal suppression (don't alert same opportunity twice)

5. ARBITRAGE REALITY CHECK:
   - True arbitrage = simultaneous buy/sell = guaranteed profit
   - This system finds PRICE DISCREPANCIES, not true arbitrage
   - You're betting Polymarket is "right" about probabilities
   - PredictIt's fees make breakeven very difficult
""")


def find_new_mappings():
    """Search for additional mapping opportunities."""
    print("\n" + "=" * 80)
    print("SEARCHING FOR NEW MAPPING OPPORTUNITIES")
    print("=" * 80)

    pi_client = PredictItClient()
    pm_client = PolymarketClient()

    pi_markets = pi_client.get_all_markets()
    pm_markets = pm_client.get_all_markets(limit=2000)

    # Potential matches to check
    potential_matches = [
        # Texas Senate Primary
        {"pi_market": 8165, "pi_contract": "Ken Paxton", "pm_slug": "will-ken-paxton-win-the-2026-republican-prima"},
        {"pi_market": 8165, "pi_contract": "John Cornyn", "pm_slug": "will-john-cornyn-win-the-2026-republican-prim"},
        # Senate Control 2026
        {"pi_market": 8155, "pi_contract": "Republican", "pm_slug": "will-the-republican-party-control-the-senate-"},
    ]

    found_opportunities = []

    for match in potential_matches:
        pi_market = next((m for m in pi_markets if m["id"] == match["pi_market"]), None)
        if not pi_market:
            continue

        pi_contract = next((c for c in pi_market["contracts"] if match["pi_contract"] in c["name"]), None)
        if not pi_contract:
            continue

        pm_market = next((m for m in pm_markets if match["pm_slug"] in m["slug"]), None)
        if not pm_market:
            continue

        pi_price = pi_contract.get("bestBuyYesCost") or pi_contract.get("lastTradePrice") or 0
        pm_price = pm_market["yes_price"]

        if pi_price > 0 and pm_price > 0:
            spread = calculate_spread(pi_price, pm_price)
            ev_yes = calculate_net_ev(pi_price, pm_price)
            ev_no = calculate_net_ev(1-pi_price, 1-pm_price)

            best_ev = max(ev_yes["ev_percentage"], ev_no["ev_percentage"])
            best_action = "BUY_YES" if ev_yes["ev_percentage"] > ev_no["ev_percentage"] else "BUY_NO"

            found_opportunities.append({
                "name": match["pi_contract"],
                "market": pi_market["name"][:50],
                "pi_market_id": match["pi_market"],
                "pm_slug": pm_market["slug"],
                "pi_price": pi_price,
                "pm_price": pm_price,
                "spread": spread["percentage_spread"],
                "ev_yes": ev_yes["ev_percentage"],
                "ev_no": ev_no["ev_percentage"],
                "best_ev": best_ev,
                "best_action": best_action,
                "volume": pm_market["volume"],
            })

    print(f"\nFound {len(found_opportunities)} new potential mappings:")
    print("-" * 80)

    for opp in sorted(found_opportunities, key=lambda x: -x["best_ev"]):
        print(f"\n{opp['name']} - {opp['market']}")
        print(f"  PredictIt: ${opp['pi_price']:.2f} (Market ID: {opp['pi_market_id']})")
        print(f"  Polymarket: ${opp['pm_price']:.4f}")
        print(f"  Spread: {opp['spread']:+.1f}%")
        print(f"  EV_YES: {opp['ev_yes']:+.2f}% | EV_NO: {opp['ev_no']:+.2f}%")
        print(f"  Best Action: {opp['best_action']} with EV: {opp['best_ev']:+.2f}%")
        print(f"  Volume: ${opp['volume']:,.0f}")

        if opp["best_ev"] > 0:
            print(f"  ** POSITIVE EV OPPORTUNITY **")

    return found_opportunities


if __name__ == "__main__":
    main()
    find_new_mappings()
