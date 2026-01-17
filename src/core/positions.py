"""
Position Tracker

Tracks open positions and monitors for exit conditions.
Exit signals are generated when:
- Spread narrows below minimum threshold
- EV drops below minimum threshold
- Price moves significantly against position
- Take profit target reached
- Stop loss triggered
- Position held too long (time-based)

Storage: Uses PostgreSQL database when configured, falls back to JSON file.
"""

import json
import os
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Literal

from src.core.calculator import calculate_net_ev, calculate_spread, calculate_realized_pnl


class ExitReason(Enum):
    """Reasons for exiting a position."""
    SPREAD_NARROWED = "Spread narrowed below threshold"
    EV_DROPPED = "Expected value dropped below threshold"
    TAKE_PROFIT = "Take profit target reached"
    STOP_LOSS = "Stop loss triggered"
    TIME_LIMIT = "Position held too long"
    MANUAL = "Manual exit requested"
    MARKET_CLOSED = "Market closed or delisted"


@dataclass
class Position:
    """Represents an open position."""
    id: str
    contract_name: str
    market_name: str
    action: Literal["BUY_YES", "BUY_NO"]
    entry_price: float
    entry_polymarket_price: float
    entry_spread_pct: float
    entry_ev_pct: float
    entry_time: datetime
    quantity: int = 1
    predictit_url: str = ""
    polymarket_slug: str = ""

    # Current state (updated on each scan)
    current_predictit_price: float = 0.0
    current_polymarket_price: float = 0.0
    current_spread_pct: float = 0.0
    current_ev_pct: float = 0.0
    last_updated: datetime | None = None

    # Exit parameters
    take_profit_pct: float = 50.0      # Exit if price moves 50% in our favor
    stop_loss_pct: float = -30.0       # Exit if price moves 30% against us
    min_spread_pct: float = 10.0       # Exit if spread narrows to 10%
    min_ev_pct: float = 2.0            # Exit if EV drops to 2%
    max_hold_hours: float = 168.0      # Exit after 7 days (168 hours)

    def __post_init__(self):
        if self.last_updated is None:
            self.last_updated = self.entry_time

    @property
    def hold_duration(self) -> timedelta:
        """How long the position has been held."""
        return datetime.now() - self.entry_time

    @property
    def hold_hours(self) -> float:
        """Hold duration in hours."""
        return self.hold_duration.total_seconds() / 3600

    @property
    def pnl_pct(self) -> float:
        """Current P&L percentage based on price movement (before fees)."""
        if self.entry_price == 0:
            return 0.0

        if self.action == "BUY_YES":
            # For YES: profit if price goes up
            return ((self.current_predictit_price - self.entry_price) / self.entry_price) * 100
        else:
            # For NO: profit if YES price goes down (NO price goes up)
            entry_no = 1 - self.entry_price
            current_no = 1 - self.current_predictit_price
            if entry_no == 0:
                return 0.0
            return ((current_no - entry_no) / entry_no) * 100

    @property
    def pnl_pct_after_fees(self) -> float:
        """Current P&L percentage accounting for 10% profit fee if profitable."""
        raw_pnl = self.pnl_pct
        if raw_pnl > 0:
            # Apply 10% profit fee to gains
            return raw_pnl * 0.90
        return raw_pnl  # No fee on losses

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        data = asdict(self)
        data["entry_time"] = self.entry_time.isoformat()
        data["last_updated"] = self.last_updated.isoformat() if self.last_updated else None
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Position":
        """Create from dictionary."""
        data["entry_time"] = datetime.fromisoformat(data["entry_time"])
        if data.get("last_updated"):
            data["last_updated"] = datetime.fromisoformat(data["last_updated"])
        return cls(**data)


@dataclass
class ExitSignal:
    """Signal indicating a position should be closed."""
    position: Position
    reason: ExitReason
    urgency: Literal["LOW", "MEDIUM", "HIGH"]
    details: str = ""


class PositionTracker:
    """Tracks and monitors open positions."""

    def __init__(self, data_dir: Path | str | None = None, use_database: bool = True):
        """
        Initialize position tracker.

        Args:
            data_dir: Directory to store position data (JSON fallback). Defaults to ./data/positions.json
            use_database: If True, use PostgreSQL database when configured (recommended)
        """
        if data_dir is None:
            data_dir = Path(__file__).parent.parent.parent / "data"
        self.data_dir = Path(data_dir)
        self.positions_file = self.data_dir / "positions.json"
        self._positions: dict[str, Position] = {}

        # Try to use database if requested (optional - JSON fallback works fine)
        self._db_store = None
        if use_database:
            try:
                from src.core.database import get_database_store
                self._db_store = get_database_store()
                if not self._db_store.is_available:
                    self._db_store = None
                    # Silently fall back to JSON - database is optional
            except ImportError:
                pass  # Database module not available, use JSON storage

        self._load_positions()

    def _load_positions(self) -> None:
        """Load positions from database or file."""
        # Try database first
        if self._db_store:
            try:
                positions_data = self._db_store.load_positions()
                for pos_data in positions_data:
                    pos = Position.from_dict(pos_data)
                    self._positions[pos.id] = pos
                return
            except Exception as e:
                print(f"Warning: Could not load from database, falling back to file: {e}")

        # Fallback to JSON file
        if self.positions_file.exists():
            try:
                with open(self.positions_file, "r") as f:
                    data = json.load(f)
                    for pos_data in data.get("positions", []):
                        pos = Position.from_dict(pos_data)
                        self._positions[pos.id] = pos
            except (json.JSONDecodeError, KeyError) as e:
                print(f"Warning: Could not load positions: {e}")

    def _save_positions(self) -> None:
        """Save positions to database and/or file."""
        # Save to database if available
        if self._db_store:
            for pos in self._positions.values():
                try:
                    self._db_store.save_position(pos.to_dict())
                except Exception as e:
                    print(f"Warning: Could not save position {pos.id} to database: {e}")

        # Also save to JSON file as backup
        self.data_dir.mkdir(parents=True, exist_ok=True)
        data = {
            "last_updated": datetime.now().isoformat(),
            "positions": [pos.to_dict() for pos in self._positions.values()],
        }
        with open(self.positions_file, "w") as f:
            json.dump(data, f, indent=2)

    def add_position(
        self,
        contract_name: str,
        market_name: str,
        action: Literal["BUY_YES", "BUY_NO"],
        entry_price: float,
        polymarket_price: float,
        spread_pct: float,
        ev_pct: float,
        quantity: int = 1,
        predictit_url: str = "",
        polymarket_slug: str = "",
        **exit_params,
    ) -> Position:
        """
        Add a new position to track.

        Returns:
            The created Position object
        """
        # Generate unique ID
        pos_id = f"{contract_name}_{action}_{datetime.now().strftime('%Y%m%d%H%M%S')}"

        position = Position(
            id=pos_id,
            contract_name=contract_name,
            market_name=market_name,
            action=action,
            entry_price=entry_price,
            entry_polymarket_price=polymarket_price,
            entry_spread_pct=spread_pct,
            entry_ev_pct=ev_pct,
            entry_time=datetime.now(),
            quantity=quantity,
            predictit_url=predictit_url,
            polymarket_slug=polymarket_slug,
            current_predictit_price=entry_price,
            current_polymarket_price=polymarket_price,
            current_spread_pct=spread_pct,
            current_ev_pct=ev_pct,
        )

        # Apply custom exit parameters
        for key, value in exit_params.items():
            if hasattr(position, key):
                setattr(position, key, value)

        self._positions[pos_id] = position
        self._save_positions()
        return position

    def remove_position(
        self,
        position_id: str,
        exit_reason: str = "MANUAL",
        exit_price: float | None = None,
    ) -> bool:
        """
        Remove a position (after exit).

        Args:
            position_id: ID of position to remove
            exit_reason: Reason for closing (for database tracking)
            exit_price: Price at exit (for P&L calculation)

        Returns:
            True if position was removed
        """
        if position_id not in self._positions:
            return False

        position = self._positions[position_id]

        # Calculate realized P&L if we have exit price
        realized_pnl = None
        realized_pnl_pct = None
        if exit_price is not None:
            pnl_data = calculate_realized_pnl(
                entry_price=position.entry_price,
                exit_price=exit_price,
                action=position.action,
                quantity=position.quantity,
                include_withdrawal_fee=False,
            )
            realized_pnl = pnl_data["net_profit"]
            realized_pnl_pct = pnl_data["pnl_percentage"]

        # Close in database if available
        if self._db_store:
            try:
                self._db_store.close_position(
                    position_id=position_id,
                    exit_reason=exit_reason,
                    exit_price=exit_price or position.current_predictit_price,
                    realized_pnl=realized_pnl,
                    realized_pnl_pct=realized_pnl_pct,
                )
            except Exception as e:
                print(f"Warning: Could not close position in database: {e}")

        # Remove from memory and JSON
        del self._positions[position_id]
        self._save_positions()
        return True

    def get_positions(self) -> list[Position]:
        """Get all open positions."""
        return list(self._positions.values())

    def get_position(self, position_id: str) -> Position | None:
        """Get a specific position by ID."""
        return self._positions.get(position_id)

    def update_position_prices(
        self,
        position_id: str,
        predictit_price: float,
        polymarket_price: float,
    ) -> Position | None:
        """
        Update current prices for a position.

        Returns:
            Updated position or None if not found
        """
        position = self._positions.get(position_id)
        if position is None:
            return None

        position.current_predictit_price = predictit_price
        position.current_polymarket_price = polymarket_price
        position.last_updated = datetime.now()

        # Recalculate spread and EV
        spread = calculate_spread(predictit_price, polymarket_price)
        position.current_spread_pct = spread["percentage_spread"]

        # Calculate current EV based on action
        if position.action == "BUY_YES":
            ev = calculate_net_ev(predictit_price, polymarket_price)
        else:
            no_price = 1 - predictit_price
            no_prob = 1 - polymarket_price
            ev = calculate_net_ev(no_price, no_prob)

        position.current_ev_pct = ev["ev_percentage"]

        self._save_positions()
        return position

    def check_exit_conditions(self, position: Position) -> ExitSignal | None:
        """
        Check if a position should be exited.

        Returns:
            ExitSignal if exit conditions are met, None otherwise
        """
        # Check time limit
        if position.hold_hours >= position.max_hold_hours:
            return ExitSignal(
                position=position,
                reason=ExitReason.TIME_LIMIT,
                urgency="MEDIUM",
                details=f"Position held for {position.hold_hours:.1f} hours (max: {position.max_hold_hours})",
            )

        # Check take profit
        if position.pnl_pct >= position.take_profit_pct:
            return ExitSignal(
                position=position,
                reason=ExitReason.TAKE_PROFIT,
                urgency="HIGH",
                details=f"P&L: {position.pnl_pct:+.1f}% (target: {position.take_profit_pct}%)",
            )

        # Check stop loss
        if position.pnl_pct <= position.stop_loss_pct:
            return ExitSignal(
                position=position,
                reason=ExitReason.STOP_LOSS,
                urgency="HIGH",
                details=f"P&L: {position.pnl_pct:+.1f}% (stop: {position.stop_loss_pct}%)",
            )

        # Check spread threshold for BOTH BUY_YES and BUY_NO
        # BUY_YES: spread should be positive (Polymarket > PredictIt)
        # BUY_NO: spread should be negative (PredictIt > Polymarket)
        if position.action == "BUY_YES":
            if position.current_spread_pct < position.min_spread_pct:
                return ExitSignal(
                    position=position,
                    reason=ExitReason.SPREAD_NARROWED,
                    urgency="MEDIUM",
                    details=f"Spread: {position.current_spread_pct:.1f}% (min: {position.min_spread_pct}%)",
                )
        else:  # BUY_NO - spread should be negative, check if it's narrowing toward zero
            # For BUY_NO, we want the spread to stay negative (PredictIt overpriced)
            # If abs(spread) narrows below threshold, exit
            if abs(position.current_spread_pct) < position.min_spread_pct:
                return ExitSignal(
                    position=position,
                    reason=ExitReason.SPREAD_NARROWED,
                    urgency="MEDIUM",
                    details=f"Spread narrowed: {position.current_spread_pct:.1f}% (min: -{position.min_spread_pct}%)",
                )

        # Check EV threshold
        if position.current_ev_pct < position.min_ev_pct:
            return ExitSignal(
                position=position,
                reason=ExitReason.EV_DROPPED,
                urgency="MEDIUM",
                details=f"EV: {position.current_ev_pct:.1f}% (min: {position.min_ev_pct}%)",
            )

        return None

    def scan_for_exits(self) -> list[ExitSignal]:
        """
        Scan all positions for exit conditions.

        Returns:
            List of ExitSignals for positions that should be closed
        """
        exit_signals = []
        for position in self._positions.values():
            signal = self.check_exit_conditions(position)
            if signal:
                exit_signals.append(signal)
        return exit_signals


# Global tracker instance
_tracker: PositionTracker | None = None


def get_position_tracker() -> PositionTracker:
    """Get the global position tracker instance."""
    global _tracker
    if _tracker is None:
        _tracker = PositionTracker()
    return _tracker


if __name__ == "__main__":
    print("Position Tracker Test")
    print("=" * 60)

    # Create tracker with temp directory
    import tempfile
    tracker = PositionTracker(tempfile.gettempdir())

    # Add a test position
    print("\n1. Adding test position...")
    pos = tracker.add_position(
        contract_name="JD Vance",
        market_name="2028 Republican Presidential Nomination",
        action="BUY_YES",
        entry_price=0.35,
        polymarket_price=0.45,
        spread_pct=28.6,
        ev_pct=12.5,
        quantity=100,
        predictit_url="https://predictit.org/...",
        polymarket_slug="republican-presidential-nominee-2028",
        take_profit_pct=30.0,
        stop_loss_pct=-20.0,
    )
    print(f"   Created: {pos.id}")
    print(f"   Entry: ${pos.entry_price} | Spread: {pos.entry_spread_pct}% | EV: {pos.entry_ev_pct}%")

    # Update with new prices (favorable movement)
    print("\n2. Simulating favorable price movement...")
    tracker.update_position_prices(pos.id, 0.42, 0.48)
    pos = tracker.get_position(pos.id)
    print(f"   Current: ${pos.current_predictit_price} | P&L: {pos.pnl_pct:+.1f}%")

    # Check exit conditions
    print("\n3. Checking exit conditions...")
    signal = tracker.check_exit_conditions(pos)
    if signal:
        print(f"   EXIT SIGNAL: {signal.reason.value}")
        print(f"   Details: {signal.details}")
    else:
        print("   No exit signal")

    # Simulate take profit trigger
    print("\n4. Simulating take profit trigger...")
    tracker.update_position_prices(pos.id, 0.50, 0.52)
    pos = tracker.get_position(pos.id)
    print(f"   Current: ${pos.current_predictit_price} | P&L: {pos.pnl_pct:+.1f}%")

    signal = tracker.check_exit_conditions(pos)
    if signal:
        print(f"   EXIT SIGNAL: {signal.reason.value}")
        print(f"   Urgency: {signal.urgency}")
        print(f"   Details: {signal.details}")

    # Clean up
    tracker.remove_position(pos.id)
    print("\n✓ Position tracker test complete")
