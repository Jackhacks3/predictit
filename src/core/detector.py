"""
Arbitrage Detector

Identifies mispriced contracts by comparing prices.
- Flags opportunities where spread > threshold AND net EV > threshold
- Assigns confidence levels based on spread and volume
"""

from datetime import datetime
from typing import Any, Literal

from ..models.signals import MatchedPair, Signal
from .calculator import calculate_net_ev, calculate_spread, should_signal


# Volume thresholds for confidence levels
HIGH_VOLUME_THRESHOLD = 100_000  # $100k+ volume = HIGH confidence
MEDIUM_VOLUME_THRESHOLD = 10_000  # $10k+ volume = MEDIUM confidence

# Probability sweet spot - mid-probability events have better EV potential
# because both YES and NO have meaningful value
MIN_PROBABILITY = 0.15  # Ignore very low probability events
MAX_PROBABILITY = 0.85  # Ignore very high probability events

# Production thresholds - higher standards for actionable signals
PRODUCTION_MIN_SPREAD_PCT = 10.0  # Minimum spread to consider
PRODUCTION_MIN_EV_PCT = 5.0  # Minimum EV after fees

# Signal validation bounds
MAX_REASONABLE_SPREAD = 50.0  # Spreads >50% likely indicate stale data
MIN_VALID_PRICE = 0.01  # Prices below 1 cent are invalid
MAX_VALID_PRICE = 0.99  # Prices above 99 cents are likely closed markets


def validate_signal(
    pi_price: float,
    pm_price: float,
    spread_pct: float,
) -> tuple[bool, str]:
    """
    Validate that a potential signal has reasonable values.

    Returns:
        Tuple of (is_valid, reason) - reason explains rejection if invalid
    """
    # Check price bounds
    if pi_price < MIN_VALID_PRICE or pi_price > MAX_VALID_PRICE:
        return False, f"PredictIt price {pi_price:.2f} out of valid range"
    if pm_price < MIN_VALID_PRICE or pm_price > MAX_VALID_PRICE:
        return False, f"Polymarket price {pm_price:.4f} out of valid range"

    # Check for unreasonable spreads (likely stale data)
    if abs(spread_pct) > MAX_REASONABLE_SPREAD:
        return False, f"Spread {spread_pct:.1f}% exceeds maximum - likely stale data"

    return True, ""


def determine_confidence(
    volume: float,
    spread_pct: float,
    ev_pct: float,
) -> Literal["HIGH", "MEDIUM", "LOW"]:
    """
    Determine confidence level based on volume and signal strength.

    Args:
        volume: Polymarket trading volume
        spread_pct: Absolute spread percentage
        ev_pct: Expected value percentage

    Returns:
        Confidence level: HIGH, MEDIUM, or LOW
    """
    # High confidence requires: high volume AND strong signal
    if volume >= HIGH_VOLUME_THRESHOLD and spread_pct >= 10.0 and ev_pct >= 5.0:
        return "HIGH"
    # Medium confidence: decent volume OR strong signal
    elif volume >= MEDIUM_VOLUME_THRESHOLD or (spread_pct >= 7.0 and ev_pct >= 3.0):
        return "MEDIUM"
    else:
        return "LOW"


def analyze_pair(
    pair: MatchedPair,
    min_spread_pct: float = PRODUCTION_MIN_SPREAD_PCT,
    min_ev_pct: float = PRODUCTION_MIN_EV_PCT,
    filter_probability: bool = True,
) -> Signal | None:
    """
    Analyze a matched pair for arbitrage opportunity.

    Args:
        pair: A MatchedPair object containing PredictIt and Polymarket contracts
        min_spread_pct: Minimum spread percentage to flag
        min_ev_pct: Minimum EV percentage to flag
        filter_probability: If True, skip extreme probability events (better EV on mid-prob)

    Returns:
        Signal object if opportunity found, None otherwise
    """
    pi = pair.predictit
    pm = pair.polymarket

    # Get PredictIt price (prefer buy_yes_price, fall back to last_price)
    pi_price = pi.buy_yes_price
    if pi_price is None:
        pi_price = pi.last_price
    if pi_price is None:
        return None

    # Get Polymarket price (yes_price is the probability)
    pm_price = pm.yes_price
    if pm_price is None or pm_price <= 0:
        return None

    # Filter extreme probabilities - they have poor EV due to fee structure
    # For very low prob: BUY_NO costs ~$0.95+, profit potential is tiny
    # For very high prob: BUY_YES has huge cost, small upside
    if filter_probability:
        if pm_price < MIN_PROBABILITY or pm_price > MAX_PROBABILITY:
            return None

    # Run the signal analysis
    analysis = should_signal(pi_price, pm_price, min_spread_pct, min_ev_pct)

    # Validate signal before proceeding
    spread_pct = analysis["spread"]["percentage_spread"] if analysis["spread"] else 0
    is_valid, reason = validate_signal(pi_price, pm_price, spread_pct)
    if not is_valid:
        return None

    if not analysis["should_signal"]:
        return None

    # Extract values
    spread_info = analysis["spread"]
    ev_info = analysis["ev"]
    action = analysis["action"]

    # Determine confidence
    confidence = determine_confidence(
        pm.volume,
        abs(spread_info["percentage_spread"]),
        ev_info["ev_percentage"],
    )

    return Signal(
        timestamp=datetime.now(),
        market_name=pi.market_name,
        contract_name=pi.contract_name,
        predictit_price=pi_price,
        polymarket_price=pm_price,
        spread=spread_info["absolute_spread"],
        spread_pct=spread_info["percentage_spread"],
        net_ev=ev_info["expected_value"],
        net_ev_pct=ev_info["ev_percentage"],
        action=action,
        confidence=confidence,
        predictit_url=pi.url,
        polymarket_slug=pm.slug,
    )


def scan(
    matched_pairs: list[MatchedPair],
    min_spread_pct: float = PRODUCTION_MIN_SPREAD_PCT,
    min_ev_pct: float = PRODUCTION_MIN_EV_PCT,
) -> list[Signal]:
    """
    Scan all matched pairs for arbitrage opportunities.

    Args:
        matched_pairs: List of MatchedPair objects from the matcher
        min_spread_pct: Minimum spread percentage threshold
        min_ev_pct: Minimum EV percentage threshold

    Returns:
        List of Signal objects, sorted by EV percentage (descending)
    """
    signals: list[Signal] = []

    for pair in matched_pairs:
        signal = analyze_pair(pair, min_spread_pct, min_ev_pct)
        if signal:
            signals.append(signal)

    # Sort by EV percentage, highest first
    signals.sort(key=lambda s: s.net_ev_pct, reverse=True)

    return signals


def format_signal(signal: Signal) -> str:
    """
    Format a signal for display.

    Args:
        signal: Signal object

    Returns:
        Formatted string representation
    """
    lines = [
        f"{'=' * 60}",
        f"SIGNAL: {signal.action} - {signal.contract_name}",
        f"{'=' * 60}",
        f"Market: {signal.market_name}",
        f"Confidence: {signal.confidence}",
        f"",
        f"Prices:",
        f"  PredictIt: ${signal.predictit_price:.2f}",
        f"  Polymarket: ${signal.polymarket_price:.4f}",
        f"  Spread: {signal.spread_pct:+.2f}%",
        f"",
        f"Expected Value:",
        f"  Net EV: ${signal.net_ev:.4f} ({signal.net_ev_pct:+.2f}%)",
        f"",
        f"Links:",
        f"  PredictIt: {signal.predictit_url}",
        f"  Polymarket: https://polymarket.com/event/{signal.polymarket_slug}",
        f"",
        f"Timestamp: {signal.timestamp.isoformat()}",
    ]
    return "\n".join(lines)


def display_signals(signals: list[Signal]) -> None:
    """
    Display all signals in a formatted way.

    Args:
        signals: List of Signal objects to display
    """
    if not signals:
        print("No arbitrage signals found.")
        return

    print(f"\n{'#' * 60}")
    print(f"# ARBITRAGE SIGNALS: {len(signals)} opportunities found")
    print(f"{'#' * 60}\n")

    for i, signal in enumerate(signals, 1):
        print(f"\n[{i}/{len(signals)}]")
        print(format_signal(signal))
        print()


if __name__ == "__main__":
    from ..clients.polymarket import PolymarketClient
    from ..clients.predictit import PredictItClient
    from ..utils.config import load_mappings
    from .matcher import ContractMatcher

    print("Arbitrage Detector - Full Scan")
    print("=" * 60)

    # Load everything
    print("\n1. Loading components...")
    mappings = load_mappings()
    pi_client = PredictItClient()
    pm_client = PolymarketClient()
    matcher = ContractMatcher(mappings)

    # Fetch markets
    print("\n2. Fetching markets...")
    pi_markets = pi_client.get_all_markets()
    pm_markets = pm_client.get_all_markets(limit=2000)
    print(f"   PredictIt: {len(pi_markets)} markets")
    print(f"   Polymarket: {len(pm_markets)} markets")

    # Match contracts
    print("\n3. Matching contracts...")
    matched_pairs = matcher.match_contracts(pi_markets, pm_markets)
    print(f"   Found {len(matched_pairs)} matched pairs")

    # Scan for opportunities
    print("\n4. Scanning for arbitrage...")
    signals = scan(matched_pairs, min_spread_pct=3.0, min_ev_pct=1.0)
    print(f"   Found {len(signals)} signals")

    # Display results
    display_signals(signals)
