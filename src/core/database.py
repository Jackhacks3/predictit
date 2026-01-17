"""
Database Integration for Position Tracking

Stores positions and signals in Neon PostgreSQL for persistence,
historical analysis, and cross-device access.

Uses environment variables for connection:
- PGHOST, PGDATABASE, PGUSER, PGPASSWORD, PGSSLMODE
"""

import os
import json
from datetime import datetime
from typing import Any
from contextlib import contextmanager

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    HAS_PSYCOPG2 = True
except ImportError:
    HAS_PSYCOPG2 = False
    psycopg2 = None
    RealDictCursor = None


def get_connection_string() -> str:
    """Build connection string from environment variables."""
    host = os.environ.get("PGHOST", "")
    database = os.environ.get("PGDATABASE", "neondb")
    user = os.environ.get("PGUSER", "")
    password = os.environ.get("PGPASSWORD", "")
    sslmode = os.environ.get("PGSSLMODE", "require")

    if not host or not user or not password:
        return ""

    return f"postgresql://{user}:{password}@{host}/{database}?sslmode={sslmode}"


def is_database_configured() -> bool:
    """Check if database connection is configured."""
    return bool(get_connection_string()) and HAS_PSYCOPG2


@contextmanager
def get_connection():
    """Get a database connection context manager."""
    if not HAS_PSYCOPG2:
        raise RuntimeError("psycopg2 not installed. Run: pip install psycopg2-binary")

    conn_str = get_connection_string()
    if not conn_str:
        raise RuntimeError("Database not configured. Set PGHOST, PGUSER, PGPASSWORD in .env")

    conn = psycopg2.connect(conn_str)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# SQL for creating the positions table
CREATE_POSITIONS_TABLE = """
CREATE TABLE IF NOT EXISTS arbitrage_positions (
    id VARCHAR(255) PRIMARY KEY,
    contract_name VARCHAR(255) NOT NULL,
    market_name VARCHAR(500) NOT NULL,
    action VARCHAR(20) NOT NULL CHECK (action IN ('BUY_YES', 'BUY_NO')),

    -- Entry data
    entry_price DECIMAL(10, 4) NOT NULL,
    entry_polymarket_price DECIMAL(10, 4) NOT NULL,
    entry_spread_pct DECIMAL(10, 2) NOT NULL,
    entry_ev_pct DECIMAL(10, 2) NOT NULL,
    entry_time TIMESTAMP WITH TIME ZONE NOT NULL,
    quantity INTEGER DEFAULT 1,

    -- URLs for reference
    predictit_url TEXT,
    polymarket_slug VARCHAR(500),

    -- Current state (updated each scan)
    current_predictit_price DECIMAL(10, 4),
    current_polymarket_price DECIMAL(10, 4),
    current_spread_pct DECIMAL(10, 2),
    current_ev_pct DECIMAL(10, 2),
    last_updated TIMESTAMP WITH TIME ZONE,

    -- Exit parameters
    take_profit_pct DECIMAL(10, 2) DEFAULT 50.0,
    stop_loss_pct DECIMAL(10, 2) DEFAULT -30.0,
    min_spread_pct DECIMAL(10, 2) DEFAULT 10.0,
    min_ev_pct DECIMAL(10, 2) DEFAULT 2.0,
    max_hold_hours DECIMAL(10, 2) DEFAULT 168.0,

    -- Status tracking
    status VARCHAR(20) DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'CLOSED', 'EXPIRED')),
    exit_reason VARCHAR(100),
    exit_time TIMESTAMP WITH TIME ZONE,
    exit_price DECIMAL(10, 4),
    realized_pnl DECIMAL(10, 4),
    realized_pnl_pct DECIMAL(10, 2),

    -- Metadata
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Index for fast lookups
CREATE INDEX IF NOT EXISTS idx_positions_status ON arbitrage_positions(status);
CREATE INDEX IF NOT EXISTS idx_positions_contract ON arbitrage_positions(contract_name);
CREATE INDEX IF NOT EXISTS idx_positions_entry_time ON arbitrage_positions(entry_time);
"""

# SQL for creating the signals table (history of all signals)
CREATE_SIGNALS_TABLE = """
CREATE TABLE IF NOT EXISTS arbitrage_signals (
    id SERIAL PRIMARY KEY,
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
    market_name VARCHAR(500) NOT NULL,
    contract_name VARCHAR(255) NOT NULL,

    -- Prices
    predictit_price DECIMAL(10, 4) NOT NULL,
    polymarket_price DECIMAL(10, 4) NOT NULL,
    spread DECIMAL(10, 4) NOT NULL,
    spread_pct DECIMAL(10, 2) NOT NULL,

    -- EV calculations
    net_ev DECIMAL(10, 4) NOT NULL,
    net_ev_pct DECIMAL(10, 2) NOT NULL,

    -- Signal details
    action VARCHAR(20) NOT NULL,
    confidence VARCHAR(20) NOT NULL,

    -- URLs
    predictit_url TEXT,
    polymarket_slug VARCHAR(500),

    -- Whether this signal was acted upon
    position_opened BOOLEAN DEFAULT FALSE,
    position_id VARCHAR(255),

    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_signals_timestamp ON arbitrage_signals(timestamp);
CREATE INDEX IF NOT EXISTS idx_signals_contract ON arbitrage_signals(contract_name);
CREATE INDEX IF NOT EXISTS idx_signals_action ON arbitrage_signals(action);
"""


def init_database() -> bool:
    """
    Initialize database tables if they don't exist.

    Returns:
        True if successful, False if database not configured
    """
    if not is_database_configured():
        return False

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(CREATE_POSITIONS_TABLE)
                cur.execute(CREATE_SIGNALS_TABLE)
        return True
    except Exception as e:
        print(f"Database initialization error: {e}")
        return False


class DatabasePositionStore:
    """
    Database-backed position storage.

    Drop-in replacement for JSON file storage in PositionTracker.
    """

    def __init__(self):
        """Initialize and ensure tables exist."""
        self._initialized = init_database()
        if not self._initialized:
            print("Warning: Database not configured, positions will not be persisted to DB")

    @property
    def is_available(self) -> bool:
        """Check if database is available."""
        return self._initialized

    def save_position(self, position_data: dict[str, Any]) -> bool:
        """
        Save or update a position in the database.

        Args:
            position_data: Position dictionary from Position.to_dict()

        Returns:
            True if successful
        """
        if not self._initialized:
            return False

        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO arbitrage_positions (
                            id, contract_name, market_name, action,
                            entry_price, entry_polymarket_price, entry_spread_pct, entry_ev_pct,
                            entry_time, quantity, predictit_url, polymarket_slug,
                            current_predictit_price, current_polymarket_price,
                            current_spread_pct, current_ev_pct, last_updated,
                            take_profit_pct, stop_loss_pct, min_spread_pct, min_ev_pct, max_hold_hours
                        ) VALUES (
                            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                        )
                        ON CONFLICT (id) DO UPDATE SET
                            current_predictit_price = EXCLUDED.current_predictit_price,
                            current_polymarket_price = EXCLUDED.current_polymarket_price,
                            current_spread_pct = EXCLUDED.current_spread_pct,
                            current_ev_pct = EXCLUDED.current_ev_pct,
                            last_updated = EXCLUDED.last_updated,
                            updated_at = NOW()
                    """, (
                        position_data["id"],
                        position_data["contract_name"],
                        position_data["market_name"],
                        position_data["action"],
                        position_data["entry_price"],
                        position_data["entry_polymarket_price"],
                        position_data["entry_spread_pct"],
                        position_data["entry_ev_pct"],
                        position_data["entry_time"],
                        position_data.get("quantity", 1),
                        position_data.get("predictit_url", ""),
                        position_data.get("polymarket_slug", ""),
                        position_data.get("current_predictit_price", position_data["entry_price"]),
                        position_data.get("current_polymarket_price", position_data["entry_polymarket_price"]),
                        position_data.get("current_spread_pct", position_data["entry_spread_pct"]),
                        position_data.get("current_ev_pct", position_data["entry_ev_pct"]),
                        position_data.get("last_updated", position_data["entry_time"]),
                        position_data.get("take_profit_pct", 50.0),
                        position_data.get("stop_loss_pct", -30.0),
                        position_data.get("min_spread_pct", 10.0),
                        position_data.get("min_ev_pct", 2.0),
                        position_data.get("max_hold_hours", 168.0),
                    ))
            return True
        except Exception as e:
            print(f"Error saving position to database: {e}")
            return False

    def load_positions(self) -> list[dict[str, Any]]:
        """
        Load all open positions from database.

        Returns:
            List of position dictionaries
        """
        if not self._initialized:
            return []

        try:
            with get_connection() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("""
                        SELECT * FROM arbitrage_positions
                        WHERE status = 'OPEN'
                        ORDER BY entry_time DESC
                    """)
                    rows = cur.fetchall()

                    # Convert to standard dict format
                    positions = []
                    for row in rows:
                        pos = dict(row)
                        # Convert Decimal to float
                        for key in ["entry_price", "entry_polymarket_price", "entry_spread_pct",
                                   "entry_ev_pct", "current_predictit_price", "current_polymarket_price",
                                   "current_spread_pct", "current_ev_pct", "take_profit_pct",
                                   "stop_loss_pct", "min_spread_pct", "min_ev_pct", "max_hold_hours"]:
                            if pos.get(key) is not None:
                                pos[key] = float(pos[key])
                        # Convert timestamp to ISO string
                        for key in ["entry_time", "last_updated", "exit_time"]:
                            if pos.get(key) is not None:
                                pos[key] = pos[key].isoformat()
                        positions.append(pos)

                    return positions
        except Exception as e:
            print(f"Error loading positions from database: {e}")
            return []

    def close_position(
        self,
        position_id: str,
        exit_reason: str,
        exit_price: float | None = None,
        realized_pnl: float | None = None,
        realized_pnl_pct: float | None = None,
    ) -> bool:
        """
        Mark a position as closed.

        Args:
            position_id: Position ID to close
            exit_reason: Reason for closing
            exit_price: Final exit price
            realized_pnl: Realized profit/loss in $
            realized_pnl_pct: Realized P&L as percentage

        Returns:
            True if successful
        """
        if not self._initialized:
            return False

        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        UPDATE arbitrage_positions
                        SET status = 'CLOSED',
                            exit_reason = %s,
                            exit_time = NOW(),
                            exit_price = %s,
                            realized_pnl = %s,
                            realized_pnl_pct = %s,
                            updated_at = NOW()
                        WHERE id = %s
                    """, (exit_reason, exit_price, realized_pnl, realized_pnl_pct, position_id))
            return True
        except Exception as e:
            print(f"Error closing position in database: {e}")
            return False

    def delete_position(self, position_id: str) -> bool:
        """
        Delete a position from the database (use close_position for normal exits).

        Args:
            position_id: Position ID to delete

        Returns:
            True if successful
        """
        if not self._initialized:
            return False

        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM arbitrage_positions WHERE id = %s", (position_id,))
            return True
        except Exception as e:
            print(f"Error deleting position from database: {e}")
            return False

    def save_signal(self, signal_data: dict[str, Any]) -> int | None:
        """
        Save a signal to the history table.

        Args:
            signal_data: Signal dictionary

        Returns:
            Signal ID if successful, None otherwise
        """
        if not self._initialized:
            return None

        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO arbitrage_signals (
                            timestamp, market_name, contract_name,
                            predictit_price, polymarket_price, spread, spread_pct,
                            net_ev, net_ev_pct, action, confidence,
                            predictit_url, polymarket_slug
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        RETURNING id
                    """, (
                        signal_data.get("timestamp", datetime.now().isoformat()),
                        signal_data["market_name"],
                        signal_data["contract_name"],
                        signal_data["predictit_price"],
                        signal_data["polymarket_price"],
                        signal_data["spread"],
                        signal_data["spread_pct"],
                        signal_data["net_ev"],
                        signal_data["net_ev_pct"],
                        signal_data["action"],
                        signal_data["confidence"],
                        signal_data.get("predictit_url", ""),
                        signal_data.get("polymarket_slug", ""),
                    ))
                    result = cur.fetchone()
                    return result[0] if result else None
        except Exception as e:
            print(f"Error saving signal to database: {e}")
            return None

    def get_signal_history(
        self,
        contract_name: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """
        Get signal history from database.

        Args:
            contract_name: Optional filter by contract
            limit: Maximum number of signals to return

        Returns:
            List of signal dictionaries
        """
        if not self._initialized:
            return []

        try:
            with get_connection() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    if contract_name:
                        cur.execute("""
                            SELECT * FROM arbitrage_signals
                            WHERE contract_name = %s
                            ORDER BY timestamp DESC
                            LIMIT %s
                        """, (contract_name, limit))
                    else:
                        cur.execute("""
                            SELECT * FROM arbitrage_signals
                            ORDER BY timestamp DESC
                            LIMIT %s
                        """, (limit,))

                    rows = cur.fetchall()
                    return [dict(row) for row in rows]
        except Exception as e:
            print(f"Error loading signals from database: {e}")
            return []

    def get_position_stats(self) -> dict[str, Any]:
        """
        Get aggregate statistics on positions.

        Returns:
            Dictionary with position statistics
        """
        if not self._initialized:
            return {"error": "Database not configured"}

        try:
            with get_connection() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("""
                        SELECT
                            COUNT(*) FILTER (WHERE status = 'OPEN') as open_positions,
                            COUNT(*) FILTER (WHERE status = 'CLOSED') as closed_positions,
                            AVG(realized_pnl_pct) FILTER (WHERE status = 'CLOSED') as avg_pnl_pct,
                            SUM(realized_pnl) FILTER (WHERE status = 'CLOSED') as total_realized_pnl,
                            COUNT(*) FILTER (WHERE status = 'CLOSED' AND realized_pnl > 0) as winning_trades,
                            COUNT(*) FILTER (WHERE status = 'CLOSED' AND realized_pnl <= 0) as losing_trades
                        FROM arbitrage_positions
                    """)
                    row = cur.fetchone()
                    return dict(row) if row else {}
        except Exception as e:
            print(f"Error getting position stats: {e}")
            return {"error": str(e)}


# Global database store instance
_db_store: DatabasePositionStore | None = None


def get_database_store() -> DatabasePositionStore:
    """Get the global database store instance."""
    global _db_store
    if _db_store is None:
        _db_store = DatabasePositionStore()
    return _db_store


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()

    print("Database Integration Test")
    print("=" * 60)

    print(f"\n1. Checking configuration...")
    print(f"   Database configured: {is_database_configured()}")
    print(f"   psycopg2 installed: {HAS_PSYCOPG2}")

    if is_database_configured():
        print(f"\n2. Initializing database...")
        success = init_database()
        print(f"   Success: {success}")

        if success:
            store = get_database_store()

            print(f"\n3. Testing position save...")
            test_position = {
                "id": "test_position_001",
                "contract_name": "JD Vance",
                "market_name": "2028 Republican Presidential Nomination",
                "action": "BUY_YES",
                "entry_price": 0.35,
                "entry_polymarket_price": 0.42,
                "entry_spread_pct": 20.0,
                "entry_ev_pct": 8.5,
                "entry_time": datetime.now().isoformat(),
                "quantity": 100,
            }
            saved = store.save_position(test_position)
            print(f"   Saved: {saved}")

            print(f"\n4. Loading positions...")
            positions = store.load_positions()
            print(f"   Found {len(positions)} open positions")

            print(f"\n5. Getting stats...")
            stats = store.get_position_stats()
            for k, v in stats.items():
                print(f"   {k}: {v}")

            print(f"\n6. Cleaning up test position...")
            deleted = store.delete_position("test_position_001")
            print(f"   Deleted: {deleted}")
    else:
        print("\n   Skipping database tests - not configured")
        print("   Add these to your .env file:")
        print("   PGHOST=your-host.neon.tech")
        print("   PGDATABASE=neondb")
        print("   PGUSER=neondb_owner")
        print("   PGPASSWORD=your-password")
        print("   PGSSLMODE=require")
