"""
DeFi Aegis v2 — Database Setup
"""

import sqlite3
from config import DB_PATH


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_conn()

    conn.executescript("""
        CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            networks_scanned INTEGER DEFAULT 0,
            markets_found INTEGER DEFAULT 0,
            positions_found INTEGER DEFAULT 0,
            duration_seconds REAL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS market_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_id INTEGER NOT NULL,
            timestamp TEXT NOT NULL,
            network TEXT NOT NULL,
            asset_symbol TEXT NOT NULL,
            asset_address TEXT,
            ltv REAL,
            liquidation_threshold REAL,
            liquidation_bonus REAL,
            supply_cap REAL,
            borrow_cap REAL,
            total_supply_usd REAL,
            total_borrow_usd REAL,
            supply_apy REAL,
            borrow_apy REAL,
            reserve_factor REAL,
            utilization_rate REAL,
            emode_category INTEGER DEFAULT 0,
            UNIQUE(scan_id, network, asset_symbol)
        );

        CREATE TABLE IF NOT EXISTS positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_id INTEGER NOT NULL,
            timestamp TEXT NOT NULL,
            network TEXT NOT NULL,
            wallet_address TEXT NOT NULL,
            health_factor REAL,
            total_supply_usd REAL,
            total_collateral_usd REAL,
            total_borrow_usd REAL,
            supplied_assets TEXT,
            borrowed_assets TEXT,
            position_type TEXT DEFAULT 'COMPLEX',
            aegis_score REAL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS diagnostics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_id INTEGER NOT NULL,
            timestamp TEXT NOT NULL,
            network TEXT NOT NULL,
            asset_symbol TEXT NOT NULL,
            total_borrow_usd REAL,
            total_supply_usd REAL,
            current_lt REAL,
            current_ltv REAL,
            current_lb REAL,
            current_supply_cap REAL,
            current_borrow_cap REAL,
            buffer_ratio REAL,
            cascade_5pct_usd REAL,
            cascade_10pct_usd REAL,
            cascade_15pct_usd REAL,
            top5_concentration REAL,
            top10_concentration REAL,
            hhi REAL,
            positions_near_liq INTEGER,
            positions_total INTEGER,
            near_liq_borrow_usd REAL,
            lb_margin REAL,
            supply_cap_util REAL,
            borrow_cap_util REAL,
            bad_debt_15pct_stress REAL,
            daily_vol_estimate REAL,
            UNIQUE(scan_id, network, asset_symbol)
        );

        CREATE TABLE IF NOT EXISTS decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_id INTEGER NOT NULL,
            timestamp TEXT NOT NULL,
            network TEXT NOT NULL,
            asset_symbol TEXT NOT NULL,
            parameter TEXT NOT NULL,
            direction TEXT NOT NULL,
            current_value REAL,
            proposed_value REAL,
            severity TEXT NOT NULL,
            ips_score REAL DEFAULT 0,
            reason TEXT
        );

        CREATE TABLE IF NOT EXISTS proposals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            network TEXT NOT NULL,
            asset_symbol TEXT NOT NULL,
            title TEXT,
            status TEXT DEFAULT 'ACTIVE',
            ips_score REAL,
            parameter_changes TEXT,
            metrics TEXT,
            rationale TEXT,
            tradeoffs TEXT,
            expected_benefit TEXT,
            chart_paths TEXT,
            raw_decisions TEXT
        );
    """)

    # ── Migrations: add new columns if they don't exist ──
    _add_column_if_missing(conn, "positions", "supplied_json", "TEXT")
    _add_column_if_missing(conn, "positions", "borrowed_json", "TEXT")
    _add_column_if_missing(conn, "diagnostics", "collateral_breakdown", "TEXT")

    conn.commit()
    conn.close()
    print("  ✓ Database initialized")


def _add_column_if_missing(conn, table, column, col_type):
    """Add a column to a table if it doesn't already exist."""
    cols = [row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
        print(f"  ✓ Added column {table}.{column}")


if __name__ == "__main__":
    init_db()
