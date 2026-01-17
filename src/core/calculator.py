"""
EV Calculator

Calculates expected value after PredictIt fees.
- 10% fee on profits (only charged if you win)
- 5% withdrawal fee (only when withdrawing to bank, configurable)
- Max position: $850 per contract

Fee Modes:
- "conservative": Apply both profit fee AND withdrawal fee (worst case)
- "standard": Apply only profit fee (typical for reinvesting on platform)
- "aggressive": Apply only profit fee, assume withdrawal fee is amortized across many trades
"""

import os
from typing import Literal

# PredictIt fee constants
PROFIT_FEE_RATE = 0.10  # 10% on profits
WITHDRAWAL_FEE_RATE = 0.05  # 5% on withdrawals (when withdrawing to bank)
MAX_POSITION = 850.0  # $850 per contract

# Fee mode from environment or default to "standard"
# - "conservative": Apply withdrawal fee to every trade (worst case)
# - "standard": Only apply withdrawal fee proportionally (realistic)
# - "aggressive": Ignore withdrawal fee (for reinvestment strategies)
FEE_MODE = os.environ.get("FEE_MODE", "standard").lower()


def calculate_net_ev(
    buy_price: float,
    win_probability: float,
    include_withdrawal_fee: bool | None = None,
) -> dict:
    """
    Calculate expected value of a PredictIt YES contract purchase.

    PredictIt contracts pay $1 if correct, $0 if wrong.
    Fees:
    - 10% on profits (always applies when you win)
    - 5% on withdrawals (only when withdrawing to bank account)

    Args:
        buy_price: Cost to buy YES contract (0.01 to 0.99)
        win_probability: Probability of winning (0.0 to 1.0), typically from Polymarket
        include_withdrawal_fee: Override for withdrawal fee calculation:
            - None: Use FEE_MODE environment setting
            - True: Include full withdrawal fee (conservative)
            - False: Exclude withdrawal fee (standard/aggressive)

    Returns:
        Dictionary with EV calculations:
        - gross_profit_if_win: Raw profit before fees ($1 - buy_price)
        - profit_after_trading_fee: Profit after 10% profit fee
        - net_profit_if_win: Profit after all applicable fees
        - loss_if_lose: Amount lost if contract loses (buy_price)
        - expected_value: Weighted EV considering win/lose probabilities
        - ev_percentage: EV as percentage of buy price
        - max_position_ev: EV if you buy $850 worth
        - fee_mode: Which fee mode was used
    """
    # Validate inputs
    buy_price = max(0.01, min(0.99, buy_price))
    win_probability = max(0.0, min(1.0, win_probability))
    lose_probability = 1.0 - win_probability

    # Determine fee handling
    if include_withdrawal_fee is None:
        # Use environment-based fee mode
        if FEE_MODE == "conservative":
            apply_withdrawal_fee = True
            withdrawal_rate = WITHDRAWAL_FEE_RATE
        elif FEE_MODE == "aggressive":
            apply_withdrawal_fee = False
            withdrawal_rate = 0.0
        else:  # "standard" - apply proportional withdrawal fee
            # Assume ~50% of funds get withdrawn per trade cycle (amortized)
            apply_withdrawal_fee = True
            withdrawal_rate = WITHDRAWAL_FEE_RATE * 0.5  # 2.5% effective
    else:
        apply_withdrawal_fee = include_withdrawal_fee
        withdrawal_rate = WITHDRAWAL_FEE_RATE if include_withdrawal_fee else 0.0

    # If you WIN: Contract pays $1
    gross_profit_if_win = 1.0 - buy_price

    # Profit fee (10%) ALWAYS applies to profit, not principal
    profit_after_trading_fee = gross_profit_if_win * (1.0 - PROFIT_FEE_RATE)

    # Total amount if win = principal + net profit after trading fee
    total_if_win = buy_price + profit_after_trading_fee

    # Withdrawal fee (if applicable) - only on the profit portion being withdrawn
    if apply_withdrawal_fee and withdrawal_rate > 0:
        # Apply withdrawal fee to total amount when taking money out
        final_amount_if_win = total_if_win * (1.0 - withdrawal_rate)
    else:
        final_amount_if_win = total_if_win

    # Net profit if win = what you get back - what you paid
    net_profit_if_win = final_amount_if_win - buy_price

    # If you LOSE: Contract pays $0, you lose your stake
    # Note: You don't get withdrawal fee back on losses (already spent)
    loss_if_lose = buy_price

    # Expected value calculation
    expected_value = (win_probability * net_profit_if_win) - (lose_probability * loss_if_lose)

    # EV as percentage of cost
    ev_percentage = (expected_value / buy_price) * 100.0 if buy_price > 0 else 0.0

    # Max position EV: How many contracts can you buy with $850?
    num_contracts = int(MAX_POSITION / buy_price) if buy_price > 0 else 0
    max_position_ev = expected_value * num_contracts

    # Break-even probability (what win% needed for EV = 0)
    # net_profit_if_win * p - loss_if_lose * (1-p) = 0
    # p = loss_if_lose / (net_profit_if_win + loss_if_lose)
    if net_profit_if_win + loss_if_lose > 0:
        breakeven_probability = loss_if_lose / (net_profit_if_win + loss_if_lose)
    else:
        breakeven_probability = 1.0

    return {
        "gross_profit_if_win": round(gross_profit_if_win, 4),
        "profit_after_trading_fee": round(profit_after_trading_fee, 4),
        "net_profit_if_win": round(net_profit_if_win, 4),
        "loss_if_lose": round(loss_if_lose, 4),
        "expected_value": round(expected_value, 4),
        "ev_percentage": round(ev_percentage, 2),
        "max_position_ev": round(max_position_ev, 2),
        "breakeven_probability": round(breakeven_probability, 4),
        "fee_mode": FEE_MODE if include_withdrawal_fee is None else ("full" if include_withdrawal_fee else "trading_only"),
    }


def calculate_realized_pnl(
    entry_price: float,
    exit_price: float,
    action: str,
    quantity: int = 1,
    include_withdrawal_fee: bool = False,
) -> dict:
    """
    Calculate realized P&L after fees for an exited position.

    Args:
        entry_price: Price paid to enter position
        exit_price: Price received on exit (or $1 if contract won, $0 if lost)
        action: "BUY_YES" or "BUY_NO"
        quantity: Number of contracts
        include_withdrawal_fee: Whether to apply 5% withdrawal fee

    Returns:
        Dictionary with P&L breakdown
    """
    if action == "BUY_YES":
        # YES position: profit if exit_price > entry_price
        gross_profit_per_contract = exit_price - entry_price
    else:
        # NO position: entry is (1 - YES_price), exit is (1 - YES_exit)
        entry_no = 1 - entry_price
        exit_no = 1 - exit_price
        gross_profit_per_contract = exit_no - entry_no

    gross_profit = gross_profit_per_contract * quantity

    # Apply fees only if profitable
    if gross_profit > 0:
        profit_after_fee = gross_profit * (1 - PROFIT_FEE_RATE)
        if include_withdrawal_fee:
            net_profit = profit_after_fee * (1 - WITHDRAWAL_FEE_RATE)
        else:
            net_profit = profit_after_fee
        fee_paid = gross_profit - net_profit
    else:
        # No fee on losses
        net_profit = gross_profit
        fee_paid = 0.0

    total_invested = entry_price * quantity if action == "BUY_YES" else (1 - entry_price) * quantity
    pnl_percentage = (net_profit / total_invested * 100) if total_invested > 0 else 0.0

    return {
        "gross_profit": round(gross_profit, 4),
        "fee_paid": round(fee_paid, 4),
        "net_profit": round(net_profit, 4),
        "pnl_percentage": round(pnl_percentage, 2),
        "total_invested": round(total_invested, 2),
    }


def calculate_spread(
    predictit_price: float, polymarket_price: float
) -> dict:
    """
    Calculate the spread between PredictIt and Polymarket prices.

    Polymarket is treated as the "true" probability source.

    Args:
        predictit_price: Current price on PredictIt (0.01 to 0.99)
        polymarket_price: Current price on Polymarket (0.0 to 1.0)

    Returns:
        Dictionary with spread analysis:
        - absolute_spread: Raw difference (polymarket - predictit)
        - percentage_spread: Spread as % of PredictIt price
        - direction: Whether PredictIt is underpriced or overpriced
    """
    absolute_spread = polymarket_price - predictit_price

    # Percentage spread relative to PredictIt price
    if predictit_price > 0:
        percentage_spread = (absolute_spread / predictit_price) * 100.0
    else:
        percentage_spread = 0.0

    # Determine direction
    if absolute_spread > 0:
        direction: Literal["predictit_underpriced", "predictit_overpriced", "equal"] = "predictit_underpriced"
    elif absolute_spread < 0:
        direction = "predictit_overpriced"
    else:
        direction = "equal"

    return {
        "absolute_spread": round(absolute_spread, 4),
        "percentage_spread": round(percentage_spread, 2),
        "direction": direction,
    }


def should_signal(
    predictit_price: float,
    polymarket_price: float,
    min_spread_pct: float = 5.0,
    min_ev_pct: float = 3.0,
) -> dict:
    """
    Determine if a price discrepancy should generate a signal.

    Args:
        predictit_price: PredictIt YES price
        polymarket_price: Polymarket YES price (treated as true probability)
        min_spread_pct: Minimum spread % to consider
        min_ev_pct: Minimum EV % to consider

    Returns:
        Dictionary with signal determination:
        - should_signal: bool
        - action: "BUY_YES" or "BUY_NO" or None
        - spread: spread calculation dict
        - ev: EV calculation dict
    """
    spread = calculate_spread(predictit_price, polymarket_price)

    # Check if PredictIt YES is underpriced -> BUY YES
    if spread["direction"] == "predictit_underpriced":
        ev = calculate_net_ev(predictit_price, polymarket_price)
        action = "BUY_YES"
    # Check if PredictIt YES is overpriced -> BUY NO (equivalent to selling YES)
    elif spread["direction"] == "predictit_overpriced":
        # For BUY_NO, flip the analysis
        no_price = 1.0 - predictit_price
        no_win_prob = 1.0 - polymarket_price
        ev = calculate_net_ev(no_price, no_win_prob)
        action = "BUY_NO"
    else:
        ev = calculate_net_ev(predictit_price, polymarket_price)
        action = None

    # Check thresholds
    meets_spread = abs(spread["percentage_spread"]) >= min_spread_pct
    meets_ev = ev["ev_percentage"] >= min_ev_pct
    should_flag = meets_spread and meets_ev and action is not None

    return {
        "should_signal": should_flag,
        "action": action if should_flag else None,
        "spread": spread,
        "ev": ev,
        "meets_spread_threshold": meets_spread,
        "meets_ev_threshold": meets_ev,
    }


if __name__ == "__main__":
    print("=" * 60)
    print("PredictIt EV Calculator Test Cases")
    print("=" * 60)

    # Test Case 1: Positive EV scenario
    print("\n[Test 1] buy_price=0.28, win_prob=0.35 (Positive EV expected)")
    print("-" * 60)
    result = calculate_net_ev(0.28, 0.35)
    for key, value in result.items():
        print(f"  {key}: {value}")

    # Test Case 2: Negative EV due to fees
    print("\n[Test 2] buy_price=0.50, win_prob=0.50 (Negative EV due to fees)")
    print("-" * 60)
    result = calculate_net_ev(0.50, 0.50)
    for key, value in result.items():
        print(f"  {key}: {value}")

    # Test Case 3: Edge case - very cheap contract
    print("\n[Test 3] buy_price=0.01, win_prob=0.05 (Cheap longshot)")
    print("-" * 60)
    result = calculate_net_ev(0.01, 0.05)
    for key, value in result.items():
        print(f"  {key}: {value}")

    # Test Case 4: Edge case - expensive contract
    print("\n[Test 4] buy_price=0.99, win_prob=0.99 (Near certain)")
    print("-" * 60)
    result = calculate_net_ev(0.99, 0.99)
    for key, value in result.items():
        print(f"  {key}: {value}")

    # Test Case 5: Spread calculation
    print("\n" + "=" * 60)
    print("Spread Calculation Tests")
    print("=" * 60)

    print("\n[Test 5a] PredictIt=0.35, Polymarket=0.42 (Underpriced)")
    spread = calculate_spread(0.35, 0.42)
    for key, value in spread.items():
        print(f"  {key}: {value}")

    print("\n[Test 5b] PredictIt=0.60, Polymarket=0.52 (Overpriced)")
    spread = calculate_spread(0.60, 0.52)
    for key, value in spread.items():
        print(f"  {key}: {value}")

    # Test Case 6: Full signal determination
    print("\n" + "=" * 60)
    print("Signal Determination Tests")
    print("=" * 60)

    print("\n[Test 6a] PredictIt=0.28, Polymarket=0.35 (Should signal BUY_YES)")
    signal = should_signal(0.28, 0.35)
    print(f"  Should Signal: {signal['should_signal']}")
    print(f"  Action: {signal['action']}")
    print(f"  Spread %: {signal['spread']['percentage_spread']}")
    print(f"  EV %: {signal['ev']['ev_percentage']}")

    print("\n[Test 6b] PredictIt=0.72, Polymarket=0.65 (Should signal BUY_NO)")
    signal = should_signal(0.72, 0.65)
    print(f"  Should Signal: {signal['should_signal']}")
    print(f"  Action: {signal['action']}")
    print(f"  Spread %: {signal['spread']['percentage_spread']}")
    print(f"  EV %: {signal['ev']['ev_percentage']}")

    print("\n[Test 6c] PredictIt=0.50, Polymarket=0.51 (Too small spread)")
    signal = should_signal(0.50, 0.51)
    print(f"  Should Signal: {signal['should_signal']}")
    print(f"  Meets Spread Threshold: {signal['meets_spread_threshold']}")
    print(f"  Meets EV Threshold: {signal['meets_ev_threshold']}")
