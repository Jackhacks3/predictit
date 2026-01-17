"""
Signal Models

Data classes for arbitrage signals.
- Market name, contract name
- Prices on both platforms
- Spread %, Net EV %
- Recommended action
- Confidence level (HIGH/MEDIUM/LOW)
- Direct URLs to markets
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal


@dataclass
class PredictItContract:
    """Represents a contract from PredictIt."""
    market_id: int
    market_name: str
    contract_id: int
    contract_name: str
    last_price: float | None
    buy_yes_price: float | None
    buy_no_price: float | None
    url: str


@dataclass
class PolymarketContract:
    """Represents a contract from Polymarket."""
    condition_id: str
    question: str
    slug: str
    yes_price: float
    no_price: float
    volume: float


@dataclass
class MatchedPair:
    """A matched pair of contracts from both platforms."""
    predictit: PredictItContract
    polymarket: PolymarketContract
    match_confidence: float  # 0.0 to 1.0


@dataclass
class Signal:
    """An arbitrage signal indicating a potential opportunity."""
    timestamp: datetime
    market_name: str
    contract_name: str
    predictit_price: float
    polymarket_price: float
    spread: float
    spread_pct: float
    net_ev: float
    net_ev_pct: float
    action: Literal["BUY_YES", "BUY_NO"]
    confidence: Literal["HIGH", "MEDIUM", "LOW"]
    predictit_url: str
    polymarket_slug: str


if __name__ == "__main__":
    # Sample PredictIt contract
    pi_contract = PredictItContract(
        market_id=7456,
        market_name="Who will win the 2028 presidential election?",
        contract_id=28561,
        contract_name="Donald Trump",
        last_price=0.42,
        buy_yes_price=0.43,
        buy_no_price=0.58,
        url="https://www.predictit.org/markets/detail/7456"
    )
    print("PredictIt Contract:")
    print(f"  {pi_contract}\n")

    # Sample Polymarket contract
    pm_contract = PolymarketContract(
        condition_id="0x1234abcd",
        question="Will Donald Trump win the 2028 US Presidential Election?",
        slug="will-donald-trump-win-2028-presidential-election",
        yes_price=0.48,
        no_price=0.52,
        volume=1_500_000.0
    )
    print("Polymarket Contract:")
    print(f"  {pm_contract}\n")

    # Sample matched pair
    matched = MatchedPair(
        predictit=pi_contract,
        polymarket=pm_contract,
        match_confidence=0.95
    )
    print("Matched Pair:")
    print(f"  Confidence: {matched.match_confidence}")
    print(f"  PredictIt: {matched.predictit.contract_name} @ ${matched.predictit.buy_yes_price}")
    print(f"  Polymarket: {matched.polymarket.question[:50]}... @ ${matched.polymarket.yes_price}\n")

    # Sample signal
    signal = Signal(
        timestamp=datetime.now(),
        market_name="2028 Presidential Election",
        contract_name="Donald Trump",
        predictit_price=0.43,
        polymarket_price=0.48,
        spread=0.05,
        spread_pct=10.42,
        net_ev=0.0256,
        net_ev_pct=5.95,
        action="BUY_YES",
        confidence="HIGH",
        predictit_url="https://www.predictit.org/markets/detail/7456",
        polymarket_slug="will-donald-trump-win-2028-presidential-election"
    )
    print("Arbitrage Signal:")
    print(f"  Market: {signal.market_name}")
    print(f"  Contract: {signal.contract_name}")
    print(f"  Action: {signal.action}")
    print(f"  PredictIt Price: ${signal.predictit_price:.2f}")
    print(f"  Polymarket Price: ${signal.polymarket_price:.2f}")
    print(f"  Spread: {signal.spread_pct:.2f}%")
    print(f"  Net EV: {signal.net_ev_pct:.2f}%")
    print(f"  Confidence: {signal.confidence}")
    print(f"  Timestamp: {signal.timestamp.isoformat()}")
