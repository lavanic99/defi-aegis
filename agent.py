"""
DeFi Aegis v2 — Agent Orchestrator
Runs the full Observe → Assess → Decide → Propose → Evaluate loop.
"""

import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, "/opt/aegis")

from db import get_conn, init_db
from market_analyzer import fetch_all_markets, store_markets
from scanner import scan_positions
from model_loader import (
    compute_diagnostics,
    run_decisions,
    generate_proposals,
    refresh_volatilities,
    refresh_slippage_cache as refresh_slippage_curves,
)
# AIP generator is part of the public skeleton (not a private model)
try:
    from proposal_engine import generate_aips_for_scan
except ImportError:
    from models.proposal_engine import generate_aips_for_scan
from fork_simulator import simulate_all_proposals


def run_agent_cycle():
    """Execute one full agent cycle."""
    start = time.time()
    now = datetime.now(timezone.utc).isoformat()

    print("=" * 70)
    print("  DeFi Aegis — Agent Cycle")
    print(f"  Started: {now}")
    print("=" * 70)

    init_db()
    conn = get_conn()

    # Create scan record
    cursor = conn.execute(
        "INSERT INTO scans (timestamp) VALUES (?)", (now,)
    )
    scan_id = cursor.lastrowid
    conn.commit()

    # ── PHASE 1: OBSERVE ──
    print("\n─── PHASE 1: OBSERVE ───")
    print("  Fetching market parameters...")
    markets = fetch_all_markets()
    markets_stored = store_markets(conn, scan_id, now, markets)
    print(f"  ✓ Stored {markets_stored} market snapshots")

    print("\n  Fetching at-risk positions...")
    positions_count = scan_positions(conn, scan_id, now)
    print(f"  ✓ Stored {positions_count} at-risk positions")

    # Update scan record
    conn.execute("""
        UPDATE scans SET networks_scanned = ?, markets_found = ?, positions_found = ?
        WHERE id = ?
    """, (4, markets_stored, positions_count, scan_id))
    conn.commit()

    # ── PHASE 1b: REFRESH RISK DATA ──
    print()
    print("─── PHASE 1b: REFRESH RISK DATA ───")
    refresh_volatilities()
    refresh_slippage_curves()

    # ── PHASE 2: ASSESS ──
    print("\n─── PHASE 2: ASSESS ───")
    diagnostics_count = compute_diagnostics(conn, scan_id, now)

    # ── PHASE 3: DECIDE ──
    print("\n─── PHASE 3: DECIDE ───")
    decision_count = run_decisions(conn, scan_id, now)

    # ── PHASE 4: PROPOSE ──
    print("\n─── PHASE 4: PROPOSE ───")
    if decision_count > 0:
        proposals = generate_proposals(conn, scan_id)
    else:
        print("  No issues detected. No proposals needed.")
        proposals = []

    # -- PHASE 4b: VERIFY (Tenderly Simulation) --
    print("\n--- PHASE 4b: VERIFY ---")
    print("  Simulating calldata on Ethereum mainnet via Tenderly...")
    try:
        sim_results = simulate_all_proposals(conn)
        verified = sum(1 for r in sim_results if r.get("success") and not r.get("skipped"))
        total_sim = sum(1 for r in sim_results if not r.get("skipped"))
        urls = []
        for r in sim_results:
            prop_id = r.get("proposal_id")
            if r.get("success") and not r.get("skipped") and prop_id:
                conn.execute("UPDATE proposals SET status = 'VERIFIED' WHERE id = ?", (prop_id,))
            for tx in r.get("transactions", []):
                if tx.get("share_url"):
                    urls.append(tx["share_url"])
        conn.commit()
        print(f"  Verified: {verified}/{total_sim} proposals executable on mainnet")
        for url in urls:
            print(f"    -> {url}")
    except Exception as e:
        print(f"  [WARN] Tenderly simulation failed: {e}")

    # ── PHASE 5: EVALUATE ──
    print("\n─── PHASE 5: EVALUATE ───")
    # Mark old proposals as STALE if superseded
    conn.execute("""
        UPDATE proposals SET status = 'SUPERSEDED'
        WHERE status = 'ACTIVE' AND scan_id < ?
        AND (network, asset_symbol) IN (
            SELECT network, asset_symbol FROM proposals WHERE scan_id = ?
        )
    """, (scan_id, scan_id))
    stale = conn.execute("SELECT changes()").fetchone()[0]
    conn.commit()
    print(f"  ✓ Marked {stale} old proposals as SUPERSEDED")

    # ── SUMMARY ──
    duration = time.time() - start
    conn.execute("UPDATE scans SET duration_seconds = ? WHERE id = ?", (duration, scan_id))
    conn.commit()

    print("\n" + "=" * 70)
    print(f"  CYCLE COMPLETE | {duration:.1f}s")
    print(f"  Markets analyzed: {diagnostics_count}")
    print(f"  Issues detected: {decision_count}")
    print(f"  Proposals generated: {len(proposals)}")
    print("=" * 70)

    conn.close()


if __name__ == "__main__":
    run_agent_cycle()
