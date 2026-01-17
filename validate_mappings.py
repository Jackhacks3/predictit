"""
Validate Contract Mappings

Checks that all PredictIt market IDs and Polymarket slugs in
contract_mappings.json are valid and accessible via their APIs.
"""

import json
import sys
from pathlib import Path
from datetime import datetime

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.clients.predictit import PredictItClient
from src.clients.polymarket import PolymarketClient
from src.utils.config import load_mappings


def validate_mappings():
    """Validate all contract mappings against live API data."""
    print("=" * 70)
    print("CONTRACT MAPPING VALIDATION")
    print(f"Timestamp: {datetime.now().isoformat()}")
    print("=" * 70)

    # Load mappings
    print("\n1. Loading mappings...")
    mappings = load_mappings()
    market_mappings = mappings.get("mappings", [])
    print(f"   Found {len(market_mappings)} market mappings")

    # Initialize clients
    print("\n2. Fetching market data...")
    pi_client = PredictItClient()
    pm_client = PolymarketClient()

    # Fetch PredictIt markets
    print("   Fetching PredictIt markets...", end=" ")
    pi_markets = pi_client.get_all_markets()
    pi_market_ids = {m["id"]: m for m in pi_markets}
    print(f"found {len(pi_markets)} markets")

    # Fetch Polymarket markets (sample for validation)
    print("   Fetching Polymarket markets...", end=" ")
    pm_markets = pm_client.get_all_markets(limit=2000)
    pm_slugs = {m.get("slug", ""): m for m in pm_markets}
    print(f"found {len(pm_markets)} markets")

    # Validate each mapping
    print("\n3. Validating mappings...")
    print("-" * 70)

    valid_count = 0
    invalid_count = 0
    results = []

    for mapping in market_mappings:
        name = mapping.get("name", "Unknown")
        pi_id = mapping.get("predictit_market_id")
        pm_slug = mapping.get("polymarket_slug")
        contracts = mapping.get("contracts", [])

        # Check PredictIt
        pi_found = pi_id in pi_market_ids
        pi_market = pi_market_ids.get(pi_id, {})
        pi_status = "OK" if pi_found else "NOT FOUND"

        # Check Polymarket
        pm_found = pm_slug in pm_slugs
        pm_market = pm_slugs.get(pm_slug, {})

        # Try partial match if exact not found
        pm_partial_match = None
        if not pm_found:
            for slug in pm_slugs:
                if pm_slug in slug or slug in pm_slug:
                    pm_partial_match = slug
                    pm_market = pm_slugs[slug]
                    break

        pm_status = "OK" if pm_found else ("PARTIAL: " + pm_partial_match if pm_partial_match else "NOT FOUND")

        # Check contracts
        contract_status = []
        if pi_found:
            pi_contracts = {c.get("name", "").lower(): c for c in pi_market.get("contracts", [])}
            for cm in contracts:
                pi_name = cm.get("predictit_name", "")
                found = pi_name.lower() in pi_contracts
                contract_status.append(f"{pi_name}: {'OK' if found else 'NOT FOUND'}")

        # Determine overall status
        is_valid = pi_found and (pm_found or pm_partial_match)
        if is_valid:
            valid_count += 1
        else:
            invalid_count += 1

        result = {
            "name": name,
            "valid": is_valid,
            "predictit_id": pi_id,
            "predictit_status": pi_status,
            "polymarket_slug": pm_slug,
            "polymarket_status": pm_status,
            "contracts": contract_status,
        }
        results.append(result)

        # Print result
        status_icon = "[OK]" if is_valid else "[FAIL]"
        print(f"\n{status_icon} {name}")
        print(f"   PredictIt ID {pi_id}: {pi_status}")
        print(f"   Polymarket slug: {pm_status}")
        if contract_status:
            print(f"   Contracts: {', '.join(contract_status)}")

    # Summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    print(f"Valid mappings:   {valid_count}")
    print(f"Invalid mappings: {invalid_count}")
    print(f"Total:            {len(market_mappings)}")

    if invalid_count > 0:
        print("\nInvalid mappings need attention:")
        for r in results:
            if not r["valid"]:
                print(f"  - {r['name']}")
                if "NOT FOUND" in r["predictit_status"]:
                    print(f"    PredictIt market {r['predictit_id']} not found")
                if "NOT FOUND" in r["polymarket_status"]:
                    print(f"    Polymarket slug '{r['polymarket_slug']}' not found")

    # Check for price discrepancies in valid mappings
    print("\n" + "=" * 70)
    print("PRICE CHECK (Valid Mappings)")
    print("=" * 70)

    for mapping in market_mappings:
        pi_id = mapping.get("predictit_market_id")
        pm_slug = mapping.get("polymarket_slug")

        if pi_id not in pi_market_ids:
            continue

        pi_market = pi_market_ids[pi_id]
        pm_market = pm_slugs.get(pm_slug)

        # Try partial match
        if not pm_market:
            for slug in pm_slugs:
                if pm_slug in slug or slug in pm_slug:
                    pm_market = pm_slugs[slug]
                    break

        if not pm_market:
            continue

        for cm in mapping.get("contracts", []):
            pi_name = cm.get("predictit_name", "")

            # Find PredictIt contract
            pi_contract = None
            for c in pi_market.get("contracts", []):
                if c.get("name", "").lower() == pi_name.lower():
                    pi_contract = c
                    break

            if not pi_contract:
                continue

            pi_price = pi_contract.get("bestBuyYesCost") or pi_contract.get("lastTradePrice") or 0
            pm_price = pm_market.get("yes_price", 0)

            if pi_price and pm_price:
                spread = pm_price - pi_price
                spread_pct = (spread / pi_price * 100) if pi_price > 0 else 0

                icon = "[UP]" if spread_pct >= 10 else "[->]" if spread_pct >= 0 else "[DOWN]"
                print(f"\n{icon} {pi_name}")
                print(f"   PredictIt: ${pi_price:.2f}")
                print(f"   Polymarket: ${pm_price:.4f}")
                print(f"   Spread: {spread_pct:+.1f}%")

    return valid_count, invalid_count


if __name__ == "__main__":
    valid, invalid = validate_mappings()
    sys.exit(0 if invalid == 0 else 1)
