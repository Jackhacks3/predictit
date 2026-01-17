"""
Enhanced Monitor

Continuous monitoring with:
- Configurable scan intervals (default 3600s/hourly for cloud hosting)
- Real-time notifications for entry/exit signals
- Position tracking and management
- Optimized API usage (only fetch mapped markets from Polymarket)
- Health check endpoint for cloud platforms
"""

import argparse
import os
import sys
import time
from datetime import datetime
from typing import Any

# Import health server for cloud deployments
try:
    from health import start_health_server, update_status
    HEALTH_SERVER_AVAILABLE = True
except ImportError:
    HEALTH_SERVER_AVAILABLE = False
    def update_status(*args, **kwargs):
        pass

from src.clients.predictit import PredictItClient
from src.clients.polymarket import PolymarketClient
from src.models.signals import Signal
from src.utils.config import load_mappings, get_polymarket_slugs
from src.utils.notifications import get_notification_manager, NotificationManager
from src.core.calculator import should_signal
from src.core.detector import scan, determine_confidence
from src.core.matcher import ContractMatcher
from src.core.positions import (
    get_position_tracker,
    PositionTracker,
    Position,
    ExitSignal,
    ExitReason,
)


class ArbitrageMonitor:
    """
    Enhanced arbitrage monitor with notifications and position tracking.
    """

    def __init__(
        self,
        min_spread_pct: float = 20.0,
        min_ev_pct: float = 5.0,
        scan_interval: int = 3600,
        fast_mode: bool = True,
    ):
        """
        Initialize the monitor.

        Args:
            min_spread_pct: Minimum spread % to trigger entry signal
            min_ev_pct: Minimum EV % to trigger entry signal
            scan_interval: Seconds between scans
            fast_mode: If True, only fetch Polymarket data for mapped slugs
        """
        self.min_spread_pct = min_spread_pct
        self.min_ev_pct = min_ev_pct
        self.scan_interval = scan_interval
        self.fast_mode = fast_mode

        # Initialize components
        self.mappings = load_mappings()
        self.pi_client = PredictItClient()
        self.pm_client = PolymarketClient()
        self.matcher = ContractMatcher(self.mappings)
        self.notifications = get_notification_manager()
        self.positions = get_position_tracker()

        # Track seen signals to avoid duplicate notifications
        self._seen_signals: set[str] = set()

        # Stats
        self.scan_count = 0
        self.signals_found = 0
        self.exits_triggered = 0

    def _get_signal_key(self, signal: Signal) -> str:
        """Generate unique key for a signal to track duplicates."""
        return f"{signal.contract_name}_{signal.action}"

    def _fetch_markets(self) -> tuple[list[dict], list[dict]]:
        """
        Fetch market data from both platforms.

        Returns:
            Tuple of (predictit_markets, polymarket_markets)
        """
        # PredictIt: Always fetch all (single request)
        pi_markets = self.pi_client.get_all_markets()

        # Polymarket: Fetch based on mode
        if self.fast_mode:
            # Only fetch markets we have mappings for
            pm_markets = []
            slugs = get_polymarket_slugs()
            for slug in slugs:
                market = self.pm_client.get_market_by_slug(slug)
                if market:
                    pm_markets.append(market)
                # Also search for related markets (multi-outcome events)
                related = self.pm_client.search_markets(slug.split("-")[0], limit=20)
                pm_markets.extend(related)
            # Deduplicate
            seen_ids = set()
            unique_markets = []
            for m in pm_markets:
                if m["id"] not in seen_ids:
                    seen_ids.add(m["id"])
                    unique_markets.append(m)
            pm_markets = unique_markets
        else:
            # Fetch all markets (slower but more complete)
            pm_markets = self.pm_client.get_all_markets(limit=2000)

        return pi_markets, pm_markets

    def _check_positions(self, pi_markets: list[dict], pm_markets: list[dict]) -> list[ExitSignal]:
        """
        Update open positions with current prices and check for exits.

        Returns:
            List of exit signals
        """
        exit_signals = []
        positions = self.positions.get_positions()

        if not positions:
            return exit_signals

        # Build price lookup from markets
        matched_pairs = self.matcher.match_contracts(pi_markets, pm_markets)

        for position in positions:
            # Find matching pair for this position
            for pair in matched_pairs:
                if pair.predictit.contract_name == position.contract_name:
                    pi_price = pair.predictit.buy_yes_price or pair.predictit.last_price or 0
                    pm_price = pair.polymarket.yes_price

                    # Update position
                    self.positions.update_position_prices(
                        position.id, pi_price, pm_price
                    )

                    # Check exit conditions
                    updated_pos = self.positions.get_position(position.id)
                    if updated_pos:
                        signal = self.positions.check_exit_conditions(updated_pos)
                        if signal:
                            exit_signals.append(signal)
                    break

        return exit_signals

    def _process_entry_signals(self, signals: list[Signal]) -> list[Signal]:
        """
        Process entry signals, filtering duplicates and sending notifications.

        Returns:
            List of new signals (not previously seen)
        """
        new_signals = []

        for signal in signals:
            key = self._get_signal_key(signal)

            if key not in self._seen_signals:
                self._seen_signals.add(key)
                new_signals.append(signal)

                # Send notification
                self.notifications.send_entry_signal(
                    contract_name=signal.contract_name,
                    action=signal.action,
                    predictit_price=signal.predictit_price,
                    polymarket_price=signal.polymarket_price,
                    spread_pct=signal.spread_pct,
                    ev_pct=signal.net_ev_pct,
                    confidence=signal.confidence,
                    url=signal.predictit_url,
                )

        return new_signals

    def _process_exit_signals(self, exit_signals: list[ExitSignal]) -> None:
        """Process exit signals and send notifications."""
        for signal in exit_signals:
            pos = signal.position

            self.notifications.send_exit_signal(
                contract_name=pos.contract_name,
                reason=signal.reason.value,
                entry_price=pos.entry_price,
                current_price=pos.current_predictit_price,
                pnl_pct=pos.pnl_pct,
            )

            # Clear from seen signals so it can re-alert if opportunity reappears
            signal_key = f"{pos.contract_name}_{pos.action}"
            self._seen_signals.discard(signal_key)

            self.exits_triggered += 1

    def run_scan(self) -> tuple[list[Signal], list[ExitSignal]]:
        """
        Run a single scan cycle.

        Returns:
            Tuple of (entry_signals, exit_signals)
        """
        self.scan_count += 1

        # Fetch markets
        pi_markets, pm_markets = self._fetch_markets()

        # Match contracts
        matched_pairs = self.matcher.match_contracts(pi_markets, pm_markets)

        # Scan for entry opportunities
        entry_signals = scan(
            matched_pairs,
            min_spread_pct=self.min_spread_pct,
            min_ev_pct=self.min_ev_pct,
        )

        # Process new entry signals
        new_entries = self._process_entry_signals(entry_signals)
        self.signals_found += len(new_entries)

        # Check open positions for exits
        exit_signals = self._check_positions(pi_markets, pm_markets)
        self._process_exit_signals(exit_signals)

        return entry_signals, exit_signals

    def run(self) -> None:
        """Run continuous monitoring loop."""
        # Start health check server for cloud platforms
        if HEALTH_SERVER_AVAILABLE:
            try:
                health_port = int(os.environ.get("HEALTH_PORT", 8080))
                start_health_server(health_port)
            except Exception as e:
                print(f"Warning: Could not start health server: {e}")

        # Calculate human-readable interval
        interval_mins = self.scan_interval / 60
        if interval_mins >= 60:
            interval_str = f"{interval_mins / 60:.1f} hours"
        elif interval_mins >= 1:
            interval_str = f"{interval_mins:.0f} minutes"
        else:
            interval_str = f"{self.scan_interval} seconds"

        print()
        print("=" * 70)
        print("ARBITRAGE MONITOR - LIVE (Cloud Ready)")
        print("=" * 70)
        print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Scan interval: {interval_str} ({self.scan_interval}s)")
        print(f"Thresholds: spread >= {self.min_spread_pct}%, EV >= {self.min_ev_pct}%")
        print(f"Fast mode: {self.fast_mode}")
        print(f"Open positions: {len(self.positions.get_positions())}")
        print()
        print("Notifications: Telegram + Console")
        print("Health check: http://0.0.0.0:8080/health")
        print("Press Ctrl+C to stop")
        print("=" * 70)

        while True:
            try:
                scan_start = time.time()
                print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Scanning...", end=" ", flush=True)

                entry_signals, exit_signals = self.run_scan()

                scan_time = time.time() - scan_start
                print(f"done ({scan_time:.1f}s)")

                # Update health status
                update_status(scan_count=self.scan_count, signals_found=self.signals_found)

                # Summary
                if entry_signals:
                    print(f"  Entry signals: {len(entry_signals)}")
                if exit_signals:
                    print(f"  Exit signals: {len(exit_signals)}")

                positions = self.positions.get_positions()
                if positions:
                    print(f"  Open positions: {len(positions)}")

                # Show next scan time for long intervals
                if self.scan_interval >= 300:  # 5+ minutes
                    next_scan = datetime.now().timestamp() + self.scan_interval
                    next_time = datetime.fromtimestamp(next_scan).strftime('%H:%M:%S')
                    print(f"  Next scan: {next_time}")

                # Wait for next scan
                time.sleep(self.scan_interval)

            except KeyboardInterrupt:
                print("\n\nMonitor stopped.")
                print(f"Total scans: {self.scan_count}")
                print(f"Signals found: {self.signals_found}")
                print(f"Exits triggered: {self.exits_triggered}")
                break

            except Exception as e:
                print(f"\nError: {e}")
                self.notifications.send_error(str(e))
                time.sleep(self.scan_interval)


def main():
    """CLI entry point for monitor."""
    parser = argparse.ArgumentParser(
        description="PredictIt-Polymarket Arbitrage Monitor",
    )
    parser.add_argument(
        "--interval", "-i",
        type=int,
        default=int(os.environ.get("SCAN_INTERVAL", 3600)),
        help="Seconds between scans (default: 3600 = hourly)",
    )
    parser.add_argument(
        "--min-spread",
        type=float,
        default=float(os.environ.get("MIN_SPREAD_PCT", 20.0)),
        help="Minimum spread %% (default: 20)",
    )
    parser.add_argument(
        "--min-ev",
        type=float,
        default=float(os.environ.get("MIN_EV_PCT", 5.0)),
        help="Minimum EV %% (default: 5)",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Fetch all Polymarket markets (slower but more complete)",
    )

    args = parser.parse_args()

    monitor = ArbitrageMonitor(
        min_spread_pct=args.min_spread,
        min_ev_pct=args.min_ev,
        scan_interval=args.interval,
        fast_mode=not args.full,
    )

    monitor.run()


if __name__ == "__main__":
    main()
