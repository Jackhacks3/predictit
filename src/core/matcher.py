"""
Contract Matcher

Matches contracts between PredictIt and Polymarket.
- Uses JSON mapping file for known contract pairs
- Fuzzy matching for unmapped contracts (future)
- Handles politician nicknames (AOC, MTG, RFK, etc.)
"""

from typing import Any

from ..models.signals import MatchedPair, PolymarketContract, PredictItContract
from ..utils.config import load_mappings


class ContractMatcher:
    """Matches contracts between PredictIt and Polymarket using manual mappings."""

    def __init__(self, mappings: dict[str, Any] | None = None) -> None:
        """
        Initialize matcher with mappings.

        Args:
            mappings: Mappings dictionary from config. If None, loads from default file.
        """
        if mappings is None:
            mappings = load_mappings()

        self._market_mappings = mappings.get("mappings", [])
        self._nickname_mappings = mappings.get("nickname_mappings", {})

        # Build lookup indices
        self._pi_market_index: dict[int, dict[str, Any]] = {}
        self._pm_slug_index: dict[str, dict[str, Any]] = {}

    def _build_predictit_index(
        self, markets: list[dict[str, Any]]
    ) -> dict[int, dict[str, Any]]:
        """Build index of PredictIt markets by ID."""
        return {m["id"]: m for m in markets if m.get("id") is not None}

    def _build_polymarket_index(
        self, markets: list[dict[str, Any]]
    ) -> dict[str, list[dict[str, Any]]]:
        """
        Build index of Polymarket markets by slug.

        Note: Polymarket multi-outcome markets have multiple markets per slug,
        so we group them in a list.
        """
        index: dict[str, list[dict[str, Any]]] = {}
        for m in markets:
            slug = m.get("slug", "")
            if slug:
                if slug not in index:
                    index[slug] = []
                index[slug].append(m)
        return index

    def _find_predictit_contract(
        self,
        market: dict[str, Any],
        contract_name: str,
    ) -> dict[str, Any] | None:
        """Find a contract in a PredictIt market by name."""
        contracts = market.get("contracts", [])
        for c in contracts:
            c_name = c.get("name", "")
            if c_name.lower() == contract_name.lower():
                return c
            # Also check normalized name
            normalized = self._nickname_mappings.get(c_name, c_name)
            if normalized.lower() == contract_name.lower():
                return c
        return None

    def _find_polymarket_outcome(
        self,
        markets: list[dict[str, Any]],
        outcome_name: str,
    ) -> dict[str, Any] | None:
        """
        Find a Polymarket market matching the outcome name.

        For multi-outcome events, each outcome is a separate market with groupItemTitle.
        """
        outcome_lower = outcome_name.lower()

        for m in markets:
            # Check groupItemTitle for multi-outcome markets
            group_title = m.get("groupItemTitle", "")
            if group_title and group_title.lower() == outcome_lower:
                return m

            # Check question for binary markets
            question = m.get("question", "").lower()
            if outcome_lower in question:
                return m

            # Check outcomes array
            outcomes = m.get("outcomes", [])
            if outcome_lower in [o.lower() for o in outcomes]:
                return m

        return None

    def _create_predictit_contract(
        self,
        market: dict[str, Any],
        contract: dict[str, Any],
    ) -> PredictItContract:
        """Create a PredictItContract from market and contract data."""
        return PredictItContract(
            market_id=market["id"],
            market_name=market.get("name", ""),
            contract_id=contract.get("id", 0),
            contract_name=contract.get("name", ""),
            last_price=contract.get("lastTradePrice"),
            buy_yes_price=contract.get("bestBuyYesCost"),
            buy_no_price=contract.get("bestBuyNoCost"),
            url=market.get("url", ""),
        )

    def _create_polymarket_contract(
        self,
        market: dict[str, Any],
    ) -> PolymarketContract:
        """Create a PolymarketContract from market data."""
        return PolymarketContract(
            condition_id=market.get("conditionId", ""),
            question=market.get("question", ""),
            slug=market.get("slug", ""),
            yes_price=market.get("yes_price", 0.0),
            no_price=market.get("no_price", 0.0),
            volume=market.get("volume", 0.0),
        )

    def match_contracts(
        self,
        predictit_markets: list[dict[str, Any]],
        polymarket_markets: list[dict[str, Any]],
    ) -> list[MatchedPair]:
        """
        Match contracts between PredictIt and Polymarket using manual mappings.

        Args:
            predictit_markets: List of markets from PredictIt API
            polymarket_markets: List of markets from Polymarket API

        Returns:
            List of MatchedPair objects with match_confidence=1.0 for manual matches
        """
        matched_pairs: list[MatchedPair] = []

        # Build indices for fast lookup
        pi_index = self._build_predictit_index(predictit_markets)
        pm_index = self._build_polymarket_index(polymarket_markets)

        # Process each manual mapping
        for mapping in self._market_mappings:
            pi_market_id = mapping.get("predictit_market_id")
            pm_slug = mapping.get("polymarket_slug")
            contract_mappings = mapping.get("contracts", [])

            # Find the PredictIt market
            pi_market = pi_index.get(pi_market_id)
            if not pi_market:
                continue

            # Find Polymarket markets for this slug
            pm_markets = pm_index.get(pm_slug, [])
            if not pm_markets:
                # Try partial slug match
                for slug, markets in pm_index.items():
                    if pm_slug in slug or slug in pm_slug:
                        pm_markets = markets
                        break

            if not pm_markets:
                continue

            # Match individual contracts
            for cm in contract_mappings:
                pi_name = cm.get("predictit_name")
                pm_outcome = cm.get("polymarket_outcome")

                # Find PredictIt contract
                pi_contract = self._find_predictit_contract(pi_market, pi_name)
                if not pi_contract:
                    continue

                # Find Polymarket market/outcome
                pm_market = self._find_polymarket_outcome(pm_markets, pm_outcome)
                if not pm_market:
                    continue

                # Create matched pair
                pi_obj = self._create_predictit_contract(pi_market, pi_contract)
                pm_obj = self._create_polymarket_contract(pm_market)

                matched_pairs.append(
                    MatchedPair(
                        predictit=pi_obj,
                        polymarket=pm_obj,
                        match_confidence=1.0,  # Manual mapping = full confidence
                    )
                )

        return matched_pairs


if __name__ == "__main__":
    from ..clients.polymarket import PolymarketClient
    from ..clients.predictit import PredictItClient
    from ..utils.config import load_mappings

    print("Contract Matcher - End-to-End Test")
    print("=" * 60)

    # Load mappings
    print("\n1. Loading mappings from config...")
    mappings = load_mappings()
    print(f"   Found {len(mappings['mappings'])} market mappings")

    # Create clients
    print("\n2. Creating API clients...")
    pi_client = PredictItClient()
    pm_client = PolymarketClient()

    # Fetch markets
    print("\n3. Fetching PredictIt markets...")
    pi_markets = pi_client.get_all_markets()
    print(f"   Found {len(pi_markets)} PredictIt markets")

    print("\n4. Fetching Polymarket markets...")
    pm_markets = pm_client.get_all_markets(limit=2000)
    print(f"   Found {len(pm_markets)} Polymarket markets")

    # Run matcher
    print("\n5. Running contract matcher...")
    matcher = ContractMatcher(mappings)
    matched_pairs = matcher.match_contracts(pi_markets, pm_markets)

    print(f"\n   Found {len(matched_pairs)} matched pairs")

    # Display results
    if matched_pairs:
        print("\n" + "=" * 60)
        print("MATCHED PAIRS:")
        print("=" * 60)

        for i, pair in enumerate(matched_pairs, 1):
            pi = pair.predictit
            pm = pair.polymarket

            print(f"\n{i}. {pi.contract_name}")
            print(f"   Market: {pi.market_name[:50]}...")
            print(f"   Confidence: {pair.match_confidence:.0%}")
            print()
            print(f"   PredictIt:")
            print(f"     Buy YES: ${pi.buy_yes_price or 'N/A'}")
            print(f"     Buy NO:  ${pi.buy_no_price or 'N/A'}")
            print(f"     Last:    ${pi.last_price or 'N/A'}")
            print()
            print(f"   Polymarket:")
            print(f"     YES: ${pm.yes_price:.4f}")
            print(f"     NO:  ${pm.no_price:.4f}")
            print(f"     Volume: ${pm.volume:,.2f}")
            print("-" * 60)
    else:
        print("\n   No matched pairs found.")
        print("   This may be because:")
        print("   - Mapped markets don't exist on one platform")
        print("   - Slugs/IDs have changed")
        print("   - Markets are closed/inactive")

        # Show what we have
        print("\n   PredictIt market IDs in mappings:")
        for m in mappings["mappings"]:
            mid = m["predictit_market_id"]
            found = mid in [p["id"] for p in pi_markets]
            status = "FOUND" if found else "NOT FOUND"
            print(f"     {mid}: {status}")

        print("\n   Polymarket slugs in mappings:")
        pm_slugs = [m["slug"] for m in pm_markets]
        for m in mappings["mappings"]:
            slug = m["polymarket_slug"]
            found = slug in pm_slugs
            status = "FOUND" if found else "NOT FOUND"
            print(f"     {slug}: {status}")
