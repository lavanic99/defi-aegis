"""
Example Diagnostics Model (stub)

Replace this with your own implementation in models/diagnostics.py

Your diagnostics module must implement:
    compute_diagnostics(conn, scan_id, timestamp) -> None
    
It should compute and store per-market risk metrics:
    - buffer_ratio: safety margin in daily vol moves
    - cascade_Xpct_usd: cumulative borrow at risk per price drop
    - concentration: top-N borrower share (HHI)
    - lb_margin: liquidation bonus vs real slippage
    - bad_debt_stress: estimated bad debt under stress scenarios
"""

def compute_diagnostics(conn, scan_id, timestamp):
    """
    Compute risk diagnostics for all markets in this scan.
    
    This stub computes basic metrics. Replace with your proprietary
    risk models for production use.
    """
    print("  [STUB] Using example diagnostics model")
    print("  [STUB] Replace models_example/diagnostics.py with your own in models/diagnostics.py")
    
    markets = conn.execute(
        "SELECT * FROM market_snapshots WHERE scan_id = ?", (scan_id,)
    ).fetchall()
    
    for m in markets:
        # Basic stub — just stores placeholder values
        conn.execute("""
            INSERT OR REPLACE INTO diagnostics 
            (scan_id, timestamp, network, asset_symbol, total_borrow_usd, total_supply_usd,
             current_lt, current_ltv, current_lb, current_supply_cap, current_borrow_cap,
             buffer_ratio, cascade_5pct_usd, cascade_10pct_usd, cascade_15pct_usd,
             top5_concentration, top10_concentration, hhi,
             positions_near_liq, positions_total, near_liq_borrow_usd,
             lb_margin, supply_cap_util, borrow_cap_util, bad_debt_15pct_stress,
             daily_vol_estimate)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            scan_id, timestamp, m["network"], m["asset_symbol"],
            m["total_borrow_usd"], m["total_supply_usd"],
            m["liquidation_threshold"], m["ltv"], m["liquidation_bonus"],
            m["supply_cap"], m["borrow_cap"],
            3.0, 0, 0, 0,  # placeholder buffer, cascades
            0.1, 0.2, 0.05,  # placeholder concentration
            0, 0, 0,  # placeholder near-liq
            0.01, 0.5, 0.5, 0, 0.03  # placeholder margins
        ))
    
    conn.commit()
    print(f"  [STUB] Computed placeholder diagnostics for {len(markets)} markets")
