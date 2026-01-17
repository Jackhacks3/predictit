#!/usr/bin/env python3
"""
PredictIt-Polymarket Arbitrage Scanner

Finds arbitrage opportunities between PredictIt and Polymarket prediction markets.

Usage:
    python main.py              # Run a single scan
    python main.py monitor      # Continuous monitoring mode
    python main.py --verbose    # Show detailed output
    python main.py --json       # Output as JSON
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime

from src.clients.predictit import PredictItClient
from src.clients.polymarket import PolymarketClient
from src.core.matcher import ContractMatcher
from src.core.detector import scan, display_signals, format_signal
from src.utils.config import load_mappings
from src.utils.notifications import (
    notify_detailed_signal,
    send_scan_summary,
    get_notification_manager,
)


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Find arbitrage opportunities between PredictIt and Polymarket",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                        # Single scan with defaults
  python main.py monitor                # Continuous monitoring
  python main.py monitor --interval 60  # Monitor every 60 seconds
  python main.py -v                     # Verbose output
  python main.py --min-spread 3.0       # Lower spread threshold
  python main.py --min-ev 0.5           # Lower EV threshold
  python main.py --json                 # JSON output for piping
  python main.py --top 5                # Show only top 5 signals
        """
    )

    # Subcommands
    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Monitor subcommand
    monitor_parser = subparsers.add_parser(
        "monitor",
        help="Continuous monitoring mode"
    )
    monitor_parser.add_argument(
        "--interval",
        type=int,
        default=int(os.environ.get("SCAN_INTERVAL", 120)),
        metavar="SEC",
        help="Seconds between scans (default: 120, or SCAN_INTERVAL env var)"
    )

    # Global arguments
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Show detailed progress and debug information"
    )

    parser.add_argument(
        "--min-spread",
        type=float,
        default=float(os.environ.get("MIN_SPREAD_PCT", 5.0)),
        metavar="PCT",
        help="Minimum spread percentage to flag (default: 5.0)"
    )

    parser.add_argument(
        "--min-ev",
        type=float,
        default=float(os.environ.get("MIN_EV_PCT", 3.0)),
        metavar="PCT",
        help="Minimum expected value percentage to flag (default: 3.0)"
    )

    parser.add_argument(
        "--json",
        action="store_true",
        help="Output results as JSON"
    )

    parser.add_argument(
        "--top",
        type=int,
        default=None,
        metavar="N",
        help="Show only top N signals (default: show all)"
    )

    parser.add_argument(
        "--all",
        action="store_true",
        help="Show all price comparisons, not just signals"
    )

    parser.add_argument(
        "--output",
        type=str,
        default=None,
        metavar="FILE",
        help="Write signals to file (append mode)"
    )

    parser.add_argument(
        "--notify",
        action="store_true",
        default=bool(os.environ.get("TELEGRAM_BOT_TOKEN")),
        help="Send Telegram notifications for viable signals (auto-enabled if TELEGRAM_BOT_TOKEN is set)"
    )

    parser.add_argument(
        "--no-notify",
        action="store_true",
        help="Disable Telegram notifications even if configured"
    )

    return parser.parse_args()


def log(message: str, verbose: bool = True):
    """Print message with timestamp."""
    if verbose:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}")


def run_scan(args, mappings=None, pi_client=None, pm_client=None, matcher=None):
    """Run a single arbitrage scan."""

    # Initialize components if not provided (for single scan mode)
    if mappings is None:
        log("Loading contract mappings...", args.verbose)
        try:
            mappings = load_mappings()
            log(f"  Loaded {len(mappings.get('mappings', []))} market mappings", args.verbose)
        except FileNotFoundError as e:
            print(f"ERROR: Could not load mappings: {e}", file=sys.stderr)
            return 1, []

    if pi_client is None:
        pi_client = PredictItClient()

    if pm_client is None:
        pm_client = PolymarketClient()

    if matcher is None:
        matcher = ContractMatcher(mappings)

    # Fetch PredictIt markets
    log("Fetching PredictIt markets...", args.verbose)
    try:
        pi_markets = pi_client.get_all_markets()
        log(f"  Retrieved {len(pi_markets)} markets", args.verbose)
    except Exception as e:
        print(f"ERROR: Failed to fetch PredictIt markets: {e}", file=sys.stderr)
        return 1, []

    # Fetch Polymarket markets
    log("Fetching Polymarket markets...", args.verbose)
    try:
        pm_markets = pm_client.get_all_markets(limit=2000)
        log(f"  Retrieved {len(pm_markets)} markets", args.verbose)
    except Exception as e:
        print(f"ERROR: Failed to fetch Polymarket markets: {e}", file=sys.stderr)
        return 1, []

    # Match contracts
    log("Matching contracts between platforms...", args.verbose)
    matched_pairs = matcher.match_contracts(pi_markets, pm_markets)
    log(f"  Found {len(matched_pairs)} matched pairs", args.verbose)

    if len(matched_pairs) == 0:
        if args.json:
            print(json.dumps({"error": "No matched pairs found", "signals": []}))
        else:
            print("\nNo matched contract pairs found.")
            print("Check that market IDs and slugs in contract_mappings.json are correct.")
        return 1, []

    # Show all pairs if requested
    if args.all and not args.json:
        print("\n" + "=" * 70)
        print("ALL MATCHED PAIRS (Price Comparison)")
        print("=" * 70)

        for pair in matched_pairs:
            pi = pair.predictit
            pm = pair.polymarket
            pi_price = pi.buy_yes_price or pi.last_price or 0
            pm_price = pm.yes_price
            spread = pm_price - pi_price
            spread_pct = (spread / pi_price * 100) if pi_price > 0 else 0

            print(f"\n{pi.contract_name}")
            print(f"  PredictIt:  ${pi_price:.2f}")
            print(f"  Polymarket: ${pm_price:.4f}")
            print(f"  Spread:     {spread_pct:+.2f}%")

    # Scan for arbitrage signals
    log(f"Scanning for arbitrage (min_spread={args.min_spread}%, min_ev={args.min_ev}%)...", args.verbose)
    signals = scan(matched_pairs, min_spread_pct=args.min_spread, min_ev_pct=args.min_ev)
    log(f"  Found {len(signals)} signals", args.verbose)

    # Apply top N filter
    if args.top and len(signals) > args.top:
        signals = signals[:args.top]

    # Output results
    if args.json:
        output = {
            "timestamp": datetime.now().isoformat(),
            "matched_pairs": len(matched_pairs),
            "signals_count": len(signals),
            "thresholds": {
                "min_spread_pct": args.min_spread,
                "min_ev_pct": args.min_ev
            },
            "signals": [
                {
                    "market_name": s.market_name,
                    "contract_name": s.contract_name,
                    "action": s.action,
                    "predictit_price": s.predictit_price,
                    "polymarket_price": s.polymarket_price,
                    "spread_pct": s.spread_pct,
                    "net_ev_pct": s.net_ev_pct,
                    "confidence": s.confidence,
                    "predictit_url": s.predictit_url,
                    "polymarket_slug": s.polymarket_slug
                }
                for s in signals
            ]
        }
        print(json.dumps(output, indent=2))
    else:
        # Print header
        print("\n" + "=" * 70)
        print("PREDICTIT-POLYMARKET ARBITRAGE SCANNER")
        print("=" * 70)
        print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Matched Pairs: {len(matched_pairs)}")
        print(f"Thresholds: spread >= {args.min_spread}%, EV >= {args.min_ev}%")

        if signals:
            display_signals(signals)

            # Summary
            print("\n" + "-" * 70)
            print("SUMMARY")
            print("-" * 70)
            high = sum(1 for s in signals if s.confidence == "HIGH")
            medium = sum(1 for s in signals if s.confidence == "MEDIUM")
            low = sum(1 for s in signals if s.confidence == "LOW")
            print(f"  Total Signals: {len(signals)}")
            print(f"  HIGH confidence: {high}")
            print(f"  MEDIUM confidence: {medium}")
            print(f"  LOW confidence: {low}")

            if signals:
                best = signals[0]
                print(f"\n  Best Opportunity: {best.contract_name}")
                print(f"    Action: {best.action}")
                print(f"    Spread: {best.spread_pct:+.2f}%")
                print(f"    Net EV: {best.net_ev_pct:+.2f}%")

            # Send Telegram notifications for viable signals
            should_notify = args.notify and not getattr(args, 'no_notify', False)
            if should_notify and signals:
                log("Sending Telegram notifications for viable signals...", args.verbose)
                # Send detailed reports for HIGH and MEDIUM confidence signals with positive EV
                notified_count = 0
                for signal in signals:
                    if signal.confidence in ("HIGH", "MEDIUM") and signal.net_ev_pct > 0:
                        try:
                            notify_detailed_signal(signal)
                            notified_count += 1
                        except Exception as e:
                            log(f"  Notification error: {e}", args.verbose)
                log(f"  Sent {notified_count} detailed notifications", args.verbose)
        else:
            print("\n" + "-" * 70)
            print("NO ARBITRAGE SIGNALS FOUND")
            print("-" * 70)
            print(f"  No opportunities meet the thresholds:")
            print(f"    - Spread >= {args.min_spread}%")
            print(f"    - Expected Value >= {args.min_ev}%")
            print("\n  Try lowering thresholds with --min-spread and --min-ev")
            print("  Or use --all to see all price comparisons")

    # Write to output file if specified
    if args.output and signals:
        try:
            with open(args.output, "a") as f:
                for s in signals:
                    line = json.dumps({
                        "timestamp": datetime.now().isoformat(),
                        "contract": s.contract_name,
                        "action": s.action,
                        "predictit": s.predictit_price,
                        "polymarket": s.polymarket_price,
                        "spread_pct": s.spread_pct,
                        "ev_pct": s.net_ev_pct
                    })
                    f.write(line + "\n")
            log(f"  Wrote {len(signals)} signals to {args.output}", args.verbose)
        except Exception as e:
            print(f"WARNING: Could not write to output file: {e}", file=sys.stderr)

    return 0, signals


def run_monitor(args):
    """Run continuous monitoring mode."""
    interval = getattr(args, "interval", 120)

    print("\n" + "#" * 70)
    print("#" + " " * 68 + "#")
    print("#" + "ARBITRAGE MONITOR - CONTINUOUS MODE".center(68) + "#")
    print("#" + " " * 68 + "#")
    print("#" * 70)
    print(f"\nStarting monitor at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Scan interval: {interval} seconds")
    print(f"Thresholds: spread >= {args.min_spread}%, EV >= {args.min_ev}%")
    print("\nPress Ctrl+C to stop\n")
    print("-" * 70)

    # Pre-load components for efficiency
    log("Initializing components...", True)
    try:
        mappings = load_mappings()
        pi_client = PredictItClient()
        pm_client = PolymarketClient()
        matcher = ContractMatcher(mappings)
        log("  Components initialized", True)
    except Exception as e:
        print(f"ERROR: Failed to initialize: {e}", file=sys.stderr)
        return 1

    scan_count = 0
    total_signals = 0

    while True:
        scan_count += 1
        print(f"\n{'=' * 70}")
        print(f"SCAN #{scan_count} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 70)

        try:
            exit_code, signals = run_scan(
                args,
                mappings=mappings,
                pi_client=pi_client,
                pm_client=pm_client,
                matcher=matcher
            )
            total_signals += len(signals)

            if signals:
                print(f"\n*** {len(signals)} SIGNAL(S) FOUND ***")
            else:
                print("\n  No signals this scan")

            print(f"\n  Total signals found: {total_signals} (across {scan_count} scans)")

        except Exception as e:
            print(f"\nERROR during scan: {type(e).__name__}: {e}", file=sys.stderr)

        # Wait for next scan
        print(f"\n  Next scan in {interval} seconds...")
        print("-" * 70)

        try:
            time.sleep(interval)
        except KeyboardInterrupt:
            print("\n\nMonitor stopped by user.")
            print(f"Total scans: {scan_count}")
            print(f"Total signals: {total_signals}")
            return 0

    return 0


def main():
    """Main entry point."""
    args = parse_args()

    try:
        if args.command == "monitor":
            return run_monitor(args)
        else:
            exit_code, _ = run_scan(args)
            return exit_code
    except KeyboardInterrupt:
        print("\n\nInterrupted by user.")
        return 130
    except Exception as e:
        print(f"\nUnexpected error: {type(e).__name__}: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
